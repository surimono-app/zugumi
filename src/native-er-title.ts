/** Recognize explicit plain ER heading rows without joining or rewriting them.
 * The renderer still parses the source; this map only authorizes keeping an
 * exact, measured heading intact while its attribute records are rearranged. */
export function authoredErTitleRows(source: string) {
  if (source.length > 8192) return;
  const titles = new Map<string, string[]>();
  for (const line of source.split("\n")) {
    if (/^\s*%%/u.test(line)) continue;
    const alias =
      /^\s*[\p{L}_][\p{L}\p{N}_-]*\s*\["([^"\r\n]+)"\]\s*\{\s*$/u.exec(line);
    if (!alias || alias[1].length > 512) continue;
    const rows = alias[1].split(/<br\s*\/?\s*>/giu);
    if (
      rows.length < 2 ||
      rows.length > 8 ||
      rows.some((row) => !row.trim() || /[<>&\\]/u.test(row))
    )
      continue;
    const title = rows.join("");
    // Two declarations with the same displayed title cannot identify one
    // table unambiguously. Do not authorize either of them.
    if (titles.has(title)) return;
    titles.set(title, rows);
  }
  return titles;
}

/** Keep every original row, its position and its leaf styling. */
export function matchesAuthoredErTitle(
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
