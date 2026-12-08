import { explicitLines } from "./layout/measure";
import { auditSequenceMessageInk } from "./native-sequence-caption-messages";
import { sequenceFrameInkNotWorse } from "./native-sequence-frame-ink";
import { sequenceHeightSelfCurve } from "./native-sequence-height";
import { sequenceIdentifierColumnWidth } from "./native-sequence-identifier";
import {
  clearSequenceMessageInk,
  measureSequenceMessageInk,
  planSequenceMessageShift,
  type SequenceMessageBox,
} from "./native-sequence-message-clearance";
import {
  clearSequenceSelfMessageInk,
  sequenceMessageSource,
  sequenceSelfMarkerMatches,
} from "./native-sequence-self-clearance";
import {
  sequenceSelfCurveForLabel,
  sequenceSelfFrameBounds,
  sequenceSelfMarkerGap,
  sequenceSelfTimeShift,
} from "./native-sequence-self-label";
import { measureSequenceTabInsets } from "./native-sequence-tabs";

const japanese = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u;
const words = new Intl.Segmenter("ja", { granularity: "word" });
const letters = new Intl.Segmenter("ja", { granularity: "grapheme" });

/** Japanese paragraphs may use their natural word boundaries. Reserve room
 * for roughly two readable rows, while Latin words and authored lines remain
 * indivisible. The subsequent caption placement proves actual line fit. */
export function sequenceCaptionColumnWidth(
  original: string,
  measure: (text: string) => number,
) {
  const label = `[${original}]`;
  const explicit = explicitLines(label);
  if (explicit.length > 1) return Math.max(...explicit.map(measure));
  if (!japanese.test(original))
    return Math.max(...label.split(/\s+/u).map(measure));
  return Math.max(
    ...[...words.segment(label)].map((part) => measure(part.segment)),
    measure(label) / 2 +
      Math.max(
        ...[...letters.segment(label)].map((part) => measure(part.segment)),
      ),
  );
}

/** Reallocate measured gaps without changing participant order. Extra space is
 * taken only from gaps above their proven minima; unavoidable growth is bounded
 * by the caller's paper budget. */
export function sequenceCaptionColumnPlan(
  centers: number[],
  minimum: number[],
  required: number[],
  maximumSpan: number,
): number[] | undefined {
  if (
    centers.length < 2 ||
    centers.length > 12 ||
    minimum.length !== centers.length - 1 ||
    required.length !== minimum.length ||
    ![...centers, ...minimum, ...required, maximumSpan].every(
      Number.isFinite,
    ) ||
    minimum.some((v) => v <= 0) ||
    required.some((v) => v < 0)
  )
    return;
  const old = centers.slice(1).map((x, i) => x - centers[i]);
  if (old.some((v) => v <= 0) || !old.some((v, i) => required[i] > v + 0.1))
    return;
  const needed = minimum.map((v, i) => Math.max(v, required[i]));
  const total = needed.reduce((a, b) => a + b, 0);
  if (total > maximumSpan + 0.001) return;
  const width = Math.max(
    total,
    Math.min(maximumSpan, centers[centers.length - 1] - centers[0]),
  );
  const spare = old.map((v, i) => Math.max(0, v - needed[i]));
  const sum = spare.reduce((a, b) => a + b, 0);
  const gaps = needed.map(
    (v, i) => v + (sum ? ((width - total) * spare[i]) / sum : 0),
  );
  const result = [centers[0]];
  for (const gap of gaps) result.push(result[result.length - 1] + gap);
  return result;
}

const compact = (s: string) => s.replace(/[\s\u200b]/gu, "");
const number = (e: Element, a: string) =>
  e.hasAttribute(a) ? Number(e.getAttribute(a)) : NaN;
const identity = (e: Element) =>
  !e.hasAttribute("transform") && getComputedStyle(e).transform === "none";

/** Only the renderer's compacted event rows may retain their time-only
 * translation. Participant, ancestor and CSS-only transforms remain unsupported. */
function selfTimeShift(e: Element): number | undefined {
  if (identity(e)) return 0;
  if (
    !e.matches(
      'text.messageText,line.messageLine0,line.messageLine1,path[data-et="message"],line.loopLine',
    ) ||
    !e.closest('svg[data-zg-sequence-height="empty-bands"]')
  )
    return;
  const shift = sequenceSelfTimeShift(e.getAttribute("transform") ?? "");
  if (shift === undefined) return;
  const matches = (matrix: DOMMatrix) =>
    [matrix.a, matrix.b, matrix.c, matrix.d, matrix.e, matrix.f].every(
      Number.isFinite,
    ) &&
    Math.abs(matrix.a - 1) < 0.000001 &&
    Math.abs(matrix.d - 1) < 0.000001 &&
    Math.abs(matrix.b) < 0.000001 &&
    Math.abs(matrix.c) < 0.000001 &&
    Math.abs(matrix.e) < 0.0001 &&
    Math.abs(matrix.f - shift) < 0.0001;
  const computed = getComputedStyle(e).transform;
  if (computed !== "none") {
    const matrix = new DOMMatrix(computed);
    if (!matrix.is2D || !matches(matrix)) return;
  }
  // WebKit reports "none" for an SVG transform attribute. The relative CTM
  // verifies the actual local movement in both engines, including CSS overrides.
  if (
    !(e instanceof SVGGraphicsElement) ||
    !(e.parentElement instanceof SVGGraphicsElement)
  )
    return;
  const actual = e.getCTM(),
    parent = e.parentElement.getCTM();
  if (!actual || !parent || !matches(parent.inverse().multiply(actual))) return;
  return shift;
}

/** Known Mermaid actor/arrow/frame geometry only. Glyphs, actor boxes, activation
 * widths and all time coordinates remain unchanged. Unknown constructs leave
 * the complete SVG untouched, rather than guessing their horizontal meaning. */
export function redistributeSequenceCaptionColumns(
  svg: SVGSVGElement,
  source: string,
  paperWidthPx: number,
  allowPaperShrink = false,
): boolean {
  if (
    source.length > 8192 ||
    !Number.isFinite(paperWidthPx) ||
    paperWidthPx <= 0
  )
    return false;
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map((a) => a.cloneNode() as Attr);
  try {
    if (
      redistributeSequenceColumns(
        svg,
        source,
        paperWidthPx,
        allowPaperShrink,
        "caption",
      )
    )
      return true;
    return retrySequenceCaptionColumns(svg, source, paperWidthPx);
  } catch {
    svg.innerHTML = original;
    for (const attribute of [...svg.attributes])
      svg.removeAttributeNode(attribute);
    for (const attribute of attributes) svg.setAttributeNodeNS(attribute);
    return false;
  }
}

/** Translate a verified self curve rigidly. Its control points, terminal
 * tangent and all time coordinates keep their original relative positions. */
export function translateSequenceColumnSelfCurve(
  path: string,
  dx: number,
): string | undefined {
  if (!Number.isFinite(dx) || !sequenceHeightSelfCurve(path)) return;
  if (dx === 0) return path;
  const values = path
    .match(/[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?/giu)
    ?.map(Number);
  if (values?.length !== 8) return;
  const moved = values.map((value, index) => value + (index % 2 ? 0 : dx));
  if (!moved.every(Number.isFinite)) return;
  return `M ${moved[0]},${moved[1]} C ${moved[2]},${moved[3]} ${moved[4]},${moved[5]} ${moved[6]},${moved[7]}`;
}

const intersects = (a: SequenceMessageBox, b: SequenceMessageBox) =>
  a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;

function messageParticipantContacts(
  ink: Map<SVGGraphicsElement, SequenceMessageBox>,
) {
  const entries = [...ink];
  const pairs = new Set<string>();
  for (const [index, [element, label]] of entries.entries()) {
    if (!element.matches("text.messageText")) continue;
    for (const [otherIndex, [other, bounds]] of entries.entries())
      if (
        other.matches('line.actor-line,rect[class^="activation"]') &&
        intersects(label, bounds)
      )
        pairs.add(`${index}:${otherIndex}`);
  }
  return pairs;
}

function sequenceColumnTextContacts(
  elements: SVGGraphicsElement[],
  ink: Map<SVGGraphicsElement, SequenceMessageBox>,
  markers: SequenceMessageBox[],
) {
  const pairs = new Set<string>();
  for (const [index, element] of elements.entries()) {
    if (element.localName !== "text") continue;
    const label = ink.get(element);
    if (!label) throw Error("caption column text was not measured");
    for (const [otherIndex, other] of elements.entries()) {
      if (index === otherIndex) continue;
      const bounds = ink.get(other);
      if (!bounds) throw Error("caption column ink was not measured");
      if (intersects(label, bounds)) pairs.add(`${index}:${otherIndex}`);
    }
    for (const [markerIndex, marker] of markers.entries())
      if (intersects(label, marker)) pairs.add(`${index}:marker${markerIndex}`);
  }
  return pairs;
}

/** A distant reply can block otherwise useful caption donation. Retry inside
 * the existing outer width, moving only source-bound message labels along
 * their arrows. Every glyph/ink pair is checked before accepting the combined
 * change; the caller restores the entire SVG on any failed postcondition. */
function retrySequenceCaptionColumns(
  svg: SVGSVGElement,
  source: string,
  paperWidthPx: number,
) {
  const parsed = sequenceMessageSource(source);
  if (
    !parsed?.frames.length ||
    /<br\b/iu.test(source) ||
    parsed.messages.some((message) => message.from === message.to) ||
    !parsed.messages.some(
      (message) =>
        Math.abs(
          parsed.participants.indexOf(message.from) -
            parsed.participants.indexOf(message.to),
        ) > 1,
    ) ||
    !identity(svg)
  )
    return false;
  const before = measureSequenceMessageInk(svg);
  if (!before) return false;
  const elements = [...before.ink.keys()];
  const previousPairs = sequenceColumnTextContacts(
    elements,
    before.ink,
    before.markerInk,
  );
  const captionPairs = (pairs: Set<string>) =>
    [...pairs].filter((pair) =>
      elements[Number(pair.split(":", 1)[0])].matches(
        "text.loopText,text.sectionTitle",
      ),
    ).length;
  const previousCaptionPairs = captionPairs(previousPairs);
  if (!previousCaptionPairs) return false;
  const viewport = svg.viewBox.baseVal;
  const originalView = [
    viewport.x,
    viewport.y,
    viewport.width,
    viewport.height,
  ];
  if (
    !redistributeSequenceColumns(
      svg,
      source,
      paperWidthPx,
      false,
      "caption",
      true,
    )
  )
    return false;
  if (!clearSequenceMessageInk(svg, source))
    throw Error("caption donation could not clear its distant message");
  const after = measureSequenceMessageInk(svg);
  if (
    !after ||
    after.ink.size !== before.ink.size ||
    after.markerInk.length !== before.markerInk.length ||
    [...after.ink.keys()].some((element, index) => element !== elements[index])
  )
    throw Error("caption donation changed the measurable drawing");
  const nextPairs = sequenceColumnTextContacts(
    elements,
    after.ink,
    after.markerInk,
  );
  if (
    [...nextPairs].some((pair) => !previousPairs.has(pair)) ||
    captionPairs(nextPairs) >= previousCaptionPairs
  )
    throw Error("caption donation did not safely reduce caption contacts");
  for (const [element, appearance] of before.styles)
    if (after.appearance(element) !== appearance)
      throw Error("caption donation changed appearance");
  for (const [element, bounds] of before.ink) {
    const moved = after.ink.get(element);
    if (
      !moved ||
      Math.abs(moved.top - bounds.top) > 0.04 ||
      Math.abs(moved.bottom - bounds.bottom) > 0.04 ||
      (element.localName !== "line" &&
        Math.abs(moved.right - moved.left - (bounds.right - bounds.left)) >
          0.04)
    )
      throw Error("caption donation changed time coordinates or rigid widths");
  }
  const currentView = svg.viewBox.baseVal;
  if (
    [currentView.x, currentView.y, currentView.width, currentView.height].some(
      (value, index) => Math.abs(value - originalView[index]) > 0.04,
    )
  )
    throw Error("caption donation changed the outer view box");
  return true;
}

/** Donate unused actor gaps to an obstructed message without growing the
 * diagram. Accept only a measurable reduction in message/lifeline contacts,
 * with no new text/ink contact and no change to appearance or time geometry. */
export function redistributeSequenceMessageColumns(
  svg: SVGSVGElement,
  source: string,
  paperWidthPx: number,
): boolean {
  return redistributeMessageColumns(svg, source, paperWidthPx, false);
}

/** Reserve an existing actor lane for a whole self-message label. Only unused
 * horizontal actor-box padding is donated, with six native pixels preferred
 * and a 3.25 pixel minimum only when the existing width needs that space.
 * around its measured text. Event times, authored rows and frame membership
 * stay fixed. The full operation is rolled back unless actual text/ink
 * contacts decrease without introducing any new pair. */
export function redistributeSequenceSelfMessageColumns(
  svg: SVGSVGElement,
  source: string,
  paperWidthPx: number,
): boolean {
  return (
    redistributeMessageColumns(svg, source, paperWidthPx, true, 6) ||
    redistributeMessageColumns(svg, source, paperWidthPx, true, 3.25)
  );
}

function redistributeMessageColumns(
  svg: SVGSVGElement,
  source: string,
  paperWidthPx: number,
  selfLabelSpace: boolean,
  selfLabelPadding = 6,
): boolean {
  let original: string | undefined;
  let attributes: Attr[] = [];
  try {
    if (
      source.length > 8192 ||
      !Number.isFinite(paperWidthPx) ||
      paperWidthPx <= 0 ||
      !identity(svg) ||
      !sequenceMessageSource(source)
    )
      return false;
    const before = measureSequenceMessageInk(svg);
    if (!before) return false;
    const horizontalExtent = (ink: typeof before) => {
      const boxes = [...ink.ink.values(), ...ink.markerInk];
      return {
        left: Math.min(...boxes.map((box) => box.left)),
        right: Math.max(...boxes.map((box) => box.right)),
      };
    };
    const originalExtent = horizontalExtent(before);
    const sourceAudit = selfLabelSpace && auditSequenceMessageInk(svg, source);
    if (selfLabelSpace && !sourceAudit) return false;
    const hasFrames =
      selfLabelSpace && !!svg.querySelector('g[data-et="control-structure"]');
    const frameAudit = hasFrames
      ? measureSequenceTabInsets(svg, source)
      : undefined;
    if (hasFrames && !frameAudit?.ink) return false;
    if (selfLabelSpace) {
      const aliases = new Map(
        [
          ...source.matchAll(
            /^[ \t]*participant\s+([A-Za-z_][\w-]*)(?:[ \t]+as[ \t]+([^\r\n]+))?[ \t]*$/gmu,
          ),
        ].map((match) => [match[1], match[2] ?? match[1]]),
      );
      const participants = [
        ...svg.querySelectorAll<SVGGElement>('g[data-et="participant"]'),
      ];
      if (
        participants.length !== aliases.size ||
        participants.some(
          (group) =>
            group.getAttribute("data-type") !== "participant" ||
            compact(
              [...group.querySelectorAll("text.actor")]
                .map((text) => text.textContent ?? "")
                .join(""),
            ) !==
              compact(aliases.get(group.getAttribute("data-id") ?? "") ?? "") ||
            [...group.querySelectorAll("*")].some(
              (element) => !element.matches("rect.actor-top,text.actor,tspan"),
            ),
        )
      )
        return false;
    }
    const elements = [...before.ink.keys()];
    const fixedText = (element: SVGGraphicsElement) => {
      const clone = element.cloneNode(true) as SVGGraphicsElement;
      for (const node of [clone, ...clone.querySelectorAll("tspan")])
        node.removeAttribute("x");
      return clone.outerHTML;
    };
    const textStructure = selfLabelSpace
      ? new Map(
          elements
            .filter((element) => element.localName === "text")
            .map((element) => [element, fixedText(element)]),
        )
      : undefined;
    // An unchanged row boundary can differ by floating-point residue after
    // an SVG viewport update. Keep the legacy comparison exact; the optional
    // self-label plan uses the same 0.01 px contact threshold as its SVG audit.
    const contact = selfLabelSpace
      ? (a: SequenceMessageBox, b: SequenceMessageBox) =>
          a.left < b.right - 0.01 &&
          a.right > b.left + 0.01 &&
          a.top < b.bottom - 0.01 &&
          a.bottom > b.top + 0.01
      : intersects;
    const contactPairs = (
      ink: Map<SVGGraphicsElement, SequenceMessageBox>,
      markers: SequenceMessageBox[],
    ) => {
      const pairs = new Set<string>();
      for (const [index, element] of elements.entries()) {
        if (
          element.localName !== "text" &&
          !(
            selfLabelSpace &&
            element.hasAttribute("data-zg-sequence-caption-background")
          )
        )
          continue;
        const label = ink.get(element);
        if (!label) throw Error("message column text was not measured");
        for (const [otherIndex, other] of elements.entries()) {
          if (index === otherIndex) continue;
          const bounds = ink.get(other);
          if (!bounds) throw Error("message column ink was not measured");
          if (contact(label, bounds)) pairs.add(`${index}:${otherIndex}`);
        }
        for (const [markerIndex, marker] of markers.entries())
          if (contact(label, marker))
            pairs.add(`${index}:marker${markerIndex}`);
      }
      return pairs;
    };
    const contacts = (ink: Map<SVGGraphicsElement, SequenceMessageBox>) => {
      let count = 0;
      for (const [element, label] of ink) {
        if (!element.matches("text.messageText")) continue;
        if (
          [...ink].some(
            ([other, bounds]) =>
              other.matches('line.actor-line,rect[class^="activation"]') &&
              intersects(label, bounds),
          )
        )
          count += 1;
      }
      return count;
    };
    const previousContacts = contacts(before.ink);
    if (!previousContacts) return false;
    const previousPairs = contactPairs(before.ink, before.markerInk);
    original = svg.innerHTML;
    attributes = [...svg.attributes].map((a) => a.cloneNode() as Attr);
    const resizedActors = new Set<SVGGraphicsElement>();
    const widenedCurves = new Set<SVGGraphicsElement>();
    let rightDonation = 0;
    if (selfLabelSpace) {
      const parsed = sequenceMessageSource(source);
      if (!parsed) return false;
      for (const event of svg.querySelectorAll<SVGPathElement>(
        'path[data-et="message"]',
      )) {
        const expected = parsed.messages.find(
          (message) => message.id === event.getAttribute("data-id"),
        );
        if (!expected || expected.from !== expected.to) continue;
        const label = event.previousElementSibling;
        if (!label?.matches("text.messageText"))
          throw Error("missing self-message label");
        const bounds = before.ink.get(label as SVGTextElement);
        if (
          !bounds ||
          ![...before.ink].some(
            ([other, ink]) =>
              other.matches('line.actor-line,rect[class^="activation"]') &&
              intersects(bounds, ink),
          )
        )
          continue;
        const path = event.getAttribute("d") ?? "";
        const curve = before.ink.get(event);
        const shift = selfTimeShift(event);
        if (!curve || shift === undefined)
          throw Error("unknown self-message time coordinates");
        const strokePadding = event.getBBox().y + shift - curve.top;
        if (!Number.isFinite(strokePadding) || strokePadding < 0)
          throw Error("unknown self-message stroke extent");
        const wider = sequenceSelfCurveForLabel(
          path,
          bounds.right - bounds.left,
          curve.top < bounds.bottom + 2.25
            ? bounds.bottom + 2.25 + strokePadding - shift
            : undefined,
        );
        if (!wider) throw Error("unknown self-message curve");
        if (wider !== path) {
          event.setAttribute("d", wider);
          widenedCurves.add(event);
        }
      }
      if (!widenedCurves.size) return false;
      for (const group of svg.querySelectorAll<SVGGElement>(
        'g[data-et="participant"]',
      )) {
        const rect = group.querySelector<SVGRectElement>("rect.actor-top");
        const texts = [...group.querySelectorAll<SVGTextElement>("text.actor")];
        if (
          !rect ||
          !texts.length ||
          texts.some((text) => !before.ink.has(text))
        )
          throw Error("unmeasured participant padding");
        const textBoxes = texts.map((text) => text.getBBox());
        const left = Math.min(...textBoxes.map((box) => box.x));
        const right = Math.max(...textBoxes.map((box) => box.x + box.width));
        const oldWidth = number(rect, "width"),
          center = number(rect, "x") + oldWidth / 2;
        const stroke =
          Number.parseFloat(getComputedStyle(rect).strokeWidth) / 2;
        const width =
          2 *
          (Math.max(center - left, right - center) + selfLabelPadding + stroke);
        if (
          ![width, oldWidth, center, stroke].every(Number.isFinite) ||
          stroke < 0 ||
          width <= 0
        )
          throw Error("unknown participant padding");
        if (
          left < center - oldWidth / 2 + stroke - 0.04 ||
          right > center + oldWidth / 2 - stroke + 0.04
        )
          throw Error("participant text was already outside its box");
        if (width < oldWidth - 0.04) {
          rect.setAttribute("x", String(center - width / 2));
          rect.setAttribute("width", String(width));
          resizedActors.add(rect);
        }
      }
      // A passive final participant can donate the outer half of its unused
      // box padding as well as the padding between columns. Keep the original
      // viewport and prove the complete final ink stays within its old extent.
      const last = parsed.participants.at(-1);
      if (
        paperWidthPx <= svg.viewBox.baseVal.width + 0.001 &&
        last &&
        parsed.messages.every(
          (message) => message.from !== last && message.to !== last,
        ) &&
        parsed.activationEvents.every((event) => event.owner !== last)
      ) {
        const narrowed = measureSequenceMessageInk(svg);
        if (!narrowed) throw Error("unknown donated outer participant padding");
        rightDonation = Math.max(
          0,
          originalExtent.right - horizontalExtent(narrowed).right,
        );
      }
    }
    if (
      !redistributeSequenceColumns(
        svg,
        source,
        paperWidthPx,
        false,
        "message",
        false,
        selfLabelSpace,
        rightDonation,
      )
    )
      throw Error("no safe message column plan");
    clearSequenceMessageInk(svg, source);
    clearSequenceSelfMessageInk(svg, source);
    if (selfLabelSpace && !clearShiftedSequenceConditions(svg))
      throw Error("no clear condition lane after self-label redistribution");
    const after = measureSequenceMessageInk(svg);
    if (
      !after ||
      after.ink.size !== before.ink.size ||
      after.markerInk.length !== before.markerInk.length ||
      contacts(after.ink) >= previousContacts
    )
      throw Error("message column redistribution did not reduce contacts");
    if (rightDonation > 0) {
      const extent = horizontalExtent(after);
      if (
        extent.left < originalExtent.left - 0.04 ||
        extent.right > originalExtent.right + 0.04
      )
        throw Error("donated participant padding expanded the drawing's ink");
    }
    if (sourceAudit) {
      const finalAudit = auditSequenceMessageInk(svg, source);
      if (
        !finalAudit ||
        finalAudit.signature !== sourceAudit.signature ||
        finalAudit.contacts.some(
          (contact) => !sourceAudit.contacts.includes(contact),
        )
      )
        throw Error(
          "self-label source binding or activation ownership changed",
        );
    }
    if (frameAudit?.ink) {
      if (!sequenceFrameInkNotWorse(svg, source, before, after))
        throw Error("self-label redistribution worsened frame ink containment");
      const finalFrames = measureSequenceTabInsets(svg, source);
      if (
        !finalFrames?.ink ||
        finalFrames.ink.signature !== frameAudit.ink.signature ||
        finalFrames.ink.contacts.some(
          (contact) => !frameAudit.ink?.contacts.includes(contact),
        )
      )
        throw Error(
          "self-label redistribution changed frame membership or tab ink",
        );
    }
    if (
      [...contactPairs(after.ink, after.markerInk)].some(
        (pair) => !previousPairs.has(pair),
      )
    )
      throw Error("message column redistribution introduced an ink contact");
    for (const [element, style] of before.styles) {
      const stable = (value: string) =>
        element.localName === "path" && element.hasAttribute("data-et")
          ? value.split("|").slice(0, -1).join("|")
          : value;
      if (stable(after.appearance(element)) !== stable(style))
        throw Error("message column appearance changed");
      if (
        textStructure?.has(element as SVGGraphicsElement) &&
        fixedText(element as SVGGraphicsElement) !==
          textStructure.get(element as SVGGraphicsElement)
      )
        throw Error(
          "self-label layout changed text beyond horizontal position",
        );
    }
    for (const [element, bounds] of before.ink) {
      const moved = after.ink.get(element);
      if (
        !moved ||
        (widenedCurves.has(element)
          ? moved.top < bounds.top - 0.04
          : Math.abs(moved.top - bounds.top) > 0.04) ||
        (widenedCurves.has(element)
          ? moved.bottom > bounds.bottom + 0.04
          : Math.abs(moved.bottom - bounds.bottom) > 0.04) ||
        (element.matches(
          'text,rect.actor-top,rect[class^="activation"],path[data-et="message"]',
        ) &&
          !resizedActors.has(element) &&
          !widenedCurves.has(element) &&
          !(selfLabelSpace && element.localName === "text") &&
          Math.abs(moved.right - moved.left - (bounds.right - bounds.left)) >
            0.04)
      )
        throw Error("message column time coordinates or rigid widths changed");
    }
    if (selfLabelSpace)
      svg.setAttribute("data-zg-sequence-self-label", "whole-word-lane");
    return true;
  } catch {
    if (original !== undefined) {
      svg.innerHTML = original;
      for (const attribute of [...svg.attributes])
        svg.removeAttributeNode(attribute);
      for (const attribute of attributes) svg.setAttributeNodeNS(attribute);
    }
    return false;
  }
}

/** A donated gap can move a lifeline underneath an existing condition.
 * Translate complete, unchanged condition rows and their existing paper
 * patches together into a clear lane of the same source-bound frame. */
function clearShiftedSequenceConditions(svg: SVGSVGElement): boolean {
  for (const frame of svg.querySelectorAll<SVGGElement>(
    'g[data-et="control-structure"]',
  )) {
    const own = (element: Element) =>
      element.closest('g[data-et="control-structure"]') === frame;
    const borders = [
      ...frame.querySelectorAll<SVGLineElement>("line.loopLine"),
    ].filter(own);
    const left = Math.min(...borders.map((line) => number(line, "x1"))) + 3;
    const right = Math.max(...borders.map((line) => number(line, "x2"))) - 3;
    const conditions: SVGTextElement[][] = [];
    let rows: SVGTextElement[] | undefined;
    for (const row of [
      ...frame.querySelectorAll<SVGTextElement>(
        "text.loopText,text.sectionTitle",
      ),
    ].filter(own)) {
      const text = compact(row.textContent ?? "");
      if (text.startsWith("[")) {
        if (rows) return false;
        rows = [];
      }
      if (!rows) return false;
      rows.push(row);
      if (text.endsWith("]")) {
        conditions.push(rows);
        rows = undefined;
      }
    }
    if (rows) return false;
    for (const texts of conditions) {
      const measured = measureSequenceMessageInk(svg);
      if (!measured) return false;
      const boxes = texts.map((text) => measured.ink.get(text));
      if (boxes.some((box) => !box)) return false;
      const patches = texts
        .map((text) => text.previousElementSibling)
        .filter(
          (element): element is SVGRectElement =>
            !!element?.matches(
              'rect[data-zg-sequence-caption-background="paper"]',
            ),
        );
      for (const patch of patches) {
        const row = patch.nextElementSibling as SVGTextElement | null;
        const background = measured.ink.get(patch);
        const text = row && measured.ink.get(row);
        if (
          !row ||
          !texts.includes(row) ||
          !background ||
          !text ||
          background.left < text.left - 1.1 ||
          background.right > text.right + 1.1 ||
          background.top < text.top - 1.1 ||
          background.bottom > text.bottom + 1.1
        )
          return false;
      }
      const content = [
        ...boxes,
        ...patches.map((patch) => measured.ink.get(patch)),
      ] as SequenceMessageBox[];
      const bounds = {
        left: Math.min(...content.map((box) => box.left)),
        right: Math.max(...content.map((box) => box.right)),
        top: Math.min(...content.map((box) => box.top)),
        bottom: Math.max(...content.map((box) => box.bottom)),
      };
      const excluded = new Set<SVGGraphicsElement>([...texts, ...patches]);
      const obstacles = [...measured.ink]
        .filter(([element]) => !excluded.has(element))
        .map(([, box]) => box)
        .concat(measured.markerInk);
      if (!obstacles.some((box) => intersects(bounds, box))) continue;
      const dx = planSequenceMessageShift(
        bounds,
        { left, right },
        obstacles,
        2.25,
      );
      if (dx === undefined) return false;
      for (const element of [...texts, ...patches]) {
        const x = number(element, "x");
        if (!Number.isFinite(x) || element.hasAttribute("transform"))
          return false;
        element.setAttribute("x", String(x + dx));
      }
    }
  }
  return true;
}

function redistributeSequenceColumns(
  svg: SVGSVGElement,
  source: string,
  paperWidthPx: number,
  allowPaperShrink: boolean,
  purpose: "caption" | "message",
  repairDistantMessages = false,
  allowSelfGrowth = false,
  rightDonation = 0,
): boolean {
  const parsedMessages = sequenceMessageSource(source);
  // A self call can share a caption lane when its source, marker and curve
  // attachment are all recognized. Bind every event in that diagram so a
  // rejected or mismatched self call cannot be mistaken for an ordinary line.
  const captionSelf =
    purpose === "caption" &&
    Boolean(
      parsedMessages?.messages.some((message) => message.from === message.to),
    );
  // Authored nested headings need a complete adjacent lane even when an
  // enclosing frame spans more than two participants. Only source-bound
  // frames may use that wider membership; their order remains unchanged.
  const captionNested =
    purpose === "caption" &&
    Boolean(
      parsedMessages?.messages.some((message) => message.frames.length > 1) &&
        parsedMessages.frames.some((frame) =>
          frame.conditions.some(
            (condition) => explicitLines(condition).length > 1,
          ),
        ),
    );
  const boundCaption = captionSelf || captionNested;
  const sourceMessages =
    purpose === "message" || repairDistantMessages || boundCaption
      ? parsedMessages
      : undefined;
  if (boundCaption && !identity(svg)) return false;
  if ((purpose === "message" || repairDistantMessages) && !sourceMessages)
    return false;
  if (
    source.length > 8192 ||
    !Number.isFinite(paperWidthPx) ||
    paperWidthPx <= 0 ||
    /(?:^\s*(?:actor|create|destroy|box|Note|autonumber)\b|%%\{|;|<(?!br\s*\/?\s*>)[^>]*>|&(?:#\w+|\w+);)/imu.test(
      source,
    )
  )
    return false;
  if (
    [
      ...svg.querySelectorAll(
        "foreignObject,use,image,svg,clipPath,mask,filter",
      ),
    ].some((e) => !e.closest("defs,marker"))
  )
    return false;
  if (
    (purpose === "message" || boundCaption) &&
    [...svg.querySelectorAll("*")].some(
      (element) =>
        !element.closest("defs,marker,clipPath,mask") &&
        !/^(?:g|text|tspan|rect|line|path|polygon|polyline|circle|ellipse|style|title|desc)$/u.test(
          element.localName,
        ),
    )
  )
    return false;
  const declarations = [
    ...source.matchAll(/^[ \t]*participant\s+([^\s@;]+)[^\r\n]*$/gmu),
  ].map((m) => m[1]);
  const graphics = [
    ...svg.querySelectorAll<SVGGraphicsElement>(
      "g,text,tspan,rect,line,path,polygon,polyline,circle,ellipse",
    ),
  ].filter(
    (e) =>
      !e.closest("defs,marker,clipPath,mask") &&
      !e.matches('[data-zg-role="paper"]'),
  );
  if (
    graphics.length > 1024 ||
    graphics.some(
      (e) =>
        !identity(e) && (!allowSelfGrowth || selfTimeShift(e) === undefined),
    )
  )
    return false;
  const actors = [
    ...svg.querySelectorAll<SVGGElement>('g[data-et="participant"]'),
  ]
    .map((group) => {
      const rect = group.querySelector<SVGRectElement>("rect.actor-top");
      const id = group.getAttribute("data-id");
      const line = [
        ...svg.querySelectorAll<SVGLineElement>("line.actor-line"),
      ].find((l) => l.getAttribute("data-id") === id);
      return {
        group,
        rect,
        id,
        line,
        x: rect ? number(rect, "x") + number(rect, "width") / 2 : NaN,
        width: rect ? number(rect, "width") : NaN,
      };
    })
    .sort((a, b) => a.x - b.x);
  if (
    actors.length < 2 ||
    actors.length > 12 ||
    actors.some(
      (a) =>
        !a.rect ||
        !a.line ||
        !a.id ||
        ![a.x, a.width].every(Number.isFinite) ||
        a.width <= 0 ||
        Math.abs(number(a.line, "x1") - a.x) > 0.01 ||
        number(a.line, "x1") !== number(a.line, "x2"),
    ) ||
    new Set(actors.map((a) => a.id)).size !== actors.length
  )
    return false;
  if (
    declarations.length !== actors.length ||
    declarations.some((id, i) => id !== actors[i].id)
  )
    return false;
  const actorIndex = (id: string | null) =>
    actors.findIndex((a) => a.id === id);
  const centers = actors.map((a) => a.x);
  const minimum = actors.slice(1).map((actor, index) => {
    const previous = actors[index];
    const top = number(actor.rect as SVGRectElement, "y");
    const height = number(actor.rect as SVGRectElement, "height");
    const previousTop = number(previous.rect as SVGRectElement, "y");
    const previousHeight = number(previous.rect as SVGRectElement, "height");
    const raised =
      allowSelfGrowth &&
      [actor, previous].some(
        (item) =>
          item.group.getAttribute("data-zg-sequence-raised-header") ===
          "passive",
      );
    const separateRows =
      raised &&
      [top, height, previousTop, previousHeight].every(Number.isFinite) &&
      (top + height + 4 <= previousTop ||
        previousTop + previousHeight + 4 <= top);
    // Vertically separated header boxes still leave every neighbouring
    // lifeline outside the other header's complete painted extent.
    return (
      (separateRows
        ? Math.max(actor.width, previous.width) / 2
        : (actor.width + previous.width) / 2) + 4
    );
  });
  const required = minimum.map(() => 0);
  const lines = [
    ...svg.querySelectorAll<SVGGraphicsElement>(
      purpose === "message" || boundCaption
        ? '[data-et="message"]'
        : 'line[data-et="message"]',
    ),
  ];
  const messageText = [
    ...svg.querySelectorAll<SVGTextElement>("text.messageText"),
  ];
  const messages = lines.map((line) => {
    const from = actorIndex(line.getAttribute("data-from")),
      to = actorIndex(line.getAttribute("data-to"));
    const label = line.previousElementSibling;
    return {
      line,
      from,
      to,
      label: label?.matches("text.messageText")
        ? (label as SVGTextElement)
        : undefined,
    };
  });
  if (
    lines.length > 128 ||
    messageText.length !== messages.length ||
    messages.some(
      (m, index) =>
        m.from < 0 ||
        m.to < 0 ||
        (m.from === m.to && purpose !== "message" && !captionSelf) ||
        !m.label ||
        (m.from !== m.to &&
          (m.line.localName !== "line" ||
            number(m.line, "y1") !== number(m.line, "y2") ||
            Math.abs(number(m.line, "x1") - centers[m.from]) > 18 ||
            Math.abs(number(m.line, "x2") - centers[m.to]) > 18)) ||
        (m.from === m.to &&
          (m.line.localName !== "path" ||
            !sequenceHeightSelfCurve(m.line.getAttribute("d") ?? ""))) ||
        (sourceMessages &&
          (sourceMessages.messages[index]?.id !==
            m.line.getAttribute("data-id") ||
            sourceMessages.messages[index]?.from !== actors[m.from].id ||
            sourceMessages.messages[index]?.to !== actors[m.to].id ||
            compact(sourceMessages.messages[index]?.text ?? "") !==
              compact(m.label.textContent ?? "") ||
            !m.line.classList.contains(
              `messageLine${sourceMessages.messages[index]?.arrow.startsWith("--") ? 1 : 0}`,
            ))),
    )
  )
    return false;
  if (sourceMessages && sourceMessages.messages.length !== messages.length)
    return false;
  if (
    sourceMessages &&
    messages.some((message, index) => {
      if (
        message.line.getAttribute("marker-start") &&
        message.line.getAttribute("marker-start") !== "none"
      )
        return true;
      const end = message.line.getAttribute("marker-end");
      let path: string | null = null;
      if (end && end !== "none") {
        const id = /^url\(#([^\s)]+)\)$/u.exec(end)?.[1];
        const marker = [...svg.querySelectorAll("marker")].find(
          (item) => item.id === id,
        );
        if (
          marker?.children.length !== 1 ||
          marker.firstElementChild?.localName !== "path"
        )
          return true;
        path = marker.firstElementChild.getAttribute("d");
      }
      return !sequenceSelfMarkerMatches(
        sourceMessages.messages[index].arrow,
        path,
      );
    })
  )
    return false;
  for (const m of messages) {
    if (!m.label) return false;
    const width = m.label.getBBox().width + 12;
    if (Math.abs(m.to - m.from) === 1)
      minimum[Math.min(m.from, m.to)] = Math.max(
        minimum[Math.min(m.from, m.to)],
        width,
      );
  }
  const activations = [
    ...svg.querySelectorAll<SVGRectElement>('rect[class^="activation"]'),
  ].map((rect) => {
    const center = number(rect, "x") + number(rect, "width") / 2;
    const actor = actors
      .map((a, i) => ({ i, d: Math.abs(a.x - center) }))
      .sort((a, b) => a.d - b.d)[0];
    return { rect, actor: actor.i, offset: center - centers[actor.i] };
  });
  if (
    (sourceMessages && sourceMessages.activations !== activations.length) ||
    activations.some(
      (a) => Math.abs(a.offset) > 15 || !Number.isFinite(a.offset),
    )
  )
    return false;
  if (
    sourceMessages &&
    messages.some((message, index) => {
      if (message.from !== message.to) return false;
      const geometry = message.line as SVGGeometryElement;
      const start = geometry.getPointAtLength(0),
        end = geometry.getPointAtLength(geometry.getTotalLength());
      const timeShift = allowSelfGrowth ? selfTimeShift(message.line) : 0;
      if (timeShift === undefined) return true;
      const active = sourceMessages.messages[index].active;
      return active === 0
        ? Math.abs(start.x - centers[message.from]) > 0.04
        : !activations.some(
            (item) =>
              item.actor === message.from &&
              Math.abs(
                number(item.rect, "x") + number(item.rect, "width") - start.x,
              ) < 0.04 &&
              Math.abs(
                start.x -
                  centers[message.from] -
                  (active * number(item.rect, "width")) / 2,
              ) < 0.04 &&
              number(item.rect, "y") <= start.y + timeShift &&
              number(item.rect, "y") + number(item.rect, "height") >=
                end.y + timeShift,
          );
    })
  )
    return false;
  const originals = [
    ...source.matchAll(
      /^\s*(?:alt|else|opt|loop|par|and|critical|option|break)\s+([^\r\n]+)$/gmu,
    ),
  ].map((m) => ({
    raw: m[1],
    key: compact(`[${m[1].replace(/<br\s*\/?\s*>/giu, "")}]`),
  }));
  const frames = [
    ...svg.querySelectorAll<SVGGElement>('g[data-et="control-structure"]'),
  ].map((group) => {
    const owned = (e: Element) =>
      e.closest('g[data-et="control-structure"]') === group;
    const borders = [
      ...group.querySelectorAll<SVGLineElement>("line.loopLine"),
    ].filter(owned);
    const left = Math.min(...borders.map((l) => number(l, "x1"))),
      right = Math.max(...borders.map((l) => number(l, "x2")));
    const members = actors
      .map((a, i) => ({ a, i }))
      .filter(({ a }) => a.x > left && a.x < right)
      .map(({ i }) => i);
    const labels = [
      ...group.querySelectorAll<SVGTextElement>(
        "text.loopText,text.sectionTitle",
      ),
    ].filter(owned);
    const tabs = [
      ...group.querySelectorAll<SVGPolygonElement>("polygon.labelBox"),
    ].filter(owned);
    const tabLabels = [
      ...group.querySelectorAll<SVGTextElement>("text.labelText"),
    ].filter(owned);
    const backgrounds = [
      ...group.querySelectorAll<SVGRectElement>(
        'rect[data-zg-sequence-caption-background="paper"]',
      ),
    ].filter(owned);
    return {
      group,
      borders,
      left,
      right,
      members,
      labels,
      tabs,
      tabLabels,
      backgrounds,
    };
  });
  if (
    (!frames.length && purpose === "caption") ||
    frames.length > 32 ||
    frames.some(
      (f) =>
        f.borders.length < 4 ||
        (purpose === "caption" && !captionNested
          ? f.members.length !== 2 || f.members[1] !== f.members[0] + 1
          : !f.members.length ||
            (purpose === "caption" && f.members.length < 2) ||
            f.members.some(
              (member, index) =>
                index > 0 && member !== f.members[index - 1] + 1,
            )) ||
        f.tabs.length !== 1 ||
        f.tabLabels.length !== 1 ||
        f.borders.some(
          (l) =>
            ![number(l, "x1"), number(l, "x2")].every(
              (v) =>
                Math.abs(v - f.left) < 0.01 || Math.abs(v - f.right) < 0.01,
            ),
        ),
    )
  )
    return false;
  if (
    sourceMessages &&
    (sourceMessages.frames.length !== frames.length ||
      new Set(frames.map((frame) => frame.group.getAttribute("data-id")))
        .size !== frames.length ||
      frames.some((frame) => {
        const expected = sourceMessages.frames.find(
          (item) => item.id === frame.group.getAttribute("data-id"),
        );
        return (
          !expected ||
          compact(frame.tabLabels[0].textContent ?? "") !== expected.kind ||
          compact(
            frame.labels.map((label) => label.textContent ?? "").join(""),
          ) !==
            compact(
              expected.conditions
                .map(
                  (condition) =>
                    `[${condition.replace(/<br\s*\/?\s*>/giu, "")}]`,
                )
                .join(""),
            )
        );
      }))
  )
    return false;
  const known = new Set<Element>();
  for (const a of actors) {
    if (!a.line || !a.rect) return false;
    known.add(a.group);
    known.add(a.line);
    known.add(a.rect);
    const extensions = [
      ...svg.querySelectorAll<SVGLineElement>(
        "line[data-zg-sequence-header-extension]",
      ),
    ].filter(
      (element) =>
        element.getAttribute("data-zg-sequence-header-extension") === a.id,
    );
    if (extensions.length > 1) return false;
    for (const extension of extensions) {
      if (
        !allowSelfGrowth ||
        !sourceMessages ||
        a.group.getAttribute("data-zg-sequence-raised-header") !== "passive" ||
        sourceMessages.messages.some(
          (message) => message.from === a.id || message.to === a.id,
        ) ||
        sourceMessages.activationEvents.some((event) => event.owner === a.id) ||
        number(extension, "x1") !== a.x ||
        number(extension, "x2") !== a.x ||
        number(extension, "y2") !== number(a.line, "y1") ||
        number(extension, "y1") !==
          number(a.rect, "y") + number(a.rect, "height") ||
        number(extension, "y1") >= number(extension, "y2")
      )
        return false;
      known.add(extension);
    }
    for (const e of a.group.querySelectorAll(
      purpose === "message" || boundCaption ? "text,tspan" : "rect,text,tspan",
    ))
      known.add(e);
  }
  for (const m of messages) {
    if (!m.label) return false;
    known.add(m.line);
    known.add(m.label);
    for (const e of m.label.querySelectorAll("tspan")) known.add(e);
  }
  for (const a of activations) known.add(a.rect);
  for (const f of frames) {
    known.add(f.group);
    for (const e of [
      ...f.borders,
      ...f.labels,
      ...f.tabs,
      ...f.tabLabels,
      ...(purpose === "message" ? f.backgrounds : []),
    ]) {
      known.add(e);
      for (const s of e.querySelectorAll("tspan")) known.add(s);
    }
  }
  if (graphics.some((e) => e.tagName !== "g" && !known.has(e))) return false;
  const canvas = svg.ownerDocument.createElement("canvas").getContext("2d");
  if (!canvas) return false;
  const captionWidths: {
    index: number;
    original: string;
    previous: string[];
    font: string;
    width: number;
    clearance: number;
  }[] = [];
  for (const f of purpose === "caption" ? frames : []) {
    const groups: SVGTextElement[][] = [];
    let pending: SVGTextElement[] = [];
    for (const label of f.labels) {
      if (label.textContent?.trim().startsWith("[")) pending = [];
      pending.push(label);
      if (label.textContent?.trim().endsWith("]")) {
        groups.push(pending);
        pending = [];
      }
    }
    if (pending.length || !groups.length) return false;
    for (const labels of groups) {
      const matches = originals.filter(
        (o) => o.key === compact(labels.map((l) => l.textContent).join("")),
      );
      if (
        !matches.length ||
        matches.some((m) => m.raw !== matches[0].raw) ||
        !/^[\p{Script=Latin}\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{N}\p{M}\p{P}\s]+$/u.test(
          matches[0].raw.replace(/<br\s*\/?\s*>/giu, ""),
        )
      )
        return false;
      const style = getComputedStyle(labels[0]);
      canvas.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
      const explicit = explicitLines(`[${matches[0].raw}]`);
      const textWidth = sequenceCaptionColumnWidth(
        matches[0].raw,
        (text) => canvas.measureText(text).width,
      );
      const i = f.members[0];
      const left = Math.max(
        8,
        ...activations
          .filter((a) => a.actor === i)
          .map((a) => a.offset + number(a.rect, "width") / 2 + 3),
      );
      const right = Math.max(
        8,
        ...activations
          .filter((a) => a.actor === i + 1)
          .map((a) => -a.offset + number(a.rect, "width") / 2 + 3),
      );
      const besideTab =
        explicit.length > 1 && labels[0].classList.contains("loopText")
          ? f.tabs[0].getBBox().width - 8
          : 0;
      required[i] = Math.max(
        required[i],
        textWidth + left + right + 9 + besideTab,
      );
      captionWidths.push({
        index: i,
        original: matches[0].raw,
        previous: labels.map((label) => label.textContent ?? ""),
        font: canvas.font,
        width: textWidth,
        clearance: left + right + 9 + besideTab,
      });
    }
  }
  if (purpose === "message" || captionSelf) {
    const measured = measureSequenceMessageInk(svg);
    if (!measured) return false;
    if (allowSelfGrowth) {
      for (const message of messages) {
        if (Math.abs(message.to - message.from) !== 1 || !message.label)
          continue;
        const label = measured.ink.get(message.label);
        if (!label) return false;
        const index = Math.min(message.from, message.to);
        for (const marker of measured.markerOwners.filter(
          (item) => item.element === message.line,
        )) {
          const owner = marker.end === "marker-end" ? message.to : message.from;
          const gap = sequenceSelfMarkerGap(
            centers[index + 1] - centers[index],
            label,
            marker.box,
            owner === index ? "left" : "right",
          );
          if (gap === undefined) return false;
          minimum[index] = Math.max(minimum[index], gap);
        }
      }
      // A frame tab follows its first enclosed participant. Preserve the
      // measured gap to an arrowhead on the next participant when their
      // vertical ink overlaps; donating that gap can hide the arrowhead.
      for (const frame of frames) {
        const first = frame.members[0];
        for (const tab of [...frame.tabs, ...frame.tabLabels]) {
          const box = measured.ink.get(tab);
          if (!box) return false;
          // Trimming a frame's translated left gutter anchors the tab beside
          // the preceding outside participant. Reserve enough of that gap for
          // a previously clear activation on the first enclosed participant.
          if (first > 0) {
            for (const activation of activations.filter(
              (item) => item.actor === first,
            )) {
              const bounds = measured.ink.get(activation.rect);
              if (!bounds) return false;
              if (
                box.top < bounds.bottom - 0.01 &&
                box.bottom > bounds.top + 0.01 &&
                box.right <= bounds.left + 0.01
              )
                minimum[first - 1] = Math.max(
                  minimum[first - 1],
                  Math.min(frame.left - centers[first - 1], 2.25) +
                    box.right -
                    frame.left +
                    centers[first] -
                    bounds.left +
                    0.25,
                );
            }
          }
          for (const marker of measured.markerOwners) {
            const message = messages.find(
              (item) => item.line === marker.element,
            );
            if (
              !message ||
              marker.end !== "marker-end" ||
              message.from === message.to ||
              message.to !== first + 1
            )
              continue;
            const bounds = marker.box;
            if (
              box.top < bounds.bottom - 0.01 &&
              box.bottom > bounds.top + 0.01 &&
              box.right <= bounds.left + 0.01
            )
              minimum[first] = Math.max(
                minimum[first],
                box.right -
                  centers[first] +
                  centers[message.to] -
                  bounds.left +
                  0.25,
              );
          }
        }
      }
    }
    const occupied = actors.map((actor, index) => {
      const bounds = [
        measured.ink.get(actor.line as SVGLineElement),
        ...activations
          .filter((item) => item.actor === index)
          .map((item) => measured.ink.get(item.rect)),
      ];
      if (bounds.some((box) => !box))
        throw Error("unmeasured message column obstacle");
      return {
        left: Math.min(
          ...bounds.map((box) => (box as SequenceMessageBox).left),
        ),
        right: Math.max(
          ...bounds.map((box) => (box as SequenceMessageBox).right),
        ),
      };
    });
    for (const message of messages) {
      if (message.from !== message.to || message.from >= centers.length - 1)
        continue;
      const curve = measured.ink.get(message.line);
      if (!curve) return false;
      minimum[message.from] = Math.max(
        minimum[message.from],
        curve.right -
          centers[message.from] +
          centers[message.from + 1] -
          occupied[message.from + 1].left +
          2.25,
      );
    }
    for (const message of purpose === "message" ? messages : []) {
      const label = measured.ink.get(message.label as SVGTextElement);
      if (!label) return false;
      const touches = [...measured.ink].some(
        ([element, bounds]) =>
          element.matches('line.actor-line,rect[class^="activation"]') &&
          intersects(label, bounds),
      );
      if (!touches) continue;
      const width = label.right - label.left;
      const low = Math.min(message.from, message.to),
        high = Math.max(message.from, message.to);
      if (message.from === message.to) {
        if (low >= centers.length - 1) continue;
        const curve = measured.ink.get(message.line);
        if (!curve || width / 2 > curve.right - occupied[low].right - 2.25)
          continue;
        required[low] = Math.max(
          required[low],
          occupied[low].right -
            centers[low] +
            width +
            4.75 +
            centers[low + 1] -
            occupied[low + 1].left,
        );
        continue;
      }
      const edge = measured.ink.get(message.line);
      if (!edge) return false;
      const candidates = Array.from({ length: high - low }, (_, offset) => {
        const index = low + offset;
        const left =
          Math.max(
            occupied[index].right + 2.25,
            index === low ? edge.left + 4 : -Infinity,
          ) - centers[index];
        const right =
          centers[index + 1] -
          Math.min(
            occupied[index + 1].left - 2.25,
            index + 1 === high ? edge.right - 4 : Infinity,
          );
        const needed = left + width + right + 0.25;
        return {
          index,
          needed,
          growth: Math.max(0, needed - (centers[index + 1] - centers[index])),
          distance: Math.abs(
            (centers[index] + centers[index + 1]) / 2 -
              (label.left + label.right) / 2,
          ),
        };
      }).sort(
        (a, b) =>
          a.growth - b.growth || a.distance - b.distance || a.index - b.index,
      );
      const candidate = candidates[0];
      if (candidate)
        required[candidate.index] = Math.max(
          required[candidate.index],
          candidate.needed,
        );
    }
  }
  const viewport = svg.viewBox.baseVal;
  const edges = viewport.width - (centers[centers.length - 1] - centers[0]);
  const maximumSpan =
    (purpose === "message" && !allowSelfGrowth) || repairDistantMessages
      ? centers[centers.length - 1] - centers[0]
      : Math.max(viewport.width, paperWidthPx * (allowPaperShrink ? 1.12 : 1)) -
        edges +
        rightDonation;
  let plan = sequenceCaptionColumnPlan(centers, minimum, required, maximumSpan);
  let naturalFallback = false;
  // Keep the established whole-word layout whenever it fits. If it exceeds
  // the paper budget, natural CamelCase boundaries may fit within the current
  // width using donor space. Do not grow an already narrower candidate and
  // prematurely displace a later whole-word layout. All actor, activation,
  // message and frame guards still apply below, including self-curve clearance.
  if (!plan && purpose === "caption") {
    const naturalRequired = required.map(() => 0);
    for (const caption of captionWidths) {
      canvas.font = caption.font;
      const width =
        sequenceIdentifierColumnWidth(
          caption.original,
          caption.previous,
          (text) => canvas.measureText(text).width,
        ) ?? caption.width;
      naturalRequired[caption.index] = Math.max(
        naturalRequired[caption.index],
        width + caption.clearance,
      );
    }
    plan = sequenceCaptionColumnPlan(
      centers,
      minimum,
      naturalRequired,
      Math.min(maximumSpan, centers[centers.length - 1] - centers[0]),
    );
    naturalFallback = !!plan;
  }
  if (
    !plan ||
    messages.some(
      (m) =>
        !m.label ||
        (m.from !== m.to &&
          Math.abs(plan[m.to] - plan[m.from]) < m.label.getBBox().width + 12),
    )
  )
    return false;
  const delta = plan.map((x, i) => x - centers[i]);
  const frameBounds = frames.map((frame) =>
    allowSelfGrowth
      ? sequenceSelfFrameBounds(frame, centers, plan, frame.members)
      : {
          left: frame.left + delta[frame.members[0]],
          right: frame.right + delta[frame.members[frame.members.length - 1]],
        },
  );
  if (
    frames.some((f, index) => {
      const bounds = frameBounds[index];
      if (!bounds) return true;
      const { left, right } = bounds;
      const members = plan
        .map((x, i) => ({ x, i }))
        .filter((p) => p.x > left && p.x < right)
        .map((p) => p.i);
      return (
        members.length !== f.members.length ||
        members.some((v, i) => v !== f.members[i])
      );
    })
  )
    return false;
  // A distant message may pass intermediate lifelines. Reallocating columns
  // must not move a previously clear label onto a different participant line.
  let needsDistantRepair = false;
  for (const message of purpose === "caption" ? messages : []) {
    if (!message.label) return false;
    const box = message.label.getBBox();
    const dx = (delta[message.from] + delta[message.to]) / 2;
    for (const [index, actor] of actors.entries()) {
      if (index === message.from || index === message.to || !actor.line)
        continue;
      const top = number(actor.line, "y1"),
        bottom = number(actor.line, "y2");
      if (box.y + box.height <= top || box.y >= bottom) continue;
      const stroke =
        Number.parseFloat(getComputedStyle(actor.line).strokeWidth) / 2;
      if (!Number.isFinite(stroke)) return false;
      const before =
        box.x < actor.x + stroke && box.x + box.width > actor.x - stroke;
      const after =
        box.x + dx < plan[index] + stroke &&
        box.x + box.width + dx > plan[index] - stroke;
      if (after && !before) {
        if (!repairDistantMessages) return false;
        needsDistantRepair = true;
      }
    }
  }
  if (repairDistantMessages && !needsDistantRepair) return false;
  const change: { e: Element; a: string; v: string }[] = [];
  const move = (e: Element, a: string, dx: number) => {
    if (e.hasAttribute(a)) {
      const n = number(e, a);
      if (!Number.isFinite(n)) return false;
      change.push({ e, a, v: String(n + dx) });
    }
    return true;
  };
  const moveText = (text: SVGTextElement, dx: number) =>
    move(text, "x", dx) &&
    [...text.querySelectorAll("tspan")].every((t) => move(t, "x", dx));
  for (const a of actors) {
    if (!a.rect || !a.line) return false;
    const dx = delta[actorIndex(a.id)];
    for (const extension of svg.querySelectorAll<SVGLineElement>(
      "line[data-zg-sequence-header-extension]",
    ))
      if (
        extension.getAttribute("data-zg-sequence-header-extension") === a.id &&
        (!move(extension, "x1", dx) || !move(extension, "x2", dx))
      )
        return false;
    if (
      !move(a.rect, "x", dx) ||
      !move(a.line, "x1", dx) ||
      !move(a.line, "x2", dx) ||
      ![...a.group.querySelectorAll<SVGTextElement>("text")].every((t) =>
        moveText(t, dx),
      )
    )
      return false;
  }
  for (const a of activations)
    if (!move(a.rect, "x", delta[a.actor])) return false;
  for (const m of messages) {
    if (
      !m.label ||
      !move(m.line, "x1", delta[m.from]) ||
      !move(m.line, "x2", delta[m.to]) ||
      !moveText(m.label, (delta[m.from] + delta[m.to]) / 2)
    )
      return false;
    if (m.from === m.to) {
      const path = translateSequenceColumnSelfCurve(
        m.line.getAttribute("d") ?? "",
        delta[m.from],
      );
      if (!path) return false;
      change.push({ e: m.line, a: "d", v: path });
    }
  }
  for (const [index, f] of frames.entries()) {
    const bounds = frameBounds[index];
    if (!bounds) return false;
    const dl = bounds.left - f.left,
      dr = bounds.right - f.right;
    for (const line of f.borders)
      for (const attr of ["x1", "x2"])
        if (
          !move(
            line,
            attr,
            Math.abs(number(line, attr) - f.left) < 0.01 ? dl : dr,
          )
        )
          return false;
    for (const text of f.labels)
      if (!moveText(text, (dl + dr) / 2)) return false;
    if (purpose === "message")
      for (const background of f.backgrounds)
        if (!move(background, "x", (dl + dr) / 2)) return false;
    for (const text of f.tabLabels) if (!moveText(text, dl)) return false;
    const points = (f.tabs[0].getAttribute("points") ?? "")
      .trim()
      .split(/[\s,]+/u)
      .map(Number);
    if (
      points.length < 6 ||
      points.length % 2 ||
      !points.every(Number.isFinite)
    )
      return false;
    change.push({
      e: f.tabs[0],
      a: "points",
      v: points.map((v, i) => (i % 2 ? v : v + dl)).join(" "),
    });
  }
  // Natural-word and self-call caption plans can use donor space beyond the
  // ordinary label width bounds. Recheck real message glyphs against every
  // lifeline and activation, including nested endpoint activations, before
  // committing them. Unknown measurements or a new contact restore geometry.
  const verifyContacts =
    (naturalFallback || boundCaption) && !repairDistantMessages;
  const previousInk = verifyContacts && measureSequenceMessageInk(svg);
  if (verifyContacts && !previousInk) return false;
  const previousContacts =
    previousInk && messageParticipantContacts(previousInk.ink);
  const restore = verifyContacts
    ? change.map((item) => ({ ...item, old: item.e.getAttribute(item.a) }))
    : [];
  const oldViewport = svg.getAttribute("viewBox");
  const oldColumns = svg.getAttribute("data-zg-sequence-columns");
  const metricScale = allowSelfGrowth ? svg.getCTM()?.a : undefined;
  if (allowSelfGrowth && (!metricScale || !Number.isFinite(metricScale)))
    return false;
  for (const item of change) item.e.setAttribute(item.a, item.v);
  const finalWidth =
    rightDonation > 0
      ? viewport.width
      : edges + plan[plan.length - 1] - plan[0];
  const widthChanged = Math.abs(finalWidth - viewport.width) > 0.001;
  svg.setAttribute(
    "viewBox",
    `${viewport.x} ${viewport.y} ${finalWidth} ${viewport.height}`,
  );
  if (allowSelfGrowth && metricScale && widthChanged) {
    // Keep native text measurement at the same pixel scale while spending
    // unused paper width. The final normalizer supplies physical dimensions.
    svg.setAttribute("width", String(finalWidth * metricScale));
    svg.setAttribute("height", String(viewport.height * metricScale));
  }
  svg.setAttribute(
    "data-zg-sequence-columns",
    purpose === "caption" ? "caption-lanes" : "message-lanes",
  );
  if (previousContacts) {
    const after = measureSequenceMessageInk(svg);
    if (
      !after ||
      [...messageParticipantContacts(after.ink)].some(
        (pair) => !previousContacts.has(pair),
      )
    ) {
      for (const item of restore)
        if (item.old === null) item.e.removeAttribute(item.a);
        else item.e.setAttribute(item.a, item.old);
      for (const [name, old] of [
        ["viewBox", oldViewport],
        ["data-zg-sequence-columns", oldColumns],
      ] as const)
        if (old === null) svg.removeAttribute(name);
        else svg.setAttribute(name, old);
      return false;
    }
  }
  return true;
}
