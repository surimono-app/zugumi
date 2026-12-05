import { breakLabel, wrappingMetrics } from "./layout/measure";

const compact = (text: string) => text.replace(/[\s\u200b]/gu, "");
const withoutBreaks = (text: string) => text.replace(/<br\s*\/?\s*>/giu, "");

export interface SequenceCaptionExtent {
  left: number;
  right: number;
}

/** Use only already empty space around one condition frame. The SVG adapter
 * supplies bounds from actual participant lifelines, parent frames and ink. */
export function sequenceCaptionFramePlan(
  original: string,
  previous: string[],
  frame: SequenceCaptionExtent,
  available: SequenceCaptionExtent,
  measure: (text: string) => number,
): (SequenceCaptionExtent & { rows: string[] }) | undefined {
  if (
    original.length > 1024 ||
    previous.length < 2 ||
    previous.length > 96 ||
    /<(?!br\s*\/?\s*>)[^>]*>|&(?:#\w+|\w+);|#\d+;/iu.test(original) ||
    compact(previous.join("")) !== compact(`[${withoutBreaks(original)}]`) ||
    ![frame.left, frame.right, available.left, available.right].every(
      Number.isFinite,
    ) ||
    available.left > frame.left ||
    available.right < frame.right ||
    frame.right <= frame.left
  )
    return;
  const label = `[${original}]`;
  const wordSplits = wrappingMetrics(label, previous).wordSplits;
  const authored = label.split(/<br\s*\/?\s*>/iu);
  const keepAuthored =
    authored.length > 1 &&
    authored.length === previous.length &&
    previous.every((row, index) => compact(row) === compact(authored[index])) &&
    previous.some((row) => measure(row) > frame.right - frame.left - 8);
  const keepExisting =
    !wordSplits &&
    previous.some((row) => measure(row) > frame.right - frame.left - 8);
  if (!keepExisting && !keepAuthored && !wordSplits) return;
  const tokens = label.split(/<br\s*\/?\s*>|\s+/iu).filter(Boolean);
  const tokenWidth = Math.max(
    0,
    ...tokens.map(measure),
    ...(keepAuthored ? authored : keepExisting ? previous : []).map(measure),
  );
  // Half a CSS pixel absorbs fractional canvas/SVG width rounding, while the
  // final SVG proof still checks the real glyph boxes before changing a frame.
  const width = Math.max(frame.right - frame.left, tokenWidth + 8.5);
  if (
    !Number.isFinite(width) ||
    width <= frame.right - frame.left ||
    width > available.right - available.left
  )
    return;
  const rows = breakLabel(label, width - 8, measure);
  if (
    rows.length > previous.length ||
    wrappingMetrics(label, rows).wordSplits ||
    compact(rows.join("")) !== compact(withoutBreaks(label)) ||
    rows.some(
      (row) => !Number.isFinite(measure(row)) || measure(row) > width - 8,
    )
  )
    return;
  const left = Math.max(
    available.left,
    Math.min((frame.left + frame.right - width) / 2, available.right - width),
  );
  return { left, right: left + width, rows };
}
