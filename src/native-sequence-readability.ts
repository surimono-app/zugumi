import { explicitLines } from "./layout/measure";

const compact = (value: string) => value.replace(/\s/gu, "");

function emptyOffsets(rows: string[]) {
  const offsets: number[] = [];
  let offset = 0;
  for (const row of rows) {
    if (!row.trim()) offsets.push(offset);
    offset += compact(row).length;
  }
  return offsets;
}

export function sequenceCaptionBlankSignature(original: string) {
  try {
    return JSON.stringify(emptyOffsets(explicitLines(original)));
  } catch {
    return;
  }
}

/** A generated invisible row may stand for an authored blank only at exactly
 * the same text offset and multiplicity. Literal author U+200B stays literal. */
export function sequenceCaptionAuditRows(
  original: string,
  rows: string[],
  generated: boolean[],
) {
  if (
    original.length > 2048 ||
    rows.length > 64 ||
    generated.length !== rows.length
  )
    return;
  let authored: string[];
  try {
    authored = explicitLines(original);
  } catch {
    return;
  }
  if (
    authored.length > 64 ||
    !compact(authored.join("")) ||
    generated.some((marked, index) => marked && rows[index] !== "\u200b") ||
    authored.some((row) => row.includes("\u200b"))
  )
    return;
  const normalized = rows.map((row, index) => (generated[index] ? "" : row));
  if (
    compact(normalized.join("")) !== compact(authored.join("")) ||
    JSON.stringify(emptyOffsets(normalized)) !==
      JSON.stringify(emptyOffsets(authored))
  )
    return;
  return normalized;
}
