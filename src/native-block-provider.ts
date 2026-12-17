import type { Point } from "./layout/types";
import type { BlockBox } from "./native-block-grid";

const number = /-?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?/i.source;
const pair = `${number},${number}`;
const cylinder = new RegExp(
  `^M(${pair}) a(${pair}) 0,0,0 (${pair}) a(${pair}) 0,0,0 (${pair}) l(${pair}) a(${pair}) 0,0,0 (${pair}) l(${pair})$`,
  "u",
);
export function nativeBlockCylinder(d: string) {
  const match = cylinder.exec(d);
  if (!match) return null;
  const [
    start,
    cap,
    width,
    back,
    returnWidth,
    wall,
    bottom,
    bottomWidth,
    close,
  ] = match.slice(1).map((v) => v.split(",").map(Number));
  const [rx, ry] = cap;
  if (
    !(rx > 0 && ry > 0 && wall[1] > 0) ||
    start[0] !== 0 ||
    start[1] !== ry ||
    width[0] !== 2 * rx ||
    width[1] !== 0 ||
    back[0] !== rx ||
    back[1] !== ry ||
    returnWidth[0] !== -2 * rx ||
    returnWidth[1] !== 0 ||
    wall[0] !== 0 ||
    bottom[0] !== rx ||
    bottom[1] !== ry ||
    bottomWidth[0] !== 2 * rx ||
    bottomWidth[1] !== 0 ||
    close[0] !== 0 ||
    close[1] !== -wall[1]
  )
    return null;
  return { width: 2 * rx, height: wall[1] + 2 * ry, ry };
}
export function nativeBlockEdgeOwner(
  root: string,
  source: string,
  target: string,
  dataId: string | null,
  id: string,
) {
  const expected = [root, 1, source, target].join("-");
  return dataId === expected && id === `${root}-${expected}`;
}
const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);
function onFacingOutline(p: Point, b: BlockBox, other: BlockBox) {
  const dx = other.cx - b.cx,
    dy = other.cy - b.cy;
  const along = (p.x - b.cx) * dx + (p.y - b.cy) * dy;
  // Native cylinders displace a diagonal cap port slightly when correcting
  // the ellipse. Require the correct facing side and the same center ray.
  const across =
    Math.abs((p.x - b.cx) * dy - (p.y - b.cy) * dx) / Math.hypot(dx, dy);
  if (!(along > 0 && across <= (b.kind === "cylinder" ? 0.75 : 0.05)))
    return false;
  return outlineDistanceBound(p, b) <= 0.12;
}

// Distance to a known point on either the wall or cap. The distance to the
// nearest outline point can only be smaller, including on an elliptical cap.
function outlineDistanceBound(p: Point, b: BlockBox) {
  const x = Math.abs(p.x - b.cx),
    y = Math.abs(p.y - b.cy);
  const rx = b.width / 2,
    ry = b.ry ?? 0,
    wall = b.height / 2 - ry;
  const rimX = Math.min(rx, x),
    rimY = wall + ry * Math.sqrt(1 - (rimX / rx) ** 2);
  return Math.min(
    Math.hypot(x - rx, Math.max(0, y - wall)),
    Math.hypot(x - rimX, y - rimY),
  );
}
const spline = new RegExp(
  `^M${pair}L${pair}(?:C${pair},${pair},${pair}C${pair},${pair},${pair}L${pair})?$`,
  "u",
);
export function nativeBlockEdgeState(
  a: BlockBox,
  b: BlockBox,
  data: string,
  d: string,
  length: number,
): "defective" | "clear" | "unknown" {
  if (
    data.length > 2048 ||
    d.length > 2048 ||
    !spline.test(d) ||
    !(length > 0 && Number.isFinite(length))
  )
    return "unknown";
  let points: Point[];
  try {
    points = JSON.parse(atob(data));
  } catch {
    return "unknown";
  }
  if (
    !Array.isArray(points) ||
    points.length !== 3 ||
    !points.every(
      (p) =>
        p &&
        Object.keys(p).length === 2 &&
        Number.isFinite(p.x) &&
        Number.isFinite(p.y),
    )
  )
    return "unknown";
  const [start, mid, end] = points;
  if (
    !onFacingOutline(start, a, b) ||
    !onFacingOutline(end, b, a) ||
    distance(mid, { x: (a.cx + b.cx) / 2, y: (a.cy + b.cy) / 2 }) > 0.02
  )
    return "unknown";
  const vertices = Array.from(d.matchAll(new RegExp(pair, "gu")), (m) => {
    const [x, y] = m[0].split(",").map(Number);
    return { x, y };
  });
  const first = vertices[0],
    last = vertices[vertices.length - 1];
  // Mermaid shortens both ends on routes shorter than its marker advance.
  // Its spline must still be local to this pair of independently owned ports.
  if (
    distance(first, start) > 8.01 ||
    distance(last, end) > 4.02 ||
    vertices.some((p) =>
      ["x", "y"].some((k) => {
        const axis = k as keyof Point;
        return (
          p[axis] < Math.min(...points.map((q) => q[axis])) - 8.01 ||
          p[axis] > Math.max(...points.map((q) => q[axis])) + 8.01
        );
      }),
    )
  )
    return "unknown";
  const prev = vertices.findLast((p) => distance(p, last) > 0.001);
  if (!prev) return "unknown";
  const norm = distance(prev, last),
    dx = (last.x - prev.x) / norm,
    dy = (last.y - prev.y) / norm;
  const tip = { x: last.x + 4 * dx, y: last.y + 4 * dy };
  const forward = dx * (b.cx - a.cx) + dy * (b.cy - a.cy);
  const straight =
    vertices.every(
      (p) => Math.abs((p.x - first.x) * dy - (p.y - first.y) * dx) < 0.002,
    ) && Math.abs(distance(first, last) - length) < 0.01;
  // Existing routes need six exposed pixels. The planner budgets seven
  // for a new route. Only deduct ink covered by this verified unit stroke
  // and, on a straight path, the four pixels behind the marker reference.
  const sourceStroke = Math.max(0, 0.5 - outlineDistanceBound(first, a));
  const exposedUpperBound = length - sourceStroke - (straight ? 4 : 0);
  return exposedUpperBound < 6 || forward <= 0 || distance(tip, end) > 1
    ? "defective"
    : "clear";
}
