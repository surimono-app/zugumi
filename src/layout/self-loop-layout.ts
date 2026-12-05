import { type LaneSide, routingQuality } from "./bypass-lanes";
import { sections, svgBudget } from "./hierarchy";
import {
  horizontal,
  type MeasuredGraph,
  PaperLayoutError,
  type PaperLayoutOptions,
  type PlacedEdge,
  type PrintLayout,
} from "./types";

function departure(edge: PlacedEdge) {
  const [a, b] = edge.points;
  return Math.abs(a.x - b.x) > 0.001
    ? b.x > a.x
      ? "right"
      : "left"
    : b.y > a.y
      ? "bottom"
      : "top";
}

/** Concentric loops compete for the same two-dimensional patch of a face.
 * Count the pairs that a reader must distinguish at that same departure. */
export function selfLoopCrowding(layout: PrintLayout) {
  const counts = new Map<string, number>();
  let pairs = 0;
  for (const edge of layout.edges) {
    if (edge.start !== edge.end) continue;
    const key = JSON.stringify([edge.start, departure(edge)]);
    const count = counts.get(key) ?? 0;
    pairs += count;
    counts.set(key, count + 1);
  }
  return pairs;
}

function bankPlans(graph: MeasuredGraph, original: PrintLayout) {
  const loops = new Map<string, string[]>();
  for (const edge of graph.edges) {
    if (edge.start !== edge.end) continue;
    const list = loops.get(edge.start) ?? [];
    list.push(edge.id);
    loops.set(edge.start, list);
  }
  const multiple = [...loops.values()].filter((list) => list.length > 1);
  if (!multiple.length || [...loops.values()].some((list) => list.length > 8))
    return [];
  const parts = sections(
    [
      ...graph.nodes.map((node) => ({ ...node, isGroup: false })),
      ...graph.groups.map((group) => ({ ...group, isGroup: true })),
    ],
    graph.edges,
    graph.direction,
    graph.foldRankBounds,
  );
  const previous = new Map(original.edges.map((edge) => [edge.id, edge]));
  const preserved = new Map<string, LaneSide>();
  // A previously selected outer return may already use the opposite bank.
  // Read its arrival face, since the source can leave along the reading axis.
  for (const part of parts.values()) {
    const axis = horizontal(part.direction) ? "y" : "x";
    for (const id of part.returns) {
      const edge = previous.get(id);
      if (!edge) continue;
      const tip = edge.points.at(-1),
        approach = edge.points.at(-2);
      if (tip && approach)
        preserved.set(id, approach[axis] < tip[axis] ? "near" : "far");
    }
  }
  return [false, true].map((reverse) => {
    const lanes = new Map(preserved);
    for (const list of multiple)
      list.forEach((id, i) => {
        lanes.set(id, (i % 2 === 0) === reverse ? "near" : "far");
      });
    return lanes;
  });
}

/** Use the existing two return banks only for a small automatic composition.
 * Keep the original when spreading loops would cost paper or simpler paths. */
export function spreadSelfLoops(
  graph: MeasuredGraph,
  options: PaperLayoutOptions,
  original: PrintLayout,
  compose: (lanes: ReadonlyMap<string, LaneSide>) => PrintLayout,
) {
  if (
    options.fitPolicy?.mode !== "auto" ||
    options.fillPaperHeight ||
    graph.nodes.length > 24 ||
    graph.edges.length > 64 ||
    !selfLoopCrowding(original)
  )
    return original;
  const width = svgBudget(options.paperWidth),
    height = svgBudget(options.paperHeight);
  if (original.width > width || original.height > height) return original;
  const previous = new Map(original.edges.map((edge) => [edge.id, edge]));
  const tipRoom = Math.max(7, original.markerSize + 1.5);
  const quality = routingQuality(original.edges, tipRoom);
  const originalCrowding = selfLoopCrowding(original);
  let best = original,
    crowded = originalCrowding;
  for (const plan of bankPlans(graph, original)) {
    try {
      const trial = compose(plan);
      if (
        trial.width > width ||
        trial.height > height ||
        trial.width > original.width * 1.75 ||
        trial.height > original.height * 1.75 ||
        trial.width * trial.height > original.width * original.height * 1.5
      )
        continue;
      const next = routingQuality(trial.edges, tipRoom);
      if (
        next.crossings > quality.crossings ||
        next.contacts > quality.contacts ||
        next.shortApproaches > quality.shortApproaches ||
        trial.edges.some(
          (edge) =>
            edge.points.length > (previous.get(edge.id)?.points.length ?? 0),
        )
      )
        continue;
      const count = selfLoopCrowding(trial);
      if (count >= originalCrowding) continue;
      if (
        count < crowded ||
        (count === crowded &&
          trial.width * trial.height < best.width * best.height - 0.001)
      ) {
        best = trial;
        crowded = count;
      }
    } catch (error) {
      if (!(error instanceof PaperLayoutError)) throw error;
    }
  }
  return best;
}
