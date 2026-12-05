import { breakLabel, explicitLines, wrappingMetrics } from "./layout/measure";
import type { SequenceCaptionExtent } from "./native-sequence-caption-frame";
import {
  sequenceCaptionWordSplits,
  sequenceIdentifierRows,
} from "./native-sequence-identifier";

const compact = (value: string) => value.replace(/[\s\u200b]/gu, "");

/** A clearance repair may wrap Japanese at legal boundaries or a previously
 * single-line condition at whole words. Authored rows stay with the existing
 * exact-line path. The DOM adapter still proves the extra row's actual height. */
function clearanceRows(
  original: string,
  previous: string[],
  width: number,
  measure: (text: string) => number,
) {
  if (explicitLines(original).length !== 1 || width <= 0) return;
  const label = `[${original}]`;
  const rows = breakLabel(label, width, measure, true);
  if (
    rows.length > Math.min(64, previous.length + 1) ||
    compact(rows.join("")) !== compact(label) ||
    sequenceCaptionWordSplits(label, rows) !== 0 ||
    rows.some((row) => !Number.isFinite(measure(row)) || measure(row) > width)
  )
    return;
  return rows;
}

/** A measured horizontal lane can avoid an activation without moving time or
 * participants. The frame only grows to enclose its old bounds and this lane;
 * the SVG adapter still proves text bounds and every non-lifeline obstacle. */
export function sequenceCaptionLanePlan(
  original: string,
  previous: string[],
  frame: SequenceCaptionExtent,
  available: SequenceCaptionExtent,
  obstacles: SequenceCaptionExtent[],
  measure: (text: string) => number,
  activationContact = false,
):
  | (SequenceCaptionExtent & {
      center: number;
      rows: string[];
      identifier?: boolean;
    })
  | undefined {
  if (
    original.length > 1024 ||
    previous.length < (activationContact ? 1 : 2) ||
    previous.length > 96 ||
    !obstacles.length ||
    obstacles.length > 64 ||
    /<(?!br\s*\/?\s*>)[^>]*>|&(?:#\w+|\w+);|#\d+;|\u200b/iu.test(original) ||
    compact(previous.join("")) !==
      compact(`[${original.replace(/<br\s*\/?\s*>/giu, "")}]`) ||
    ![frame.left, frame.right, available.left, available.right].every(
      Number.isFinite,
    ) ||
    available.left > frame.left ||
    available.right < frame.right ||
    frame.left >= frame.right ||
    obstacles.some(
      (item) =>
        !Number.isFinite(item.left) ||
        !Number.isFinite(item.right) ||
        item.left >= item.right,
    )
  )
    return;
  const label = `[${original}]`;
  const explicit = explicitLines(label);
  const width =
    Math.max(
      ...label
        .split(/<br\s*\/?\s*>|\s+/iu)
        .filter(Boolean)
        .map(measure),
      ...(explicit.length > 1 ? explicit.map(measure) : []),
    ) + 8.5;
  if (!Number.isFinite(width) || width <= 8.5) return;
  const rows = breakLabel(label, width - 8, measure);
  const intactRows = !(
    rows.length > previous.length + (activationContact ? 1 : 0) ||
    compact(rows.join("")) !== compact(explicit.join("")) ||
    wrappingMetrics(label, rows).wordSplits ||
    rows.some(
      (row) => !Number.isFinite(measure(row)) || measure(row) > width - 8,
    )
  );
  if (!intactRows && !activationContact) return;
  const gaps: SequenceCaptionExtent[] = [];
  let edge = available.left;
  for (const obstacle of [...obstacles].sort((a, b) => a.left - b.left)) {
    if (obstacle.right <= edge || obstacle.left >= available.right) continue;
    if (obstacle.left > edge)
      gaps.push({
        left: edge,
        right: Math.min(obstacle.left, available.right),
      });
    edge = Math.max(edge, obstacle.right);
  }
  if (edge < available.right) gaps.push({ left: edge, right: available.right });
  const center = (frame.left + frame.right) / 2;
  const candidates = gaps
    .filter((gap) => intactRows && gap.right - gap.left >= width)
    .map((gap) => {
      const left = Math.max(
        gap.left,
        Math.min(center - width / 2, gap.right - width),
      );
      return {
        left: Math.min(frame.left, left),
        right: Math.max(frame.right, left + width),
        center: left + width / 2,
        rows,
      };
    });
  const intact = candidates.sort(
    (a, b) =>
      a.right - a.left - (b.right - b.left) ||
      Math.abs(a.center - center) - Math.abs(b.center - center),
  )[0];
  if (intact)
    return {
      ...intact,
      ...(activationContact && { identifier: true }),
    };
  const natural = gaps.flatMap((gap) => {
    const rows =
      sequenceIdentifierRows(
        original,
        previous,
        gap.right - gap.left - 8.5,
        measure,
        activationContact,
      ) ??
      (activationContact
        ? clearanceRows(original, previous, gap.right - gap.left - 8.5, measure)
        : undefined);
    if (!rows) return [];
    const width = Math.max(...rows.map(measure)) + 8.5;
    const left = Math.max(
      gap.left,
      Math.min(center - width / 2, gap.right - width),
    );
    return [
      {
        left: Math.min(frame.left, left),
        right: Math.max(frame.right, left + width),
        center: left + width / 2,
        rows,
        identifier: true,
      },
    ];
  });
  return natural.sort(
    (a, b) =>
      a.rows.length - b.rows.length ||
      a.right - a.left - (b.right - b.left) ||
      Math.abs(a.center - center) - Math.abs(b.center - center),
  )[0];
}
