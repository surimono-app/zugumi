import { explicitLines } from "./layout/measure";
import { assessNativeLabelLines } from "./native-label-readability";
import { sequenceCaptionAuditRows } from "./native-sequence-readability";

const graphemes = new Intl.Segmenter("ja", { granularity: "grapheme" });

/** Use the same manuscript-aware word boundaries as the published audit. */
export function sequenceCaptionWordSplits(label: string, rows: string[]) {
  const normalized = sequenceCaptionAuditRows(
    label,
    rows,
    rows.map((row) => row === "\u200b"),
  );
  return normalized && assessNativeLabelLines(label, normalized)?.wordSplits;
}

function boundary(left: string, right: string, next: string) {
  if (/[([{]$/u.test(left) || /^[)\]},;:.!?]/u.test(right)) return false;
  return (
    /[\s_.:/-]$/u.test(left) ||
    (/\p{Ll}$/u.test(left) && /^\p{Lu}/u.test(right)) ||
    (/\p{Lu}$/u.test(left) &&
      /^\p{Lu}/u.test(right) &&
      /^\p{Ll}/u.test(next)) ||
    (/\p{N}$/u.test(left) && /^\p{L}/u.test(right)) ||
    (/\p{L}$/u.test(left) && /^\p{N}/u.test(right))
  );
}

/** Repair a fractured identifier at a measured natural boundary. At most one
 * extra row is proposed; the adapter proves its available height and ink before
 * adoption. No new characters or markup are inserted into the manuscript. */
export function sequenceIdentifierRows(
  original: string,
  previous: string[],
  width: number,
  measure: (text: string) => number,
  activationContact = false,
): string[] | undefined {
  if (
    original.length > 1024 ||
    previous.length < 2 ||
    previous.length > 64 ||
    !Number.isFinite(width) ||
    width <= 0 ||
    /<(?!br\s*\/?\s*>)[^>]*>|&(?:#\w+|\w+);|#\d+;|\u200b/iu.test(original) ||
    !/(?:\p{Ll}\p{Lu}|\p{Lu}\p{Lu}\p{Ll}|\p{L}\p{N}|\p{N}\p{L})/u.test(original)
  )
    return;
  const label = `[${original}]`;
  const before = sequenceCaptionWordSplits(label, previous);
  if (before === undefined || (before === 0 && !activationContact)) return;
  const rows: string[] = [];
  for (const paragraph of explicitLines(label)) {
    if (!paragraph) {
      rows.push("");
      continue;
    }
    const letters = [...graphemes.segment(paragraph)].map(
      (part) => part.segment,
    );
    const cuts = [letters.length];
    for (let index = 1; index < letters.length; index++)
      if (
        boundary(letters[index - 1], letters[index], letters[index + 1] ?? "")
      )
        cuts.push(index);
    cuts.sort((a, b) => b - a);
    let start = 0;
    while (start < letters.length) {
      const end = cuts.find((cut) => {
        if (cut <= start) return false;
        const measured = measure(letters.slice(start, cut).join(""));
        return Number.isFinite(measured) && measured > 0 && measured <= width;
      });
      if (end === undefined) return;
      rows.push(letters.slice(start, end).join(""));
      if (rows.length > Math.min(64, previous.length + 1)) return;
      start = end;
    }
  }
  if (sequenceCaptionWordSplits(label, rows) !== 0) return;
  return rows;
}
