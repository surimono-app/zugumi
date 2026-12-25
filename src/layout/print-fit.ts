import { markerCrossings } from "./connected-frames";
import { sections, svgBudget } from "./hierarchy";
import { measuredTextCache } from "./measure";
import { divideRows, joinPassages } from "./peer-rows";
import { assessPrintedPage, typePenalty } from "./print-assessment";
import {
  type FitAssessment,
  type FitStrategy,
  type FitTrial,
  type OfficialGraph,
  PaperLayoutError,
  type PaperLayoutOptions,
  type PrintLayout,
  type TextMeasure,
} from "./types";

export { typePenalty } from "./print-assessment";

type Compose = (
  data: OfficialGraph,
  paper: PaperLayoutOptions,
  measure: TextMeasure,
) => PrintLayout;
type Trial = [
  strategy: FitStrategy,
  lineEm: number,
  padding: number,
  scale: number,
];
type Policy = NonNullable<PaperLayoutOptions["fitPolicy"]>;

function trialOptions(
  paper: PaperLayoutOptions,
  policy: Policy,
  [strategy, lineEm, padding, scale]: Trial,
) {
  function face(role: "node" | "edge" | "heading", minimumPt: number) {
    const { size } = paper[role];
    if (scale === 1 || policy.lockedFontSizes?.[role]) return paper[role];
    const lower = Math.min(size, minimumPt / policy.ptPerPx);
    const rounded = Math.ceil(Math.max(lower, size * scale) * 10000) / 10000;
    return {
      ...paper[role],
      size: scale > 1 ? rounded : Math.min(size, rounded),
    };
  }
  const pad = policy.lockPadding ? 1 : padding;
  return {
    ...paper,
    lineEm,
    ...(strategy === "whole-words" ||
    strategy === "whole-word-rows" ||
    strategy === "whole-word-frames" ||
    strategy === "peer-rows"
      ? { wholeWords: true, keepWords: true }
      : {}),
    ...(strategy === "whole-word-frames"
      ? { foldForWords: true, paperFold: paper.paperFold ?? ("auto" as const) }
      : {}),
    ...(strategy === "whole-word-rows" ? { paperFold: "auto" as const } : {}),
    ...(strategy === "peer-rows" ? { paperFold: "off" as const } : {}),
    // This candidate improves the routes of an already printable straight
    // layout. Reflow into new lanes is assessed by the separate fold policy.
    ...(strategy === "balanced-branches"
      ? { balanceBranches: true, paperFold: "off" as const }
      : {}),
    paddingX: paper.paddingX * (strategy === "compact-height" ? 1 : pad),
    paddingY: paper.paddingY * (strategy === "compact-width" ? 1 : pad),
    node: face("node", policy.minBodyPt),
    heading: face("heading", policy.minBodyPt),
    edge: face("edge", policy.minEdgePt),
  };
}

function trace(rank: FitAssessment): FitTrial {
  const {
    strategy,
    fits,
    bodyPt,
    score,
    crossings,
    contacts,
    bends,
    detours,
    lanes,
    wordSplits,
  } = rank;
  return {
    strategy,
    fits,
    bodyPt,
    score,
    crossings,
    contacts,
    bends,
    detours,
    lanes,
    wordSplits,
  };
}

function hasBentForwardEdge(layout: PrintLayout) {
  const bent = new Set(
    layout.edges
      .filter((edge) => edge.points.length > 2)
      .map((edge) => edge.id),
  );
  if (!bent.size) return false;
  // Use the router's original parent/feedback classification. A frame may
  // read in the opposite direction from the page; its forward edges must not
  // be mistaken for returns by comparing their global coordinates.
  const parts = sections(
    [
      ...layout.nodes.map((node) => ({ ...node, isGroup: false })),
      ...layout.groups.map((group) => ({ ...group, isGroup: true })),
    ],
    layout.edges,
    layout.direction,
  );
  return [...parts.values()].some((part) =>
    part.links.some((edge) => bent.has(edge.id) && !part.returns.has(edge.id)),
  );
}

export function fitPrintedPage(
  data: OfficialGraph,
  paper: PaperLayoutOptions,
  measure: TextMeasure,
  compose: Compose,
): PrintLayout {
  if (!paper.fitPolicy) return compose(data, paper, measure);
  const policy = paper.fitPolicy;
  const cached = measuredTextCache(measure);
  const labels = {
    boxes: new Map(data.nodes.map((n) => [n.id, n.label ?? n.id])),
    edges: new Map(data.edges.map((e) => [e.id, e.label ?? ""])),
  };
  let best = compose(data, paper, cached);
  let rank = assessPrintedPage(best, paper, policy, "original", labels);
  const reference = rank;
  const history = [trace(rank)];
  let candidates = 1,
    selected = 0;
  /** Only a drawing that still breaks a Latin word is composed again. Smaller
   * type within the limits comes first, then more rows, unless an author or
   * host decided on the rows. No candidate may tangle the lines instead. */
  function keepLatinWords() {
    if (policy.mode === "fixed") return;
    const width = svgBudget(paper.paperWidth),
      height = svgBudget(paper.paperHeight);
    const pages = (layout: PrintLayout) => Math.ceil(layout.height / height);
    const trials: Trial[] = [
      ["whole-words", 22, 1, 1],
      ["whole-words", 22, 0.88, 0.94],
      ["whole-words", 36, 0.78, 0],
      ["whole-word-rows", 36, 1, 1],
      ["whole-word-rows", 36, 0.78, 0],
      ["whole-word-frames", 22, 1, 1],
      ["whole-word-frames", 36, 0.78, 0],
      ["peer-rows", 22, 1, 1],
      ["peer-rows", 36, 0.78, 0],
    ];
    const frames = data.nodes.filter((node) => node.isGroup).length;
    for (const trial of trials) {
      if (!rank.latinSplits) return;
      const rearranges =
        trial[0] === "whole-word-frames" || trial[0] === "peer-rows";
      // Folding on overflow alone leaves a chart that fits in its rows.
      if (rearranges && paper.paperFoldWhen === "overflow" && rank.fits)
        continue;
      // With automatic folding every candidate above already compared rows.
      if (trial[0] === "whole-word-rows" && paper.paperFold !== undefined)
        continue;
      if (
        trial[0] === "peer-rows" &&
        (paper.paperFoldLanes !== undefined ||
          (paper.paperFold !== undefined && paper.paperFold !== "auto"))
      )
        continue;
      if (
        trial[0] === "whole-word-frames" &&
        (frames < 2 || paper.paperFold === "off")
      )
        continue;
      candidates++;
      try {
        const options = trialOptions(paper, policy, trial);
        const divided =
          trial[0] === "peer-rows"
            ? divideRows(data, options, cached)
            : undefined;
        if (trial[0] === "peer-rows" && !divided) continue;
        const layout = divided
          ? joinPassages(compose(divided, options, cached), data)
          : compose(data, options, cached);
        const next = assessPrintedPage(layout, paper, policy, trial[0], labels);
        history.push(trace(next));
        if (
          next.latinSplits < rank.latinSplits &&
          next.wordSplits <= rank.wordSplits &&
          (next.fits ||
            (!rank.fits &&
              layout.width <= Math.max(best.width, width) &&
              pages(layout) <= pages(best))) &&
          (!missesLanes(next) || missesLanes(rank)) &&
          next.crossings <= rank.crossings &&
          next.contacts <= rank.contacts &&
          next.shortApproaches <= rank.shortApproaches &&
          // A shaft at the arrowhead of another edge reads as its end.
          (!rearranges ||
            markerCrossings(layout, paper.strokeWidth) <=
              markerCrossings(best, paper.strokeWidth))
        ) {
          best = layout;
          rank = next;
          selected = history.length - 1;
        }
      } catch (error) {
        if (!(error instanceof PaperLayoutError)) throw error;
      }
    }
  }
  function finish() {
    keepLatinWords();
    return {
      ...best,
      printFit: {
        ...rank,
        candidates,
        trials: history.map((t, i) => ({ ...t, selected: i === selected })),
      },
    };
  }
  // A requested count is a condition on the final diagram, even when the
  // straight drawing accidentally fits. Too few nodes is a structural limit.
  const requested =
    paper.paperFold && paper.paperFold !== "off"
      ? paper.paperFoldLanes
      : undefined;
  const missesLanes = (r: FitAssessment) =>
    requested !== undefined && r.lanes !== requested;
  const typeOutlier = rank.bodyPt < 8 || rank.bodyPt > 12;
  const crowded = data.nodes.length > 64 || data.edges.length > 90;
  const manualRetry =
    missesLanes(rank) && !!requested && requested <= best.nodes.length;
  const branchTrial =
    rank.fits &&
    !manualRetry &&
    !best.fold &&
    !best.componentArrangement &&
    data.nodes.length <= 24 &&
    data.edges.length >= 3 &&
    data.edges.length <= 36 &&
    // A few successful port alignments must not suppress a placement that can
    // straighten the remaining forward edges. A return-only bend does not by
    // itself warrant larger boxes or a different branch order.
    (rank.detours > 0 ||
      rank.bends >= data.edges.length * 2 ||
      rank.crossings > 0 ||
      rank.contacts > 0 ||
      hasBentForwardEdge(best));
  const readableRetry =
    rank.fits &&
    !manualRetry &&
    (typeOutlier ||
      (!crowded &&
        (rank.crampedNodes > 0 ||
          rank.wordSplits > 0 ||
          rank.contacts > 0 ||
          rank.crossings > 0)));
  if (
    policy.mode === "fixed" ||
    (policy.paginateHeight &&
      !rank.fits &&
      best.width <= svgBudget(paper.paperWidth)) ||
    (rank.fits && !readableRetry && !branchTrial && !manualRetry)
  )
    return finish();

  const wide = best.width / paper.paperWidth >= best.height / paper.paperHeight;
  const preferredWidth = rank.wordSplits ? 36 : wide ? 7.5 : 32;
  const trials: Trial[] = crowded
    ? [
        readableRetry && typeOutlier
          ? ["balanced-type", 22, 1, 10 / (paper.node.size * policy.ptPerPx)]
          : ["minimum-type", preferredWidth, 0.78, 0],
      ]
    : readableRetry
      ? [
          ["compact", 22, 0.8, 1],
          ["rewrap", rank.wordSplits ? 36 : 10, 1, 1],
          [
            "balanced-type",
            22,
            0.88,
            typeOutlier
              ? 10 / (paper.node.size * policy.ptPerPx)
              : rank.crampedNodes || rank.wordSplits
                ? 0.94
                : 1,
          ],
        ]
      : branchTrial
        ? []
        : [
            ["rewrap", preferredWidth, 1, 1],
            ["compact", wide ? 5.5 : 32, 0.78, 1],
            [wide ? "compact-width" : "compact-height", wide ? 8 : 32, 0.58, 1],
            ["balanced-type", preferredWidth, 0.86, 0.94],
            ["minimum-type", wide ? 6.5 : 32, 0.78, 0],
          ];
  if (branchTrial) {
    // Keep selectable labels legible on a spacious sheet, with a second
    // same-type trial for narrow pages and explicit author dimensions.
    const scale = Math.min(
      1.25,
      Math.max(1, 10.8 / (paper.node.size * policy.ptPerPx)),
    );
    trials.unshift(
      ["balanced-branches", 22, 1.15, scale],
      ["balanced-branches", 22, 1, 1],
    );
  }
  if (readableRetry && !crowded && rank.crossings + rank.contacts >= 2) {
    trials.push(["roomier", 22, 1.14, 1], ["balanced-type", 22, 0.84, 0.96]);
  }
  // For labels already fitting on one natural line, another maximum line
  // length above their natural width cannot affect boxes at the same size.
  const longestEm = best.nodes.reduce((max, n) => {
    const widest = Math.max(
      ...(labels.boxes.get(n.id) ?? n.id)
        .split(/\n|<br\s*\/?\s*>/iu)
        .map((t) => cached(t, n.label.font)),
    );
    return Math.max(max, widest / n.label.font.size);
  }, 0);
  const keyOf = (o: PaperLayoutOptions) =>
    [
      Math.min(longestEm, o.lineEm ?? 22),
      o.paddingX,
      o.paddingY,
      o.node.size,
      o.heading.size,
      o.edge.size,
      o.keepWords === true,
      o.balanceBranches === true,
    ].join("/");
  const seen = new Set([keyOf(paper)]);
  let bestTrial: Trial | undefined;
  function consider(trial: Trial) {
    const options: PaperLayoutOptions = trialOptions(paper, policy, trial);
    if (reference.wordSplits && trial[0] !== "compact")
      options.keepWords = true;
    const key = keyOf(options);
    if (seen.has(key)) return;
    seen.add(key);
    candidates++;
    try {
      const layout = compose(data, options, cached);
      const next = assessPrintedPage(layout, paper, policy, trial[0], labels);
      history.push(trace(next));
      const gainsLanes = missesLanes(rank) && !missesLanes(next);
      const better =
        next.fits !== rank.fits
          ? next.fits
          : missesLanes(next) !== missesLanes(rank)
            ? gainsLanes
            : next.score + 0.02 < rank.score;
      const safeRoutes =
        !reference.fits ||
        (missesLanes(reference) && !missesLanes(next)) ||
        (next.crossings <= reference.crossings &&
          next.contacts <= reference.contacts);
      if (better && safeRoutes) {
        best = layout;
        rank = next;
        selected = history.length - 1;
        bestTrial = trial;
      }
    } catch (error) {
      if (!(error instanceof PaperLayoutError)) throw error;
    }
  }
  for (const trial of trials) {
    consider(trial);
    if (
      rank.fits &&
      !missesLanes(rank) &&
      rank.bodyPt >= paper.node.size * policy.ptPerPx - 0.001 &&
      rank.crossings === 0 &&
      rank.contacts === 0 &&
      rank.detours === 0 &&
      (!branchTrial || selected > 0) &&
      rank.crampedNodes === 0 &&
      rank.wordSplits === 0 &&
      typePenalty(rank.bodyPt) < 0.05
    )
      break;
  }
  // Having obtained a printable low-type page, give back some of the lost
  // point size at the same line measure and padding. Bound this to one pass.
  if (
    bestTrial &&
    rank.fits &&
    !crowded &&
    !missesLanes(rank) &&
    rank.bodyPt < 9 &&
    paper.node.size * policy.ptPerPx - rank.bodyPt >= 0.35
  ) {
    const [, em, pad] = bestTrial;
    const ratio = (1 + rank.bodyPt / (paper.node.size * policy.ptPerPx)) / 2;
    consider(["refined-type", em, pad, ratio]);
  }
  return finish();
}
