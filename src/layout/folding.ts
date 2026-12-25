import { routingQuality } from "./bypass-lanes";
import { foldBlocks, singleEnclosingFrame } from "./fold-blocks";
import { foldRankBounds } from "./fold-components";
import {
  foldedLayout,
  longestRuns,
  measuredSections,
  translateBody,
} from "./fold-lanes";
import {
  elongatedFlow,
  type FoldSelection,
  foldScore,
  inspectLayoutRoutes,
  routePenalty,
  turnCost,
} from "./fold-policy";
import { center, geometryIssues } from "./geometry";
import { margin, svgBudget } from "./hierarchy";
import { cutsMoreWords } from "./measure";
import { placeGraph } from "./place";
import { groupHeading, rankGutter } from "./rhythm";
import {
  type FoldStyle,
  horizontal,
  type MeasuredGraph,
  PaperLayoutError,
  type PaperLayoutOptions,
  type PrintLayout,
} from "./types";

function foldBody(
  chart: PrintLayout,
  options: PaperLayoutOptions,
  selection?: FoldSelection,
): PrintLayout {
  const flat = horizontal(chart.direction);
  const along = flat ? "x" : "y";
  const paperAlong = svgBudget(flat ? options.paperWidth : options.paperHeight);
  const paperCross = svgBudget(flat ? options.paperHeight : options.paperWidth);
  if (!selection && (flat ? chart.width : chart.height) <= paperAlong)
    return chart;
  const chain = foldBlocks(chart, options);
  if (!chain) return chart;
  const blocks = measuredSections(chain, chart, options);
  const branchBlocks = blocks.filter((b) => b.branched).length;
  const cycleBlocks = blocks.filter((b) => b.cyclic).length;
  const crossSize = flat ? "height" : "width",
    alongSize = flat ? "width" : "height";
  if (
    blocks.some(
      (b) =>
        b.bounds[alongSize] + 2 > paperAlong ||
        b.bounds[crossSize] + 2 > paperCross,
    )
  )
    return chart;
  const tiny = Math.min(...blocks.map((b) => b.bounds[crossSize]));
  const minimumGap = rankGutter(options, 0, 0, false, 0);
  const requested = options.paperFoldLanes;
  const maxLanes = Math.min(
    requested ??
      (selection?.elective
        ? options.paperFold === "auto"
          ? Math.ceil(chart.nodes.length / 3)
          : Math.floor(chart.nodes.length / 3)
        : Math.ceil(chart.nodes.length / 2)),
    blocks.length,
    Math.floor((paperCross - 2 + minimumGap) / (tiny + minimumGap)),
  );
  const greedy = longestRuns(blocks, flat, paperAlong - 2);
  if (
    (requested !== undefined &&
      (requested > maxLanes || requested < greedy.length)) ||
    greedy.length > maxLanes ||
    (requested === undefined && greedy[0] === 1 && blocks[0].nodes.length === 1)
  )
    return chart;
  const sign = chart.direction === "TB" || chart.direction === "LR" ? 1 : -1;
  const first = center(blocks[0].head)[along] * sign;
  const lastBlock = blocks[blocks.length - 1];
  const last = center(lastBlock.tail)[along] * sign;
  const cuts = blocks.slice(0, -1).map((block, i) => {
    const tail = block.tail;
    const head = blocks[i + 1].head;
    return ((center(tail)[along] + center(head)[along]) * sign) / 2;
  });
  let best = chart,
    bestScore = selection?.threshold ?? Infinity;
  const preference = options.paperFoldStyle ?? "return";
  const styles: FoldStyle[] =
    preference === "auto" ? ["return", "snake"] : [preference];
  const compareInk = options.paperFold === "auto" || preference === "auto";
  let evaluated = 0;
  for (
    let count = requested ?? Math.max(2, greedy.length);
    count <= maxLanes;
    count++
  ) {
    // Even a perfectly proportioned page cannot recover this many turns.
    if (selection && (count - 1) * turnCost >= bestScore) break;
    // Near-equal runs minimise the longest lane. Also try shifting seams by
    // a fraction of a step when a wide caption sits at a proposed turn.
    const tried = new Set<string>();
    for (const bias of [
      0,
      -0.35,
      0.35,
      ...(count === greedy.length ? [null] : []),
    ]) {
      const ends: number[] = bias === null ? greedy : [];
      if (bias !== null) {
        let index = 0;
        for (let i = 1; i < count; i++) {
          const target =
            first + (last - first) * (i / count + bias / blocks.length);
          const limit = blocks.length - (count - i) - 1;
          while (
            index < limit &&
            Math.abs(cuts[index + 1] - target) < Math.abs(cuts[index] - target)
          )
            index++;
          ends.push(++index);
        }
        ends.push(blocks.length);
      }
      if (
        requested === undefined &&
        ends[0] === 1 &&
        blocks[0].nodes.length === 1
      )
        continue;
      const key = ends.join(",");
      if (tried.has(key)) continue;
      tried.add(key);
      for (const style of styles) {
        // In branched manuscripts and in three or more runs, keeping the same
        // reading direction pays for a longer return. A simple pair of runs
        // normally favours a short direct crossing. Ink bounds and both page
        // axes still determine which conventions are actually feasible.
        const sameDirection = branchBlocks > 0 || cycleBlocks > 0 || count >= 3;
        const penalty =
          preference === "auto" && (style === "return") !== sameDirection
            ? Math.log(1.45)
            : 0;
        for (const gutter of [1.5, 0.5, 0]) {
          const result = foldedLayout(
            chart,
            blocks,
            ends,
            options,
            branchBlocks,
            cycleBlocks,
            gutter,
            style,
            selection &&
              ((size) => selection.score(size, count) + penalty < bestScore),
          );
          if (result === "dominated") break;
          if (!result) continue;
          if (!selection) return result;
          let score = selection.score(result, count) + penalty;
          if (compareInk) {
            score += routePenalty(
              inspectLayoutRoutes(result),
              result.edges.length,
              options.node.size,
            );
            evaluated++;
          }
          if (score < bestScore) {
            best = result;
            bestScore = score;
          }
          // Keep the route comparison bounded on large, nearly equivalent pages.
          if (compareInk && evaluated >= 24) return best;
          break;
        }
      }
    }
  }
  return best;
}

/** Fold only complete routes that already have a verified, full-size layout.
 * A surrounding frame remains a single frame and reserves the original title
 * before budgeting the available area for its folded contents. */
export function foldToPaper(
  chart: PrintLayout,
  options: PaperLayoutOptions,
  reference = chart,
): PrintLayout {
  if (!options.paperFold || options.paperFold === "off" || chart.fold)
    return chart;
  const alreadyFits =
    reference.width <= svgBudget(options.paperWidth) &&
    reference.height <= svgBudget(options.paperHeight);
  const manual = options.paperFoldLanes !== undefined;
  const elective = alreadyFits && !manual;
  const compareInk =
    options.paperFold === "auto" || options.paperFoldStyle === "auto";
  const long = elective && elongatedFlow(reference, options);
  const examineCrossings =
    elective &&
    options.paperFold === "auto" &&
    options.paperFoldWhen !== "overflow" &&
    reference.nodes.length >= 5 &&
    reference.edges.length <= 80;
  const currentInk =
    elective && compareInk && (long || examineCrossings)
      ? inspectLayoutRoutes(reference)
      : undefined;
  if (
    elective &&
    !long &&
    !(examineCrossings && currentInk && currentInk.crossings > 0)
  )
    return chart;
  const referencePenalty = currentInk
    ? routePenalty(currentInk, reference.edges.length, options.node.size)
    : 0;
  const selection: FoldSelection | undefined =
    elective ||
    manual ||
    options.paperFold === "auto" ||
    options.paperFoldStyle === "auto"
      ? {
          elective,
          threshold: elective
            ? foldScore(reference, 1, options) +
              referencePenalty -
              Math.log(1.4)
            : Infinity,
          score: (
            result: Pick<PrintLayout, "width" | "height">,
            lanes: number,
          ) => foldScore(result, lanes, options),
        }
      : undefined;
  if (!chart.groups.length) return foldBody(chart, options, selection);
  const frame = singleEnclosingFrame(chart);
  if (!frame) return chart;
  const heading = groupHeading(frame, options);
  const border = frame.paint.strokeWidth / 2;
  const outside = margin + border;
  const inset =
    Math.max(options.node.size, ...chart.nodes.map((n) => n.label.font.size)) *
      1.25 +
    border;
  const paperWidth = svgBudget(options.paperWidth) - 2 * (outside + inset);
  const paperHeight =
    svgBudget(options.paperHeight) - 2 * (outside + inset) - heading.bodyOffset;
  if (
    paperWidth <= 0 ||
    paperHeight <= 0 ||
    heading.minFrameWidth + 2 * outside > svgBudget(options.paperWidth)
  )
    return chart;
  const inner = foldBody(
    { ...chart, direction: frame.direction, groups: [] },
    { ...options, paperWidth, paperHeight },
    selection && {
      ...selection,
      score: (result, lanes) =>
        foldScore(
          {
            width:
              Math.max(heading.minFrameWidth, result.width + 2 * inset) +
              2 * outside,
            height: result.height + 2 * (inset + outside) + heading.bodyOffset,
          },
          lanes,
          options,
        ),
    },
  );
  if (!inner.fold) return chart;
  const width = Math.max(heading.minFrameWidth, inner.width + 2 * inset);
  const height = inner.height + 2 * inset + heading.bodyOffset;
  const offsetX = outside + (width - inner.width) / 2;
  const offsetY = outside + inset + heading.bodyOffset;
  translateBody(inner, offsetX, offsetY);
  const group = {
    ...frame,
    x: outside,
    y: outside,
    width,
    height,
    headingBox: {
      ...heading.box,
      x: outside + heading.box.x,
      y: outside + heading.box.y,
    },
  };
  const result = {
    ...inner,
    direction: chart.direction,
    width: width + 2 * outside,
    height: height + 2 * outside,
    groups: [group],
  };
  if (
    result.width > svgBudget(options.paperWidth) ||
    result.height > svgBudget(options.paperHeight) ||
    geometryIssues(result).length
  )
    return chart;
  return result;
}

/** Retry a revision loop only when its ordinary placement failed to fold.
 * Whole-page fit and readability still use the original printed dimensions. */
function foldAtCycleBounds(
  chart: PrintLayout,
  measured: MeasuredGraph,
  options: PaperLayoutOptions,
) {
  if (
    options.paperFold !== "auto" &&
    !(options.paperFold === "branches" && options.paperFoldLanes)
  )
    return chart;
  if (chart.groups.length && !singleEnclosingFrame(chart)) return chart;
  if (
    !options.paperFoldLanes &&
    chart.width <= svgBudget(options.paperWidth) &&
    chart.height <= svgBudget(options.paperHeight) &&
    !elongatedFlow(chart, options)
  )
    return chart;
  if (!foldBlocks(chart, options)?.some((b) => b.cyclic)) return chart;
  const bounds = foldRankBounds(measured);
  if (!bounds.length) return chart;
  try {
    const flat = horizontal(chart.groups[0]?.direction ?? chart.direction);
    const paperAlong = flat ? "paperWidth" : "paperHeight";
    const along = flat ? "width" : "height";
    // Reserve natural rank spacing before folding the long axis into runs.
    // Keep the cross-axis budget tied to the real sheet throughout.
    const budget = Math.max(
      options[paperAlong],
      chart[along] + chart.nodes.length * rankGutter(options, 1, 0, false, 0),
    );
    const baseline = placeGraph(
      { ...measured, foldRankBounds: bounds },
      { ...options, [paperAlong]: budget, fillPaperHeight: false },
    );
    const trial = foldToPaper(baseline, options, chart);
    if (trial.fold) {
      const previous = routingQuality(chart.edges),
        current = routingQuality(trial.edges);
      if (
        current.crossings <= previous.crossings &&
        current.contacts <= previous.contacts
      ) {
        // Changing rank order can change the packer's array order. Keep the
        // original node sequence for host lookups and standalone SVG text.
        const order = new Map(chart.nodes.map((n, i) => [n.id, i]));
        trial.nodes.sort(
          (a, b) => (order.get(a.id) ?? 0) - (order.get(b.id) ?? 0),
        );
        return trial;
      }
    }
  } catch (error) {
    if (!(error instanceof PaperLayoutError)) throw error;
  }
  return chart;
}

/** The overflowing straight original may have compressed all its rank gaps.
 * Once folding has secured a fit, try spending the remaining long-axis budget
 * on the original ranks, then check the folded ink and paths again. */
export function foldMeasuredGraph(
  chart: PrintLayout,
  measured: MeasuredGraph,
  options: PaperLayoutOptions,
  natural = chart,
) {
  // Before fitHorizontalText narrowed any words, all labels have the natural
  // line breaks used by the author's full-size layout. Prefer that candidate.
  // A short but wide A5 flow can appear to fit only because successive
  // horizontal labels have been squeezed into stacks of a few characters.
  // Compare a fold at their original line breaks before accepting that fit.
  const squeezed =
    options.paperFold === "auto" &&
    natural !== chart &&
    chart.nodes.some((n, i) => {
      const original = natural.nodes[i];
      return (
        n.id === original?.id &&
        n.label.lines.length >= 3 &&
        n.label.lines.length > original.label.lines.length
      );
    });
  const cutsWords =
    options.paperFold === "auto" &&
    natural !== chart &&
    chart.nodes.some((n, i) => cutsMoreWords(n.label, natural.nodes[i]?.label));
  const useNatural =
    natural !== chart &&
    (squeezed ||
      cutsWords ||
      options.paperFoldLanes !== undefined ||
      elongatedFlow(chart, options));
  let compact = useNatural
    ? foldToPaper(natural, options, squeezed || cutsWords ? natural : chart)
    : chart;
  if (!compact.fold) compact = foldToPaper(chart, options);
  if (!compact.fold) compact = foldAtCycleBounds(chart, measured, options);
  if (!compact.fold) return chart;
  const elective =
    chart.width <= svgBudget(options.paperWidth) &&
    chart.height <= svgBudget(options.paperHeight);
  if (elective && natural !== chart) {
    const normalQuality = routingQuality(chart.edges),
      selectedQuality = routingQuality(compact.edges);
    if (
      selectedQuality.contacts > normalQuality.contacts ||
      selectedQuality.crossings > normalQuality.crossings
    ) {
      compact = foldToPaper(chart, options);
      if (!compact.fold) return chart;
    }
  }
  const flat = compact.fold.axis === "rows";
  const along = flat ? "width" : "height";
  const paperAlong = flat ? "paperWidth" : "paperHeight";
  const spare = svgBudget(options[paperAlong]) - compact[along];
  const laneCount = compact.fold.lanes;
  if (spare <= Math.max(options.node.size, measured.nodes.length / laneCount))
    return compact;
  const before = routingQuality(compact.edges);
  const triedSizes = new Set([JSON.stringify([natural.width, natural.height])]);
  for (const portion of [1, 0.5]) {
    const longer = {
      ...options,
      [paperAlong]: chart[along] + portion * laneCount * spare,
      fillPaperHeight: options.fillPaperHeight && !flat,
    };
    try {
      const broad = placeGraph(measured, longer);
      const key = JSON.stringify([broad.width, broad.height]);
      // Once the rank gutters reach their preferred sizes, a larger budget
      // often reproduces the original. Avoid enumerating all its folds again.
      if (triedSizes.has(key)) continue;
      triedSizes.add(key);
      const roomy = foldToPaper(broad, options, chart);
      if (
        !roomy.fold ||
        roomy.fold.lanes > laneCount ||
        roomy.fold.style !== compact.fold.style ||
        roomy[along] <= compact[along] + 1 ||
        (elective &&
          foldScore(roomy, roomy.fold.lanes, options) >
            foldScore(compact, laneCount, options) + Math.log(1.12))
      )
        continue;
      const after = routingQuality(roomy.edges);
      if (
        after.crossings <= before.crossings &&
        after.contacts <= before.contacts &&
        after.bends <= before.bends
      )
        return roomy;
    } catch (error) {
      if (!(error instanceof PaperLayoutError)) throw error;
    }
  }
  return compact;
}
