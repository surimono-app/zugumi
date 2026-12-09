import { nativePlacement } from "./native-paper";
import { sequenceCaptionsAvoidSequenceInk } from "./native-sequence-caption-ink";
import { prepareSequenceHeaderClearance } from "./native-sequence-header-clearance";
import {
  measureSequenceMessageInk,
  type SequenceMessageBox,
} from "./native-sequence-message-clearance";
import { fitSequenceRetainedTextBoxes } from "./native-sequence-participants";
import { sequenceMessageSource } from "./native-sequence-self-clearance";
import {
  measureSequenceTabInsets,
  type SequenceTabInsets,
} from "./native-sequence-tabs";
import type { PaperInput } from "./paper";

/** Source-matched keywords may gain padding only while every event
 * and visible frame member stays the same and no new event ink is covered. */
export function sequenceTabClearanceAdmitted(
  before: SequenceTabInsets | undefined,
  after: SequenceTabInsets | undefined,
  minimumInsetPx: number,
): boolean {
  return Boolean(
    before &&
      after &&
      Number.isInteger(before.count) &&
      before.count >= 1 &&
      before.count <= 32 &&
      before.count === after.count &&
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

/** Keep a growing tab clear of another keyword, tab or frame divider. Event
 * ink and condition captions have separate audits; these contacts protect the
 * additional boundaries introduced by nested and sibling control frames.
 * Existing shared border contacts remain legal, but no new pair may appear. */
export function sequenceTabFrameContacts(
  svg: SVGSVGElement,
  source: string,
): string[] | undefined {
  if (source.length > 8192) return;
  const parsed = sequenceMessageSource(source);
  if (!parsed?.frames.length || parsed.frames.length > 32) return;
  const measured = measureSequenceMessageInk(svg);
  if (!measured) return;
  const frames = [
    ...svg.querySelectorAll<SVGGElement>('g[data-et="control-structure"]'),
  ];
  if (frames.length !== parsed.frames.length) return;
  const same = (a: number, b: number) => Math.abs(a - b) <= 0.04;
  const raw = (element: SVGGraphicsElement): SequenceMessageBox | undefined => {
    const matrix = measured.matrix(element),
      box = element.getBBox();
    if (
      !matrix ||
      ![box.x, box.y, box.width, box.height].every(Number.isFinite)
    )
      return;
    return {
      left: box.x * matrix.a + matrix.e,
      right: (box.x + box.width) * matrix.a + matrix.e,
      top: box.y * matrix.d + matrix.f,
      bottom: (box.y + box.height) * matrix.d + matrix.f,
    };
  };
  const regions = new Map<
    string,
    { bounds: SequenceMessageBox; divisions: number[] }
  >();
  const shapes: {
    id: string;
    kind: "tab" | "keyword" | "border";
    index: number;
    element: SVGGraphicsElement;
  }[] = [];
  const ids = new Set<string>();
  for (const frame of frames) {
    const id = frame.getAttribute("data-id"),
      expected = parsed.frames.find((item) => item.id === id);
    if (!id || !expected || ids.has(id)) return;
    ids.add(id);
    for (const [kind, selector] of [
      ["tab", "polygon.labelBox"],
      ["keyword", "text.labelText"],
      ["border", "line.loopLine"],
    ] as const) {
      const owned = [
        ...frame.querySelectorAll<SVGGraphicsElement>(selector),
      ].filter(
        (element) =>
          element.closest('g[data-et="control-structure"]') === frame,
      );
      if (
        (kind === "border" && owned.length < 4) ||
        (kind !== "border" && owned.length !== 1)
      )
        return;
      for (const [index, element] of owned.entries()) {
        if (!measured.ink.has(element)) return;
        shapes.push({ id, kind, index, element });
      }
      if (kind !== "border") continue;
      const lines = owned.map(raw);
      if (lines.some((line) => !line)) return;
      const known = lines as SequenceMessageBox[],
        horizontal = known
          .filter(
            (line) => same(line.top, line.bottom) && line.right > line.left,
          )
          .sort((a, b) => a.top - b.top),
        vertical = known.filter(
          (line) => same(line.left, line.right) && line.bottom > line.top,
        );
      if (
        horizontal.length !== expected.conditions.length + 1 ||
        vertical.length !== 2 ||
        known.length !== horizontal.length + vertical.length
      )
        return;
      const bounds = {
        left: Math.min(...known.map((line) => line.left)),
        right: Math.max(...known.map((line) => line.right)),
        top: horizontal[0].top,
        bottom: horizontal.at(-1)?.top ?? NaN,
      };
      if (
        horizontal.some(
          (line, index) =>
            !same(line.left, bounds.left) ||
            !same(line.right, bounds.right) ||
            (index > 0 && line.top <= horizontal[index - 1].top),
        ) ||
        vertical.some(
          (line) =>
            !same(line.top, bounds.top) || !same(line.bottom, bounds.bottom),
        ) ||
        !vertical.some((line) => same(line.left, bounds.left)) ||
        !vertical.some((line) => same(line.left, bounds.right))
      )
        return;
      regions.set(id, {
        bounds,
        divisions: horizontal.map((line) => line.top),
      });
      const tab = shapes.find(
        (shape) => shape.id === id && shape.kind === "tab",
      );
      const tabBox = tab && raw(tab.element);
      if (
        !tabBox ||
        !same(tabBox.left, bounds.left) ||
        !same(tabBox.top, bounds.top)
      )
        return;
    }
  }
  // Closing event IDs and source opening order distinguish nesting from
  // adjacent frames even when their keywords and condition text are equal.
  for (const [index, expected] of parsed.frames.entries()) {
    const outer = regions.get(expected.id);
    if (!outer) return;
    for (const later of parsed.frames.slice(index + 1)) {
      const inner = regions.get(later.id);
      if (!inner) return;
      const nested = Number(later.id.slice(1)) < Number(expected.id.slice(1));
      if (
        nested
          ? !(
              inner.bounds.top > outer.bounds.top &&
              inner.bounds.bottom < outer.bounds.bottom &&
              inner.bounds.left >= outer.bounds.left &&
              inner.bounds.right <= outer.bounds.right
            )
          : inner.bounds.top < outer.bounds.bottom - 0.04
      )
        return;
    }
  }
  const events = [
    ...svg.querySelectorAll<SVGGraphicsElement>('[data-et="message"]'),
  ];
  if (events.length !== parsed.messages.length) return;
  for (const [index, event] of events.entries()) {
    const expected = parsed.messages[index],
      box = raw(event);
    if (
      !box ||
      event.getAttribute("data-id") !== expected.id ||
      event.getAttribute("data-from") !== expected.from ||
      event.getAttribute("data-to") !== expected.to
    )
      return;
    for (const [id, region] of regions) {
      const membership = expected.frames.find((item) => item.id === id);
      if (membership) {
        const top = region.divisions[membership.branch],
          bottom = region.divisions[membership.branch + 1];
        if (
          top === undefined ||
          bottom === undefined ||
          box.top < top ||
          box.bottom > bottom ||
          box.left < region.bounds.left - 0.04 ||
          box.right > region.bounds.right + 0.04
        )
          return;
      } else if (
        box.top < region.bounds.bottom - 0.04 &&
        box.bottom > region.bounds.top + 0.04 &&
        box.left < region.bounds.right - 0.04 &&
        box.right > region.bounds.left + 0.04
      )
        return;
    }
  }
  const contacts: string[] = [];
  for (const [index, a] of shapes.entries()) {
    for (const b of shapes.slice(index + 1)) {
      if (
        (a.kind === "border" && b.kind === "border") ||
        (a.id === b.id && a.kind !== "border" && b.kind !== "border")
      )
        continue;
      const first = measured.ink.get(a.element),
        second = measured.ink.get(b.element);
      if (!first || !second) return;
      if (
        first.left < second.right - 0.01 &&
        first.right > second.left + 0.01 &&
        first.top < second.bottom - 0.01 &&
        first.bottom > second.top + 0.01
      )
        contacts.push(
          JSON.stringify([
            [a.id, a.kind, a.index],
            [b.id, b.kind, b.index],
          ]),
        );
    }
  }
  return contacts.sort();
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

function readableTabPlacement(
  svg: SVGSVGElement,
  paper: PaperInput,
  minimumTextPt: number,
): boolean {
  const view = svg.viewBox.baseVal;
  if (
    ![
      view.width,
      view.height,
      paper.widthPt,
      paper.heightPt,
      minimumTextPt,
    ].every((value) => Number.isFinite(value) && value > 0)
  )
    return false;
  const measured = measureSequenceMessageInk(svg);
  if (!measured) return false;
  const sizes = [...svg.querySelectorAll<SVGGraphicsElement>("text,tspan")]
    .filter(
      (element) =>
        !element.closest("defs") &&
        [...element.childNodes].some(
          (node) =>
            node.nodeType === Node.TEXT_NODE && node.textContent?.trim(),
        ),
    )
    .map((element) => {
      const matrix = measured.matrix(element);
      return matrix
        ? Number.parseFloat(getComputedStyle(element).fontSize) * matrix.a
        : NaN;
    });
  if (
    !sizes.length ||
    sizes.some((size) => !Number.isFinite(size) || size <= 0)
  )
    return false;
  const placement = nativePlacement(
    [view.x, view.y, view.width, view.height],
    Math.min(...sizes) * 0.75,
    paper,
  );
  return (
    placement.smallestTextPt !== undefined &&
    placement.smallestTextPt >= minimumTextPt - 0.00001
  );
}

/** The aligned-heading trial has already retained readable ordinary-size text
 * and cleared self-message contacts. Its remaining keyword overhang can use
 * the same tab-only transaction without selecting another native layout.
 * Keep this exception within the successful scale-0.75 heading result and its
 * existing readable paper placement. A small preceding uniform fit is retained;
 * the tab transaction cannot change that viewport or any physical text size. */
export function clearSequenceWrappedHeadingTab(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
  minimumTextPt = 8,
): boolean {
  try {
    if (
      svg.getAttribute("data-zg-sequence-same-row-headings") !== "wrapped" ||
      paper.plannedScale !== 0.75 ||
      !readableTabPlacement(svg, paper, minimumTextPt)
    )
      return false;
    return clearSequenceKeywordTab(svg, source, 0, paper);
  } catch {
    return false;
  }
}

/** A single-loop self-call drawing can retain its current participant rows
 * while repairing an ordinary-size keyword. This narrow alternative needs
 * neither new wrapping nor uniform fitting: its complete native viewport must
 * already fit at the requested reduced scale and preserve the type floor.
 * The caller restricts it to a wrapped candidate; earlier native profiles must
 * retain their established separate padding trial and participant rows. */
export function clearSequenceUnscaledKeywordTab(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
  minimumTextPt = 8,
): boolean {
  try {
    if (
      svg.hasAttribute("data-zg-sequence-same-row-headings") ||
      paper.plannedScale !== 0.75 ||
      source.length > 8192
    )
      return false;
    const parsed = sequenceMessageSource(source);
    if (
      parsed?.frames.length !== 1 ||
      parsed.frames[0].kind !== "loop" ||
      !parsed.messages.some((message) => message.from === message.to)
    )
      return false;
    const view = svg.viewBox.baseVal;
    const scale = 0.75 * paper.plannedScale;
    if (
      view.width * scale > paper.widthPt + 0.01 ||
      view.height * scale > paper.heightPt + 0.01 ||
      !readableTabPlacement(svg, paper, minimumTextPt)
    )
      return false;
    return clearSequenceKeywordTab(svg, source, 0, paper);
  } catch {
    return false;
  }
}

/** Clear native-size keywords that cross their tab rules without rerendering
 * or shrinking the diagram. The caller restricts this to automatic native
 * layouts without explicit padding. Unknown geometry, new caption/event ink,
 * or a failed write restores the complete original SVG contents. */
export function clearSequenceKeywordTab(
  svg: SVGSVGElement,
  source: string,
  ordinarySizePx = 0,
  paper?: PaperInput,
): boolean {
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  try {
    if (source.length > 8192) return false;
    const parsed = sequenceMessageSource(source);
    if (!parsed?.frames.length || parsed.frames.length > 32) return false;
    if (
      paper &&
      (parsed.frames.length > 1 || parsed.frames[0].kind !== "loop")
    ) {
      const view = svg.viewBox.baseVal;
      const scale = 0.75 * paper.plannedScale;
      // A wider scope must not change which smaller-type or wrapped candidate
      // wins later. Native drawings that still need paper scaling keep their
      // established tab-padding trial and participant rows.
      if (
        ![view.width, view.height, paper.widthPt, paper.heightPt, scale].every(
          (value) => Number.isFinite(value) && value > 0,
        ) ||
        view.width * scale > paper.widthPt + 0.01 ||
        view.height * scale > paper.heightPt + 0.01
      )
        return false;
    }
    const before = measureSequenceTabInsets(svg, source);
    const headers = prepareSequenceHeaderClearance(svg, source);
    if (
      before?.count !== parsed.frames.length ||
      before.minimumInsetPx >= 0 ||
      !before.ink ||
      (sequenceCaptionsAvoidSequenceInk(svg) !== true &&
        headers?.hasOnlyOwnedKeywordContacts() !== true)
    )
      return false;
    const keywords = [...svg.querySelectorAll("text.labelText")];
    if (keywords.length !== before.count) return false;
    const sizes = keywords.map((keyword) =>
      Number.parseFloat(getComputedStyle(keyword).fontSize),
    );
    if (
      !Number.isFinite(ordinarySizePx) ||
      ordinarySizePx < 0 ||
      sizes.some(
        (size) => !Number.isFinite(size) || size <= ordinarySizePx + 0.2,
      )
    )
      return false;
    const frameContacts = sequenceTabFrameContacts(svg, source);
    if (!frameContacts) return false;
    const surrounding = unchangedTabSurroundings(svg);
    if (!fitSequenceRetainedTextBoxes(svg, source, "tabs"))
      throw Error("A keyword tab could not retain its measured text.");
    // A tab write may not alter the condition or its paint before the optional
    // joint placement starts. Late source/appearance faults abort, not retry.
    if (unchangedTabSurroundings(svg) !== surrounding)
      throw Error("A keyword tab changed its preceding condition scene.");
    const movedHeaders = sequenceCaptionsAvoidSequenceInk(svg) !== true;
    if (movedHeaders && !headers?.apply())
      throw Error("A keyword and its condition have no clear header interval.");
    const afterContacts = sequenceTabFrameContacts(svg, source);
    if (
      !sequenceTabClearanceAdmitted(
        before,
        measureSequenceTabInsets(svg, source),
        Math.max(...sizes) * 0.2,
      ) ||
      !afterContacts ||
      afterContacts.some((contact) => !frameContacts.includes(contact)) ||
      sequenceCaptionsAvoidSequenceInk(svg) !== true ||
      (movedHeaders
        ? headers?.matches() !== true
        : unchangedTabSurroundings(svg) !== surrounding)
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
