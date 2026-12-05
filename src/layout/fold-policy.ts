import { routingQuality } from "./bypass-lanes";
import { horizontal, type PaperLayoutOptions, type PrintLayout } from "./types";

export type Dimensions = Pick<PrintLayout, "width" | "height">;
export function elongatedFlow(
  chart: PrintLayout,
  paper: PaperLayoutOptions,
  minimumNodes = paper.paperFold === "auto" ? 5 : 8,
) {
  if (
    (paper.paperFoldWhen ??
      (paper.paperFold === "auto" ? "elongated" : "overflow")) !==
      "elongated" ||
    chart.nodes.length < minimumNodes
  )
    return false;
  const flat = horizontal(chart.groups[0]?.direction ?? chart.direction);
  const w = chart.width / paper.paperWidth,
    h = chart.height / paper.paperHeight;
  const along = flat ? w : h,
    cross = flat ? h : w;
  return along >= 0.8 && cross <= 0.4 && along >= 2.4 * cross;
}

export const turnCost = Math.log(1.18);

/** Measure relative to the text block, including on non-standard narrow paper.
 * Every extra change of direction must earn its cost in improved proportions. */
export function foldScore(
  layout: Dimensions,
  lanes: number,
  paper: PaperLayoutOptions,
) {
  const aspect =
    layout.width / paper.paperWidth / (layout.height / paper.paperHeight);
  // A short pair of lanes costs one reading transition. Beyond that, extra
  // turns repeatedly interrupt a sentence of actions; a closer page aspect
  // alone should not turn an ordinary twelve-step chain into six pairs.
  const repeatedTurns =
    paper.paperFold === "auto" ? Math.max(0, lanes - 2) * Math.log(1.42) : 0;
  return Math.abs(Math.log(aspect)) + (lanes - 1) * turnCost + repeatedTurns;
}

type InkMetrics = Pick<
  ReturnType<typeof routingQuality>,
  "crossings" | "contacts" | "shortApproaches" | "bends" | "length"
>;

/** Only compare candidates that already fit at the requested type size.
 * Crossings and contacts are individual reading ambiguities. Total bends and
 * route length are averaged per connection so long manuscripts remain comparable.
 * Length is in em per edge, independent of screen scale. */
export function routePenalty(ink: InkMetrics, edgeCount: number, em: number) {
  const count = Math.max(1, edgeCount);
  return (
    1.6 * ink.crossings +
    0.85 * ink.contacts +
    0.3 * ink.shortApproaches +
    (0.22 * ink.bends) / count +
    0.045 * Math.log1p(ink.length / (count * Math.max(1, em)))
  );
}

export function inspectLayoutRoutes(layout: PrintLayout) {
  const { crossings, contacts, shortApproaches, bends, length } =
    routingQuality(layout.edges, layout.markerSize);
  return { crossings, contacts, shortApproaches, bends, length };
}

export interface FoldSelection {
  /** Eligible even without overflow; limits the search to useful-length lanes. */
  elective: boolean;
  /** A candidate has to beat the straight layout by this material margin. */
  threshold: number;
  score: (layout: Dimensions, lanes: number) => number;
}
