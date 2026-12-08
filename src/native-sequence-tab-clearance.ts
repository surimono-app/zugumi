import { sequenceCaptionsAvoidSequenceInk } from "./native-sequence-caption-ink";
import { fitSequenceRetainedTextBoxes } from "./native-sequence-participants";
import { sequenceMessageSource } from "./native-sequence-self-clearance";
import {
  measureSequenceTabInsets,
  type SequenceTabInsets,
} from "./native-sequence-tabs";

/** A single source-matched keyword may gain padding only while every event
 * and visible frame member stays the same and no new event ink is covered. */
export function sequenceTabClearanceAdmitted(
  before: SequenceTabInsets | undefined,
  after: SequenceTabInsets | undefined,
  minimumInsetPx: number,
): boolean {
  return Boolean(
    before &&
      after &&
      before.count === 1 &&
      after.count === 1 &&
      before.signature === after.signature &&
      before.ink &&
      after.ink &&
      before.ink.signature === after.ink.signature &&
      [before.minimumInsetPx, after.minimumInsetPx, minimumInsetPx].every(
        Number.isFinite,
      ) &&
      minimumInsetPx > 0 &&
      before.minimumInsetPx < 0 &&
      after.minimumInsetPx >= minimumInsetPx - 0.02 &&
      !after.ink.contacts.some(
        (contact) => !before.ink?.contacts.includes(contact),
      ),
  );
}

/** Preserve all serialized content except the keyword coordinates and tab
 * outline. This also preserves root dimensions, fonts and authored line breaks. */
function unchangedTabSurroundings(svg: SVGSVGElement): string {
  const copy = svg.cloneNode(true) as SVGSVGElement;
  for (const polygon of copy.querySelectorAll("polygon.labelBox"))
    polygon.removeAttribute("points");
  for (const word of copy.querySelectorAll("text.labelText"))
    for (const element of [word, ...word.querySelectorAll("*")]) {
      element.removeAttribute("x");
      element.removeAttribute("y");
    }
  return copy.outerHTML;
}

/** Clear a native-size loop keyword that crosses its tab rule without rerendering
 * or shrinking the diagram. The caller restricts this to automatic native
 * layouts without explicit padding. Unknown geometry, new caption/event ink,
 * or a failed write restores the complete original SVG contents. */
export function clearSequenceKeywordTab(
  svg: SVGSVGElement,
  source: string,
  ordinarySizePx = 0,
): boolean {
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  try {
    if (source.length > 8192) return false;
    const parsed = sequenceMessageSource(source);
    if (parsed?.frames.length !== 1 || parsed.frames[0].kind !== "loop")
      return false;
    const before = measureSequenceTabInsets(svg, source);
    if (
      before?.count !== 1 ||
      before.minimumInsetPx >= 0 ||
      !before.ink ||
      sequenceCaptionsAvoidSequenceInk(svg) !== true
    )
      return false;
    const keyword = svg.querySelector("text.labelText");
    if (!keyword) return false;
    const fontSize = Number.parseFloat(getComputedStyle(keyword).fontSize);
    if (
      !Number.isFinite(fontSize) ||
      !Number.isFinite(ordinarySizePx) ||
      ordinarySizePx < 0 ||
      fontSize <= ordinarySizePx + 0.2
    )
      return false;
    const surrounding = unchangedTabSurroundings(svg);
    if (!fitSequenceRetainedTextBoxes(svg, source, "tabs"))
      throw Error("A keyword tab could not retain its measured text.");
    if (
      !sequenceTabClearanceAdmitted(
        before,
        measureSequenceTabInsets(svg, source),
        fontSize * 0.2,
      ) ||
      sequenceCaptionsAvoidSequenceInk(svg) !== true ||
      unchangedTabSurroundings(svg) !== surrounding
    )
      throw Error("A keyword tab changed its source-bound surroundings.");
    return true;
  } catch {
    svg.innerHTML = original;
    for (const attribute of [...svg.attributes])
      svg.removeAttributeNode(attribute);
    for (const attribute of attributes) svg.setAttributeNodeNS(attribute);
    return false;
  }
}
