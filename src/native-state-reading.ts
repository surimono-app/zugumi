import { explicitLines } from "./layout/measure";
import type {
  NativeLabelReadabilityAudit,
  NativeLabelReadabilityDetail,
} from "./native-label-readability";

const graphemes = new Intl.Segmenter("ja", { granularity: "grapheme" });
const compact = (text: string) => text.replace(/\s/gu, "");

/** Three or more consecutive one/two-glyph Japanese rows form a narrow
 * column. Authored breaks interrupt that run; ordinary two-line labels do
 * not earn a layout preference. This is a tie-break, not a new diagnosis. */
function narrowColumnPenalty(detail: NativeLabelReadabilityDetail) {
  let authored: string[];
  try {
    authored = explicitLines(detail.label).map(compact);
  } catch {
    return;
  }
  const lines = detail.lines.map(compact);
  if (lines.join("") !== authored.join("")) return;
  const hard = new Set<number>();
  let offset = 0;
  for (const line of authored.slice(0, -1)) {
    offset += [...graphemes.segment(line)].length;
    hard.add(offset);
  }
  offset = 0;
  let run = 0,
    penalty = 0;
  for (const line of lines) {
    if (hard.has(offset)) run = 0;
    const length = [...graphemes.segment(line)].length;
    const short =
      length > 0 &&
      length <= 2 &&
      /^[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{M}ー々]+$/u.test(
        line,
      );
    run = short ? run + 1 : 0;
    if (run >= 3) penalty++;
    offset += length;
  }
  return penalty;
}

export function stateLabelsNeedRoom(
  audit: NativeLabelReadabilityAudit | undefined,
) {
  return (
    !!audit?.complete &&
    (audit.wordSplits > 0 ||
      audit.stackedLabels > 0 ||
      audit.details.some(
        (detail) =>
          detail.role !== "condition" && (narrowColumnPenalty(detail) ?? 0) > 0,
      ))
  );
}

/** Compare every matched state label, so improving one cannot pay for a new
 * narrow column elsewhere. Geometry and physical type size remain gates in
 * the caller. Conditions belong to a different layout and are excluded. */
export function lessNarrowStateLabels(
  before: NativeLabelReadabilityAudit,
  after: NativeLabelReadabilityAudit,
) {
  if (
    !before.complete ||
    !after.complete ||
    before.signature !== after.signature
  )
    return false;
  const collect = (audit: NativeLabelReadabilityAudit) => {
    const buckets = new Map<string, number[]>();
    for (const detail of audit.details) {
      if (detail.role === "condition") continue;
      const penalty = narrowColumnPenalty(detail);
      if (penalty === undefined) return;
      const key = JSON.stringify([detail.role, detail.label]);
      const bucket = buckets.get(key) ?? [];
      bucket.push(penalty);
      buckets.set(key, bucket);
    }
    for (const bucket of buckets.values()) bucket.sort((a, b) => a - b);
    return buckets;
  };
  const base = collect(before),
    candidate = collect(after);
  if (!base || !candidate || base.size !== candidate.size) return false;
  let improved = false;
  for (const [key, penalties] of base) {
    const next = candidate.get(key);
    if (!next || penalties.length !== next.length) return false;
    // The readability audit has no node ID for identical labels. Every new
    // occurrence must be at least as good as every old one; pairing sorted
    // occurrences alone could hide a regression at a different state.
    if (penalties.length > 1 && next[next.length - 1] > penalties[0])
      return false;
    for (const [index, penalty] of penalties.entries()) {
      if (next[index] > penalty) return false;
      if (next[index] < penalty) improved = true;
    }
  }
  return improved;
}
