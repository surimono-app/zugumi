import { type DecisionMeasure, makeMeasuredGraph } from "./graph";
import { sections, svgBudget } from "./hierarchy";
import { measuredTextCache, widestIntactWord } from "./measure";
import { placeGraph } from "./place";
import {
  horizontal,
  type MeasuredGraph,
  type MeasuredNode,
  type OfficialGraph,
  PaperLayoutError,
  type PaperLayoutOptions,
  type PrintLayout,
  printMarkerSize,
  type TextMeasure,
} from "./types";

/** A horizontal manuscript that already fits keeps its exact wrapping. Only
 * after a real overflow, share the missing width among its widest ranks and
 * remeasure the affected text. Keep the trial only if both page axes fit. */
export function fitHorizontalText(
  raw: OfficialGraph,
  measured: MeasuredGraph,
  original: PrintLayout,
  options: PaperLayoutOptions,
  measure: TextMeasure,
  decisionMode: DecisionMeasure = "balanced",
) {
  const width = svgBudget(options.paperWidth);
  if (
    original.width <= width ||
    !(
      horizontal(measured.direction) ||
      measured.groups.some((g) => horizontal(g.direction))
    )
  )
    return original;
  const leaves = new Map(measured.nodes.map((n) => [n.id, n]));
  const frames = new Map(original.groups.map((g) => [g.id, g]));
  const parts = sections(
    [
      ...measured.nodes.map((n) => ({ ...n, isGroup: false })),
      ...measured.groups.map((g) => ({ ...g, isGroup: true })),
    ],
    measured.edges,
    measured.direction,
  );
  const wordLimits = new Map<string, number>(),
    limits = new Map<string, number>();
  const horizontalEdges = new Set<string>();
  const height = svgBudget(options.paperHeight);
  if (measured.nodes.some((n) => n.label.font.size * 1.45 > height))
    return original;
  for (const part of parts.values()) {
    if (!horizontal(part.direction)) continue;
    for (const e of part.links) horizontalEdges.add(e.id);
    // Even one glyph per line cannot make a horizontal chain narrower than
    // its minimum boxes and rank gaps. Avoid re-routing impossible long graphs.
    const minWidth = part.rows.reduce(
      (sum, row) =>
        sum +
        Math.max(
          0,
          ...row.map((id) => (leaves.get(id)?.label.font.size ?? 0) * 2.8),
        ),
      Math.max(0, part.rows.length - 1) *
        (2 * printMarkerSize(options.strokeWidth) + 1),
    );
    if (minWidth > width) return original;
    const over =
      (part.id ? (frames.get(part.id)?.width ?? 0) : original.width) - width;
    if (over <= 0 || part.rows.some((row) => row.some((id) => !leaves.has(id))))
      continue;
    const ranks = part.rows
      .filter((row) => row.length)
      .map((ids) => {
        const nodes = ids
          .map((id) => leaves.get(id))
          .filter((node) => node !== undefined);
        const widest = Math.max(...nodes.map((n) => n.width));
        const minimum = Math.max(...nodes.map((n) => n.label.font.size * 2.8));
        const words = Math.min(
          widest,
          Math.max(minimum, ...nodes.map((n) => n.wholeWordWidth ?? 0)),
        );
        return { nodes, widest, minimum, words };
      })
      .sort((a, b) => a.widest - b.widest);
    if (options.wholeWords) shareWidth(ranks, over, wordLimits);
    // The minimum box widths alone can already exceed even a dense paper fit.
    if (ranks.reduce((sum, r) => sum + r.widest - r.minimum, 0) < over)
      continue;
    let remaining = ranks.reduce((sum, r) => sum + r.widest, 0) - over - 0.001;
    for (const [i, r] of ranks.entries()) {
      const target = Math.max(
        r.minimum,
        Math.min(r.widest, remaining / (ranks.length - i)),
      );
      remaining -= target;
      for (const n of r.nodes)
        if (n.width > target + 0.001) limits.set(n.id, target);
    }
  }
  const remeasure = measuredTextCache(measure);
  const attempted = new Set<string>();
  function fingerprint(g: MeasuredGraph) {
    return JSON.stringify([
      g.nodes.map((n) => [n.width, n.height]),
      g.edges.map((e) => e.label && [e.label.width, e.label.height]),
    ]);
  }
  attempted.add(fingerprint(measured));
  function tryWrap(
    nodeWidths: Map<string, number>,
    edgeWidths?: Map<string, number>,
  ) {
    const trial = makeMeasuredGraph(
      raw,
      options,
      remeasure,
      nodeWidths,
      edgeWidths,
      decisionMode,
    );
    const key = fingerprint(trial);
    if (attempted.has(key)) return;
    attempted.add(key);
    try {
      const result = placeGraph(trial, options);
      if (result.width <= width && result.height <= height) return result;
    } catch (error) {
      if (!(error instanceof PaperLayoutError)) throw error;
    }
  }

  // A nested row can overflow as a whole even when its individual frames
  // fit. A circle can also grow again if its label is forced onto too many
  // lines. Check a bounded set of line breaks, preserving shorter labels
  // and full-size captions first; accept only a complete two-axis fit.
  const along = measured.nodes.filter((node) => {
    if (horizontal(measured.direction)) return true;
    for (let id = node.parent; id; id = frames.get(id)?.parent)
      if (horizontal(frames.get(id)?.direction ?? measured.direction))
        return true;
    return false;
  });
  // Keep an already intact Latin word or URL component together when the
  // optional fit tightens a condition label. Original whitespace and hard
  // line breaks are still handled by the same grapheme-aware line breaker.
  const words = new Map<string, number>();
  for (const edge of measured.edges) {
    if (!edge.label || !horizontalEdges.has(edge.id)) continue;
    words.set(edge.id, widestIntactWord(edge.label, remeasure));
  }
  const steps = [
    [0.9, Infinity],
    [0.6, Infinity],
    [0.9, 2.5],
    [0.6, 1.8],
  ];
  function tryStep([ratio, captionEm]: number[], keepsWords: boolean) {
    const nodeWidths = new Map(
      along.map((n) => [
        n.id,
        Math.max(n.width * ratio, keepsWords ? (n.wholeWordWidth ?? 0) : 0),
      ]),
    );
    const edgeWidths = new Map<string, number>();
    for (const edge of measured.edges) {
      if (!edge.label || !horizontalEdges.has(edge.id)) continue;
      const limit = Math.max(
        edge.label.font.size * captionEm,
        edge.label.width * (captionEm >= 2.5 ? 0.65 : 0.45),
        words.get(edge.id) ?? 0,
      );
      if (edge.label.width > limit) edgeWidths.set(edge.id, limit);
    }
    return tryWrap(nodeWidths, edgeWidths);
  }
  // Try to keep every Latin word in one piece before allowing a box so narrow
  // that a word breaks.
  if (options.wholeWords) {
    const targeted = wordLimits.size ? tryWrap(wordLimits) : undefined;
    if (targeted) return targeted;
    for (const step of steps) {
      const candidate = tryStep(step, true);
      if (candidate) return candidate;
    }
  }
  if (limits.size) {
    const targeted = tryWrap(limits);
    if (targeted) return targeted;
  }
  for (const step of steps) {
    const candidate = tryStep(step, false);
    if (candidate) return candidate;
  }
  return original;
}

/** Shares the missing width among the widest ranks, none below its words. */
function shareWidth(
  ranks: {
    nodes: MeasuredNode[];
    widest: number;
    words: number;
  }[],
  over: number,
  limits: Map<string, number>,
) {
  // The words alone can already exceed even a dense paper fit.
  if (ranks.reduce((sum, r) => sum + r.widest - r.words, 0) < over) return;
  let remaining = ranks.reduce((sum, r) => sum + r.widest, 0) - over - 0.001;
  const open = new Set(ranks);
  // A rank whose word is above an equal share takes that width first.
  for (let settled = false; !settled; ) {
    settled = true;
    let rest = remaining,
      count = open.size;
    for (const r of open) {
      const share = Math.min(r.widest, rest / count--);
      if (share < r.words) {
        open.delete(r);
        remaining -= r.words;
        limit(r, r.words);
        settled = false;
        break;
      }
      rest -= share;
    }
  }
  let count = open.size;
  for (const r of open) {
    const target = Math.min(r.widest, remaining / count--);
    remaining -= target;
    limit(r, target);
  }
  function limit(rank: { nodes: MeasuredNode[] }, target: number) {
    for (const n of rank.nodes)
      if (n.width > target + 0.001) limits.set(n.id, target);
  }
}
