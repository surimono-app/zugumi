import { explicitLines } from "./layout/measure";
import type { NativeLabelReadabilityAudit } from "./native-label-readability";

const compact = (value: string) => value.replace(/[\s\u200b]/gu, "");
const japanese = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u;

/** A cleared Japanese condition can still form a very narrow column. Prefer
 * fewer automatic rows only when every condition keeps its text and no other
 * condition gains rows. The caller retains ink and physical font-size gates. */
export function lessNarrowSequenceCaptions(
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
    const buckets = new Map<string, { authored: boolean; lines: string[] }[]>();
    for (const detail of audit.details) {
      if (detail.role !== "condition") continue;
      let explicit: string[];
      try {
        explicit = explicitLines(detail.label);
      } catch {
        return;
      }
      if (compact(detail.lines.join("")) !== compact(explicit.join(""))) return;
      const bucket = buckets.get(detail.label) ?? [];
      bucket.push({
        authored: explicit.length > 1,
        lines: detail.lines.map(compact),
      });
      buckets.set(detail.label, bucket);
    }
    return buckets;
  };
  const base = collect(before),
    candidate = collect(after);
  if (!base || !candidate || base.size !== candidate.size) return false;
  let improved = false;
  for (const [label, entries] of base) {
    const next = candidate.get(label);
    if (!next || entries.length !== next.length) return false;
    if (entries[0].authored) {
      const rows = (values: typeof entries) =>
        values.map((value) => JSON.stringify(value.lines)).sort();
      // Without occurrence IDs, differently wrapped copies cannot be paired
      // safely. An equal multiset could hide a swap that worsens one copy.
      if (entries.length > 1 && new Set(rows(entries)).size !== 1) return false;
      if (JSON.stringify(rows(entries)) !== JSON.stringify(rows(next)))
        return false;
      continue;
    }
    const oldCounts = entries
      .map((entry) => entry.lines.length)
      .sort((a, b) => a - b);
    const newCounts = next
      .map((entry) => entry.lines.length)
      .sort((a, b) => a - b);
    // Equal labels have no stable identity in this audit. Require the worst
    // new occurrence to be at least as good as the best old occurrence.
    if (entries.length > 1 && newCounts[newCounts.length - 1] > oldCounts[0])
      return false;
    for (const [index, count] of oldCounts.entries()) {
      if (newCounts[index] > count) return false;
      if (japanese.test(label) && count >= 4 && newCounts[index] < count)
        improved = true;
    }
  }
  return improved;
}
