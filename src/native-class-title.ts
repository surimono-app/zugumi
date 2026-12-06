/** Bind explicit class heading rows to their authored class identifier. The
 * renderer remains responsible for parsing; this only permits keeping an
 * exact heading intact while the surrounding class compartments are reflowed. */
export function authoredClassTitleRows(source: string) {
  if (source.length > 8192) return;
  const titles = new Map<string, string[]>();
  const displayed = new Set<string>();
  for (const line of source.split("\n")) {
    if (/^\s*%%/u.test(line)) continue;
    const alias =
      /^\s*class\s+([\p{L}_][\p{L}\p{N}_-]*)\s*\["([^"\r\n]+)"\]\s*(?:\{\s*)?$/u.exec(
        line,
      );
    if (!alias || alias[2].length > 512) continue;
    const rows = alias[2].split(/<br\s*\/?\s*>/giu);
    if (
      rows.length < 2 ||
      rows.length > 8 ||
      rows.some((row) => !row.trim() || /[<>&\\]/u.test(row))
    )
      continue;
    const title = rows.join("");
    if (titles.has(alias[1]) || displayed.has(title)) return;
    titles.set(alias[1], rows);
    displayed.add(title);
  }
  return titles;
}

/** Recognize the pinned native renderer's class identifier before SVG ID
 * normalization. A heading from another class cannot authorize this node. */
export function nativeClassIdentifier(node: SVGGElement) {
  return /(?:^|-)classId-([\p{L}_][\p{L}\p{N}_-]*)-\d+$/u.exec(node.id)?.[1];
}

/** Preserve every authored row and painted leaf without rewriting its text. */
export function matchesAuthoredClassTitle(
  text: SVGTextElement,
  expected?: string[],
) {
  if (!expected || text.textContent !== expected.join("")) return false;
  const rows = [...text.children];
  return (
    rows.length === expected.length &&
    rows.every(
      (row, index) =>
        row.localName === "tspan" &&
        row.classList.contains("row") &&
        row.textContent === expected[index] &&
        row.children.length > 0 &&
        [...row.children].every(
          (leaf) => leaf.localName === "tspan" && !leaf.children.length,
        ),
    )
  );
}
