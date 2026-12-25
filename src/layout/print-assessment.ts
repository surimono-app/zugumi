import { inspectLayoutRoutes, routePenalty } from "./fold-policy";
import { svgBudget } from "./hierarchy";
import { brokenWords, wrappingMetrics } from "./measure";
import { distance } from "./orthogonal";
import type {
  FitAssessment,
  FitStrategy,
  PaperLayoutOptions,
  PrintLayout,
} from "./types";

export interface OriginalLabels {
  boxes: Map<string, string>;
  edges: Map<string, string>;
}

/** The preferred reading band is in final printed points. Losing a point
 * below 9 pt costs more than exceeding 11 pt by one point. */
export function typePenalty(pt: number) {
  return 1.8 * Math.max(0, 9 - pt) ** 2 + 0.12 * Math.max(0, pt - 11) ** 2;
}

export function assessPrintedPage(
  layout: PrintLayout,
  paper: PaperLayoutOptions,
  policy: NonNullable<PaperLayoutOptions["fitPolicy"]>,
  strategy: FitStrategy,
  labels: OriginalLabels,
): FitAssessment {
  const w = layout.width / svgBudget(paper.paperWidth);
  const h = layout.height / svgBudget(paper.paperHeight);
  const overviewScale = Math.min(1, 1 / Math.max(w, h));
  const bodies = layout.nodes
    .map((n) => n.label.font.size * policy.ptPerPx)
    .sort((a, b) => a - b);
  const middle = Math.floor(bodies.length / 2);
  const bodyPt = bodies.length
    ? (bodies[middle] + bodies[Math.floor((bodies.length - 1) / 2)]) / 2
    : paper.node.size * policy.ptPerPx;
  const smallestTextPt = Math.min(
    bodyPt,
    ...bodies,
    ...layout.groups.map((g) => g.label.font.size * policy.ptPerPx),
    ...layout.edges.flatMap((e) =>
      e.label ? [e.label.font.size * policy.ptPerPx] : [],
    ),
  );
  let crampedNodes = 0,
    singleGlyphLines = 0,
    extraLines = 0,
    wordSplits = 0,
    latinSplits = 0;
  for (const { id, label } of layout.nodes) {
    const wrap = wrappingMetrics(labels.boxes.get(id) ?? id, label.lines, true);
    wordSplits += wrap.wordSplits;
    latinSplits += brokenWords(labels.boxes.get(id) ?? id, label.lines);
    if (wrap.addedBreaks < 2) continue;
    if (wrap.singleGlyphLines >= (wrap.addedBreaks + 1) / 2) crampedNodes++;
    singleGlyphLines += wrap.singleGlyphLines;
    extraLines += Math.max(0, wrap.addedBreaks - 2);
  }
  for (const { id, label } of layout.groups) {
    const raw = labels.boxes.get(id) ?? id;
    wordSplits += wrappingMetrics(raw, label.lines, true).wordSplits;
    latinSplits += brokenWords(raw, label.lines);
  }
  for (const { id, label } of layout.edges) {
    if (!label) continue;
    const raw = labels.edges.get(id) ?? "";
    wordSplits += wrappingMetrics(raw, label.lines, true).wordSplits;
    latinSplits += brokenWords(raw, label.lines);
  }
  const ink = inspectLayoutRoutes(layout);
  // A line can run around the entire diagram without crossing another line.
  // Compare with its shortest possible orthogonal connection. Exclude returns,
  // framed and folded flows whose outside lanes have semantic meaning.
  let detours = 0;
  if (!layout.fold && !layout.groups.length && !layout.componentArrangement) {
    const horizontal = layout.direction === "LR" || layout.direction === "RL";
    const sign =
      layout.direction === "RL" || layout.direction === "BT" ? -1 : 1;
    for (const edge of layout.edges) {
      const path = edge.points;
      const a = path[0],
        b = path[path.length - 1];
      if (path.length < 4 || (horizontal ? b.x - a.x : b.y - a.y) * sign <= 0)
        continue;
      const direct = distance(a, b);
      let length = 0;
      for (let i = 1; i < path.length; i++)
        length += distance(path[i], path[i - 1]);
      if (length - direct > Math.max(2 * paper.node.size, direct * 0.4))
        detours++;
    }
  }
  const lanes = layout.fold?.lanes ?? 1;
  const overflow = Math.max(0, w - 1) + Math.max(0, h - 1);
  const scoreParts = {
    wrapping:
      1.45 * crampedNodes +
      0.16 * singleGlyphLines +
      0.09 * extraLines +
      1.25 * wordSplits,
    overflow: 18 * Math.log1p(overflow),
    typography:
      typePenalty(bodyPt * overviewScale) +
      3 *
        Math.max(
          0,
          Math.min(policy.minBodyPt, policy.minEdgePt) -
            smallestTextPt * overviewScale,
        ) **
          2,
    routing:
      routePenalty(ink, layout.edges.length, paper.node.size) + 0.85 * detours,
    proportions:
      0.22 * Math.abs(Math.log(w / h)) * Math.min(1, layout.nodes.length / 10),
    turns: 0.12 * Math.max(0, lanes - 1),
  };
  const score = Object.values(scoreParts).reduce(
    (total, part) => total + part,
    0,
  );
  return {
    strategy,
    fits: w <= 1 && h <= 1,
    bodyPt,
    smallestTextPt,
    detours,
    crampedNodes,
    singleGlyphLines,
    wordSplits,
    latinSplits,
    overviewScale,
    score,
    scoreParts,
    lanes,
    crossings: ink.crossings,
    contacts: ink.contacts,
    bends: ink.bends,
    shortApproaches: ink.shortApproaches,
  };
}
