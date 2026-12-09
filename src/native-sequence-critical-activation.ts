import { sequenceCaptionsAvoidSequenceInk } from "./native-sequence-caption-ink";
import {
  measureSequenceMessageInk,
  type SequenceMessageBox,
} from "./native-sequence-message-clearance";
import { sequenceMessageSource } from "./native-sequence-self-clearance";
import { sequenceTabFrameContacts } from "./native-sequence-tab-clearance";
import { measureSequenceTabInsets } from "./native-sequence-tabs";
import { mmToPt, type PaperInput } from "./paper";

const same = (a: number, b: number) => Math.abs(a - b) <= 0.04;
const touches = (a: SequenceMessageBox, b: SequenceMessageBox) =>
  a.left < b.right - 0.01 &&
  a.right > b.left + 0.01 &&
  a.top < b.bottom - 0.01 &&
  a.bottom > b.top + 0.01;
const valid = (box: SequenceMessageBox) =>
  Object.values(box).every(Number.isFinite) &&
  box.right > box.left &&
  box.bottom > box.top;

/** Extend a frame only through the unused gap before its first participant.
 * The tab needs 2.25 native pixels beside the activation and the new left rule
 * retains at least 4 pixels beside the preceding excluded lifeline. */
export function planCriticalFrameLeftShift(
  tab: SequenceMessageBox,
  activation: SequenceMessageBox,
  frameLeftInk: number,
  precedingLifelineRight: number,
  viewportLeft: number,
): number | undefined {
  if (
    !valid(tab) ||
    !valid(activation) ||
    ![frameLeftInk, precedingLifelineRight, viewportLeft].every(
      Number.isFinite,
    ) ||
    !touches(tab, activation)
  )
    return;
  const shift = activation.left - 2.25 - tab.right;
  if (
    shift >= -0.04 ||
    frameLeftInk + shift < precedingLifelineRight + 4 ||
    frameLeftInk + shift < viewportLeft + 2 ||
    tab.left + shift < viewportLeft + 2
  )
    return;
  return shift;
}

/** Preserve one critical/option frame's events while exposing its activation.
 * This is a separate transaction from keyword padding and caption placement.
 * It permits exactly the left border, the connected horizontal endpoints, the
 * polygon and its plain keyword to shift. Every other serialized attribute,
 * source identity, measured ink box and computed paint remains unchanged.
 * Unsupported geometry or any failed final audit restores the complete SVG. */
export function clearSequenceCriticalActivation(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
): boolean {
  const originalMarkup = svg.outerHTML;
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  let applied = false;
  try {
    if (
      source.length > 8192 ||
      paper.plannedScale !== 1 ||
      Math.abs(paper.widthPt - mmToPt(180)) > 0.000001 ||
      Math.abs(paper.heightPt - mmToPt(267)) > 0.000001
    )
      return false;
    const parsed = sequenceMessageSource(source);
    if (
      parsed?.participants.length !== 6 ||
      parsed.frames.length !== 1 ||
      parsed.frames[0].kind !== "critical" ||
      parsed.frames[0].conditions.length !== 2 ||
      parsed.messages.length !== 6 ||
      parsed.activationEvents.length !== 1 ||
      parsed.activationEvents[0].owner !== parsed.participants[1] ||
      [...source.matchAll(/^[ \t]*activate[ \t]+[A-Za-z_][\w-]*[ \t]*$/gmu)]
        .length !== 1 ||
      [...source.matchAll(/^[ \t]*deactivate[ \t]+[A-Za-z_][\w-]*[ \t]*$/gmu)]
        .length !== 1
    )
      return false;
    const compactText = (text: string) => text.replace(/[\s\u200b]+/gu, "");
    const declarations = [
      ...source.matchAll(
        /^[ \t]*participant[ \t]+([A-Za-z_][\w-]*)[ \t]+as[ \t]+([^\r\n]+)$/gmu,
      ),
    ];
    const aliases = new Map(declarations.map((match) => [match[1], match[2]]));
    const participants = [
      ...svg.querySelectorAll<SVGGElement>('g[data-et="participant"]'),
    ];
    if (
      aliases.size !== 6 ||
      declarations.length !== aliases.size ||
      participants.length !== aliases.size ||
      new Set(participants.map((group) => group.getAttribute("data-id")))
        .size !== 6 ||
      [...aliases.values(), ...parsed.frames[0].conditions].some((text) =>
        /[<>;&@#]/u.test(text),
      ) ||
      participants.some((group) => {
        const alias = aliases.get(group.getAttribute("data-id") ?? "");
        return (
          !alias ||
          group.getAttribute("data-type") !== "participant" ||
          compactText(
            [...group.querySelectorAll("text.actor")]
              .map((text) => text.textContent ?? "")
              .join(""),
          ) !== compactText(alias)
        );
      })
    )
      return false;
    const view = svg.viewBox.baseVal;
    if (
      ![view.width, view.height, paper.widthPt, paper.heightPt].every(
        (value) => Number.isFinite(value) && value > 0,
      ) ||
      view.width * 0.75 > paper.widthPt + 0.01 ||
      view.height * 0.75 > paper.heightPt + 0.01 ||
      svg.hasAttribute("transform") ||
      getComputedStyle(svg).transform !== "none"
    )
      return false;
    const before = measureSequenceMessageInk(svg),
      tabs = measureSequenceTabInsets(svg, source),
      frameContacts = sequenceTabFrameContacts(svg, source);
    if (
      !before ||
      !tabs?.ink ||
      tabs.count !== 1 ||
      tabs.minimumInsetPx < 3.18 ||
      tabs.ink.contacts.length !== 1 ||
      !frameContacts ||
      sequenceCaptionsAvoidSequenceInk(svg) !== true
    )
      return false;
    const frame = svg.querySelector<SVGGElement>(
        'g[data-et="control-structure"]',
      ),
      polygon = frame?.querySelector<SVGPolygonElement>("polygon.labelBox"),
      keyword = frame?.querySelector<SVGTextElement>("text.labelText"),
      activation = svg.querySelector<SVGRectElement>(
        'rect[class^="activation"]',
      ),
      lines = [
        ...(frame?.querySelectorAll<SVGLineElement>("line.loopLine") ?? []),
      ];
    if (
      !frame ||
      !polygon ||
      !keyword ||
      !activation ||
      lines.length !== 5 ||
      keyword.children.length ||
      keyword.textContent !== "critical" ||
      Math.abs(Number.parseFloat(getComputedStyle(keyword).fontSize) - 16) >
        0.01
    )
      return false;
    const conditions = [
      ...frame.querySelectorAll("text.loopText,text.sectionTitle"),
    ];
    if (
      conditions.some(
        (condition) =>
          condition.children.length ||
          condition.closest('g[data-et="control-structure"]') !== frame,
      ) ||
      compactText(
        conditions.map((condition) => condition.textContent ?? "").join(""),
      ) !==
        compactText(
          parsed.frames[0].conditions
            .map((condition) => `[${condition}]`)
            .join(""),
        )
    )
      return false;
    const tabBox = before.ink.get(polygon),
      wordBox = before.ink.get(keyword),
      activationBox = before.ink.get(activation);
    if (
      !tabBox ||
      !wordBox ||
      !activationBox ||
      !touches(tabBox, activationBox) ||
      !touches(wordBox, activationBox)
    )
      return false;
    const union = {
      left: Math.min(tabBox.left, wordBox.left),
      right: Math.max(tabBox.right, wordBox.right),
      top: Math.min(tabBox.top, wordBox.top),
      bottom: Math.max(tabBox.bottom, wordBox.bottom),
    };
    const scalar = (element: Element, name: string) => {
      const raw = element.getAttribute(name);
      if (!raw || !/^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/iu.test(raw))
        throw Error("A critical frame has an unknown coordinate.");
      const value = Number(raw);
      if (!Number.isFinite(value))
        throw Error("A critical frame coordinate is not finite.");
      return value;
    };
    const left = Math.min(
      ...lines.flatMap((line) => [scalar(line, "x1"), scalar(line, "x2")]),
    );
    const borders = lines.filter(
      (line) =>
        same(scalar(line, "x1"), left) || same(scalar(line, "x2"), left),
    );
    if (borders.length !== 4) return false;
    const lifelines = [
        ...svg.querySelectorAll<SVGLineElement>("line.actor-line"),
      ],
      preceding = lifelines.find(
        (line) =>
          (line.getAttribute("data-id") ?? line.getAttribute("name")) ===
          parsed.participants[0],
      ),
      precedingBox = preceding && before.ink.get(preceding);
    if (!precedingBox || precedingBox.right >= left) return false;
    const leftRule = borders.find((line) =>
        same(scalar(line, "x1"), scalar(line, "x2")),
      ),
      leftRuleBox = leftRule && before.ink.get(leftRule);
    if (!leftRuleBox) return false;
    const shift = planCriticalFrameLeftShift(
      union,
      activationBox,
      leftRuleBox.left,
      precedingBox.right,
      view.x,
    );
    if (shift === undefined) return false;
    const changed: SVGGraphicsElement[] = [...borders, polygon, keyword];
    if (
      changed.some((element) => {
        const matrix = before.matrix(element);
        return (
          !matrix ||
          !same(matrix.a, 1) ||
          !same(matrix.d, 1) ||
          matrix.b !== 0 ||
          matrix.c !== 0 ||
          matrix.e !== 0
        );
      })
    )
      return false;
    if (svg.outerHTML !== originalMarkup)
      throw Error("The initial critical frame audit changed the saved scene.");
    const nodes = [svg, ...svg.querySelectorAll("*")],
      expected = svg.cloneNode(true) as SVGSVGElement,
      copies = [expected, ...expected.querySelectorAll("*")];
    const writes: { node: Element; name: string; value: string }[] = [];
    for (const line of borders)
      for (const name of ["x1", "x2"])
        if (same(scalar(line, name), left))
          writes.push({
            node: line,
            name,
            value: String(scalar(line, name) + shift),
          });
    writes.push({
      node: polygon,
      name: "points",
      value: [...polygon.points]
        .map((point) => `${point.x + shift} ${point.y}`)
        .join(" "),
    });
    writes.push({
      node: keyword,
      name: "x",
      value: String(scalar(keyword, "x") + shift),
    });
    // Compute the complete permitted final tree before touching live nodes.
    // Fault-injected writes to the live SVG cannot edit this independent copy.
    for (const write of writes)
      copies[nodes.indexOf(write.node)].setAttribute(write.name, write.value);
    const expectedMarkup = expected.outerHTML;
    const contactKeys = (measured: NonNullable<typeof before>) => {
      const result = new Set<string>();
      for (const a of changed) {
        const box = measured.ink.get(a);
        if (!box) throw Error("Critical frame ink is incomplete.");
        for (const [b, other] of measured.ink) {
          if (a === b) continue;
          if (touches(box, other))
            result.add(`${nodes.indexOf(a)}:${nodes.indexOf(b)}`);
        }
        measured.markerInk.forEach((other, index) => {
          if (touches(box, other))
            result.add(`${nodes.indexOf(a)}:marker:${index}`);
        });
      }
      return result;
    };
    const contacts = contactKeys(before);
    for (const write of writes)
      write.node.setAttribute(write.name, write.value);
    const after = measureSequenceMessageInk(svg),
      afterTabs = measureSequenceTabInsets(svg, source),
      afterFrames = sequenceTabFrameContacts(svg, source);
    if (
      !after ||
      !afterTabs?.ink ||
      !afterFrames ||
      svg.outerHTML !== expectedMarkup ||
      afterTabs.signature !== tabs.signature ||
      afterTabs.ink.signature !== tabs.ink.signature ||
      afterTabs.ink.contacts.length !== 0 ||
      !same(afterTabs.minimumInsetPx, tabs.minimumInsetPx) ||
      afterFrames.some((contact) => !frameContacts.includes(contact)) ||
      sequenceCaptionsAvoidSequenceInk(svg) !== true ||
      [...after.styles].some(
        ([node, paint]) => before.styles.get(node) !== paint,
      ) ||
      after.styles.size !== before.styles.size ||
      after.ink.size !== before.ink.size ||
      JSON.stringify(after.markerInk) !== JSON.stringify(before.markerInk) ||
      [...contactKeys(after)].some((contact) => !contacts.has(contact))
    )
      throw Error("A critical frame changed its source-bound scene.");
    for (const [node, old] of before.ink) {
      const current = after.ink.get(node);
      if (!current) throw Error("A critical frame lost measured ink.");
      const expectedBox = changed.includes(node)
        ? {
            ...old,
            left: old.left + shift,
            right:
              node === polygon || node === keyword || node === leftRule
                ? old.right + shift
                : old.right,
          }
        : old;
      if (
        Object.keys(old).some(
          (key) =>
            !same(
              current[key as keyof SequenceMessageBox],
              expectedBox[key as keyof SequenceMessageBox],
            ),
        )
      )
        throw Error("A critical frame changed an unapproved ink coordinate.");
    }
    if (svg.outerHTML !== expectedMarkup)
      throw Error("The final critical frame audit changed the saved scene.");
    applied = true;
    return true;
  } catch {
    return false;
  } finally {
    if (!applied && svg.outerHTML !== originalMarkup) {
      svg.innerHTML = original;
      for (const attribute of [...svg.attributes])
        svg.removeAttributeNode(attribute);
      for (const attribute of attributes) svg.setAttributeNodeNS(attribute);
    }
  }
}
