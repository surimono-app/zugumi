import { crossesMarker } from "./connected-frames";
import { foldComponents } from "./fold-components";
import { foldScore, inspectLayoutRoutes, routePenalty } from "./fold-policy";
import { makeMeasuredGraph } from "./graph";
import { svgBudget } from "./hierarchy";
import { measuredTextCache, widestIntactWord } from "./measure";
import { groupHeading, localStrokeRadius, rankGutter } from "./rhythm";
import { serialCombinations } from "./serial-combinations";
import { framePageMargin, wrapperSpan } from "./serial-enclosures";
import { type Packed, packFrames } from "./serial-pack";
import {
  type FramePlan,
  frameInset,
  partition,
  ranksOf,
  reserveLaneRails,
  serialSections,
} from "./serial-ranks";
import { routedLayout } from "./serial-routing";
import { expandRowText, textAlternatives, textPenalty } from "./serial-text";
import {
  type FoldStyle,
  horizontal,
  type MeasuredGraph,
  type OfficialGraph,
  PaperLayoutError,
  type PaperLayoutOptions,
  type PrintLayout,
  type TextMeasure,
} from "./types";

/** A long frame may need two or more lanes of its own. Keep its nodes,
 * branches and real cross-frame edges in one diagram and route on the
 * assembled page after all old coordinates have been discarded. */
export function foldSerialFrames(
  chart: PrintLayout,
  raw: OfficialGraph,
  paper: PaperLayoutOptions,
  measure: TextMeasure,
) {
  const manual = paper.paperFoldLanes;
  const cramped = chart.nodes.some(
    (n) =>
      n.label.lines.length >= 3 &&
      n.label.lines.filter((line) => Array.from(line.trim()).length === 1)
        .length >=
        n.label.lines.length / 2,
  );
  const compareReadable =
    paper.paperFold === "auto" &&
    !manual &&
    chart.nodes.length <= 64 &&
    cramped;
  if (
    (chart.fold && !compareReadable) ||
    chart.frameArrangement ||
    !paper.paperFold ||
    paper.paperFold === "off" ||
    (!chart.groups.length && chart.nodes.length < 8) ||
    (manual !== undefined && manual > chart.nodes.length) ||
    chart.groups.filter((g) => !g.parent).length > (manual ?? 8)
  )
    return chart;
  const fits =
    chart.width <= svgBudget(paper.paperWidth) &&
    chart.height <= svgBudget(paper.paperHeight);
  // An existing collision inside an arrowhead can make two distinct edges
  // look connected. An automatic fold can separate these routes even on a
  // page that already fits, while an overflow-only request keeps its layout.
  if (
    !manual &&
    fits &&
    (paper.paperFold !== "auto" ||
      paper.paperFoldWhen === "overflow" ||
      (!compareReadable && !crossesMarker(chart, paper.strokeWidth)))
  )
    return chart;
  const topology = serialSections(chart);
  if (
    !topology ||
    (manual && manual < topology.length) ||
    (paper.paperFold === "linear" &&
      (raw.edges.length !== chart.nodes.length - 1 ||
        topology.some((t) => t.part.rows.some((row) => row.length > 1))))
  )
    return chart;
  const flat = horizontal(topology[0].part.direction);
  const margin = framePageMargin(chart.groups);
  const along = svgBudget(flat ? paper.paperWidth : paper.paperHeight);
  // A box can never become narrower than the graph measurer's port/type
  // minima. Before remeasuring labels, reject runs that cannot fit even
  // with every legal lane and the shortest unlabelled terminal gaps.
  const across = svgBudget(flat ? paper.paperHeight : paper.paperWidth);
  const minBreadth = Math.min(
    ...chart.nodes.map((n) =>
      flat
        ? Math.max(
            n.label.font.size * 1.45,
            n.label.lineHeight + 2 * paper.paddingY,
          )
        : n.label.font.size * 2.8,
    ),
  );
  const laneGutter = rankGutter(paper, 0.55, 0, true, 0);
  const capacity = Math.floor(
    (across - 2 * margin + laneGutter) / (minBreadth + laneGutter),
  );
  const laneLimit = Math.min(manual ?? 8, capacity);
  if (topology.length > laneLimit || (manual && manual > capacity))
    return chart;
  const nodesById = new Map(chart.nodes.map((n) => [n.id, n]));
  let minimumLength = 0,
    rankCount = 0;
  for (const { part } of topology)
    for (const row of part.rows) {
      rankCount++;
      let length = 0;
      for (const id of row) {
        const n = nodesById.get(id);
        if (n)
          length = Math.max(
            length,
            flat
              ? n.label.font.size * 2.8
              : n.label.lineHeight + 2 * paper.paddingY,
          );
      }
      minimumLength += length;
    }
  const gutters =
    Math.max(0, rankCount - laneLimit) * rankGutter(paper, 0, 0, false, 0);
  if (minimumLength + gutters > along * laneLimit) return chart;
  const metrics = measuredTextCache(measure);
  const natural = makeMeasuredGraph(raw, paper, metrics);
  const returning = topology.flatMap(({ part }) =>
    part.links.filter((link) => part.returns.has(link.id)),
  );
  const components = returning.length ? foldComponents(natural) : undefined;
  const cycleBlocks = new Set(
    returning.map((link) => components?.get(link.start)),
  ).size;
  let branchBlocks = 0;
  for (const { part } of topology) {
    const exits = new Map<string, number>();
    for (const link of part.links)
      if (!part.returns.has(link.id))
        exits.set(link.start, (exits.get(link.start) ?? 0) + 1);
    branchBlocks += [...exits.values()].filter((n) => n > 1).length;
  }
  interface Candidate {
    graph: MeasuredGraph;
    packed: Packed;
    fold: NonNullable<PrintLayout["fold"]>;
    base: number;
  }
  const candidates: Candidate[] = [];
  const budget = chart.edges.length > 80 ? 4 : 16;
  const parents = new Map(natural.nodes.map((n) => [n.id, n.parent]));
  const compactCaptions = new Map<string, number>();
  if (!flat)
    for (const edge of natural.edges) {
      if (edge.label && parents.get(edge.start) === parents.get(edge.end))
        compactCaptions.set(
          edge.id,
          Math.max(
            paper.edge.size * 2 + 0.01,
            widestIntactWord(edge.label, metrics),
          ),
        );
    }
  const words = new Map(
    natural.nodes.map((n) => [n.id, widestIntactWord(n.label, metrics)]),
  );
  const preference = paper.paperFoldStyle ?? "return";
  const styles: FoldStyle[] =
    preference === "auto" ? ["return", "snake"] : [preference];
  const trials = new Set<string>();
  const forkPeers = new Set(
    topology.flatMap((t) => t.part.rows.filter((row) => row.length > 1).flat()),
  );
  const measurements: MeasuredGraph[] = [];
  for (const maxEm of [Infinity, 6, 5, 4, 3.5, 3, 2.5, 2.35, 2.15, 2, 1.85]) {
    const widths = new Map(
      natural.nodes.map((n) => [
        n.id,
        (n.shape === "diamond" ? 2 : 1) *
          (Math.max(
            (maxEm + (flat && forkPeers.has(n.id) ? 1 : 0)) * n.label.font.size,
            words.get(n.id) ?? 0,
          ) +
            2 * paper.paddingX) +
          (n.shape === "hexagon" ? n.label.lineHeight / 2 : 0) +
          2 * localStrokeRadius(n.paint, paper.strokeWidth) +
          0.01,
      ]),
    );
    const edgeWidths = !flat && maxEm <= 3 ? compactCaptions : undefined;
    const graph = Number.isFinite(maxEm)
      ? makeMeasuredGraph(raw, paper, metrics, widths, edgeWidths, "balanced")
      : natural;
    const key = JSON.stringify([
      graph.nodes.map((n) => [n.width, n.height]),
      edgeWidths !== undefined,
    ]);
    if (trials.has(key)) continue;
    trials.add(key);
    measurements.push(graph);
  }
  const alternatives = textAlternatives(measurements);
  for (const graph of measurements) {
    const groupRanks = topology.map((t) => ranksOf(t.part, graph, paper));
    // Rank count alone can assign too few lanes to a frame with wide boxes.
    // Compute every feasible count once per frame, then compose whole plans.
    const options = topology.map(({ frame, part, wrappers }, i) => {
      const ranks = groupRanks[i];
      const inset = frameInset(frame, ranks, paper);
      const budget =
        along -
        wrapperSpan(wrappers, flat, paper) -
        2 * (margin + inset) -
        (flat || !frame ? 0 : groupHeading(frame, paper).bodyOffset);
      const parts: FramePlan[] = [];
      for (
        let count = manual
          ? Math.max(1, manual - (rankCount - ranks.length))
          : 1;
        count <= Math.min(ranks.length, laneLimit - topology.length + 1);
        count++
      ) {
        const rows = partition(ranks, count, budget);
        if (rows) {
          const plan = {
            frame,
            ranks,
            rows,
            wrappers,
            direction: part.direction,
          };
          parts.push(
            reserveLaneRails(
              flat ? expandRowText(plan, alternatives, budget, paper) : plan,
              part,
              graph,
              paper,
            ),
          );
        }
      }
      return parts;
    });
    for (const plans of serialCombinations(
      options,
      laneLimit,
      !!manual,
      along,
      across,
    )) {
      const total = plans.reduce((sum, p) => sum + p.rows.length, 0);
      for (const style of styles) {
        const packed = packFrames(plans, graph, paper, style);
        if (!packed) continue;
        const fold = {
          axis: flat ? ("rows" as const) : ("columns" as const),
          style,
          lanes: total,
          branchBlocks,
          cycleBlocks,
        };
        const base =
          foldScore(packed, total, paper) + textPenalty(packed.nodes);
        candidates.push({ packed, graph, fold, base });
        if (candidates.length > 4 * budget) {
          candidates.sort((a, b) => a.base - b.base);
          candidates.length = 2 * budget;
        }
      }
    }
  }
  // Packing and measuring are cheaper than obstacle-aware routing. Test the
  // best printable designs first. A non-negative ink penalty bounds the
  // search, and a fixed budget caps expensive reroutes on crowded diagrams.
  candidates.sort((a, b) => a.base - b.base);
  let best = chart;
  let score =
    fits && compareReadable && !crossesMarker(chart, paper.strokeWidth)
      ? foldScore(chart, chart.fold?.lanes ?? 1, paper) +
        textPenalty(chart.nodes) +
        routePenalty(
          inspectLayoutRoutes(chart),
          chart.edges.length,
          paper.node.size,
        ) -
        0.05
      : Infinity;
  for (const candidate of candidates.slice(0, budget)) {
    if (candidate.base >= score) break;
    try {
      const routed = routedLayout(
        chart,
        candidate.graph,
        candidate.packed,
        paper,
        candidate.fold,
      );
      if (routed && candidate.base + routed.penalty < score) {
        best = routed.layout;
        score = candidate.base + routed.penalty;
      }
    } catch (error) {
      if (!(error instanceof PaperLayoutError)) throw error;
    }
  }
  return best;
}
