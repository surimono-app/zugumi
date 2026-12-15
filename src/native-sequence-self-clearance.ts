import { sequenceAnalysisLines } from "./native-sequence-activation";
import {
  sequenceHeightSelfCurve,
  sequenceHeightSource,
} from "./native-sequence-height";
import {
  measureSequenceMessageInk,
  planSequenceMessageShift,
  type SequenceMessageBox,
} from "./native-sequence-message-clearance";

interface SelfSourceMessage {
  id: string;
  from: string;
  to: string;
  arrow: string;
  text: string;
  active: number;
  frames: { id: string; branch: number }[];
}
interface SelfSourceFrame {
  id: string;
  kind: string;
  conditions: string[];
}
export interface SequenceSelfSource {
  participants: string[];
  activations: number;
  activationEvents: {
    start: string;
    end: string;
    owner: string;
    depth: number;
  }[];
  messages: SelfSourceMessage[];
  frames: SelfSourceFrame[];
}

export function sequenceSelfMarkerMatches(
  arrow: string,
  path: string | null,
): boolean {
  if (!/^(?:-->>|->>|-->|->|--x|-x|--\)|-\))$/u.test(arrow)) return false;
  const kind = arrow.replace(/^--?/u, "");
  if (kind === ">") return path === null;
  if (path === null || path.length > 256) return false;
  const tokens = path.match(
    /[MLZz]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?/giu,
  );
  if (!tokens || tokens.join("") !== path.replace(/[\s,]/gu, "")) return false;
  const normalized = tokens
    .map((token) =>
      /^[MLZz]$/u.test(token) ? token.replace("Z", "z") : String(Number(token)),
    )
    .join(" ");
  const expected: Record<string, string> = {
    ">>": "M -1 0 L 10 5 L 0 10 z",
    x: "M 1 2 L 6 7 M 6 2 L 1 7",
    ")": "M 18 7 L 9 13 L 14 7 L 9 1 z",
  };
  return normalized === expected[kind];
}

/** Bind each admitted statement to Mermaid's event number, including the
 * closing statement that owns a control frame. Unsupported syntax never
 * contributes guessed event numbers or inferred activation ownership. */
export function sequenceMessageSource(
  source: string,
): SequenceSelfSource | undefined {
  const parsed = sequenceHeightSource(source);
  if (!parsed) return;
  const frames: SelfSourceFrame[] = [];
  const stack: { frame: SelfSourceFrame; branch: number }[] = [];
  const active = new Map<string, number>();
  const activationEvents: SequenceSelfSource["activationEvents"] = [];
  const activeStarts = new Map<string, { id: string; depth: number }[]>();
  const messages: (Omit<SelfSourceMessage, "frames"> & {
    membership: { frame: SelfSourceFrame; branch: number }[];
  })[] = [];
  let event = 0;
  for (const line of sequenceAnalysisLines(source)) {
    if (
      !line ||
      line.startsWith("%%") ||
      line === "sequenceDiagram" ||
      /^participant\s/u.test(line)
    )
      continue;
    const id = `i${event++}`;
    const message =
      /^([A-Za-z_][\w-]*?)\s*(-->>|->>|-->|->|--x|-x|--\)|-\))\s*([A-Za-z_][\w-]*)\s*:\s*(\S.*)$/u.exec(
        line,
      );
    if (message) {
      const [, from, arrow, to, text] = message;
      messages.push({
        id,
        from,
        arrow,
        to,
        text,
        active: active.get(from) ?? 0,
        membership: stack.map(({ frame, branch }) => ({ frame, branch })),
      });
      continue;
    }
    const life = /^(activate|deactivate)\s+(\S+)$/u.exec(line);
    if (life) {
      const starts = activeStarts.get(life[2]) ?? [];
      if (life[1] === "activate") {
        starts.push({ id, depth: starts.length });
        activeStarts.set(life[2], starts);
      } else {
        const opening = starts.pop();
        if (!opening) return;
        activationEvents.push({
          start: opening.id,
          end: id,
          owner: life[2],
          depth: opening.depth,
        });
      }
      active.set(
        life[2],
        (active.get(life[2]) ?? 0) + (life[1] === "activate" ? 1 : -1),
      );
      continue;
    }
    const opening = /^(alt|opt|loop|par|critical|break)\s+(\S.*)$/u.exec(line);
    if (opening) {
      const frame = { id: "", kind: opening[1], conditions: [opening[2]] };
      frames.push(frame);
      stack.push({ frame, branch: 0 });
      continue;
    }
    const branch = /^(else|and|option)(?:\s+(.*))?$/u.exec(line);
    if (branch) {
      const current = stack.at(-1);
      if (!current) return;
      current.frame.conditions.push(branch[2] ?? "");
      current.branch += 1;
      continue;
    }
    if (line === "end") {
      const current = stack.pop();
      if (!current) return;
      current.frame.id = id;
      continue;
    }
    return;
  }
  if (
    messages.length !== parsed.messages.length ||
    messages.length > 128 ||
    frames.length !== parsed.frames ||
    frames.some((frame) => !frame.id)
  )
    return;
  return {
    participants: parsed.participants,
    activations: parsed.activations,
    activationEvents: activationEvents.sort(
      (a, b) => Number(a.start.slice(1)) - Number(b.start.slice(1)),
    ),
    frames,
    messages: messages.map(({ membership, ...message }) => ({
      ...message,
      frames: membership.map(({ frame, branch }) => ({ id: frame.id, branch })),
    })),
  };
}

export function sequenceSelfMessageSource(
  source: string,
): SequenceSelfSource | undefined {
  const parsed = sequenceMessageSource(source);
  return parsed?.messages.some((message) => message.from === message.to)
    ? parsed
    : undefined;
}

const compact = (value: string) => value.replace(/[\s\u200b]/gu, "");
const same = (a: number, b: number) => Math.abs(a - b) <= 0.04;
const combine = (boxes: SequenceMessageBox[]): SequenceMessageBox => ({
  left: Math.min(...boxes.map((box) => box.left)),
  right: Math.max(...boxes.map((box) => box.right)),
  top: Math.min(...boxes.map((box) => box.top)),
  bottom: Math.max(...boxes.map((box) => box.bottom)),
});
const overlaps = (a: SequenceMessageBox, b: SequenceMessageBox) =>
  a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;

/** Match only the pinned native, inactive cubic drawn one unit to the
 * right of its owning lifeline. These are exact route measurements, not a
 * wider endpoint tolerance for custom paths or active bars. */
export function sequenceInactiveInsetStockPath(path: string, lifeline: number) {
  if (!sequenceHeightSelfCurve(path) || !Number.isFinite(lifeline))
    return false;
  const values = path
    .match(/[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?/giu)
    ?.map(Number);
  if (values?.length !== 8) return false;
  const [x, y, firstX, firstY, lastX, lastY, endX, endY] = values;
  return (
    x === lifeline + 1 &&
    endX === x &&
    firstX === x + 60 &&
    lastX === firstX &&
    firstY === y - 10 &&
    endY === y + 20 &&
    lastY === endY + 10
  );
}

type SelfLane = {
  origin: number;
  right: number;
  curveRight: number;
  stockInsetLeadingEdge?: boolean;
};

/** Move only the text belonging to a verified self event. A source frame is
 * identified by its closing statement, so a spare neighbouring lane never
 * becomes permission to move a label to a different branch or participant. */
export function clearSequenceSelfMessageInk(
  svg: SVGSVGElement,
  source: string,
  enableStockInactiveInset = false,
): boolean {
  let original: string | undefined;
  try {
    const parsed = sequenceSelfMessageSource(source);
    if (!parsed) return false;
    const measured = measureSequenceMessageInk(svg);
    if (!measured) return false;
    const { ink, markerInk, styles, matrix, box, appearance } = measured;
    const raw = (
      element: SVGGraphicsElement,
    ): SequenceMessageBox | undefined => {
      const transform = matrix(element),
        bounds = element.getBBox();
      if (
        !transform ||
        ![bounds.x, bounds.y, bounds.width, bounds.height].every(
          Number.isFinite,
        ) ||
        bounds.width < 0 ||
        bounds.height < 0
      )
        return;
      return {
        left: bounds.x * transform.a + transform.e,
        right: (bounds.x + bounds.width) * transform.a + transform.e,
        top: bounds.y * transform.d + transform.f,
        bottom: (bounds.y + bounds.height) * transform.d + transform.f,
      };
    };
    const actors = new Map<string, SequenceMessageBox>();
    for (const line of svg.querySelectorAll<SVGLineElement>(
      "line.actor-line",
    )) {
      const id = line.getAttribute("data-id") ?? line.getAttribute("name"),
        bounds = raw(line);
      if (
        !id ||
        actors.has(id) ||
        !ink.has(line) ||
        !bounds ||
        !same(bounds.left, bounds.right) ||
        bounds.bottom <= bounds.top
      )
        return false;
      actors.set(id, bounds);
    }
    if (
      actors.size !== parsed.participants.length ||
      [...actors.entries()]
        .sort((a, b) => a[1].left - b[1].left)
        .some(([id], index) => id !== parsed.participants[index])
    )
      return false;

    const activations = [
      ...svg.querySelectorAll<SVGRectElement>('rect[class^="activation"]'),
    ];
    if (activations.length !== parsed.activations) return false;
    const activeBoxes = activations.map((rect) => {
      const actual = raw(rect),
        occupied = ink.get(rect);
      if (!actual || !occupied) throw Error("unmeasured activation");
      return { actual, occupied };
    });
    const groups = [
      ...svg.querySelectorAll<SVGGElement>('g[data-et="control-structure"]'),
    ];
    if (groups.length !== parsed.frames.length) return false;
    const frames = new Map<
      string,
      { bounds: SequenceMessageBox; divisions: number[] }
    >();
    for (const group of groups) {
      const id = group.getAttribute("data-id"),
        expected = parsed.frames.find((frame) => frame.id === id);
      if (!id || !expected || frames.has(id)) return false;
      const own = <T extends Element>(selector: string): T[] =>
        [...group.querySelectorAll<T>(selector)].filter(
          (element) =>
            element.closest('g[data-et="control-structure"]') === group,
        );
      const labels = own<SVGTextElement>("text.labelText"),
        conditions = own<SVGTextElement>("text.loopText,text.sectionTitle");
      if (
        labels.length !== 1 ||
        compact(labels[0].textContent ?? "") !== expected.kind ||
        compact(conditions.map((text) => text.textContent ?? "").join("")) !==
          compact(
            expected.conditions
              .map(
                (condition) => `[${condition.replace(/<br\s*\/?\s*>/giu, "")}]`,
              )
              .join(""),
          )
      )
        return false;
      const lines = own<SVGLineElement>("line.loopLine").map((line) => {
        const bounds = raw(line);
        if (!bounds || !ink.has(line)) throw Error("unmeasured control frame");
        return bounds;
      });
      const horizontal = lines
        .filter((line) => same(line.top, line.bottom) && line.right > line.left)
        .sort((a, b) => a.top - b.top);
      const vertical = lines.filter(
        (line) => same(line.left, line.right) && line.bottom > line.top,
      );
      if (
        horizontal.length !== expected.conditions.length + 1 ||
        vertical.length !== 2 ||
        lines.length !== horizontal.length + vertical.length
      )
        return false;
      const bounds = combine(lines);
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
        return false;
      frames.set(id, { bounds, divisions: horizontal.map((line) => line.top) });
    }

    const events = [
      ...svg.querySelectorAll<SVGGraphicsElement>('[data-et="message"]'),
    ];
    const allRows = [
      ...svg.querySelectorAll<SVGTextElement>("text.messageText"),
    ];
    if (events.length !== parsed.messages.length || allRows.length > 256)
      return false;
    const seen = new Set<SVGTextElement>();
    const targets: {
      rows: SVGTextElement[];
      bounds: SequenceMessageBox;
      lane: SelfLane;
    }[] = [];
    const view = svg.viewBox.baseVal;
    if (
      ![view.x, view.y, view.width, view.height].every(Number.isFinite) ||
      view.width <= 0 ||
      view.height <= 0
    )
      return false;
    for (const [index, event] of events.entries()) {
      const expected = parsed.messages[index];
      if (
        event.getAttribute("data-id") !== expected.id ||
        event.getAttribute("data-from") !== expected.from ||
        event.getAttribute("data-to") !== expected.to ||
        !event.matches(
          `line.messageLine${expected.arrow.startsWith("--") ? 1 : 0},path.messageLine${expected.arrow.startsWith("--") ? 1 : 0}`,
        ) ||
        !ink.has(event)
      )
        return false;
      const rows: SVGTextElement[] = [];
      let sibling = event.previousElementSibling;
      while (sibling?.matches("text.messageText")) {
        rows.unshift(sibling as SVGTextElement);
        sibling = sibling.previousElementSibling;
      }
      if (
        !rows.length ||
        rows.some(
          (row) =>
            seen.has(row) ||
            !ink.has(row) ||
            row.children.length ||
            ["x", "y"].some((name) => {
              const value = row.getAttribute(name);
              return (
                !value ||
                !/^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/iu.test(
                  value.trim(),
                ) ||
                !Number.isFinite(Number(value))
              );
            }),
        ) ||
        compact(rows.map((row) => row.textContent ?? "").join("")) !==
          compact(expected.text)
      )
        return false;
      for (const row of rows) seen.add(row);
      if (expected.from !== expected.to) continue;
      if (
        event.localName !== "path" ||
        !sequenceHeightSelfCurve(event.getAttribute("d") ?? "")
      )
        return false;
      const startMarker = event.getAttribute("marker-start"),
        endMarker = event.getAttribute("marker-end");
      if (startMarker && startMarker !== "none") return false;
      let markerPath: string | null = null;
      if (endMarker && endMarker !== "none") {
        const id = /^url\(#([^\s)]+)\)$/u.exec(endMarker)?.[1];
        const marker = [
          ...svg.querySelectorAll<SVGMarkerElement>("marker"),
        ].find((item) => item.id === id);
        if (
          marker?.children.length !== 1 ||
          marker.firstElementChild?.localName !== "path"
        )
          return false;
        markerPath = marker.firstElementChild.getAttribute("d");
        if (!markerPath) return false;
      }
      if (!sequenceSelfMarkerMatches(expected.arrow, markerPath)) return false;
      const transform = matrix(event),
        curve = raw(event);
      if (!transform || !curve) return false;
      const geometry = event as SVGGeometryElement;
      const start = geometry.getPointAtLength(0),
        end = geometry.getPointAtLength(geometry.getTotalLength());
      const origin = start.x * transform.a + transform.e;
      const startY = start.y * transform.d + transform.f,
        endY = end.y * transform.d + transform.f;
      if (
        !same(origin, end.x * transform.a + transform.e) ||
        endY <= startY ||
        !same(origin, curve.left)
      )
        return false;
      const actor = actors.get(expected.from);
      if (!actor || curve.top < actor.top || curve.bottom > actor.bottom)
        return false;
      const stockOwnedInset =
        enableStockInactiveInset &&
        expected.active === 0 &&
        expected.arrow === "->>" &&
        expected.frames.length > 0 &&
        rows.length === 1 &&
        /^[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]{3,12}$/u.test(
          expected.text,
        ) &&
        rows[0].textContent === expected.text &&
        rows[0].getAttribute("text-anchor") === "middle" &&
        getComputedStyle(rows[0]).textAnchor === "middle" &&
        !event.hasAttribute("transform") &&
        !rows[0].hasAttribute("transform") &&
        transform.a === 1 &&
        transform.e === 0 &&
        matrix(rows[0])?.a === 1 &&
        matrix(rows[0])?.e === 0 &&
        same(Number(rows[0].getAttribute("x")), origin) &&
        sequenceInactiveInsetStockPath(
          event.getAttribute("d") ?? "",
          actor.left,
        );
      const owner =
        expected.active > 0
          ? activeBoxes.some(
              ({ actual }) =>
                same(actual.right, origin) &&
                same(
                  actual.right - actor.left,
                  (expected.active * (actual.right - actual.left)) / 2,
                ) &&
                actual.right > actor.left &&
                actual.top <= startY &&
                actual.bottom >= endY,
            )
          : same(origin, actor.left) || stockOwnedInset;
      if (!owner) return false;
      const bounds = combine(
        rows.map((row) => ink.get(row) as SequenceMessageBox),
      );
      // Do not move another label merely because it shares the native inset.
      // It must visibly cross this call's actual owning participant line.
      if (
        stockOwnedInset &&
        !(bounds.left + 0.25 < actor.left && bounds.right - 0.25 > actor.left)
      )
        continue;
      const position = parsed.participants.indexOf(expected.from);
      const next = actors.get(parsed.participants[position + 1]);
      const lane = {
        origin,
        right: Math.min(next?.left ?? view.x + view.width, view.x + view.width),
        curveRight: curve.right,
        ...(stockOwnedInset ? { stockInsetLeadingEdge: true } : {}),
      };
      let admissible = true;
      for (const [id, frame] of frames) {
        const membership = expected.frames.find((item) => item.id === id);
        if (membership) {
          const top = frame.divisions[membership.branch],
            bottom = frame.divisions[membership.branch + 1];
          if (
            top === undefined ||
            bottom === undefined ||
            curve.left < frame.bounds.left - 0.04 ||
            curve.right > frame.bounds.right + 0.04 ||
            curve.top < top ||
            curve.bottom > bottom ||
            bounds.top < top ||
            bounds.bottom > bottom
          ) {
            admissible = false;
            break;
          }
          lane.origin = Math.max(lane.origin, frame.bounds.left);
          lane.right = Math.min(lane.right, frame.bounds.right);
        } else if (
          bounds.bottom > frame.bounds.top &&
          bounds.top < frame.bounds.bottom
        ) {
          if (bounds.right <= frame.bounds.left)
            lane.right = Math.min(lane.right, frame.bounds.left);
          else if (bounds.left >= frame.bounds.right)
            lane.origin = Math.max(lane.origin, frame.bounds.right);
          else {
            admissible = false;
            break;
          }
        }
      }
      if (!admissible) continue;
      // Only a real contact makes this an improvement candidate. Existing
      // clear text keeps its exact coordinates even if it could be centred.
      const rowSet = new Set<SVGGraphicsElement>(rows);
      if (
        ![...ink.entries()].some(
          ([element, item]) => !rowSet.has(element) && overlaps(bounds, item),
        ) &&
        !markerInk.some((item) => overlaps(bounds, item))
      )
        continue;
      targets.push({ rows, bounds, lane });
    }
    if (seen.size !== allRows.length || !targets.length) return false;

    const planned: {
      rows: SVGTextElement[];
      lane: SelfLane;
    }[] = [];
    const changes: { row: SVGTextElement; x: number }[] = [];
    for (const target of targets) {
      const rowSet = new Set<SVGGraphicsElement>(target.rows);
      const obstacles = [...ink.entries()]
        .filter(([element]) => !rowSet.has(element))
        .map(([, bounds]) => bounds)
        .concat(markerInk);
      const dx = planSequenceSelfMessageShift(
        target.bounds,
        target.lane,
        obstacles,
      );
      if (dx === undefined || dx < 0.001) continue;
      for (const row of target.rows) {
        const x = row.getAttribute("x"),
          transform = matrix(row),
          before = ink.get(row);
        if (
          row.children.length ||
          !x ||
          !/^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/iu.test(x.trim()) ||
          !Number.isFinite(Number(x)) ||
          !transform ||
          !before
        )
          return false;
        changes.push({ row, x: Number(x) + dx / transform.a });
        ink.set(row, {
          ...before,
          left: before.left + dx,
          right: before.right + dx,
        });
      }
      planned.push({ rows: target.rows, lane: target.lane });
    }
    if (!changes.length) return false;
    for (const container of [svg, ...svg.querySelectorAll("g,marker")])
      styles.set(container, appearance(container));
    original = svg.innerHTML;
    const expectation = svg.cloneNode(true) as SVGSVGElement;
    const copiedRows = [
      ...expectation.querySelectorAll<SVGTextElement>("text.messageText"),
    ];
    for (const change of changes)
      copiedRows[allRows.indexOf(change.row)].setAttribute(
        "x",
        String(change.x),
      );
    for (const change of changes)
      change.row.setAttribute("x", String(change.x));
    if (svg.outerHTML !== expectation.outerHTML)
      throw Error("self-message changed more than its label x");
    const afterInk = new Map<SVGGraphicsElement, SequenceMessageBox>();
    for (const [element, expected] of ink) {
      const after = box(element);
      if (
        !after ||
        (Object.keys(expected) as (keyof SequenceMessageBox)[]).some(
          (key) => !same(after[key], expected[key]),
        )
      )
        throw Error(
          "self-message or surrounding geometry changed unexpectedly",
        );
      afterInk.set(element, after);
    }
    for (const [element, before] of styles)
      if (appearance(element) !== before)
        throw Error("self-message appearance changed unexpectedly");
    for (const target of planned) {
      const rowSet = new Set<SVGGraphicsElement>(target.rows);
      const bounds = combine(
        target.rows.map((row) => afterInk.get(row) as SequenceMessageBox),
      );
      const obstacles = [...afterInk.entries()]
        .filter(([element]) => !rowSet.has(element))
        .map(([, item]) => item)
        .concat(markerInk);
      const remaining = planSequenceSelfMessageShift(
        bounds,
        target.lane,
        obstacles,
      );
      if (remaining === undefined || Math.abs(remaining) > 0.04)
        throw Error("self-message text did not clear visible ink");
    }
    return true;
  } catch {
    if (original !== undefined) svg.innerHTML = original;
    return false;
  }
}

export function planSequenceSelfMessageShift(
  label: SequenceMessageBox,
  lane: SelfLane,
  obstacles: SequenceMessageBox[],
): number | undefined {
  if (
    ![lane.origin, lane.right, lane.curveRight].every(Number.isFinite) ||
    lane.right <= lane.origin ||
    lane.curveRight <= lane.origin
  )
    return;
  const width = label.right - label.left;
  return planSequenceMessageShift(
    label,
    {
      // Keep the whole label beside its own participant and keep its centre
      // above the unchanged curve. A known native inactive inset can
      // instead start above it and read to the right, without widening the
      // curve or changing neighbouring lifelines or the original time row.
      // Never use an empty lane to its left.
      left: Math.max(label.left, lane.origin + 2.25),
      right: Math.min(
        lane.right - 2.25,
        lane.curveRight +
          (lane.stockInsetLeadingEdge ? width - 2.25 : width / 2),
      ),
    },
    obstacles,
    2.25,
  );
}
