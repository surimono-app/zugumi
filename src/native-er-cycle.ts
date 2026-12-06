import type { ErBranchBox } from "./native-er-branch";
import {
  erAbsoluteControlPoints,
  erMonotoneHorizontalEnds,
} from "./native-er-clearance";
import type { ErRouteEnds } from "./native-er-record-graph";

/** A cycle return may descend once and rise once, while its controls stay
 * monotone in x. Relative commands, extra excursions and vertical ports refuse. */
export function erCycleRouteEnds(path: string): ErRouteEnds | undefined {
  const direct = erMonotoneHorizontalEnds(path);
  if (direct) return direct;
  const points = erAbsoluteControlPoints(path);
  if (!points) return;
  const start = points[0],
    end = points[points.length - 1],
    sign = Math.sign(end.x - start.x);
  const first = points.find(
    (p) => Math.hypot(p.x - start.x, p.y - start.y) > 1e-6,
  );
  const last = [...points]
    .reverse()
    .find((p) => Math.hypot(p.x - end.x, p.y - end.y) > 1e-6);
  if (
    !sign ||
    !first ||
    !last ||
    Math.abs(first.y - start.y) > 1e-6 ||
    Math.abs(last.y - end.y) > 1e-6
  )
    return;
  let rising = false,
    descended = false;
  for (let i = 1; i < points.length; i++) {
    const dx = points[i].x - points[i - 1].x,
      dy = points[i].y - points[i - 1].y;
    if (dx * sign < -1e-6 || (rising && dy > 1e-6)) return;
    if (dy > 1e-6) descended = true;
    if (dy < -1e-6) {
      if (!descended) return;
      rising = true;
    }
  }
  const level = Math.max(...points.map((p) => p.y));
  if (!rising || level <= Math.max(start.y, end.y) + 2) return;
  return { start, end, detour: { side: 1, level } };
}

/** Preserve the three ordered horizontal ranks of one directed triangle. */
export function erThreeTableCycle(
  boxes: ErBranchBox[],
  ends: Array<[number, number]>,
  returning: boolean[],
  side: 1 | -1,
) {
  if (
    boxes.length !== 3 ||
    ends.length !== 3 ||
    returning.length !== 3 ||
    returning.filter(Boolean).length !== 1 ||
    boxes.some(
      (box) =>
        Object.values(box).some((v) => !Number.isFinite(v)) ||
        box.width <= 0 ||
        box.height <= 0,
    )
  )
    return;
  const ranks = boxes
    .map((_, i) => i)
    .sort((a, b) => side * (boxes[a].x - boxes[b].x));
  for (let i = 1; i < 3; i++) {
    const a = boxes[ranks[i - 1]],
      b = boxes[ranks[i]];
    if (side > 0 ? a.x + a.width + 1 > b.x : b.x + b.width + 1 > a.x) return;
  }
  const expected = [
    [ranks[0], ranks[1]],
    [ranks[1], ranks[2]],
    [ranks[2], ranks[0]],
  ];
  const routeIndexes = expected.map((pair) =>
    ends.findIndex(([a, b]) => a === pair[0] && b === pair[1]),
  );
  if (
    routeIndexes.some((i) => i < 0) ||
    new Set(routeIndexes).size !== 3 ||
    !returning[routeIndexes[2]]
  )
    return;
  const center = (i: number) => boxes[i].y + boxes[i].height / 2;
  if (center(ranks[1]) + 2 >= Math.min(center(ranks[0]), center(ranks[2])))
    return;
  return { ranks, routeIndexes, side };
}

/** Use the two inter-rank corridors for a lower return, with horizontal
 * tangents at both unchanged endpoint sides. All turns stay outside tables. */
export function erCycleReturnRoute(
  start: { x: number; y: number },
  end: { x: number; y: number },
  firstTurn: number,
  lastTurn: number,
  lane: number,
) {
  if (
    ![start.x, start.y, end.x, end.y, firstTurn, lastTurn, lane].every(
      Number.isFinite,
    )
  )
    return;
  const sign = Math.sign(end.x - start.x);
  if (
    !sign ||
    (firstTurn - start.x) * sign < 16 ||
    (lastTurn - firstTurn) * sign < 24 ||
    (end.x - lastTurn) * sign < 16 ||
    lane < Math.max(start.y, end.y) + 16
  )
    return;
  const r = 6,
    rx = r * sign;
  return `M${start.x},${start.y} L${firstTurn - rx},${start.y} Q${firstTurn},${start.y} ${firstTurn},${start.y + r} L${firstTurn},${lane - r} Q${firstTurn},${lane} ${firstTurn + rx},${lane} L${lastTurn - rx},${lane} Q${lastTurn},${lane} ${lastTurn},${lane - r} L${lastTurn},${end.y + r} Q${lastTurn},${end.y} ${lastTurn + rx},${end.y} L${end.x},${end.y}`;
}
