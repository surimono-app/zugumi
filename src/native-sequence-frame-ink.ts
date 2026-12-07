import type {
  measureSequenceMessageInk,
  SequenceMessageBox,
} from "./native-sequence-message-clearance";
import { sequenceMessageSource } from "./native-sequence-self-clearance";

type Ink = NonNullable<ReturnType<typeof measureSequenceMessageInk>>;

const overflow = (box: SequenceMessageBox, frame: SequenceMessageBox) => [
  Math.max(0, frame.left - box.left),
  Math.max(0, box.right - frame.right),
  Math.max(0, frame.top - box.top),
  Math.max(0, box.bottom - frame.bottom),
];
const overlap = (a: SequenceMessageBox, b: SequenceMessageBox) =>
  a.left < b.right - 0.01 &&
  a.right > b.left + 0.01 &&
  a.top < b.bottom - 0.01 &&
  a.bottom > b.top + 0.01;

/** Frame gutters may shrink only if every source-owned event and marker
 * remains at least as enclosed as before. Preserve nested frame containment
 * and prevent a newly trimmed vertical border from touching a lifeline. */
export function sequenceFrameInkNotWorse(
  svg: SVGSVGElement,
  source: string,
  before: Ink,
  after: Ink,
): boolean {
  const parsed = sequenceMessageSource(source);
  if (!parsed) return false;
  const groups = [
    ...svg.querySelectorAll<SVGGElement>('g[data-et="control-structure"]'),
  ];
  if (groups.length !== parsed.frames.length) return false;
  const frames = groups.map((group) => {
    const id = group.getAttribute("data-id");
    const borders = [
      ...group.querySelectorAll<SVGLineElement>("line.loopLine"),
    ].filter(
      (line) => line.closest('g[data-et="control-structure"]') === group,
    );
    const bounds = (ink: Ink) => {
      const boxes = borders.map((line) => ink.ink.get(line));
      if (boxes.length < 4 || boxes.some((box) => !box)) return;
      const measured = boxes as SequenceMessageBox[];
      return {
        left: Math.min(...measured.map((box) => box.left)),
        right: Math.max(...measured.map((box) => box.right)),
        top: Math.min(...measured.map((box) => box.top)),
        bottom: Math.max(...measured.map((box) => box.bottom)),
      };
    };
    return { id, borders, before: bounds(before), after: bounds(after) };
  });
  if (
    frames.some(
      (frame) =>
        !frame.id ||
        !frame.before ||
        !frame.after ||
        !parsed.frames.some((expected) => expected.id === frame.id),
    )
  )
    return false;
  if (new Set(frames.map((frame) => frame.id)).size !== frames.length)
    return false;
  const notWorse = (
    old: SequenceMessageBox,
    next: SequenceMessageBox,
    frame: (typeof frames)[number],
  ) =>
    overflow(next, frame.after as SequenceMessageBox).every(
      (distance, i) =>
        distance <= overflow(old, frame.before as SequenceMessageBox)[i] + 0.04,
    );
  const events = [
    ...svg.querySelectorAll<SVGGraphicsElement>('[data-et="message"]'),
  ];
  for (const expected of parsed.messages) {
    const event = events.find(
      (element) => element.getAttribute("data-id") === expected.id,
    );
    if (!event) return false;
    const elements: SVGGraphicsElement[] = [event];
    for (
      let row = event.previousElementSibling;
      row?.matches("text.messageText");
      row = row.previousElementSibling
    )
      elements.push(row as SVGTextElement);
    const components = elements.map((element) => ({
      before: before.ink.get(element),
      after: after.ink.get(element),
    }));
    const oldMarkers = before.markerOwners.filter(
        (marker) => marker.element === event,
      ),
      newMarkers = after.markerOwners.filter(
        (marker) => marker.element === event,
      );
    if (
      oldMarkers.length !== newMarkers.length ||
      oldMarkers.some((marker, i) => marker.end !== newMarkers[i].end)
    )
      return false;
    components.push(
      ...oldMarkers.map((marker, i) => ({
        before: marker.box,
        after: newMarkers[i].box,
      })),
    );
    for (const membership of expected.frames) {
      const frame = frames.find((item) => item.id === membership.id);
      if (
        !frame ||
        components.some(
          (part) =>
            !part.before ||
            !part.after ||
            !notWorse(part.before, part.after, frame),
        )
      )
        return false;
    }
  }
  const lifelines = [
    ...svg.querySelectorAll<SVGLineElement>("line.actor-line"),
  ];
  for (const frame of frames) {
    for (const border of frame.borders) {
      if (border.getAttribute("x1") !== border.getAttribute("x2")) continue;
      const oldBorder = before.ink.get(border),
        newBorder = after.ink.get(border);
      if (!oldBorder || !newBorder) return false;
      for (const line of lifelines) {
        const oldLine = before.ink.get(line),
          newLine = after.ink.get(line);
        if (
          !oldLine ||
          !newLine ||
          (overlap(newBorder, newLine) && !overlap(oldBorder, oldLine))
        )
          return false;
      }
    }
    for (const inner of frames) {
      if (inner === frame) continue;
      const old = inner.before as SequenceMessageBox,
        next = inner.after as SequenceMessageBox;
      if (
        overflow(old, frame.before as SequenceMessageBox).every(
          (distance) => distance <= 0.04,
        ) &&
        !notWorse(old, next, frame)
      )
        return false;
    }
  }
  return true;
}
