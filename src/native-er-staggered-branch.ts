import type { ErBox } from "./native-er-clearance";

export interface ErStaggeredPoint {
  x: number;
  y: number;
}
export interface ErStaggeredEdge {
  leaf: number;
  startGap: number;
  startY: number;
  endGap: number;
  endY: number;
  forward: number;
  backward: number;
  captionWidth: number;
  captionHeight: number;
}

/** Exact clipping for the bounded straight segments emitted by this policy. */
export function erSegmentHitsBox(
  a: ErStaggeredPoint,
  b: ErStaggeredPoint,
  box: ErBox,
  padding = 0,
) {
  let first = 0;
  let last = 1;
  for (const [key, low, high] of [
    ["x", box.left - padding, box.right + padding],
    ["y", box.top - padding, box.bottom + padding],
  ] as const) {
    const delta = b[key] - a[key];
    if (Math.abs(delta) < 1e-9) {
      if (a[key] < low || a[key] > high) return false;
      continue;
    }
    let entry = (low - a[key]) / delta;
    let exit = (high - a[key]) / delta;
    if (entry > exit) [entry, exit] = [exit, entry];
    first = Math.max(first, entry);
    last = Math.min(last, exit);
    if (first > last) return false;
  }
  return true;
}

/** An explicitly different LR policy: retain center order and side ports,
 * but put complete tables in disjoint vertical bands with outside detours. */
export function planErStaggeredBranch(input: {
  tables: ReadonlyArray<{ width: number; height: number }>;
  hub: number;
  leaves: ReadonlyArray<number>;
  edges: ReadonlyArray<ErStaggeredEdge>;
  availableWidth: number;
  availableHeight: number;
  outer: number;
  leg: number;
}) {
  const {
    tables,
    hub,
    leaves,
    edges,
    availableWidth,
    availableHeight,
    outer,
    leg,
  } = input;
  const positive = (values: number[]) =>
    values.every((v) => Number.isFinite(v) && v > 0);
  if (
    tables.length !== 3 ||
    leaves.length !== 2 ||
    edges.length !== 2 ||
    !Number.isInteger(hub) ||
    hub < 0 ||
    hub > 2 ||
    new Set([hub, ...leaves]).size !== 3 ||
    leaves.some((id) => !Number.isInteger(id) || id < 0 || id > 2) ||
    !positive([availableWidth, availableHeight, outer, leg]) ||
    tables.some((t) => !positive([t.width, t.height])) ||
    new Set(edges.map((e) => e.leaf)).size !== 2 ||
    edges.some(
      (e) =>
        !leaves.includes(e.leaf) ||
        !positive([e.forward, e.backward, e.captionWidth, e.captionHeight]) ||
        [e.startGap, e.endGap].some(
          (g) => !Number.isFinite(g) || g < 0 || g > 24,
        ) ||
        [e.startY, e.endY].some(
          (y) => !Number.isFinite(y) || Math.abs(y) >= 0.48,
        ),
    )
  )
    return;
  const parent = tables[hub];
  const gap = Math.max(48, ...edges.map((e) => e.captionHeight * 2 + 16));
  const right = outer + parent.width;
  const outside =
    right + Math.max(...edges.map((e) => e.startGap + e.forward)) + leg;
  const upperTop = outer;
  const hubTop = upperTop + tables[leaves[0]].height + gap;
  const lowerTop = hubTop + parent.height + gap;
  const positions = tables.map(() => ({ x: 0, y: 0 }));
  positions[hub] = {
    x: outer + parent.width / 2,
    y: hubTop + parent.height / 2,
  };
  positions[leaves[0]] = {
    x: outside - tables[leaves[0]].width / 2,
    y: upperTop + tables[leaves[0]].height / 2,
  };
  positions[leaves[1]] = {
    x: outside - tables[leaves[1]].width / 2,
    y: lowerTop + tables[leaves[1]].height / 2,
  };
  if (leaves.some((id) => positions[id].x <= positions[hub].x + 1)) return;
  const boxes = tables.map((table, id) => ({
    left: positions[id].x - table.width / 2,
    right: positions[id].x + table.width / 2,
    top: positions[id].y - table.height / 2,
    bottom: positions[id].y + table.height / 2,
  }));
  const routes = edges.map((edge) => {
    const index = leaves.indexOf(edge.leaf);
    const start = {
      x: right + edge.startGap,
      y: positions[hub].y + edge.startY * parent.height,
    };
    const end = {
      x: boxes[edge.leaf].left - edge.endGap,
      y: positions[edge.leaf].y + edge.endY * tables[edge.leaf].height,
    };
    const inside = end.x - edge.backward - leg;
    const y = index === 0 ? hubTop - gap / 2 : hubTop + parent.height + gap / 2;
    const captionY = y + (index === 0 ? -1 : 1) * (edge.captionHeight / 2 + 4);
    return {
      leaf: edge.leaf,
      points: [
        start,
        { x: outside, y: start.y },
        { x: outside, y },
        { x: inside, y },
        { x: inside, y: end.y },
        end,
      ],
      caption: { x: (outside + inside) / 2, y: captionY },
      captionBox: {
        left: (outside + inside - edge.captionWidth) / 2,
        right: (outside + inside + edge.captionWidth) / 2,
        top: captionY - edge.captionHeight / 2,
        bottom: captionY + edge.captionHeight / 2,
      },
    };
  });
  const upper = routes.find((route) => route.leaf === leaves[0]);
  const lower = routes.find((route) => route.leaf === leaves[1]);
  if (!upper || !lower || upper.points[0].y >= lower.points[0].y) return;
  const xs = [
    ...boxes.flatMap((b) => [b.left, b.right]),
    ...routes.flatMap((r) => [
      r.captionBox.left,
      r.captionBox.right,
      ...r.points.map((p) => p.x),
    ]),
  ];
  const ys = [
    ...boxes.flatMap((b) => [b.top, b.bottom]),
    ...routes.flatMap((r) => [
      r.captionBox.top,
      r.captionBox.bottom,
      ...r.points.map((p) => p.y),
    ]),
  ];
  if (![...xs, ...ys].every(Number.isFinite)) return;
  const left = Math.min(...xs) - outer,
    top = Math.min(...ys) - outer;
  const width = Math.max(...xs) + outer - left;
  const height = Math.max(...ys) + outer - top;
  if (
    !positive([width, height]) ||
    width > availableWidth + 0.01 ||
    height > availableHeight + 0.01
  )
    return;
  return { positions, boxes, routes, left, top, width, height, gap, outside };
}
