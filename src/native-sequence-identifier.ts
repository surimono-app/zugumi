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

/** Reserve a measured natural identifier lane only after a whole-word column
 * plan fails. Every candidate uses the existing manuscript and readability
 * checks, with the same one-extra-row limit. Authored lines are indivisible.
 * The caption adapter remains responsible for actual vertical and ink fit. */
export function sequenceIdentifierColumnWidth(
  original: string,
  previous: string[],
  measure: (text: string) => number,
): number | undefined {
  if (original.length > 1024 || /<|[\r\n]/u.test(original)) return;
  const measured = new Map<string, number>();
  const widthOf = (text: string) => {
    const cached = measured.get(text);
    if (cached !== undefined) return cached;
    const width = measure(text);
    measured.set(text, width);
    return width;
  };
  let high = Math.max(...`[${original}]`.split(/\s+/u).map(widthOf));
  if (!Number.isFinite(high) || high <= 0) return;
  let rows = sequenceIdentifierRows(original, previous, high, widthOf, true);
  if (!rows) return;
  let low = 0;
  // A bounded search avoids enumerating every substring of long captions.
  // Retain only successful, measured rows rather than trusting the estimate.
  for (let attempt = 0; attempt < 12; attempt++) {
    const width = (low + high) / 2;
    const candidate = sequenceIdentifierRows(
      original,
      previous,
      width,
      widthOf,
      true,
    );
    if (candidate) {
      rows = candidate;
      high = width;
    } else low = width;
  }
  return Math.max(...rows.map(widthOf));
}
