import type { NativeLabelReadabilityAudit } from "./native-label-readability";
import {
  measureSequenceMessageInk,
  type SequenceMessageBox,
} from "./native-sequence-message-clearance";
import {
  type SequenceSelfSource,
  sequenceMessageSource,
  sequenceSelfMarkerMatches,
} from "./native-sequence-self-clearance";

interface SequenceTabInkAudit {
  signature: string;
  contacts: string[];
}

export interface SequenceTabInsets {
  signature: string;
  count: number;
  /** Conservative rectangular inset; the bevel is excluded in full. */
  minimumInsetPx: number;
  ink?: SequenceTabInkAudit;
}

interface SequenceTabCandidate {
  textKey: string;
  textCount: number;
  outsideLabels: number;
  overfullLabels?: number;
  overlappingLabels: number | null;
  readability?: NativeLabelReadabilityAudit;
  smallestTextPt?: number;
  scale: number;
  tabs?: SequenceTabInsets;
}

/** Tab padding is an independent quality improvement, never a reason to lose
 * a previously accepted word, authored row, font size or safe paper candidate.
 * The caller also requires complete condition/message ink clearance. */
export function preferSequenceTabCandidate(
  before: SequenceTabCandidate,
  after: SequenceTabCandidate,
): boolean {
  const old = before.tabs,
    next = after.tabs,
    oldReading = before.readability,
    nextReading = after.readability;
  if (
    !old ||
    !next ||
    !oldReading?.complete ||
    !nextReading?.complete ||
    oldReading.signature !== nextReading.signature ||
    nextReading.wordSplits > oldReading.wordSplits ||
    nextReading.stackedLabels > oldReading.stackedLabels ||
    old.signature !== next.signature ||
    !old.ink ||
    !next.ink ||
    old.ink.signature !== next.ink.signature ||
    next.ink.contacts.some((contact) => !old.ink?.contacts.includes(contact)) ||
    old.count < 1 ||
    old.count !== next.count ||
    before.textKey !== after.textKey ||
    before.textCount > 200 ||
    after.textCount > 200 ||
    before.overlappingLabels === null ||
    after.overlappingLabels === null ||
    after.overlappingLabels > before.overlappingLabels ||
    after.outsideLabels > before.outsideLabels ||
    (after.overfullLabels ?? 0) > (before.overfullLabels ?? 0) ||
    before.smallestTextPt === undefined ||
    after.smallestTextPt === undefined ||
    ![
      before.smallestTextPt,
      after.smallestTextPt,
      before.scale,
      after.scale,
      old.minimumInsetPx,
      next.minimumInsetPx,
    ].every(Number.isFinite) ||
    before.scale <= 0 ||
    after.scale <= 0 ||
    before.smallestTextPt <= 0 ||
    after.smallestTextPt <= 0 ||
    after.smallestTextPt < before.smallestTextPt - 0.0001
  )
    return false;
  const beforePt = old.minimumInsetPx * before.scale * 0.75,
    afterPt = next.minimumInsetPx * after.scale * 0.75;
  return (
    afterPt >= after.smallestTextPt * 0.2 - 0.01 && afterPt > beforePt + 0.5
  );
}

/** Compare complete event identities, rather than a collision count. A frame
 * may already mask its own activation at the header; enlargement must not
 * cover another event, message row or marker. Bounds include stroke and marker
 * ink in the final connected SVG's root coordinate system. */
function measureTabEventContacts(
  svg: SVGSVGElement,
  parsed: SequenceSelfSource,
  tabs: { id: string; polygon: SVGPolygonElement; text: SVGTextElement }[],
): SequenceTabInkAudit | undefined {
  const measured = measureSequenceMessageInk(svg);
  if (!measured) return;
  const { ink, markerOwners, matrix } = measured;
  const compact = (text: string) => text.replace(/[\s\u200b]/gu, "");
  const raw = (element: SVGGraphicsElement): SequenceMessageBox | undefined => {
    const transform = matrix(element),
      box = element.getBBox();
    if (
      !transform ||
      ![box.x, box.y, box.width, box.height].every(Number.isFinite)
    )
      return;
    return {
      left: box.x * transform.a + transform.e,
      right: (box.x + box.width) * transform.a + transform.e,
      top: box.y * transform.d + transform.f,
      bottom: (box.y + box.height) * transform.d + transform.f,
    };
  };
  const lines = [...svg.querySelectorAll<SVGLineElement>("line.actor-line")];
  const actors = new Map<string, number>();
  for (const line of lines) {
    const id = line.getAttribute("data-id") ?? line.getAttribute("name"),
      box = raw(line);
    if (
      !id ||
      !parsed.participants.includes(id) ||
      actors.has(id) ||
      !ink.has(line) ||
      !box ||
      Math.abs(box.left - box.right) > 0.04 ||
      box.bottom <= box.top
    )
      return;
    actors.set(id, (box.left + box.right) / 2);
  }
  if (actors.size !== parsed.participants.length) return;
  const frames = [
    ...svg.querySelectorAll<SVGGElement>('g[data-et="control-structure"]'),
  ];
  if (
    frames.length !== parsed.frames.length ||
    new Set(frames.map((frame) => frame.getAttribute("data-id"))).size !==
      frames.length
  )
    return;
  const frameMembers: [string, string[]][] = [];
  for (const frame of frames) {
    const id = frame.getAttribute("data-id");
    if (!id || !parsed.frames.some((expected) => expected.id === id)) return;
    const borders = [
      ...frame.querySelectorAll<SVGLineElement>("line.loopLine"),
    ].filter(
      (line) => line.closest('g[data-et="control-structure"]') === frame,
    );
    if (borders.length < 4) return;
    const bounds = borders.map((line) =>
      ink.has(line) ? raw(line) : undefined,
    );
    if (
      bounds.some(
        (box) =>
          !box || (box.right - box.left > 0.04 && box.bottom - box.top > 0.04),
      )
    )
      return;
    const measuredBorders = bounds as SequenceMessageBox[];
    const left = Math.min(...measuredBorders.map((box) => box.left)),
      right = Math.max(...measuredBorders.map((box) => box.right));
    if (right <= left) return;
    // A tab-only native rerender can narrow a frame even when its events and
    // text are unchanged. Preserve every visible lifeline enclosure, including
    // a participant that has no message inside this source frame.
    const members = parsed.participants.filter((participant) => {
      const x = actors.get(participant) as number;
      return x > left && x < right;
    });
    if (!members.length) return;
    frameMembers.push([id, members]);
  }
  const events = [
    ...svg.querySelectorAll<SVGGraphicsElement>('[data-et="message"]'),
  ];
  const labels = [...svg.querySelectorAll<SVGTextElement>("text.messageText")];
  const activations = [
    ...svg.querySelectorAll<SVGRectElement>('rect[class^="activation"]'),
  ];
  if (
    events.length !== parsed.messages.length ||
    labels.length > 256 ||
    activations.length !== parsed.activationEvents.length ||
    activations.length > 128
  )
    return;
  const obstacles: { key: string; boxes: SequenceMessageBox[] }[] = [];
  const seenRows = new Set<SVGTextElement>();
  const eventKeys = new Map<SVGGraphicsElement, string>();
  for (const [index, event] of events.entries()) {
    const expected = parsed.messages[index];
    if (
      event.getAttribute("data-id") !== expected.id ||
      event.getAttribute("data-from") !== expected.from ||
      event.getAttribute("data-to") !== expected.to ||
      !event.matches(
        `line.messageLine${expected.arrow.startsWith("--") ? 1 : 0},path.messageLine${expected.arrow.startsWith("--") ? 1 : 0}`,
      ) ||
      !ink.has(event) ||
      event.hasAttribute("marker-start") ||
      event.hasAttribute("marker-mid")
    )
      return;
    const end = event.getAttribute("marker-end");
    let markerPath: string | null = null;
    if (end && end !== "none") {
      const id = /^url\(#([^\s)]+)\)$/u.exec(end)?.[1];
      const markers = [
        ...svg.querySelectorAll<SVGMarkerElement>("marker"),
      ].filter((item) => item.id === id);
      if (
        markers.length !== 1 ||
        markers[0].children.length !== 1 ||
        markers[0].firstElementChild?.localName !== "path"
      )
        return;
      markerPath = markers[0].firstElementChild.getAttribute("d");
    }
    if (!sequenceSelfMarkerMatches(expected.arrow, markerPath)) return;
    const key = JSON.stringify([
      "message",
      expected.id,
      expected.from,
      expected.to,
    ]);
    eventKeys.set(event, key);
    obstacles.push({ key, boxes: [ink.get(event) as SequenceMessageBox] });
    const rows: SVGTextElement[] = [];
    for (
      let row = event.previousElementSibling;
      row?.matches("text.messageText");
      row = row.previousElementSibling
    )
      rows.unshift(row as SVGTextElement);
    if (
      !rows.length ||
      rows.some((row) => seenRows.has(row) || !ink.has(row)) ||
      compact(rows.map((row) => row.textContent ?? "").join("")) !==
        compact(expected.text)
    )
      return;
    for (const row of rows) seenRows.add(row);
    // Wrapped rows still belong to one source message. Their individual
    // rectangles avoid treating unpainted space between rows as ink.
    obstacles.push({
      key: JSON.stringify([
        "message-text",
        expected.id,
        expected.from,
        expected.to,
      ]),
      boxes: rows.map((row) => ink.get(row) as SequenceMessageBox),
    });
  }
  if (seenRows.size !== labels.length) return;
  for (const marker of markerOwners) {
    const key = eventKeys.get(marker.element);
    if (!key) return;
    obstacles.push({
      key: JSON.stringify([marker.end, key]),
      boxes: [marker.box],
    });
  }
  const activationKeys: string[] = [];
  const groups = new Map<
    string,
    { element: SVGRectElement; box: SequenceMessageBox; index: number }[]
  >();
  for (const [index, activation] of activations.entries()) {
    const box = raw(activation),
      className = activation.getAttribute("class");
    if (
      !box ||
      !ink.has(activation) ||
      box.right <= box.left ||
      box.bottom <= box.top
    )
      return;
    const matches = parsed.activationEvents.filter(
      (expected) =>
        className === `activation${expected.depth % 3}` &&
        Math.abs(
          (box.left + box.right) / 2 -
            (actors.get(expected.owner) ?? NaN) -
            (expected.depth * (box.right - box.left)) / 2,
        ) <= 0.1,
    );
    const owners = [
      ...new Set(
        matches.map((expected) =>
          JSON.stringify([expected.owner, expected.depth]),
        ),
      ),
    ];
    if (owners.length !== 1) return;
    const group = groups.get(owners[0]) ?? [];
    group.push({ element: activation, box, index });
    groups.set(owners[0], group);
  }
  for (const [key, group] of groups) {
    const expected = parsed.activationEvents.filter(
      (event) => JSON.stringify([event.owner, event.depth]) === key,
    );
    group.sort((a, b) => a.box.top - b.box.top);
    if (
      group.length !== expected.length ||
      group.some(
        (item, index) =>
          index > 0 && item.box.top < group[index - 1].box.bottom - 0.04,
      )
    )
      return;
    for (const [index, item] of group.entries()) {
      const event = expected[index];
      const identity = JSON.stringify([
        "activation",
        item.index,
        event.start,
        event.end,
        event.owner,
        event.depth,
      ]);
      activationKeys[item.index] = identity;
      obstacles.push({
        key: identity,
        boxes: [ink.get(item.element) as SequenceMessageBox],
      });
    }
  }
  if (
    activationKeys.length !== activations.length ||
    activationKeys.some((key) => !key)
  )
    return;
  const contacts: string[] = [];
  for (const tab of tabs) {
    const polygon = ink.get(tab.polygon),
      text = ink.get(tab.text);
    if (!polygon || !text) return;
    for (const obstacle of obstacles)
      if (
        [polygon, text].some((a) =>
          obstacle.boxes.some(
            (b) =>
              a.left < b.right - 0.01 &&
              a.right > b.left + 0.01 &&
              a.top < b.bottom - 0.01 &&
              a.bottom > b.top + 0.01,
          ),
        )
      )
        contacts.push(JSON.stringify([tab.id, obstacle.key]));
  }
  return {
    signature: JSON.stringify({
      messages: parsed.messages,
      frameMembers: frameMembers.sort(([left], [right]) =>
        left.localeCompare(right),
      ),
      activations: activationKeys,
      markers: markerOwners.map((marker) => [
        eventKeys.get(marker.element),
        marker.end,
      ]),
    }),
    contacts: contacts.sort(),
  };
}

/** Measure only source-matched native fragment tabs. The inset excludes the
 * entire bevel, so a negative result is not a claim of painted-glyph contact.
 * Unknown shapes, transforms or measurements provide no comparison verdict. */
export function measureSequenceTabInsets(
  svg: SVGSVGElement,
  source: string,
): SequenceTabInsets | undefined {
  try {
    const parsed = sequenceMessageSource(source);
    if (!parsed?.frames.length || parsed.frames.length > 32) return;
    const frames = [
      ...svg.querySelectorAll<SVGGElement>('g[data-et="control-structure"]'),
    ];
    if (
      frames.length !== parsed.frames.length ||
      new Set(frames.map((frame) => frame.getAttribute("data-id"))).size !==
        frames.length
    )
      return;
    const identity = (element: Element) => {
      for (
        let current: Element | null = element;
        current;
        current = current.parentElement
      ) {
        if (
          current.hasAttribute("transform") ||
          getComputedStyle(current).transform !== "none"
        )
          return false;
        if (current === svg) return true;
      }
      return false;
    };
    const stroke = (element: Element) => {
      const style = getComputedStyle(element);
      const width =
        style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth);
      if (!Number.isFinite(width) || width < 0 || width > 8)
        throw Error("Unmeasured sequence tab stroke.");
      return width / 2;
    };
    const signature: string[] = [],
      insets: number[] = [];
    const measuredTabs: {
      id: string;
      polygon: SVGPolygonElement;
      text: SVGTextElement;
    }[] = [];
    for (const frame of frames) {
      const expected = parsed.frames.find(
        (item) => item.id === frame.getAttribute("data-id"),
      );
      const owned = <T extends Element>(items: T[]) =>
        items.filter(
          (item) => item.closest('g[data-et="control-structure"]') === frame,
        );
      const tabs = owned([
        ...frame.querySelectorAll<SVGPolygonElement>("polygon.labelBox"),
      ]);
      const texts = owned([
        ...frame.querySelectorAll<SVGTextElement>("text.labelText"),
      ]);
      if (
        !expected ||
        tabs.length !== 1 ||
        texts.length !== 1 ||
        !identity(tabs[0]) ||
        !identity(texts[0]) ||
        texts[0].textContent?.trim() !== expected.kind ||
        [...texts[0].querySelectorAll("*")].some(
          (child) =>
            child.tagName !== "tspan" ||
            child.children.length ||
            !identity(child),
        )
      )
        return;
      const points = (tabs[0].getAttribute("points") ?? "")
        .trim()
        .split(/[\s,]+/u)
        .map(Number);
      if (points.length !== 10 || !points.every(Number.isFinite)) return;
      const [
        left,
        top,
        right,
        top2,
        right2,
        bevelTop,
        bevelLeft,
        bottom,
        left2,
        bottom2,
      ] = points;
      if (
        Math.abs(left - left2) > 0.01 ||
        Math.abs(right - right2) > 0.01 ||
        Math.abs(top - top2) > 0.01 ||
        Math.abs(bottom - bottom2) > 0.01 ||
        !(
          left < bevelLeft &&
          bevelLeft < right &&
          top < bevelTop &&
          bevelTop < bottom
        )
      )
        return;
      const box = texts[0].getBBox(),
        halfStroke = stroke(tabs[0]),
        textStroke = Math.max(
          stroke(texts[0]),
          ...[...texts[0].querySelectorAll("tspan")].map(stroke),
        );
      if (
        ![box.x, box.y, box.width, box.height].every(Number.isFinite) ||
        box.width <= 0 ||
        box.height <= 0
      )
        return;
      insets.push(
        box.x - textStroke - left - halfStroke,
        bevelLeft - halfStroke - box.x - box.width - textStroke,
        box.y - textStroke - top - halfStroke,
        bottom - halfStroke - box.y - box.height - textStroke,
      );
      signature.push(`${expected.id}:${expected.kind}`);
      measuredTabs.push({ id: expected.id, polygon: tabs[0], text: texts[0] });
    }
    const ink = measureTabEventContacts(svg, parsed, measuredTabs);
    if (!ink) return;
    return {
      signature: JSON.stringify(signature.sort()),
      count: frames.length,
      minimumInsetPx: Math.min(...insets),
      ink,
    };
  } catch {
    return;
  }
}
