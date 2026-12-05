import { center, edgeInk, expand, overlap, segments } from "./geometry";
import { nodeStrokeExtents, routeClearance, terminalApproach } from "./rhythm";
import { SpatialIndex, segmentBox } from "./spatial";
import {
  type Box,
  type Direction,
  horizontal,
  type PaperLayoutOptions,
  type PlacedEdge,
  type PlacedGroup,
  type PlacedNode,
  type Point,
  printMarkerSize,
} from "./types";

interface Interval {
  low: number;
  high: number;
}
interface ReadingAxis {
  along: "x" | "y";
  cross: "x" | "y";
  extent: "width" | "height";
  sign: number;
}
interface Arm {
  edge: PlacedEdge;
  first: Point;
  last: Point;
  rail: Interval;
  caption?: { onStart: boolean; room: Interval };
}
interface Occupant {
  box: Box;
  node?: string;
  owner?: PlacedEdge;
  revision?: Point[];
}
interface Paper {
  nodes: Map<string, PlacedNode>;
  groups: Map<string, PlacedGroup>;
  frames: SpatialIndex<PlacedGroup>;
  obstacles: SpatialIndex<Occupant>;
  clearance: number;
  captionGap: number;
  shaft: number;
  marker: number;
  rule: number;
}
function axisOf(direction: Direction): ReadingAxis {
  return {
    along: horizontal(direction) ? "x" : "y",
    cross: horizontal(direction) ? "y" : "x",
    extent: horizontal(direction) ? "width" : "height",
    sign: direction === "RL" || direction === "BT" ? -1 : 1,
  };
}
/** Signed interval increases in reading order, including BT and RL. */
function bounds(box: Box, { along, extent, sign }: ReadingAxis): Interval {
  const start = sign * box[along],
    end = sign * (box[along] + box[extent]);
  return { low: Math.min(start, end), high: Math.max(start, end) };
}
function indexEdge(paper: Paper, edge: PlacedEdge) {
  // A replacement invalidates its old geometry but keeps the shared index usable
  // for later joins. Each edge belongs to at most one pair at its target.
  const boxes = edgeInk(edge, edge.points, paper.rule, paper.marker);
  if (edge.labelBox) boxes.push(edge.labelBox);
  for (const box of boxes)
    paper.obstacles.add(box, { box, owner: edge, revision: edge.points });
}
function armInterval(
  edge: PlacedEdge,
  axis: ReadingAxis,
  paper: Paper,
): Arm | undefined {
  const { along, cross, sign } = axis;
  const [first, p, q, last] = edge.points;
  if (
    Math.abs(first[cross] - p[cross]) > 0.001 ||
    Math.abs(q[cross] - last[cross]) > 0.001 ||
    Math.abs(p[along] - q[along]) > 0.001 ||
    sign * (last[along] - first[along]) <= 0
  )
    return;
  const start = paper.nodes.get(edge.start),
    end = paper.nodes.get(edge.end);
  if (!start || !end) return;
  const tail = bounds(start, axis).high,
    tip = bounds(end, axis).low;
  const rail = { low: tail + paper.shaft, high: tip - paper.shaft };
  const arm: Arm = { edge, first, last, rail };
  const source = start.parent && paper.groups.get(start.parent);
  const target = end.parent && paper.groups.get(end.parent);
  let gap: Interval | undefined;
  if (source && target && source !== target) {
    const low = bounds(source, axis).high + source.paint.strokeWidth / 2;
    const high = bounds(target, axis).low - target.paint.strokeWidth / 2;
    if (low < high) {
      gap = { low, high };
      rail.low = Math.max(rail.low, low + paper.captionGap);
      rail.high = Math.min(rail.high, high - paper.captionGap);
    }
  }
  const box = edge.labelBox;
  if (box) {
    const crossCenter = center(box)[cross];
    const onStart = Math.abs(crossCenter - first[cross]) < 0.001;
    if (!onStart && Math.abs(crossCenter - last[cross]) >= 0.001) return;
    const room = {
      low:
        tail +
        (edge.arrowStart === "none"
          ? 0
          : paper.marker + (edge.startMarkerInset ?? 0)),
      high:
        tip -
        (edge.arrowEnd === "none"
          ? 0
          : paper.marker + (edge.endMarkerInset ?? 0)),
    };
    const old = bounds(box, axis);
    if (gap && old.low >= gap.low && old.high <= gap.high) {
      room.low = Math.max(room.low, gap.low);
      room.high = Math.min(room.high, gap.high);
    }
    arm.caption = { onStart, room };
  }
  return arm;
}
function clearFrame(line: Box, a: Point, b: Point, paper: Paper, pad: number) {
  const normal = a.x === b.x ? "x" : "y";
  const size = normal === "x" ? "width" : "height";
  for (const frame of paper.frames.near(expand(line, pad))) {
    // Orthogonal crossings are allowed. Keep a parallel rule away from both borders.
    const distance = Math.min(
      Math.abs(a[normal] - frame[normal]),
      Math.abs(a[normal] - frame[normal] - frame[size]),
    );
    if (distance < pad + frame.paint.strokeWidth / 2) return false;
  }
  return true;
}
function planned(
  arm: Arm,
  peer: Arm,
  rail: number,
  axis: ReadingAxis,
  paper: Paper,
) {
  const { first, last, edge } = arm;
  const { along, sign } = axis;
  const points = [
    first,
    { ...first, [along]: rail * sign },
    { ...last, [along]: rail * sign },
    last,
  ];
  const radius = paper.rule * (edge.stroke === "thick" ? 1 : 0.5);
  function obstructed(zone: Box, shaft: boolean) {
    return paper.obstacles.near(zone).some((o) => {
      if (
        o.owner &&
        (o.revision !== o.owner.points ||
          o.owner === edge ||
          o.owner === peer.edge)
      )
        return false;
      if (shaft && (o.node === edge.start || o.node === edge.end)) return false;
      return overlap(zone, o.box);
    });
  }
  for (const [a, b] of segments(points)) {
    const line = segmentBox(a, b);
    if (
      obstructed(expand(line, paper.clearance + radius), true) ||
      !clearFrame(line, a, b, paper, paper.captionGap + radius)
    )
      return;
  }
  const original = edge.labelBox;
  if (!original || !arm.caption) return { points, label: undefined };
  const { onStart, room } = arm.caption;
  const half = original[axis.extent] / 2;
  const floor = (onStart ? room.low : rail) + paper.captionGap + half;
  const ceiling = (onStart ? rail : room.high) - paper.captionGap - half;
  if (floor > ceiling + 0.001) return;
  const preferred = Math.min(
    ceiling,
    Math.max(floor, sign * center(original)[along]),
  );
  for (const pos of [preferred, (floor + ceiling) / 2, floor, ceiling]) {
    const label = { ...original, [along]: sign * pos - half };
    const zone = expand(label, paper.clearance);
    if (obstructed(zone, false)) continue;
    if (
      paper.frames.near(zone).some((g) => {
        const innerPad = g.paint.strokeWidth / 2;
        return (
          overlap(expand(g, innerPad), zone) &&
          (zone.x < g.x + innerPad ||
            zone.y < g.y + innerPad ||
            zone.x + zone.width > g.x + g.width - innerPad ||
            zone.y + zone.height > g.y + g.height - innerPad)
        );
      })
    )
      continue;
    return { points, label };
  }
}
function align(left: Arm, right: Arm, axis: ReadingAxis, paper: Paper) {
  const { cross, extent } = axis;
  // Disjoint transverse spans leave two independent elbows and arrowheads.
  if (
    left.last[cross] - left.first[cross] < paper.clearance ||
    right.first[cross] - right.last[cross] < paper.clearance ||
    right.last[cross] - left.last[cross] < paper.clearance
  )
    return;
  let low = Math.max(left.rail.low, right.rail.low);
  let high = Math.min(left.rail.high, right.rail.high);
  const middle = (low + high) / 2;
  const oldRail = axis.sign * left.edge.points[1][axis.along];
  const rightRail = axis.sign * right.edge.points[1][axis.along];
  if (
    Math.abs(oldRail - rightRail) < 0.001 &&
    oldRail >= low &&
    oldRail <= high
  )
    return;
  for (const arm of [left, right]) {
    if (!arm.caption || !arm.edge.labelBox) continue;
    const span = arm.edge.labelBox[extent] + 2 * paper.captionGap;
    const { onStart, room } = arm.caption;
    if (onStart) low = Math.max(low, room.low + span);
    else high = Math.min(high, room.high - span);
  }
  if (low > high) return;
  const ideal = Math.min(high, Math.max(low, middle));
  // First try the closest feasible position to the middle of the gutter.
  // If occupied, probe both sides in order of increasing deviation.
  const rails = new Set([ideal]);
  for (const f of [0.25, 0.5, 0.75, 1]) {
    rails.add(ideal + f * (low - ideal));
    rails.add(ideal + f * (high - ideal));
  }
  for (const rail of [...rails].sort(
    (a, b) => Math.abs(a - middle) - Math.abs(b - middle),
  )) {
    const a = planned(left, right, rail, axis, paper);
    const b = a && planned(right, left, rail, axis, paper);
    if (!a || !b) continue;
    const crossesCaption = (
      caption: Box | undefined,
      edge: PlacedEdge,
      points: Point[],
    ) => {
      if (!caption) return false;
      const zone = expand(caption, paper.clearance);
      return edgeInk(edge, points, paper.rule, paper.marker).some((ink) =>
        overlap(zone, ink),
      );
    };
    if (
      crossesCaption(a.label, right.edge, b.points) ||
      crossesCaption(b.label, left.edge, a.points) ||
      (a.label && b.label && overlap(expand(a.label, paper.clearance), b.label))
    )
      continue;
    for (const [arm, next] of [
      [left, a],
      [right, b],
    ] as const) {
      arm.edge.points = next.points;
      if (next.label) arm.edge.labelBox = next.label;
      indexEdge(paper, arm.edge);
    }
    return;
  }
}
/** Try one common crossbar for two opposing two-bend arms of a fan-in.
 * Leave complex detours, returns, and unsafe pairs on their original paths. */
export function alignMergeRails(
  edges: PlacedEdge[],
  nodes: PlacedNode[],
  groups: PlacedGroup[],
  directions: ReadonlyMap<string, Direction>,
  returns: ReadonlySet<string>,
  options: PaperLayoutOptions,
) {
  const incoming = new Map<string, PlacedEdge[]>();
  for (const edge of edges) {
    if (edge.points.length !== 4 || returns.has(edge.id)) continue;
    const key = JSON.stringify([edge.end, directions.get(edge.id) ?? "TB"]);
    const peers = incoming.get(key) ?? [];
    peers.push(edge);
    incoming.set(key, peers);
  }
  const pairs = [...incoming.values()].filter((arms) => arms.length === 2);
  if (!pairs.length) return;
  const clearance = routeClearance(options.strokeWidth);
  const paper: Paper = {
    nodes: new Map(nodes.map((n) => [n.id, n])),
    groups: new Map(groups.map((g) => [g.id, g])),
    frames: new SpatialIndex(),
    obstacles: new SpatialIndex(),
    clearance,
    captionGap: Math.max(clearance, options.edge.size * 0.4),
    shaft: Math.max(
      terminalApproach(options.strokeWidth) * 2.25,
      options.edge.size * 1.25,
    ),
    marker: printMarkerSize(options.strokeWidth),
    rule: options.strokeWidth,
  };
  for (const n of nodes) {
    const { x, y } = nodeStrokeExtents(n);
    const box = {
      x: n.x - x,
      y: n.y - y,
      width: n.width + 2 * x,
      height: n.height + 2 * y,
    };
    paper.obstacles.add(box, { box, node: n.id });
  }
  for (const g of groups) {
    paper.frames.add(expand(g, g.paint.strokeWidth / 2), g);
    const heading = expand(
      g.headingBox,
      options.headerStyle === "band" ? 0 : options.strokeWidth / 2,
    );
    paper.obstacles.add(heading, { box: heading });
  }
  for (const edge of edges) indexEdge(paper, edge);
  for (const [a, b] of pairs) {
    const axis = axisOf(directions.get(a.id) ?? "TB");
    const x = armInterval(a, axis, paper),
      y = armInterval(b, axis, paper);
    if (!x || !y) continue;
    if (x.first[axis.cross] <= y.first[axis.cross]) align(x, y, axis, paper);
    else align(y, x, axis, paper);
  }
}
