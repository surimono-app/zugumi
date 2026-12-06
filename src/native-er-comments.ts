import { prepareStyledNativeText } from "./engines/class-reflow";

export interface ErCommentRecord {
  type: string;
  name: string;
  keys: string;
  comment: string;
}

/** The original source is the authority for whether comment breaks
 * were authored. Unknown declarations and markup cannot authorize joining. */
function readPlainErCommentRecords(source: string, maximum: number) {
  if (source.length > 8192) return;
  const records = new Map<string, ErCommentRecord[]>();
  let current: ErCommentRecord[] | undefined;
  for (const line of source.split("\n")) {
    if (!line.trim() || /^\s*%%/u.test(line)) continue;
    if (current) {
      if (/^\s*\}\s*$/u.test(line)) {
        if (!current.length) return;
        current = undefined;
        continue;
      }
      const field =
        /^\s*(\S+)\s+(\S+)(?:\s+((?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))*))?(?:\s+"([^"\r\n]*)")?\s*$/u.exec(
          line,
        );
      if (!field || current.length >= 12 || /[<>&\\]/u.test(field[4] ?? ""))
        return;
      current.push({
        type: field[1],
        name: field[2],
        keys: (field[3] ?? "").replace(/\s+/gu, ""),
        comment: field[4] ?? "",
      });
      continue;
    }
    const opening = /^\s*([\p{L}_][\p{L}\p{N}_-]*)\s*\{\s*$/u.exec(line);
    if (opening) {
      if (records.has(opening[1]) || records.size >= maximum) return;
      current = [];
      records.set(opening[1], current);
    } else if (/\{\s*$|^\s*\}\s*$/u.test(line)) return;
  }
  return !current && records.size ? records : undefined;
}

export function plainErCommentRecords(source: string) {
  const records = readPlainErCommentRecords(source, 2);
  return records?.size === 2 ? records : undefined;
}

/** Source-bound plain cells for spacing within existing ER table widths.
 * Explicit comment rows, aliases and unsupported table declarations stay native. */
export function plainErCellRecords(source: string) {
  return readPlainErCommentRecords(source, 12);
}

/** Prepare a display-only comment that exactly matches its original source.
 * Keep the existing DOM untouched during inspection. Leaf attributes survive
 * the later reflow, and the author's explicit multi-line text never enters. */
export function preparePlainErComment(
  text: SVGTextElement,
  original: string,
): ReturnType<typeof prepareStyledNativeText> {
  if (!original || original.length > 512 || text.textContent !== original)
    return;
  const rows = [...text.children];
  if (
    rows.length < 2 ||
    rows.length > 8 ||
    rows.some(
      (row) =>
        row.localName !== "tspan" ||
        !row.classList.contains("row") ||
        !row.children.length ||
        [...row.children].some(
          (leaf) => leaf.localName !== "tspan" || leaf.children.length,
        ),
    )
  )
    return;
  const attributes = (row: Element) =>
    JSON.stringify(
      [...row.attributes]
        .filter((attribute) => !["x", "y", "dy"].includes(attribute.name))
        .map((attribute) => [attribute.name, attribute.value])
        .sort((a, b) => a[0].localeCompare(b[0])),
    );
  if (rows.some((row) => attributes(row) !== attributes(rows[0]))) return;
  const merged = rows[0].cloneNode(false) as SVGTSpanElement;
  for (const row of rows)
    for (const leaf of row.children) merged.append(leaf.cloneNode(true));
  try {
    text.replaceChildren(merged);
    return prepareStyledNativeText(text);
  } finally {
    text.replaceChildren(...rows);
  }
}
