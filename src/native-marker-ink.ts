/** Exact polygonal paint for the known closed state arrow. No SVG path parsing
 * or point sampling is used: a narrow paper patch must not erase its stroke. */
export interface InkPoint {
  x: number;
  y: number;
}
export interface InkBox {
  left: number;
  top: number;
  right: number;
  bottom: number;
}
const cross = (a: InkPoint, b: InkPoint) => a.x * b.y - a.y * b.x;
const subtract = (a: InkPoint, b: InkPoint) => ({ x: a.x - b.x, y: a.y - b.y });
const add = (a: InkPoint, b: InkPoint, scale = 1) => ({
  x: a.x + b.x * scale,
  y: a.y + b.y * scale,
});
const coordinate = String.raw`[+-]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][+-]?\d+)?`;
const linearTail = new RegExp(
  `(${coordinate})\\s*,\\s*(${coordinate})\\s*L\\s*(${coordinate})\\s*,\\s*(${coordinate})\\s*$`,
  "u",
);

/** Mermaid's supported state paths end in an absolute straight segment.
 * An approximate tangent on an unknown curved tail is not an ink bound. */
export function stateArrowEnd(path: string) {
  if (/[achlmqstvz]/u.test(path)) return;
  const values = linearTail.exec(path)?.slice(1).map(Number);
  if (!values || values.some((value) => !Number.isFinite(value))) return;
  const [x1, y1, x2, y2] = values;
  if (Math.hypot(x2 - x1, y2 - y1) < 1e-6) return;
  return {
    x: x2,
    y: y2,
    angle: (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI,
  };
}

export function stateArrowPaint(
  strokeWidth: number,
  join: string,
  miterLimit: number,
): InkPoint[][] | undefined {
  if (
    !Number.isFinite(strokeWidth) ||
    strokeWidth < 0 ||
    strokeWidth > 32 ||
    !Number.isFinite(miterLimit) ||
    miterLimit < 1 ||
    miterLimit > 32 ||
    !["miter", "bevel"].includes(join)
  )
    return;
  const vertices = [
    { x: 19, y: 7 },
    { x: 9, y: 13 },
    { x: 14, y: 7 },
    { x: 9, y: 1 },
  ];
  const result = [vertices];
  if (strokeWidth === 0) return result;
  const radius = strokeWidth / 2;
  const directions = vertices.map((point, index) => {
    const delta = subtract(vertices[(index + 1) % vertices.length], point);
    const length = Math.hypot(delta.x, delta.y);
    return { x: delta.x / length, y: delta.y / length };
  });
  for (let index = 0; index < vertices.length; index++) {
    const point = vertices[index],
      next = vertices[(index + 1) % vertices.length];
    const direction = directions[index],
      normal = { x: -direction.y, y: direction.x };
    result.push([
      add(point, normal, radius),
      add(next, normal, radius),
      add(next, normal, -radius),
      add(point, normal, -radius),
    ]);
    const previous =
      directions[(index + vertices.length - 1) % vertices.length];
    const turn = cross(previous, direction);
    if (Math.abs(turn) < 1e-8) return;
    // Rectangular stroke segments already cover the inside of the turn.
    const side = turn > 0 ? -1 : 1;
    const first = add(point, { x: -previous.y, y: previous.x }, side * radius);
    const last = add(point, normal, side * radius);
    const distance = cross(subtract(last, first), direction) / turn;
    const miter = add(first, previous, distance);
    const withinLimit =
      Math.hypot(miter.x - point.x, miter.y - point.y) <=
      radius * miterLimit + 1e-9;
    result.push(
      join === "miter" && withinLimit
        ? [point, first, miter, last]
        : [point, first, last],
    );
  }
  return result;
}

/** Includes touching boundaries and a small numeric margin in SVG root units. */
export function polygonTouchesBox(
  polygon: readonly InkPoint[],
  box: InkBox,
  margin = 0.05,
): boolean {
  if (
    polygon.length < 3 ||
    polygon.some((p) => !Number.isFinite(p.x) || !Number.isFinite(p.y)) ||
    ![box.left, box.top, box.right, box.bottom, margin].every(
      Number.isFinite,
    ) ||
    margin < 0
  )
    return true;
  const target = {
    left: box.left - margin,
    top: box.top - margin,
    right: box.right + margin,
    bottom: box.bottom + margin,
  };
  const inside = (point: InkPoint) =>
    point.x >= target.left &&
    point.x <= target.right &&
    point.y >= target.top &&
    point.y <= target.bottom;
  if (polygon.some(inside)) return true;
  for (let index = 0; index < polygon.length; index++) {
    const a = polygon[index],
      b = polygon[(index + 1) % polygon.length];
    let enter = 0,
      exit = 1;
    for (const [origin, delta, low, high] of [
      [a.x, b.x - a.x, target.left, target.right],
      [a.y, b.y - a.y, target.top, target.bottom],
    ]) {
      if (Math.abs(delta) < 1e-12) {
        if (origin < low || origin > high) {
          enter = 1;
          exit = 0;
          break;
        }
      } else {
        const first = (low - origin) / delta,
          last = (high - origin) / delta;
        enter = Math.max(enter, Math.min(first, last));
        exit = Math.min(exit, Math.max(first, last));
      }
    }
    if (enter <= exit) return true;
  }
  // A rectangle entirely enclosed by a concave arrow has no crossing edges.
  let enclosed = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const a = polygon[i],
      b = polygon[j];
    if (
      a.y > target.top !== b.y > target.top &&
      target.left < ((b.x - a.x) * (target.top - a.y)) / (b.y - a.y) + a.x
    )
      enclosed = !enclosed;
  }
  return enclosed;
}
