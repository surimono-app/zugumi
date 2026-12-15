import type { ErBranchBox } from "./native-er-branch";
import type { ErBox } from "./native-er-clearance";
import { erFourTableBranch } from "./native-er-four-table";

type Point = { x: number; y: number };

/** Bind an observed endpoint to the browser's single-precision path value.
 * The allowed clipping band below is this specific write's rounding distance,
 * not a diagram-wide epsilon. Excessive coordinate loss is refused. */
export function erContinuationEndpoint(
  local: Point,
  translation: { e: number; f: number },
  observed: Point,
) {
  const values = [
    local.x,
    local.y,
    translation.e,
    translation.f,
    observed.x,
    observed.y,
  ];
  if (!values.every(Number.isFinite)) return;
  const wanted = { x: local.x + translation.e, y: local.y + translation.f };
  const rounded = {
    x: Math.fround(local.x) + translation.e,
    y: Math.fround(local.y) + translation.f,
  };
  const arithmetic = Number.EPSILON * 16 * Math.max(1, ...values.map(Math.abs));
  const rounding = {
    x: Math.abs(rounded.x - wanted.x) + arithmetic,
    y: Math.abs(rounded.y - wanted.y) + arithmetic,
  };
  if (
    Math.abs(observed.x - rounded.x) > arithmetic ||
    Math.abs(observed.y - rounded.y) > arithmetic ||
    Math.max(rounding.x, rounding.y) > 1 / 8192
  )
    return;
  return { wanted, observed, rounding };
}

/** A preexisting path can be parsed directly to Float32 by the browser.
 * At a midpoint in the JS-parsed coordinate, either adjacent Float32 can
 * represent that source value. Outside that one exact case, require the
 * same value as Math.fround. This does not apply to newly written routes. */
export function erContinuationSourceEndpoint(local: Point, observed: Point) {
  return (["x", "y"] as const).every((axis) => {
    const value = local[axis],
      actual = observed[axis];
    if (![value, actual].every(Number.isFinite)) return false;
    const rounded = Math.fround(value),
      delta = actual - value;
    return (
      Math.abs(delta) <= 1 / 8192 &&
      (actual === rounded ||
        (Math.fround(actual) === actual && delta === value - rounded))
    );
  });
}

/** Compare continuous rectangular clipping in marker-local coordinates.
 * Any changed boundary must stay inside the measured endpoint's rounding band.
 * This does not claim bitwise identity of continuous ink or sampled paint. */
export function erContinuationClipPreserved(
  part: ErBox,
  previous: { owner: ErBox; point: Point },
  current: { owner: ErBox; point: Point; rounding: Point },
) {
  if (
    ![part, previous.owner, current.owner].every(
      (box) =>
        Object.values(box).every(Number.isFinite) &&
        box.left < box.right &&
        box.top < box.bottom,
    ) ||
    ![
      previous.point.x,
      previous.point.y,
      current.point.x,
      current.point.y,
      current.rounding.x,
      current.rounding.y,
    ].every(Number.isFinite) ||
    Math.min(current.rounding.x, current.rounding.y) < 0 ||
    Math.max(current.rounding.x, current.rounding.y) > 1 / 8192
  )
    return false;
  const clip = (owner: ErBox, point: Point) => {
    const bounds = [
      Math.max(part.left, owner.left - point.x),
      Math.max(part.top, owner.top - point.y),
      Math.min(part.right, owner.right - point.x),
      Math.min(part.bottom, owner.bottom - point.y),
    ];
    return bounds[0] < bounds[2] && bounds[1] < bounds[3] ? bounds : null;
  };
  const before = clip(previous.owner, previous.point),
    after = clip(current.owner, current.point);
  if (!before || !after) return before === after;
  return before.every(
    (value, index) =>
      Math.abs(value - after[index]) <=
      (index % 2 === 0 ? current.rounding.x : current.rounding.y),
  );
}

export interface ErContinuationEdge {
  from: number;
  to: number;
  startGap: number;
  startY: number;
  endGap: number;
  endY: number;
  forward: number;
  backward: number;
  captionWidth: number;
  captionHeight: number;
}

/** Classify before reshaping: only the original upper child may continue.
 * Directed source roles are checked independently of geometric adjacency. */
export function inspectErUpperContinuation(
  boxes: ErBranchBox[],
  ends: Array<[number, number]>,
) {
  const branch = erFourTableBranch(boxes, ends, 1);
  if (!branch || branch.through !== branch.branches[0]) return;
  const expected = new Set([
    `${branch.hub}:${branch.branches[0]}`,
    `${branch.hub}:${branch.branches[1]}`,
    `${branch.through}:${branch.end}`,
  ]);
  if (
    ends.length !== expected.size ||
    ends.some(([from, to]) => !expected.delete(`${from}:${to}`)) ||
    expected.size !== 0
  )
    return;
  return branch;
}

/** Four disjoint bands keep the original upper continuation above its hub.
 * Unlike separate ranks, horizontal table ranges may overlap explicitly. */
export function planErStaggeredContinuation(input: {
  tables: ReadonlyArray<{ width: number; height: number }>;
  hub: number;
  upper: number;
  lower: number;
  terminal: number;
  edges: ReadonlyArray<ErContinuationEdge>;
  availableWidth: number;
  availableHeight: number;
  outer: number;
  leg: number;
}) {
  const {
    tables,
    hub,
    upper,
    lower,
    terminal,
    edges,
    availableWidth,
    availableHeight,
    outer,
    leg,
  } = input;
  const positive = (values: number[]) =>
    values.every((value) => Number.isFinite(value) && value > 0);
  const roles = [hub, upper, lower, terminal];
  const expected = new Set([
    `${hub}:${upper}`,
    `${hub}:${lower}`,
    `${upper}:${terminal}`,
  ]);
  if (
    tables.length !== 4 ||
    edges.length !== 3 ||
    roles.some((id) => !Number.isInteger(id) || id < 0 || id > 3) ||
    new Set(roles).size !== 4 ||
    !positive([availableWidth, availableHeight, outer, leg]) ||
    tables.some((table) => !positive([table.width, table.height])) ||
    edges.some(
      (edge) =>
        !expected.delete(`${edge.from}:${edge.to}`) ||
        !positive([
          edge.forward,
          edge.backward,
          edge.captionWidth,
          edge.captionHeight,
        ]) ||
        [edge.startGap, edge.endGap].some(
          (gap) => !Number.isFinite(gap) || gap < 0 || gap > 24,
        ) ||
        [edge.startY, edge.endY].some(
          (y) => !Number.isFinite(y) || Math.abs(y) >= 0.48,
        ),
    ) ||
    expected.size !== 0
  )
    return;
  const parent = tables[hub];
  const gap = Math.max(48, ...edges.map((edge) => edge.captionHeight * 2 + 16));
  const hubRight = outer + parent.width;
  const firstOutside =
    hubRight +
    Math.max(
      ...edges
        .filter((edge) => edge.from === hub)
        .map((edge) => edge.startGap + edge.forward),
    ) +
    leg;
  const continuation = edges.find((edge) => edge.from === upper);
  if (!continuation) return;
  const secondOutside =
    firstOutside + continuation.startGap + continuation.forward + leg;
  const terminalRight = Math.max(
    secondOutside,
    Math.max(
      ...[upper, lower].map((id) => firstOutside - tables[id].width / 2),
    ) +
      1 +
      tables[terminal].width / 2,
  );
  const order = [terminal, upper, hub, lower];
  const positions = tables.map(() => ({ x: 0, y: 0 }));
  let top = outer;
  for (const id of order) {
    const right =
      id === hub ? hubRight : id === terminal ? terminalRight : firstOutside;
    positions[id] = {
      x: right - tables[id].width / 2,
      y: top + tables[id].height / 2,
    };
    top += tables[id].height + gap;
  }
  if (
    [upper, lower].some(
      (id) =>
        positions[id].x <= positions[hub].x + 1 ||
        positions[terminal].x < positions[id].x + 1,
    )
  )
    return;
  const boxes = tables.map((table, id) => ({
    left: positions[id].x - table.width / 2,
    right: positions[id].x + table.width / 2,
    top: positions[id].y - table.height / 2,
    bottom: positions[id].y + table.height / 2,
  }));
  const routes = edges.map((edge) => {
    const direction = edge.to === lower ? 1 : -1;
    const start = {
      x: boxes[edge.from].right + edge.startGap,
      y: positions[edge.from].y + edge.startY * tables[edge.from].height,
    };
    const end = {
      x: boxes[edge.to].left - edge.endGap,
      y: positions[edge.to].y + edge.endY * tables[edge.to].height,
    };
    const outside = edge.from === hub ? firstOutside : secondOutside;
    const inside = end.x - edge.backward - leg;
    const band =
      direction < 0
        ? (boxes[edge.from].top + boxes[edge.to].bottom) / 2
        : (boxes[edge.from].bottom + boxes[edge.to].top) / 2;
    const captionY = band + direction * (edge.captionHeight / 2 + 4);
    const captionX = (outside + inside) / 2;
    return {
      from: edge.from,
      to: edge.to,
      points: [
        start,
        { x: outside, y: start.y },
        { x: outside, y: band },
        { x: inside, y: band },
        { x: inside, y: end.y },
        end,
      ],
      caption: { x: captionX, y: captionY },
      captionBox: {
        left: captionX - edge.captionWidth / 2,
        right: captionX + edge.captionWidth / 2,
        top: captionY - edge.captionHeight / 2,
        bottom: captionY + edge.captionHeight / 2,
      },
    };
  });
  const upperRoute = routes.find(
    (route) => route.from === hub && route.to === upper,
  );
  const lowerRoute = routes.find((route) => route.to === lower);
  if (
    !upperRoute ||
    !lowerRoute ||
    upperRoute.points[0].y >= lowerRoute.points[0].y
  )
    return;
  const xs = [
    ...boxes.flatMap((box) => [box.left, box.right]),
    ...routes.flatMap((route) => [
      route.captionBox.left,
      route.captionBox.right,
      ...route.points.map((point) => point.x),
    ]),
  ];
  const ys = [
    ...boxes.flatMap((box) => [box.top, box.bottom]),
    ...routes.flatMap((route) => [
      route.captionBox.top,
      route.captionBox.bottom,
      ...route.points.map((point) => point.y),
    ]),
  ];
  if (![...xs, ...ys].every(Number.isFinite)) return;
  const left = Math.min(...xs) - outer,
    first = Math.min(...ys) - outer;
  const width = Math.max(...xs) + outer - left,
    height = Math.max(...ys) + outer - first;
  if (
    !positive([width, height]) ||
    width > availableWidth + 0.01 ||
    height > availableHeight + 0.01
  )
    return;
  return {
    positions,
    boxes,
    routes,
    left,
    top: first,
    width,
    height,
    gap,
    order,
    firstOutside,
    secondOutside,
  };
}
