import {
  expand,
  samePoint,
  segmentHits,
  segments,
  segmentsTouch,
  sharedSegment,
  simplify,
} from "./geometry";
import { type SpatialIndex, segmentBox } from "./spatial";
import { type Box, PaperLayoutError, type Point } from "./types";

type Line = [Point, Point];
export interface Lane {
  line: Line;
  frame: boolean;
  owner?: string;
}
interface RoutingArea {
  barriers: SpatialIndex<Box>;
  prior: SpatialIndex<Lane>;
  width: number;
  height: number;
  inkInset: number;
  owner: string;
  exclusive?: { lines: Line[]; start: Point; end: Point };
  continuation?: { before: Point; after: Point; leg: number };
}
const frameClearance = 4.5;
function proximity(a: Point, b: Point, c: Point, d: Point, gap: number) {
  const h = Math.abs(a.y - b.y) < 0.001,
    k = Math.abs(c.y - d.y) < 0.001;
  if (h !== k) return 0;
  const normal = h ? "y" : "x",
    axis = h ? "x" : "y";
  const distance = Math.abs(a[normal] - c[normal]);
  if (distance >= gap) return 0;
  const shared =
    Math.min(Math.max(a[axis], b[axis]), Math.max(c[axis], d[axis])) -
    Math.max(Math.min(a[axis], b[axis]), Math.min(c[axis], d[axis]));
  return (Math.max(0, shared) * (gap - distance)) / gap;
}

export const distance = (a: Point, b: Point) =>
  Math.abs(a.x - b.x) + Math.abs(a.y - b.y);
function crosses(a: Point, b: Point, c: Point, d: Point) {
  if (a.x === b.x && c.y === d.y)
    return (
      Math.min(c.x, d.x) < a.x &&
      a.x < Math.max(c.x, d.x) &&
      Math.min(a.y, b.y) < c.y &&
      c.y < Math.max(a.y, b.y)
    );
  if (a.y === b.y && c.x === d.x) return crosses(c, d, a, b);
  return false;
}
function interference(a: Point, b: Point, area: RoutingArea): number {
  const exclusive = area.exclusive;
  if (exclusive) {
    for (const [c, d] of exclusive.lines) {
      if (!segmentsTouch(a, b, c, d)) continue;
      if (sharedSegment(a, b, c, d) > 0.001) return Infinity;
      // Only this leg's two intended joints may touch lines already owned
      // by the same edge. Thus two grid steps cannot meet on its previous leg.
      const joinsAt = (p: Point) =>
        (samePoint(a, p) || samePoint(b, p)) &&
        (samePoint(c, p) || samePoint(d, p));
      if (!joinsAt(exclusive.start) && !joinsAt(exclusive.end)) return Infinity;
    }
  }
  let cost = 0;
  for (const {
    line: [c, d],
    frame,
    owner,
  } of area.prior.near(expand(segmentBox(a, b), frameClearance))) {
    if (owner === area.owner) continue;
    const shared = sharedSegment(a, b, c, d);
    if (!frame && shared > 0.8) return Infinity;
    cost += 60 * shared;
    cost += 8 * proximity(a, b, c, d, frame ? frameClearance : 2.1);
    if (!frame && crosses(a, b, c, d)) cost += 18;
  }
  return cost;
}
function onPaper(p: Point, width: number, height: number, inset: number) {
  return (
    p.x >= inset &&
    p.x <= width - inset &&
    p.y >= inset &&
    p.y <= height - inset
  );
}
function reverses(a: Point, b: Point, c: Point) {
  return (b.x - a.x) * (c.x - b.x) + (b.y - a.y) * (c.y - b.y) < -0.001;
}

/** Score turns on the printed connector, including the fixed straight pieces
 * at a node or caption. Counting bends only between the two routing gates
 * makes an elbow flush against the arrowhead artificially cheap. */
function bendCost(points: Point[], continuation: RoutingArea["continuation"]) {
  if (!continuation) return Math.max(0, points.length - 2) * 7;
  const path = simplify([continuation.before, ...points, continuation.after]);
  if (path.length <= 2) return 0;
  const ideal = continuation.leg;
  let cost = 7 * (path.length - 2);
  for (let i = 1; i < path.length; i++) {
    const a = path[i - 1],
      b = path[i],
      next = path[i + 1];
    // Folding back over a terminal stub is not a valid connection.
    if (next && reverses(a, b, next)) return Infinity;
    const missing = Math.max(0, ideal - distance(a, b));
    cost += (2 * missing * missing) / ideal;
  }
  const first = distance(path[0], path[1]);
  const last = distance(path[path.length - 2], path[path.length - 1]);
  // Among comparable three-leg routes, the centered rail gives equal
  // breathing room to the tail and the arrowhead for any paper scale.
  if (path.length === 4)
    cost += ideal * (Math.abs(first - last) / (first + last));
  return cost;
}
export function possibleRoute(
  start: Point,
  end: Point,
  area: RoutingArea,
): Point[] {
  const { barriers, width, height } = area;
  if (samePoint(start, end)) return [start];
  let choice: Point[] | undefined;
  let best = Number.POSITIVE_INFINITY;
  const length = distance(start, end);
  function test(candidate: Point[]) {
    const path = simplify(candidate);
    if (path.some((p) => !onPaper(p, width, height, area.inkInset))) return;
    let cost = bendCost(path, area.continuation);
    for (const [a, b] of segments(path)) {
      if (barriers.near(segmentBox(a, b)).some((box) => segmentHits(a, b, box)))
        return;
      cost += distance(a, b) + interference(a, b, area);
      if (cost >= best) return;
    }
    best = cost;
    choice = path;
  }
  if (Math.abs(start.x - end.x) < 0.001 || Math.abs(start.y - end.y) < 0.001)
    test([start, end]);
  if (best === length && choice) return choice;
  test([start, { x: start.x, y: end.y }, end]);
  test([start, { x: end.x, y: start.y }, end]);
  const xs = new Set([(start.x + end.x) / 2]),
    ys = new Set([(start.y + end.y) / 2]);
  for (const box of barriers.near(expand(segmentBox(start, end), 65))) {
    xs.add(box.x);
    xs.add(box.x + box.width);
    ys.add(box.y);
    ys.add(box.y + box.height);
  }
  // Give a fan-in more than one parallel lane between node rows.
  for (const fraction of [0.15, 0.3, 0.7, 0.85]) {
    xs.add(start.x + (end.x - start.x) * fraction);
    ys.add(start.y + (end.y - start.y) * fraction);
  }
  for (const x of xs) test([start, { x, y: start.y }, { x, y: end.y }, end]);
  for (const y of ys) test([start, { x: start.x, y }, { x: end.x, y }, end]);
  if (choice && best < length + 60) return choice;
  // More complicated obstructions need several turns. The visibility grid only
  // contains start/end, obstacle sides and a surrounding lane on the page.
  const route = gridRoute(start, end, area, best);
  if (route) {
    if (!area.continuation) return route;
    test(route);
  }
  if (choice) return choice;
  throw new PaperLayoutError(
    "route-obstructed",
    "edges",
    "ノードとラベルを避けて辺を通す余白がありません。",
  );
}
interface Visit {
  idx: number;
  cost: number;
  estimate: number;
}
function heapPush(heap: Visit[], v: Visit) {
  let i = heap.length;
  heap.push(v);
  while (i) {
    const p = (i - 1) >> 1;
    if (heap[p].estimate <= v.estimate) break;
    heap[i] = heap[p];
    i = p;
  }
  heap[i] = v;
}
function heapPop(heap: Visit[]): Visit {
  const root = heap[0],
    tail = heap.pop();
  if (!tail || !heap.length) return root;
  let i = 0;
  while (i * 2 + 1 < heap.length) {
    let c = i * 2 + 1;
    if (c + 1 < heap.length && heap[c + 1].estimate < heap[c].estimate) c++;
    if (tail.estimate <= heap[c].estimate) break;
    heap[i] = heap[c];
    i = c;
  }
  heap[i] = tail;
  return root;
}
function gridRoute(
  start: Point,
  end: Point,
  area: RoutingArea,
  bound: number,
): Point[] | undefined {
  const { barriers, width, height } = area;
  const outer = Math.max(1, area.inkInset);
  const xs = new Set([start.x, end.x, outer, width - outer]),
    ys = new Set([start.y, end.y, outer, height - outer]);
  // A finite detour window limits the grid size of an edge in a very long chart.
  const radius = Math.max(60, Math.min(200, distance(start, end)));
  const local = barriers.near(expand(segmentBox(start, end), radius));
  for (const b of local) {
    xs.add(b.x);
    xs.add(b.x + b.width);
    ys.add(b.y);
    ys.add(b.y + b.height);
  }
  for (const line of area.exclusive?.lines ?? []) {
    for (const p of line) {
      for (const offset of [-2.5, 0, 2.5]) {
        xs.add(p.x + offset);
        ys.add(p.y + offset);
      }
    }
  }
  if (
    !onPaper(start, width, height, area.inkInset) ||
    !onPaper(end, width, height, area.inkInset)
  )
    return;
  const xx = [...xs]
    .filter((x) => x >= area.inkInset && x <= width - area.inkInset)
    .sort((a, b) => a - b);
  const yy = [...ys]
    .filter((y) => y >= area.inkInset && y <= height - area.inkInset)
    .sort((a, b) => a - b);
  const nx = xx.length,
    ny = yy.length;
  if (nx * ny > 45000) return undefined;
  const pos = (x: number, y: number) => y * nx + x;
  const first = pos(xx.indexOf(start.x), yy.indexOf(start.y));
  const last = pos(xx.indexOf(end.x), yy.indexOf(end.y));
  const scores = new Float64Array(nx * ny * 3).fill(Number.POSITIVE_INFINITY);
  const pred = new Int32Array(scores.length).fill(-1);
  const heap: Visit[] = [
    { idx: first * 3, cost: 0, estimate: distance(start, end) },
  ];
  scores[first * 3] = 0;
  // A long detour may leave the window. Every candidate segment is still
  // checked against every obstacle, including those outside that window.
  const costs = new Map<number, number>();
  while (heap.length) {
    const entry = heapPop(heap);
    if (entry.cost !== scores[entry.idx] || entry.estimate >= bound) continue;
    const vertex = Math.floor(entry.idx / 3),
      dir = entry.idx % 3;
    const x = vertex % nx,
      y = Math.floor(vertex / nx);
    if (vertex === last) {
      const path: Point[] = [];
      for (let key = entry.idx; key >= 0; key = pred[key]) {
        const v = Math.floor(key / 3);
        path.push({ x: xx[v % nx], y: yy[Math.floor(v / nx)] });
      }
      return simplify(path.reverse());
    }
    const a = { x: xx[x], y: yy[y] };
    for (const [dx, dy, d] of [
      [-1, 0, 1],
      [1, 0, 1],
      [0, -1, 2],
      [0, 1, 2],
    ]) {
      const nextX = x + dx,
        nextY = y + dy;
      if (nextX < 0 || nextX >= nx || nextY < 0 || nextY >= ny) continue;
      const neighbor = pos(nextX, nextY),
        b = { x: xx[nextX], y: yy[nextY] };
      if (
        area.continuation &&
        ((vertex === first && reverses(area.continuation.before, a, b)) ||
          (neighbor === last && reverses(a, b, area.continuation.after)))
      )
        continue;
      const segmentKey = Math.min(vertex, neighbor) * 2 + (d - 1);
      let part = costs.get(segmentKey);
      if (part === undefined) {
        part = barriers
          .near(segmentBox(a, b))
          .some((box) => segmentHits(a, b, box))
          ? Number.POSITIVE_INFINITY
          : distance(a, b) + interference(a, b, area);
        costs.set(segmentKey, part);
      }
      const cost = entry.cost + part + (dir !== 0 && dir !== d ? 7 : 0);
      const key = neighbor * 3 + d;
      if (cost >= scores[key]) continue;
      scores[key] = cost;
      pred[key] = entry.idx;
      heapPush(heap, { idx: key, cost, estimate: cost + distance(b, end) });
    }
  }
  return undefined;
}
