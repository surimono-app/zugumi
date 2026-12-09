import {
  measureSequenceMessageInk,
  type SequenceMessageBox,
} from "./native-sequence-message-clearance";
import { sequenceMessageSource } from "./native-sequence-self-clearance";

const compact = (text: string) => text.replace(/[\s\u200b]/gu, "");
const intersects = (a: SequenceMessageBox, b: SequenceMessageBox) =>
  a.left < b.right - 0.01 &&
  a.right > b.left + 0.01 &&
  a.top < b.bottom - 0.01 &&
  a.bottom > b.top + 0.01;
const union = (boxes: SequenceMessageBox[]): SequenceMessageBox => ({
  left: Math.min(...boxes.map((box) => box.left)),
  right: Math.max(...boxes.map((box) => box.right)),
  top: Math.min(...boxes.map((box) => box.top)),
  bottom: Math.max(...boxes.map((box) => box.bottom)),
});

/** Move a complete existing condition below its own enlarged tab. There is
 * exactly one proposed vertical shift: it must stay in the original header
 * interval and clear every measured non-lifeline obstacle. */
export function planSequenceHeaderShift(
  caption: SequenceMessageBox,
  tab: SequenceMessageBox,
  header: SequenceMessageBox,
  obstacles: SequenceMessageBox[],
  clearance = 2.25,
): number | undefined {
  const coordinates = (box: SequenceMessageBox) => [
    box.left,
    box.right,
    box.top,
    box.bottom,
  ];
  const valid = (box: SequenceMessageBox) =>
    coordinates(box).every(Number.isFinite) &&
    box.right > box.left &&
    box.bottom > box.top;
  if (
    ![caption, tab, header].every(valid) ||
    obstacles.length > 2048 ||
    obstacles.some(
      (box) =>
        !coordinates(box).every(Number.isFinite) ||
        box.right < box.left ||
        box.bottom < box.top,
    ) ||
    !Number.isFinite(clearance) ||
    clearance < 2 ||
    !intersects(caption, tab)
  )
    return;
  const dy = tab.bottom + clearance - caption.top;
  const moved = {
    ...caption,
    top: caption.top + dy,
    bottom: caption.bottom + dy,
  };
  if (
    dy <= 0 ||
    moved.left < header.left + clearance ||
    moved.right > header.right - clearance ||
    moved.top < header.top + clearance ||
    moved.bottom > header.bottom - clearance ||
    obstacles.some((box) =>
      intersects(moved, {
        left: box.left - clearance,
        right: box.right + clearance,
        top: box.top - clearance,
        bottom: box.bottom + clearance,
      }),
    )
  )
    return;
  return dy;
}

/** The tab transaction captures these rows before changing any tab. Only a
 * source-owned first condition may move, and only its y coordinate changes.
 * Its complete words, row breaks, background dimensions, paint and every
 * other serialized member are independently retained by the returned audit. */
export function prepareSequenceHeaderClearance(
  svg: SVGSVGElement,
  source: string,
) {
  const parsed = sequenceMessageSource(source);
  const initial = measureSequenceMessageInk(svg);
  if (!parsed?.frames.length || parsed.frames.length > 32 || !initial) return;
  const all = [...svg.querySelectorAll<SVGElement>("*")];
  const frames = [
    ...svg.querySelectorAll<SVGGElement>('g[data-et="control-structure"]'),
  ];
  if (frames.length !== parsed.frames.length) return;
  const plain = (element: Element) => {
    for (let node: Element | null = element; node; node = node.parentElement) {
      if (
        node.hasAttribute("transform") ||
        getComputedStyle(node).transform !== "none"
      )
        return false;
      if (node === svg) return true;
    }
    return false;
  };
  const targets: {
    id: string;
    frame: SVGGElement;
    rows: SVGTextElement[];
    members: SVGGraphicsElement[];
    top: number;
    bottom: number;
    left: number;
    right: number;
    shift: number;
  }[] = [];
  const seen = new Set<string>();
  for (const frame of frames) {
    const id = frame.getAttribute("data-id");
    const expected = parsed.frames.find((item) => item.id === id);
    if (!id || !expected || seen.has(id)) return;
    seen.add(id);
    const own = (element: Element) =>
      element.closest('g[data-et="control-structure"]') === frame;
    const conditionRows = [
      ...frame.querySelectorAll<SVGTextElement>(
        "text.loopText,text.sectionTitle",
      ),
    ].filter(own);
    const groups: SVGTextElement[][] = [];
    let group: SVGTextElement[] | undefined;
    for (const row of conditionRows) {
      const text = compact(row.textContent ?? "");
      if (text.startsWith("[")) {
        if (group) return;
        group = [];
      }
      if (!group) return;
      group.push(row);
      if (text.endsWith("]")) {
        groups.push(group);
        group = undefined;
      }
    }
    if (
      group ||
      groups.length !== expected.conditions.length ||
      groups.some(
        (rows, index) =>
          compact(rows.map((row) => row.textContent ?? "").join("")) !==
          compact(
            `[${expected.conditions[index].replace(/<br\s*\/?\s*>/giu, "")}]`,
          ),
      )
    )
      return;
    const rows = groups[0];
    if (
      !rows?.length ||
      rows.length > 32 ||
      rows.some(
        (row) =>
          !row.matches("text.loopText") || row.children.length || !plain(row),
      )
    )
      return;
    const patches = rows.flatMap((row) => {
      const before = row.previousElementSibling;
      return before?.hasAttribute("data-zg-sequence-caption-background")
        ? [before as SVGRectElement]
        : [];
    });
    if (
      patches.some(
        (patch) =>
          !patch.matches('rect[data-zg-sequence-caption-background="paper"]') ||
          !own(patch) ||
          !plain(patch),
      )
    )
      return;
    for (const patch of patches) {
      const row = patch.nextElementSibling as SVGTextElement;
      const patchBox = initial.ink.get(patch),
        rowBox = initial.ink.get(row);
      if (
        !patchBox ||
        !rowBox ||
        !rows.includes(row) ||
        patchBox.left < rowBox.left - 1.1 ||
        patchBox.right > rowBox.right + 1.1 ||
        patchBox.top < rowBox.top - 1.1 ||
        patchBox.bottom > rowBox.bottom + 1.1
      )
        return;
    }
    const borders = [
      ...frame.querySelectorAll<SVGLineElement>("line.loopLine"),
    ].filter(own);
    const boxes = borders.map((border) => initial.ink.get(border));
    if (boxes.length < 4 || boxes.some((box) => !box)) return;
    const bounds = union(boxes as SequenceMessageBox[]);
    const headerEnd = [bounds.bottom];
    // A header belongs before its first source event and any nested frame.
    // It cannot jump over a message or a frame merely because the new location
    // would happen to be empty.
    for (const message of parsed.messages) {
      if (
        !message.frames.some(
          (member) => member.id === id && member.branch === 0,
        )
      )
        continue;
      const event = [
        ...svg.querySelectorAll<SVGGraphicsElement>('[data-et="message"]'),
      ].find((element) => element.getAttribute("data-id") === message.id);
      const box = event && initial.ink.get(event);
      if (!box) return;
      headerEnd.push(box.top);
    }
    for (const border of boxes as SequenceMessageBox[]) {
      if (border.bottom - border.top < 10 && border.top > bounds.top + 10)
        headerEnd.push(border.top);
    }
    for (const other of frames) {
      if (other === frame) continue;
      const sides = [...other.querySelectorAll<SVGLineElement>("line.loopLine")]
        .filter(
          (line) => line.closest('g[data-et="control-structure"]') === other,
        )
        .map((line) => initial.ink.get(line));
      if (sides.some((box) => !box) || !sides.length) return;
      const inner = union(sides as SequenceMessageBox[]);
      if (
        inner.top > bounds.top &&
        inner.bottom < bounds.bottom &&
        inner.left >= bounds.left &&
        inner.right <= bounds.right
      )
        headerEnd.push(inner.top);
    }
    const members = [...rows, ...patches];
    if (
      members.some(
        (member) =>
          !initial.ink.has(member) ||
          !Number.isFinite(Number(member.getAttribute("y"))) ||
          !member.hasAttribute("y"),
      )
    )
      return;
    targets.push({
      id,
      frame,
      rows,
      members,
      ...bounds,
      bottom: Math.min(...headerEnd),
      shift: 0,
    });
  }
  const records = targets.flatMap((target) =>
    target.members.map((element) => ({
      target,
      element,
      index: all.indexOf(element),
      y: element.getAttribute("y") as string,
      box: initial.ink.get(element) as SequenceMessageBox,
      style: initial.styles.get(element),
    })),
  );
  if (records.some((row) => row.index < 0 || row.style === undefined)) return;
  // A pre-existing contact is eligible only when every intersecting member is
  // part of the complete first condition and the other ink is that source
  // frame's own keyword text. Other captions, borders, events, paint and
  // markers never acquire an exception from this classification.
  const ownedKeywordContactOnly = () => {
    let contacts = 0;
    const captions = [
      ...svg.querySelectorAll<SVGGraphicsElement>(
        "text.loopText,text.sectionTitle,[data-zg-sequence-caption-background]",
      ),
    ];
    for (const caption of captions) {
      const box = initial.ink.get(caption);
      const target = targets.find((item) => item.members.includes(caption));
      if (!box) return false;
      for (const [element, obstacle] of initial.ink) {
        if (
          element === caption ||
          target?.members.includes(element) ||
          element.matches("line.actor-line") ||
          !intersects(box, obstacle)
        )
          continue;
        if (
          !target ||
          !element.matches("text.labelText") ||
          element.closest('g[data-et="control-structure"]') !== target.frame
        )
          return false;
        contacts++;
      }
      if (initial.markerInk.some((marker) => intersects(box, marker)))
        return false;
    }
    return contacts > 0;
  };
  const existingOwnedContact = ownedKeywordContactOnly();
  const neutral = (root: SVGSVGElement) => {
    for (const polygon of root.querySelectorAll("polygon.labelBox"))
      polygon.removeAttribute("points");
    for (const word of root.querySelectorAll("text.labelText"))
      for (const element of [word, ...word.querySelectorAll("*")]) {
        element.removeAttribute("x");
        element.removeAttribute("y");
      }
    return root.outerHTML;
  };
  const original = neutral(svg.cloneNode(true) as SVGSVGElement);
  const matches = () => {
    const current = measureSequenceMessageInk(svg);
    const live = [...svg.querySelectorAll("*")];
    if (
      !current ||
      live.length !== all.length ||
      live.some((element, index) => element !== all[index])
    )
      return false;
    for (const [element, style] of initial.styles)
      if (current.styles.get(element) !== style) return false;
    const copy = svg.cloneNode(true) as SVGSVGElement;
    const copied = [...copy.querySelectorAll("*")];
    for (const row of records) {
      const actual = current.ink.get(row.element),
        expectedY = row.target.shift
          ? String(Number(row.y) + row.target.shift)
          : row.y;
      if (
        row.element.getAttribute("y") !== expectedY ||
        !actual ||
        Math.abs(actual.left - row.box.left) > 0.04 ||
        Math.abs(actual.right - row.box.right) > 0.04 ||
        Math.abs(actual.top - row.box.top - row.target.shift) > 0.04 ||
        Math.abs(actual.bottom - row.box.bottom - row.target.shift) > 0.04
      )
        return false;
      copied[row.index].setAttribute("y", row.y);
    }
    return neutral(copy) === original;
  };
  return {
    matches,
    hasOnlyOwnedKeywordContacts: () => existingOwnedContact,
    apply(): boolean {
      if (!matches()) return false;
      let changed = false;
      for (const target of targets) {
        const measured = measureSequenceMessageInk(svg);
        if (!measured) return false;
        const tabs = [
          ...target.frame.querySelectorAll<SVGGraphicsElement>(
            "polygon.labelBox,text.labelText",
          ),
        ].filter(
          (element) =>
            element.closest('g[data-et="control-structure"]') === target.frame,
        );
        const tabBoxes = tabs.map((tab) => measured.ink.get(tab));
        if (tabs.length !== 2 || tabBoxes.some((box) => !box)) return false;
        const tab = union(tabBoxes as SequenceMessageBox[]);
        const boxes = target.members.map((member) => measured.ink.get(member));
        if (boxes.some((box) => !box)) return false;
        const caption = union(boxes as SequenceMessageBox[]);
        if (!intersects(caption, tab)) continue;
        const excluded = new Set(target.members);
        const obstacles = [...measured.ink]
          .filter(
            ([element]) =>
              !excluded.has(element) && !element.matches("line.actor-line"),
          )
          .map(([, box]) => box)
          .concat(measured.markerInk);
        // 2px is the existing measured caption/border and saved-header floor.
        // Prefer 2.25px. Only an audited pre-existing owned contact may use the
        // minimum when its unchanged side gutters cannot hold that preference.
        const shift =
          planSequenceHeaderShift(caption, tab, target, obstacles) ??
          (existingOwnedContact
            ? planSequenceHeaderShift(caption, tab, target, obstacles, 2)
            : undefined);
        if (shift === undefined) return false;
        target.shift = shift;
        for (const record of records.filter(
          (record) => record.target === target,
        ))
          record.element.setAttribute("y", String(Number(record.y) + shift));
        changed = true;
      }
      return changed && matches();
    },
  };
}
