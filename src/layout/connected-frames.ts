import { routingQuality } from "./bypass-lanes";
import { elongatedFlow, foldScore } from "./fold-policy";
import { center, expand, markerBox, segmentHits, segments } from "./geometry";
import { makeMeasuredGraph } from "./graph";
import { sections, svgBudget } from "./hierarchy";
import { brokenWords, measuredTextCache, widestIntactWord } from "./measure";
import { placeGraph } from "./place";
import { localStrokeRadius } from "./rhythm";
import { SpatialIndex, segmentBox } from "./spatial";
import { hexagonWidth } from "./symbols";
import {
  type Box,
  horizontal,
  type MeasuredNode,
  type OfficialGraph,
  PaperLayoutError,
  type PaperLayoutOptions,
  type PrintLayout,
  type TextMeasure,
} from "./types";

/** Reserve the given width for text inside the unchanged node shape. The
 * measuring pass still applies kinsoku, explicit line breaks and port minima. */
function boxWidth(
  node: MeasuredNode,
  textWidth: number,
  paper: PaperLayoutOptions,
) {
  const inset = localStrokeRadius(node.paint, paper.strokeWidth);
  const width = textWidth + 2 * (paper.paddingX + inset);
  if (node.shape === "diamond") return width * 2;
  if (node.shape === "hexagon")
    return hexagonWidth(
      width,
      node.label.lineHeight,
      node.label.lineHeight + 2 * (paper.paddingY + inset),
    );
  if (node.shape === "circle")
    return Math.hypot(
      width,
      node.label.lineHeight + 2 * (paper.paddingY + inset),
    );
  return width;
}

/** The router can legitimately cross a distant shaft, but a crossing
 * inside another edge's arrowhead or X looks like a different junction. */
export function crossesMarker(chart: PrintLayout, rule: number) {
  return markerCrossings(chart, rule, 1) > 0;
}

/** How many times an edge touches the marker of another one, up to a limit. */
export function markerCrossings(
  chart: PrintLayout,
  rule: number,
  limit = Infinity,
) {
  const markers = new SpatialIndex<{ owner: string; box: Box }>();
  for (const edge of chart.edges) {
    for (const [marker, tip, inner, inset] of [
      [edge.arrowStart, edge.points[0], edge.points[1], edge.startMarkerInset],
      [
        edge.arrowEnd,
        edge.points.at(-1),
        edge.points.at(-2),
        edge.endMarkerInset,
      ],
    ] as const) {
      if (marker === "none" || !tip || !inner) continue;
      const box = markerBox(tip, inner, chart.markerSize, inset);
      markers.add(box, { owner: edge.id, box });
    }
  }
  let count = 0;
  for (const e of chart.edges) {
    const radius = rule * (e.stroke === "thick" ? 1 : 0.5);
    const touched = new Set<object>();
    for (const [a, b] of segments(e.points))
      for (const m of markers.near(expand(segmentBox(a, b), radius)))
        if (
          m.owner !== e.id &&
          !touched.has(m) &&
          segmentHits(a, b, expand(m.box, radius))
        ) {
          touched.add(m);
          if (++count >= limit) return count;
        }
  }
  return count;
}

/** On overflow, turn only the transitions BETWEEN outer ranks. Each frame
 * keeps its author's reading direction, including directions inherited from
 * a parent. Reroute every edge from its original nodes with real port sizes. */
export function foldConnectedFrames(
  chart: PrintLayout,
  source: OfficialGraph,
  paper: PaperLayoutOptions,
  measure: TextMeasure,
): PrintLayout {
  if (
    chart.fold ||
    chart.frameArrangement ||
    (paper.paperFold !== "auto" && paper.paperFold !== "branches") ||
    paper.paperFoldStyle === "snake" ||
    chart.groups.filter((g) => !g.parent).length < 2
  )
    return chart;
  const flat = horizontal(chart.direction);
  const width = svgBudget(paper.paperWidth),
    height = svgBudget(paper.paperHeight);
  const elective =
    !paper.paperFoldLanes &&
    (flat ? chart.width <= width : chart.height <= height);
  const labels = new Map(source.nodes.map((n) => [n.id, n.label ?? n.id]));
  const breaks = (layout: PrintLayout) =>
    layout.nodes.reduce(
      (sum, n) => sum + brokenWords(labels.get(n.id) ?? "", n.label.lines),
      0,
    );
  // Overflow-only is the compatibility policy for connected frames. When
  // elongated diagrams are explicitly requested, a broken identifier is a
  // reason to compare a fold even in a short manuscript with only two frames.
  // Another candidate compares it for any broken word.
  if (
    elective &&
    !paper.foldForWords &&
    (paper.paperFoldWhen !== "elongated" ||
      !elongatedFlow({ ...chart, groups: [] }, paper, 2))
  )
    return chart;
  const originalBreaks = elective ? breaks(chart) : 0;
  if (elective && originalBreaks === 0) return chart;
  const levels = sections(
    [
      ...chart.nodes.map((n) => ({ ...n, isGroup: false })),
      ...chart.groups.map((g) => ({ ...g, isGroup: true })),
    ],
    chart.edges,
    chart.direction,
  );
  const root = levels.get(undefined);
  if (!root?.links.length || root.returns.size) return chart;
  const ranks = root.rows.filter((row) => row.length);
  if (
    ranks.length < 2 ||
    ranks.length > 8 ||
    (paper.paperFoldLanes && ranks.length !== paper.paperFoldLanes)
  )
    return chart;
  const groups = new Map(chart.groups.map((g) => [g.id, g]));
  const split: OfficialGraph = {
    ...source,
    direction: flat ? "TB" : "LR",
    nodes: source.nodes.map((n) =>
      n.isGroup ? { ...n, dir: groups.get(n.id)?.direction } : n,
    ),
  };
  const metrics = measuredTextCache(measure);
  const natural = makeMeasuredGraph(split, paper, metrics);
  const previous = routingQuality(chart.edges);
  const priorNodes = new Map(chart.nodes.map((n) => [n.id, n]));
  const ports = new Map<string, number[]>();
  const branchTargets = new Map<string, Set<string>>();
  const originalEdges = new Map(chart.edges.map((e) => [e.id, e]));
  for (const link of root.links) {
    const sourceId = originalEdges.get(link.id)?.start;
    const node = sourceId && priorNodes.get(sourceId);
    if (!node) continue;
    const anchors = ports.get(link.end) ?? [];
    anchors.push(center(node)[flat ? "x" : "y"]);
    ports.set(link.end, anchors);
    const targets = branchTargets.get(link.start) ?? new Set<string>();
    targets.add(link.end);
    branchTargets.set(link.start, targets);
  }
  const framePortOrder = new Map(
    [...ports].map(([id, anchors]) => [
      id,
      anchors.reduce((a, b) => a + b, 0) / anchors.length,
    ]),
  );
  const parent = new Map(natural.nodes.map((n) => [n.id, n.parent]));
  for (const group of natural.groups) parent.set(group.id, group.parent);
  const outer = (id: string) => {
    let next = parent.get(id);
    while (next) {
      id = next;
      next = parent.get(id);
    }
    return id;
  };
  let overfull = new Set<string>();
  function trial(graph: typeof natural) {
    try {
      let result = placeGraph({ ...graph, framePortOrder }, paper);
      if (
        result.width <= width &&
        result.height <= height &&
        crossesMarker(result, paper.strokeWidth)
      ) {
        result = placeGraph(
          { ...graph, framePortOrder, protectMarkers: true },
          paper,
        );
        if (crossesMarker(result, paper.strokeWidth)) return;
      }
      if (result.width > width || result.height > height) {
        if (graph === natural)
          overfull = new Set(
            result.groups
              .filter((g) => !g.parent && g.width > width - 2)
              .map((g) => g.id),
          );
        return;
      }
      if (
        elective &&
        (breaks(result) >= originalBreaks ||
          (!paper.foldForWords &&
            foldScore(result, ranks.length, paper) >=
              foldScore(chart, 1, paper)))
      )
        return;
      const quality = routingQuality(result.edges);
      if (
        quality.crossings > previous.crossings ||
        quality.contacts > previous.contacts
      )
        return;
      const order = new Map(chart.nodes.map((n, i) => [n.id, i]));
      result.nodes.sort(
        (a, b) => (order.get(a.id) ?? 0) - (order.get(b.id) ?? 0),
      );
      result.direction = chart.direction;
      result.fold = {
        lanes: ranks.length,
        axis: flat ? "rows" : "columns",
        style: "return",
        frameRanks: true,
        branchBlocks: [...branchTargets.values()].filter((v) => v.size > 1)
          .length,
        cycleBlocks: 0,
      };
      return result;
    } catch (error) {
      if (!(error instanceof PaperLayoutError)) throw error;
    }
  }
  const full = trial(natural);
  if (full) return full;
  // Large horizontal frames sometimes need a second line of type where a
  // narrower frame on another row has ample room. Limit changes to the
  // oversized frame and keep complete words/URL components wherever possible.
  if (!overfull.size) return chart;
  const nodes = natural.nodes.filter((n) => overfull.has(outer(n.id)));
  const edges = natural.edges.filter(
    (e) =>
      e.label &&
      overfull.has(outer(e.start)) &&
      outer(e.start) === outer(e.end),
  );
  const word = new Map(
    nodes.map((n) => [n.id, widestIntactWord(n.label, metrics)]),
  );
  const captionWord = new Map(
    edges.map((e) => [e.id, e.label ? widestIntactWord(e.label, metrics) : 0]),
  );
  const tried = new Set<string>();
  for (const [nodeEm, edgeEm] of [
    [4, Infinity],
    [3, Infinity],
    [3, 2],
    [2, Infinity],
    [2, 2],
  ]) {
    const nodeWidths = new Map(
      nodes.map((n) => [
        n.id,
        boxWidth(
          n,
          Math.max(n.label.font.size * nodeEm, word.get(n.id) ?? 0) + 0.001,
          paper,
        ),
      ]),
    );
    const captionWidths = new Map(
      edges.map((e) => [
        e.id,
        Math.max(paper.edge.size * edgeEm, captionWord.get(e.id) ?? 0) + 0.001,
      ]),
    );
    const candidate = makeMeasuredGraph(
      split,
      paper,
      metrics,
      nodeWidths,
      captionWidths,
    );
    const signature = JSON.stringify([
      candidate.nodes.map((n) => [n.width, n.height]),
      candidate.edges.map((e) => e.label && [e.label.width, e.label.height]),
    ]);
    if (tried.has(signature)) continue;
    tried.add(signature);
    const result = trial(candidate);
    if (result) return result;
  }
  return chart;
}
