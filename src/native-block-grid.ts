import type { Point } from "./layout/types";

import type {
  BlockEdge,
  BlockGrid,
  BlockKind,
} from "./native-block-grid-source";

export {
  type BlockGrid,
  type BlockGridNode,
  parseBlockGrid,
} from "./native-block-grid-source";

export interface BlockBox {
  id: string;
  kind: BlockKind;
  cx: number;
  cy: number;
  width: number;
  height: number;
  ry?: number;
}

export interface BlockRoute extends BlockEdge {
  start: Point;
  mid: Point;
  end: Point;
  shaftEnd: Point;
  tip: Point;
}

type Size = { width: number; height: number };
type Bounds = Point & Size;
type Result =
  | { status: "unchanged" }
  | { status: "unsupported"; reason: string }
  | {
      status: "candidate";
      boxes: BlockBox[];
      edges: BlockRoute[];
      viewBox: Bounds;
    };

const gap = 22;
const tolerance = 0.02;
function advance(p: Point, u: Point, d: number): Point {
  return { x: p.x + u.x * d, y: p.y + u.y * d };
}
function dot(a: Point, b: Point) {
  return a.x * b.x + a.y * b.y;
}
function minus(a: Point, b: Point) {
  return { x: a.x - b.x, y: a.y - b.y };
}
function normal(u: Point) {
  return { x: -u.y, y: u.x };
}
function unit(p: Point) {
  const length = Math.hypot(p.x, p.y);
  return { x: p.x / length, y: p.y / length };
}
function center(b: BlockBox) {
  return { x: b.cx, y: b.cy };
}

// Return an outward unit support normal as well as the point of contact.
function boundary(b: BlockBox, u: Point) {
  const rx = b.width / 2,
    h = b.height / 2,
    ry = b.ry ?? 0;
  const side = rx / Math.abs(u.x),
    wall = h - ry;
  if (Math.abs(u.y) * side <= wall || u.y === 0) {
    return {
      point: advance(center(b), u, side),
      normal: { x: Math.sign(u.x), y: 0 },
    };
  }
  if (b.kind === "rect") {
    return {
      point: advance(center(b), u, h / Math.abs(u.y)),
      normal: { x: 0, y: Math.sign(u.y) },
    };
  }
  // Intersect from the cap's horizontal diameter outward to avoid subtracting
  // two large, nearly equal roots for a shallow cap on a tall cylinder.
  const base = wall / Math.abs(u.y);
  const x0 = (base * u.x) / rx,
    dx = u.x / rx,
    dy = u.y / ry;
  const a = dx * dx + dy * dy,
    halfB = x0 * dx,
    c = 1 - x0 * x0;
  const t = base + c / (Math.sqrt(halfB * halfB + a * c) + halfB);
  const point = advance(center(b), u, t);
  return {
    point,
    normal: unit({
      x: (t * u.x) / rx ** 2,
      y: (t * u.y - Math.sign(u.y) * wall) / ry ** 2,
    }),
  };
}

type Polygon = Point[];
function separated(a: Polygon, b: Polygon, clearance: number) {
  // A projected clearance on any separating axis is a lower bound on the
  // true clearance. Ambiguous corner-to-corner distances are rejected.
  for (const polygon of [a, b]) {
    for (let i = 0; i < polygon.length; i++) {
      const axis = unit(
        normal(minus(polygon[(i + 1) % polygon.length], polygon[i])),
      );
      const aa = a.map((p) => dot(p, axis)),
        bb = b.map((p) => dot(p, axis));
      if (
        Math.min(...aa) - Math.max(...bb) >= clearance ||
        Math.min(...bb) - Math.max(...aa) >= clearance
      )
        return true;
    }
  }
  return false;
}
function outlineBounds(b: BlockBox): Polygon {
  const x = b.width / 2,
    y = b.height / 2;
  return [
    { x: b.cx - x, y: b.cy - y },
    { x: b.cx + x, y: b.cy - y },
    { x: b.cx + x, y: b.cy + y },
    { x: b.cx - x, y: b.cy + y },
  ];
}

function makeRoute(edge: BlockEdge, a: BlockBox, b: BlockBox) {
  const axis = unit(minus(center(b), center(a))),
    side = normal(axis);
  const departure = boundary(a, axis),
    start = departure.point;
  const target = boundary(b, { x: -axis.x, y: -axis.y }),
    end = target.point;
  const tip = advance(end, axis, -0.25),
    shaftEnd = advance(tip, axis, -4);
  // Subtract the clipped marker length and the distance to the source's
  // outer stroke, projected onto the ray at the departure angle.
  const sourceNormal = departure.normal;
  if (dot(minus(tip, start), axis) - 8 - 0.5 / dot(axis, sourceNormal) < 7)
    return "Exposed shaft is too short";
  // Rounded outward from the six vertices of the stroked native triangle
  // after clipping to the 8 by 8 marker viewport.
  const head = [
    [-8, -4],
    [-7.1055, -4],
    [0, -0.4473],
    [0, 0.4473],
    [-7.1055, 4],
    [-8, 4],
  ].map(([x, y]) => advance(advance(tip, axis, x), side, y));
  if (
    ![start, end, departure.normal, target.normal, ...head].every(
      (p) => Number.isFinite(p.x) && Number.isFinite(p.y),
    )
  )
    return "Invalid connector geometry";
  for (let i = 0; i < head.length; i++) {
    const depth = -dot(minus(head[i], end), target.normal);
    if (depth > (i === 2 || i === 3 ? 0.5 : -0.5))
      return "Arrowhead contacts its target outline";
    if (dot(minus(head[i], start), sourceNormal) < 1.5)
      return "Arrowhead contacts its source outline";
  }
  const shaft = [
    advance(start, side, 0.5),
    advance(shaftEnd, side, 0.5),
    advance(shaftEnd, side, -0.5),
    advance(start, side, -0.5),
  ];
  if ([shaft[1], shaft[2]].some((p) => dot(minus(p, end), target.normal) < 0.5))
    return "Shaft contacts its target outline";
  const route: BlockRoute = {
    ...edge,
    start,
    end,
    mid: { x: (start.x + end.x) / 2, y: (start.y + end.y) / 2 },
    shaftEnd,
    tip,
  };
  return { route, head, shaft };
}
function routesFor(grid: BlockGrid, boxes: BlockBox[]): BlockRoute[] | string {
  const byId = new Map(boxes.map((b) => [b.id, b]));
  const routes: BlockRoute[] = [],
    previous: Polygon[] = [];
  for (const edge of grid.edges) {
    const a = byId.get(edge.source),
      b = byId.get(edge.target);
    if (!a || !b) return "Missing connector endpoint";
    const built = makeRoute(edge, a, b);
    if (typeof built === "string") return built;
    const ink = [built.head, built.shaft];
    for (const box of boxes) {
      if (box === a || box === b) continue;
      if (ink.some((p) => !separated(p, outlineBounds(box), 1.5)))
        return "Connector contacts a third block";
    }
    if (ink.some((p) => previous.some((other) => !separated(p, other, 1))))
      return "Connectors intersect or lack clearance";
    routes.push(built.route);
    previous.push(...ink);
  }
  return routes;
}
function measure(grid: BlockGrid, input: readonly BlockBox[]) {
  const byId = new Map(input.map((b) => [b.id, b]));
  if (byId.size !== grid.nodes.length || byId.size !== input.length)
    return null;
  const boxes: BlockBox[] = [],
    rowY: number[] = [],
    height: number[] = [],
    cols: number[] = [];
  for (const node of grid.nodes) {
    const b = byId.get(node.id);
    if (
      !b ||
      b.kind !== node.kind ||
      ![b.cx, b.cy, b.width, b.height].every(Number.isFinite) ||
      Math.min(b.width, b.height) <= 0
    )
      return null;
    if (
      b.kind === "cylinder"
        ? !(b.ry && b.ry > 0 && 2 * b.ry < b.height)
        : b.ry !== undefined
    )
      return null;
    if (Math.abs((rowY[node.row] ?? b.cy) - b.cy) > tolerance) return null;
    boxes.push(b);
    cols.push(node.column + (node.span - 1) / 2);
    rowY[node.row] ??= b.cy;
    height[node.row] = Math.max(height[node.row] ?? 0, b.height);
  }
  if (rowY.some((y, i) => i > 0 && y <= rowY[i - 1])) return null;
  const min = Math.min(...cols),
    max = Math.max(...cols),
    left = boxes[cols.indexOf(min)].cx;
  const pitch =
    max === min ? 0 : (boxes[cols.indexOf(max)].cx - left) / (max - min);
  if (
    (max !== min && pitch <= 0) ||
    boxes.some(
      (b, i) => Math.abs(b.cx - left - (cols[i] - min) * pitch) > tolerance,
    )
  )
    return null;
  return { boxes, cols, min, left, pitch, rowY, height };
}
function viewport(boxes: BlockBox[]): Bounds {
  const x = Math.min(...boxes.map((b) => b.cx - b.width / 2)) - 5,
    y = Math.min(...boxes.map((b) => b.cy - b.height / 2)) - 5;
  return {
    x,
    y,
    width: Math.max(...boxes.map((b) => b.cx + b.width / 2)) + 5 - x,
    height: Math.max(...boxes.map((b) => b.cy + b.height / 2)) + 5 - y,
  };
}
function disjointBoxes(boxes: BlockBox[]) {
  return boxes.every((b, i) =>
    boxes
      .slice(0, i)
      .every(
        (other) =>
          Math.abs(b.cx - other.cx) > (b.width + other.width) / 2 + 1 ||
          Math.abs(b.cy - other.cy) > (b.height + other.height) / 2 + 1,
      ),
  );
}

export function planBlockGrid(
  grid: BlockGrid,
  input: readonly BlockBox[],
  limits: Size,
): Result {
  if (![limits.width, limits.height].every((v) => Number.isFinite(v) && v > 0))
    return { status: "unsupported", reason: "Invalid paper area" };
  const measurements = measure(grid, input);
  if (!measurements)
    return {
      status: "unsupported",
      reason: "Source grid and measured outlines disagree",
    };
  const { boxes, cols, min, left, pitch, rowY, height } = measurements;
  const originalView = viewport(boxes);
  if (originalView.width > limits.width || originalView.height > limits.height)
    return {
      status: "unsupported",
      reason: "Original exceeds the paper area at unit scale",
    };
  if (disjointBoxes(boxes) && Array.isArray(routesFor(grid, boxes)))
    return { status: "unchanged" };
  const newPitch = Math.max(
    pitch,
    ...boxes.map((b, i) => (b.width + gap) / grid.nodes[i].span),
  );
  const newY = [rowY[0]];
  for (let i = 1; i < rowY.length; i++) {
    newY.push(
      newY[i - 1] +
        Math.max(rowY[i] - rowY[i - 1], gap + (height[i] + height[i - 1]) / 2),
    );
  }
  const moved = boxes.map((b, i) => ({
    ...b,
    cx: left + (cols[i] - min) * newPitch,
    cy: newY[grid.nodes[i].row],
  }));
  const viewBox = viewport(moved);
  if (
    !Number.isFinite(viewBox.width) ||
    !Number.isFinite(viewBox.height) ||
    viewBox.width > limits.width ||
    viewBox.height > limits.height
  )
    return {
      status: "unsupported",
      reason: "Grid exceeds the paper area at unit scale",
    };
  if (!disjointBoxes(moved))
    return { status: "unsupported", reason: "Block outlines overlap" };
  const edges = routesFor(grid, moved);
  if (typeof edges === "string")
    return { status: "unsupported", reason: edges };
  return { status: "candidate", boxes: moved, edges, viewBox };
}

// Recomputing the viewBox can move a measurement by one representable
// step. Compare unrounded, positive point sizes without a fixed tolerance.
export function sameBlockTextSize(chosen: number, trial: number | undefined) {
  return (
    trial !== undefined &&
    Number.isFinite(chosen) &&
    Number.isFinite(trial) &&
    chosen > 0 &&
    trial > 0 &&
    Math.abs(chosen - trial) <= Number.EPSILON * Math.min(chosen, trial)
  );
}
