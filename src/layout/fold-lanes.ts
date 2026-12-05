import type { FoldBlock } from "./fold-blocks";
import type { Dimensions } from "./fold-policy";
import { clearFoldReturns } from "./fold-return";
import {
  center,
  expand,
  geometryIssues,
  markerBox,
  segments,
  segmentsTouch,
  simplify,
} from "./geometry";
import { margin, svgBudget } from "./hierarchy";
import { diagramPorts, terminalPoints } from "./ports";
import { nodeStrokeExtents, rankGutter, terminalApproach } from "./rhythm";
import { SpatialIndex, segmentBox } from "./spatial";
import {
  type Box,
  type Direction,
  type FoldStyle,
  horizontal,
  type PaperLayoutOptions,
  type PlacedEdge,
  type PlacedNode,
  type Point,
  type PrintLayout,
} from "./types";

export function translateBody(
  body: Pick<PrintLayout, "nodes" | "edges">,
  dx: number,
  dy: number,
) {
  for (const n of body.nodes) {
    n.x += dx;
    n.y += dy;
  }
  for (const e of body.edges) {
    for (const p of e.points) {
      p.x += dx;
      p.y += dy;
    }
    if (e.labelBox) {
      e.labelBox.x += dx;
      e.labelBox.y += dy;
    }
  }
}
interface Bounds {
  left: number;
  right: number;
  top: number;
  bottom: number;
}
const empty = (): Bounds => ({
  left: Infinity,
  right: -Infinity,
  top: Infinity,
  bottom: -Infinity,
});
function include(bounds: Bounds, b: Box, x = 0, y = x) {
  bounds.left = Math.min(bounds.left, b.x - x);
  bounds.right = Math.max(bounds.right, b.x + b.width + x);
  bounds.top = Math.min(bounds.top, b.y - y);
  bounds.bottom = Math.max(bounds.bottom, b.y + b.height + y);
}
function rect(b: Bounds): Box {
  return {
    x: b.left,
    y: b.top,
    width: b.right - b.left,
    height: b.bottom - b.top,
  };
}
function nodeInk(bounds: Bounds, n: PlacedNode) {
  const ext = nodeStrokeExtents(n);
  include(bounds, n, ext.x, ext.y);
}
function edgeInk(
  bounds: Bounds,
  e: PlacedEdge,
  marker: number,
  options: PaperLayoutOptions,
) {
  const radius = options.strokeWidth * (e.stroke === "thick" ? 1 : 0.5);
  for (const p of e.points)
    include(bounds, { ...p, width: 0, height: 0 }, radius);
  if (e.labelBox) include(bounds, e.labelBox);
  const last = e.points.length - 1;
  if (e.arrowStart !== "none")
    include(
      bounds,
      markerBox(e.points[0], e.points[1], marker, e.startMarkerInset),
    );
  if (e.arrowEnd !== "none")
    include(
      bounds,
      markerBox(e.points[last], e.points[last - 1], marker, e.endMarkerInset),
    );
}
interface Section extends FoldBlock {
  head: PlacedNode;
  tail: PlacedNode;
  bounds: Box;
  exitBounds?: Box;
}
export function measuredSections(
  blocks: FoldBlock[],
  chart: PrintLayout,
  options: PaperLayoutOptions,
): Section[] {
  const nodes = new Map(chart.nodes.map((n) => [n.id, n]));
  return blocks.map((block, i) => {
    const ink = empty();
    for (const n of block.nodes) nodeInk(ink, n);
    for (const e of block.internal) edgeInk(ink, e, chart.markerSize, options);
    const exitInk = empty();
    if (block.exit) edgeInk(exitInk, block.exit, chart.markerSize, options);
    return {
      ...block,
      // A seam touches the original exit/entry node even when a revision
      // loop's declaration order differs from the order of its ports.
      head: nodes.get(blocks[i - 1]?.exit?.end ?? "") ?? block.nodes[0],
      tail:
        nodes.get(block.exit?.start ?? "") ??
        block.nodes[block.nodes.length - 1],
      bounds: rect(ink),
      exitBounds: block.exit ? rect(exitInk) : undefined,
    };
  });
}

/** Minimum number of indivisible runs even before adjoining ends and captions.
 * Adding a neighbouring block can only increase a run's ink span, so packing
 * the longest prefix gives an exact lower bound without enumerating seams. */
export function longestRuns(blocks: Section[], flat: boolean, budget: number) {
  const along = flat ? "x" : "y",
    dim = flat ? "width" : "height";
  const ends: number[] = [];
  let min = Infinity,
    max = -Infinity;
  for (const [i, b] of blocks.entries()) {
    const shaft = i ? blocks[i - 1].exitBounds : undefined;
    const lo = Math.min(min, b.bounds[along], shaft?.[along] ?? Infinity);
    const hi = Math.max(
      max,
      b.bounds[along] + b.bounds[dim],
      shaft ? shaft[along] + shaft[dim] : -Infinity,
    );
    if (i && hi - lo > budget) {
      ends.push(i);
      min = b.bounds[along];
      max = min + b.bounds[dim];
    } else {
      min = lo;
      max = hi;
    }
  }
  ends.push(blocks.length);
  return ends;
}
interface Lane {
  mirror: number;
  alongShift: number;
  crossShift: number;
  labelCross: number;
}
const axis = (flat: boolean, along: number, cross: number): Point =>
  flat ? { x: along, y: cross } : { x: cross, y: along };
function transform(p: Point, lane: Lane, flat: boolean) {
  const along = flat ? p.x : p.y,
    cross = flat ? p.y : p.x;
  return axis(
    flat,
    along * lane.mirror + lane.alongShift,
    cross + lane.crossShift,
  );
}
function transformBox<T extends Box>(box: T, lane: Lane, flat: boolean): T {
  const p = transform(box, lane, flat);
  if (lane.mirror < 0) {
    if (flat) p.x -= box.width;
    else p.y -= box.height;
  }
  return { ...box, ...p };
}

export function foldedLayout(
  chart: PrintLayout,
  blocks: Section[],
  ends: number[],
  options: PaperLayoutOptions,
  branchBlocks: number,
  cycleBlocks: number,
  gutter: number,
  style: FoldStyle,
  improve?: (size: Dimensions) => boolean,
) {
  const flat = horizontal(chart.direction);
  const along = flat ? "x" : "y",
    cross = flat ? "y" : "x";
  const across = flat ? "height" : "width";
  const alongSize = flat ? "width" : "height";
  const lanes: Lane[] = [];
  const width = svgBudget(options.paperWidth),
    height = svgBudget(options.paperHeight);
  const turns = new Map<string, Lane>();
  let start = 0,
    prevEnd = 0,
    crossMax = 0;
  const full = empty();
  for (const [i, end] of ends.entries()) {
    const block = blocks[start],
      last = blocks[end - 1];
    const ink = empty();
    for (let j = start; j < end; j++) {
      include(ink, blocks[j].bounds);
      const bridge = blocks[j].exitBounds;
      if (j < end - 1 && bridge) include(ink, bridge);
    }
    const bounds = rect(ink);
    const entry = start ? blocks[start - 1].exit : undefined;
    const firstNode = block.head;
    const lastNode = last.tail;
    const mirror = style === "snake" && i % 2 ? -1 : 1;
    // Start each same-direction run on the same ink edge. Centre alignment
    // would waste width on rows whose first boxes have different lengths.
    const reverse = chart.direction === "BT" || chart.direction === "RL";
    const lead = bounds[along] + (reverse ? bounds[alongSize] : 0);
    const alongShift =
      style === "return"
        ? -lead
        : entry
          ? prevEnd - mirror * center(firstNode)[along]
          : 0;
    const labelSpan = entry?.label
      ? entry.label[across] + 2 * (options.edgePadding ?? 2)
      : 0;
    // Return rails run the length of the gutter. Keep a leg of clear shaft
    // beyond both terminal markers even in the tightest accepted drawing.
    const railGap =
      style === "return"
        ? labelSpan +
          2 * (terminalApproach(options.strokeWidth) + options.edge.size * 0.4)
        : 0;
    const gap = entry
      ? Math.max(railGap, rankGutter(options, gutter, labelSpan, false, 0)) *
        entry.minLength
      : 0;
    const crossShift = crossMax + gap - bounds[cross];
    const lane: Lane = {
      mirror,
      alongShift,
      crossShift,
      labelCross: crossMax + gap / 2,
    };
    crossMax += gap + bounds[across];
    lanes.push(lane);
    if (entry) turns.set(entry.id, lane);
    include(full, transformBox(bounds, lane, flat));
    if (
      full.right - full.left + 2 > width ||
      full.bottom - full.top + 2 > height
    )
      return;
    prevEnd = mirror * center(lastNode)[along] + alongShift;
    start = end;
  }
  const owner = new Map<string, Lane>();
  let blockIndex = 0;
  for (const [i, end] of ends.entries()) {
    for (; blockIndex < end; blockIndex++) {
      for (const n of blocks[blockIndex].nodes) owner.set(n.id, lanes[i]);
    }
  }
  function laneFor(id: string) {
    const lane = owner.get(id);
    if (!lane) throw new Error("折り返す工程の所属段がありません。");
    return lane;
  }
  const nodes = chart.nodes.map((n) => transformBox(n, laneFor(n.id), flat));
  const placed = new Map(nodes.map((n) => [n.id, n]));
  const cutEdges = chart.edges.filter((e) => turns.has(e.id));
  const direction: Direction = flat ? "TB" : "LR";
  const dirs = new Map(cutEdges.map((e) => [e.id, direction]));
  const { starts, ends: cutEnds } = terminalPoints(
    diagramPorts(cutEdges, dirs, new Set()),
    placed,
    terminalApproach(options.strokeWidth),
    new Map(),
    options.strokeWidth,
  );
  const edges: PlacedEdge[] = chart.edges.map((e) => {
    const turn = turns.get(e.id);
    if (!turn) {
      const lane = laneFor(e.start);
      return {
        ...e,
        points: e.points.map((p) => transform(p, lane, flat)),
        ...(e.labelBox
          ? { labelBox: transformBox(e.labelBox, lane, flat) }
          : {}),
      };
    }
    const a = starts.get(e.id)?.anchor,
      b = cutEnds.get(e.id)?.anchor;
    if (!a || !b) throw new Error("折り返す辺の端点がありません。");
    // Mirrored runs meet on one straight cross-lane shaft. In same-direction
    // runs the two elbows stay on a rail wholly outside both lanes' ink.
    const points =
      style === "return"
        ? simplify([
            a,
            axis(flat, a[along], turn.labelCross),
            axis(flat, b[along], turn.labelCross),
            b,
          ])
        : [a, { ...b, [along]: a[along] }];
    const edge = {
      ...e,
      points,
      startMarkerInset: undefined,
      endMarkerInset: undefined,
    };
    if (e.labelBox) {
      const pos = axis(
        flat,
        (a[along] + b[along] - e.labelBox[alongSize]) / 2,
        turn.labelCross - e.labelBox[across] / 2,
      );
      edge.labelBox = { ...e.labelBox, ...pos };
    }
    edgeInk(full, edge, chart.markerSize, options);
    return edge;
  });
  if (
    style === "return" &&
    edges.some((e) => {
      if (!turns.has(e.id) || !e.labelBox || e.points.length !== 4)
        return false;
      // A caption in the middle of a return must leave both elbows visible.
      return (
        Math.abs(e.points[1][along] - e.points[2][along]) <
        e.labelBox[alongSize] + 2 * Math.max(2, options.edge.size * 0.3)
      );
    })
  )
    return;
  const page = rect(full);
  const mx = Math.min(margin, (width - page.width) / 2),
    my = Math.min(margin, (height - page.height) / 2);
  if (mx < 1 || my < 1) return;
  const size = {
    width: Math.min(width, page.width + 2 * mx),
    height: Math.min(height, page.height + 2 * my),
  };
  // A lower-scoring arrangement cannot be selected, even if it is drawable.
  if (improve && !improve(size)) return "dominated";
  const dx = mx - page.x,
    dy = my - page.y;
  translateBody({ nodes, edges }, dx, dy);
  const result: PrintLayout = {
    ...chart,
    nodes,
    edges,
    ...size,
    fold: {
      axis: flat ? "rows" : "columns",
      lanes: ends.length,
      branchBlocks,
      cycleBlocks,
      style,
    },
  };
  if (cycleBlocks && style === "return")
    clearFoldReturns(result, new Set(turns.keys()), flat, options);
  if (geometryIssues(result).length) return;
  // Every retained path is unchanged within its lane. Query just nearby
  // turns so long strips do not compare every new shaft to every old shaft.
  const bridges = new SpatialIndex<{ id: string; a: Point; b: Point }>();
  for (const e of edges) {
    if (!turns.has(e.id)) continue;
    for (const [a, b] of segments(e.points))
      bridges.add(segmentBox(a, b), { id: e.id, a, b });
  }
  for (const e of edges)
    for (const [a, b] of segments(e.points)) {
      if (
        bridges
          .near(expand(segmentBox(a, b), 0.001))
          .some((o) => o.id !== e.id && segmentsTouch(o.a, o.b, a, b))
      )
        return;
    }
  return result;
}
