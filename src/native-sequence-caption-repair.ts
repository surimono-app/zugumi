import { inspectNativeLabelReadability } from "./native-label-readability";
import { reflowSequenceFragmentCaptions } from "./native-sequence-caption";
import {
  sequenceCaptionsAvoidMessageMarkers,
  sequenceCaptionsAvoidSequenceInk,
} from "./native-sequence-caption-ink";
import { sequenceMessageSource } from "./native-sequence-self-clearance";

const compact = (text: string) => text.replace(/[\s\u200b]/gu, "");

function captionScene(
  svg: SVGSVGElement,
  source: NonNullable<ReturnType<typeof sequenceMessageSource>>,
) {
  const lines = [...svg.querySelectorAll<SVGLineElement>("line.actor-line")];
  const actors = lines
    .map((line) => ({
      id: line.getAttribute("data-id") ?? line.getAttribute("name"),
      x: Number(line.getAttribute("x1")),
    }))
    .sort((a, b) => a.x - b.x);
  if (
    actors.length !== source.participants.length ||
    actors.some(
      (actor, index) =>
        actor.id !== source.participants[index] || !Number.isFinite(actor.x),
    )
  )
    return;
  const events = [...svg.querySelectorAll('[data-et="message"]')];
  if (
    events.length !== source.messages.length ||
    events.some((event, index) => {
      const expected = source.messages[index];
      const rows: string[] = [];
      let row = event.previousElementSibling;
      while (row?.matches("text.messageText")) {
        rows.unshift(row.textContent ?? "");
        row = row.previousElementSibling;
      }
      return (
        event.getAttribute("data-id") !== expected.id ||
        event.getAttribute("data-from") !== expected.from ||
        event.getAttribute("data-to") !== expected.to ||
        compact(rows.join("")) !== compact(expected.text)
      );
    })
  )
    return;
  const frames = [
    ...svg.querySelectorAll<SVGGElement>('g[data-et="control-structure"]'),
  ];
  if (frames.length !== source.frames.length) return;
  const membership: [string, string[]][] = [];
  for (const frame of frames) {
    const id = frame.getAttribute("data-id");
    const expected = source.frames.find((item) => item.id === id);
    const own = (element: Element) =>
      element.closest('g[data-et="control-structure"]') === frame;
    const borders = [...frame.querySelectorAll("line.loopLine")].filter(own);
    const labels = [...frame.querySelectorAll("text.labelText")].filter(own);
    const conditions = [
      ...frame.querySelectorAll("text.loopText,text.sectionTitle"),
    ].filter(own);
    const values = borders.flatMap((line) => [
      Number(line.getAttribute("x1")),
      Number(line.getAttribute("x2")),
    ]);
    if (
      !id ||
      !expected ||
      borders.length < 4 ||
      !values.every(Number.isFinite) ||
      labels.length !== 1 ||
      compact(labels[0].textContent ?? "") !== expected.kind ||
      compact(conditions.map((text) => text.textContent ?? "").join("")) !==
        compact(
          expected.conditions
            .map((text) => `[${text.replace(/<br\s*\/?\s*>/giu, "")}]`)
            .join(""),
        )
    )
      return;
    const left = Math.min(...values),
      right = Math.max(...values);
    if (left >= right) return;
    membership.push([
      id,
      actors
        .filter((actor) => actor.x > left && actor.x < right)
        .map((actor) => actor.id as string),
    ]);
  }
  return JSON.stringify({
    membership,
    retained: [
      ...svg.querySelectorAll(
        'defs,g[data-et="participant"],line.actor-line,rect[class^="activation"],text.messageText,[data-et="message"]',
      ),
    ].map((element) => element.outerHTML),
  });
}

/** The first native candidate must remain recoverable even if optional caption
 * measurement or DOM writes fail. Accept a repair only with the same original
 * events, participants, frame membership, label semantics and clear caption ink. */
export function repairSequenceFragmentCaptions(
  svg: SVGSVGElement,
  source: string,
  paperColor?: string,
): boolean {
  let original: string | undefined;
  let attributes: Attr[] = [];
  try {
    const parsed = sequenceMessageSource(source);
    if (
      !parsed?.frames.length ||
      svg.hasAttribute("transform") ||
      [...svg.querySelectorAll("[transform]")].some(
        (element) => !element.closest("defs,marker"),
      )
    )
      return false;
    original = svg.innerHTML;
    attributes = [...svg.attributes].map(
      (attribute) => attribute.cloneNode() as Attr,
    );
    const before = inspectNativeLabelReadability(
      svg,
      "sequenceDiagram",
      source,
    );
    const scene = captionScene(svg, parsed);
    if (
      !before.complete ||
      !scene ||
      (before.wordSplits === 0 &&
        sequenceCaptionsAvoidSequenceInk(svg) === true)
    )
      return false;
    reflowSequenceFragmentCaptions(svg, source, paperColor, 2, true);
    if (svg.innerHTML === original) return false;
    const after = inspectNativeLabelReadability(svg, "sequenceDiagram", source);
    if (
      !after.complete ||
      after.signature !== before.signature ||
      after.wordSplits > before.wordSplits ||
      after.stackedLabels > before.stackedLabels ||
      captionScene(svg, parsed) !== scene ||
      sequenceCaptionsAvoidSequenceInk(svg) !== true ||
      !sequenceCaptionsAvoidMessageMarkers(svg, [
        ...svg.querySelectorAll<SVGTextElement>(
          "text.loopText,text.sectionTitle",
        ),
      ])
    )
      throw Error(
        "Optional caption repair did not retain its source and ink proof.",
      );
    svg.setAttribute("data-zg-sequence-caption-repair", "source-bound");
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
