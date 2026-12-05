/** Mermaid measures an authored empty line with U+200B. WebKit reports a zero
 * box for that glyph, which the upstream measurer treats as an error. Give
 * only those empty display rows a figure-space advance during native layout.
 * NBSP is unsuitable: WebKit serializes it as the non-XML entity &nbsp;. */
function blankMarker(source: string) {
  for (let length = 1; length <= 16; length++) {
    const marker = `${"\u2060".repeat(length)}\u2007\u2060`;
    if (!source.includes(marker)) return marker;
  }
}

export function sequenceBlankLineCandidate(
  source: string,
  originalSource = source,
) {
  const marker = blankMarker(originalSource);
  if (!marker) return source;
  return source
    .split("\n")
    .map((line) =>
      /^\s*%%/u.test(line)
        ? line
        : line.replace(/(<br\s*\/?\s*>)(?=<br\s*\/?\s*>)/giu, `$1${marker}`),
    )
    .join("\n");
}

/** Restore the same invisible row marker as ordinary Mermaid output before
 * text auditing. Row positions, author breaks and all other glyphs stay put. */
export function restoreSequenceBlankLineText(value: string, source: string) {
  const marker = blankMarker(source);
  return marker && value === marker ? "\u200b" : value;
}

export function restoreSequenceBlankLines(svg: SVGSVGElement, source: string) {
  const marker = blankMarker(source);
  if (!marker) return;
  for (const text of svg.querySelectorAll("text,tspan")) {
    if (!text.childElementCount && text.textContent === marker) {
      text.textContent = "\u200b";
      text.setAttribute("data-zg-sequence-blank", "normalized");
    }
  }
}
