import { sequenceAnalysisLines } from "./native-sequence-activation";
import { sequenceCaptionsAvoidSequenceInk } from "./native-sequence-caption-ink";
import type { PaperInput } from "./paper";

export interface SequenceHeightBand {
  top: number;
  bottom: number;
}
export interface SequenceHeightCut {
  start: number;
  end: number;
  removed: number;
}
export interface SequenceHeightPlan {
  beforeHeight: number;
  afterHeight: number;
  requestedHeight: number;
  limited: boolean;
  minimumGap: number;
  cuts: SequenceHeightCut[];
}

function mergedSequenceHeightBands(
  top: number,
  height: number,
  bands: SequenceHeightBand[],
): SequenceHeightBand[] | undefined {
  if (
    ![top, height].every(Number.isFinite) ||
    height <= 0 ||
    bands.length < 2 ||
    bands.length > 2048 ||
    bands.some(
      (band) =>
        ![band.top, band.bottom].every(Number.isFinite) ||
        band.bottom < band.top ||
        band.top < top ||
        band.bottom > top + height,
    )
  )
    return;
  const merged: SequenceHeightBand[] = [];
  for (const band of [...bands].sort((a, b) => a.top - b.top)) {
    const previous = merged.at(-1);
    if (previous && previous.bottom >= band.top)
      previous.bottom = Math.max(previous.bottom, band.bottom);
    else merged.push({ ...band });
  }
  return merged;
}

export function planSequenceHeight(
  top: number,
  height: number,
  bands: SequenceHeightBand[],
  targetHeight: number,
  minimumGap: number,
  allowPartial = false,
): SequenceHeightPlan | undefined {
  if (
    ![targetHeight, minimumGap].every(Number.isFinite) ||
    targetHeight <= 0 ||
    minimumGap <= 0 ||
    height - targetHeight < 0.25
  )
    return;
  const merged = mergedSequenceHeightBands(top, height, bands);
  if (!merged) return;
  const gaps = merged.slice(1).map((band, index) => ({
    start: merged[index].bottom,
    end: band.top,
    capacity: Math.max(0, band.top - merged[index].bottom - minimumGap),
  }));
  const available = gaps.reduce((sum, gap) => sum + gap.capacity, 0);
  const needed = height - targetHeight;
  if (
    !Number.isFinite(available) ||
    available < 0.25 ||
    (!allowPartial && available < needed)
  )
    return;
  const removed = Math.min(needed, available);
  return {
    beforeHeight: height,
    afterHeight: height - removed,
    requestedHeight: targetHeight,
    limited: removed < needed,
    minimumGap,
    cuts: gaps
      .filter((gap) => gap.capacity > 0)
      .map((gap) => ({
        start: gap.start,
        end: gap.end,
        removed: (removed * gap.capacity) / available,
      })),
  };
}

/** Caption reflow can replace many narrow rows with a short label, while the
 * original renderer keeps the old heading height. Only an empty band directly
 * following a recovered caption is eligible. A gap above six text ems becomes
 * three ems; normal event spacing and complete authored row blocks stay intact.
 * The supplied minimum gap is the same half-em used by paper-fit compaction. */
export function planSequenceCaptionSpace(
  top: number,
  height: number,
  bands: SequenceHeightBand[],
  captionEnds: number[],
  minimumGap: number,
): SequenceHeightPlan | undefined {
  const threshold = minimumGap * 12;
  const retainedGap = minimumGap * 6;
  if (
    !Number.isFinite(threshold) ||
    minimumGap <= 0 ||
    !captionEnds.length ||
    captionEnds.length > 2048 ||
    captionEnds.some(
      (end) => !Number.isFinite(end) || end < top || end > top + height,
    )
  )
    return;
  const merged = mergedSequenceHeightBands(top, height, bands);
  if (!merged) return;
  const cuts: SequenceHeightCut[] = [];
  for (const [index, band] of merged.slice(1).entries()) {
    const start = merged[index].bottom;
    const end = band.top;
    if (
      end - start > threshold + 0.25 &&
      captionEnds.some((captionEnd) => Math.abs(captionEnd - start) <= 0.04)
    )
      cuts.push({ start, end, removed: end - start - retainedGap });
  }
  if (!cuts.length) return;
  const afterHeight = height - cuts.reduce((sum, cut) => sum + cut.removed, 0);
  return {
    beforeHeight: height,
    afterHeight,
    requestedHeight: afterHeight,
    limited: false,
    minimumGap: retainedGap,
    cuts,
  };
}
/** Empty bands may shrink. Every occupied band keeps unit slope, and all
 * endpoints use this one continuous, strictly increasing map. */
export function sequenceHeightY(plan: SequenceHeightPlan, y: number): number {
  return (
    y -
    plan.cuts.reduce(
      (sum, cut) =>
        sum +
        (y <= cut.start
          ? 0
          : y >= cut.end
            ? cut.removed
            : (cut.removed * (y - cut.start)) / (cut.end - cut.start)),
      0,
    )
  );
}
export function sequenceHeightSource(source: string):
  | {
      participants: string[];
      messages: { from: string; to: string }[];
      frames: number;
      activations: number;
      conditions?: string[][];
    }
  | undefined {
  // Authored condition rows are admitted only when their complete block can
  // be bound to the measured SVG. Other markup remains outside this adapter.
  if (
    source.length > 16384 ||
    /[;<]|&(?:#\w+|\w+);|#\d+;|%%\s*\{/u.test(
      source.replace(/<br\s*\/?\s*>/giu, ""),
    )
  )
    return;
  const lines = sequenceAnalysisLines(source).filter(
    (line) => line && !line.startsWith("%%"),
  );
  if (lines.shift() !== "sequenceDiagram" || lines.length > 512) return;
  const participants: string[] = [];
  const messages: { from: string; to: string }[] = [];
  const stack: string[] = [];
  const active = new Map<string, number>();
  const conditions: string[][] = [];
  let frames = 0;
  let activations = 0;
  let eventsStarted = false;
  for (const line of lines) {
    const actor = /^participant\s+([A-Za-z_][\w-]*)(?:\s+as\s+.+)?$/u.exec(
      line,
    );
    if (actor) {
      if (
        eventsStarted ||
        participants.includes(actor[1]) ||
        /<br\s*\/?\s*>/iu.test(line)
      )
        return;
      participants.push(actor[1]);
      continue;
    }
    eventsStarted = true;
    const message =
      /^([A-Za-z_][\w-]*?)\s*(?:-->>|->>|-->|->|--x|-x|--\)|-\))\s*([A-Za-z_][\w-]*)\s*:\s*\S.*$/u.exec(
        line,
      );
    if (message) {
      const [, from, to] = message;
      if (
        !participants.includes(from) ||
        !participants.includes(to) ||
        /<br\s*\/?\s*>/iu.test(line)
      )
        return;
      messages.push({ from, to });
      continue;
    }
    const life = /^(activate|deactivate)\s+(\S+)$/u.exec(line);
    if (life) {
      if (!participants.includes(life[2])) return;
      const next =
        (active.get(life[2]) ?? 0) + (life[1] === "activate" ? 1 : -1);
      if (next < 0 || next > 8) return;
      active.set(life[2], next);
      if (life[1] === "activate") activations += 1;
      continue;
    }
    const frame = /^(alt|opt|loop|par|critical|break)\s+(\S.*)$/u.exec(line);
    if (frame) {
      stack.push(frame[1]);
      frames += 1;
      conditions.push(`[${frame[2]}]`.split(/<br\s*\/?\s*>/iu));
      if (stack.length > 12) return;
      continue;
    }
    const branch = /^(else|and|option)(?:\s+(.*))?$/u.exec(line);
    if (branch) {
      const parent = { else: "alt", and: "par", option: "critical" }[branch[1]];
      if (stack.at(-1) !== parent) return;
      conditions.push(`[${branch[2] ?? ""}]`.split(/<br\s*\/?\s*>/iu));
      continue;
    }
    if (line === "end") {
      if (!stack.pop()) return;
      continue;
    }
    return;
  }
  if (
    participants.length < 2 ||
    participants.length > 12 ||
    !messages.length ||
    stack.length ||
    [...active.values()].some((count) => count !== 0)
  )
    return;
  return {
    participants,
    messages,
    frames,
    activations,
    ...(conditions.some((rows) => rows.length > 1) ? { conditions } : {}),
  };
}

/** Mermaid's known self-message is one absolute cubic returning to the same
 * lifeline below its start. The complete curve moves rigidly; no control point
 * or arrow tangent is rewritten. Additional segments are not guessed. */
export function sequenceHeightSelfCurve(path: string): boolean {
  if (path.length > 512) return false;
  const match = /^M\s+([^MC]+)\s+C\s+([^MC]+)$/u.exec(path.trim());
  if (!match) return false;
  const numeric = /^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/iu;
  const read = (part: string) => {
    const text = part.trim();
    if (!text || /^,|,$|,\s*,/u.test(text)) return [];
    const tokens = text.split(/[\s,]+/u);
    return tokens.every((token) => numeric.test(token))
      ? tokens.map(Number)
      : [];
  };
  const start = read(match[1]);
  const curve = read(match[2]);
  if (
    start.length !== 2 ||
    curve.length !== 6 ||
    ![...start, ...curve].every(Number.isFinite)
  )
    return false;
  const [x, y] = start;
  const [x1, y1, x2, y2, endX, endY] = curve;
  return x === endX && y < endY && x1 === x2 && x1 > x && y1 <= y && y2 >= endY;
}

interface HeightBox {
  x: number;
  y: number;
  width: number;
  height: number;
}
interface HeightShape {
  element: SVGGraphicsElement;
  matrix: DOMMatrix;
  box: HeightBox;
  mode: "rigid" | "line" | "rect";
  anchorY?: number;
}

function simpleTransform(element: Element): boolean {
  const value = element.getAttribute("transform");
  if (value === null) return true;
  if (
    !/^(?:\s*(?:translate|scale|matrix)\(\s*[-+\d.eE,\s]+\)\s*)+$/u.test(value)
  )
    return false;
  for (const match of value.matchAll(/(translate|scale|matrix)\(([^)]*)\)/gu)) {
    const text = match[2].trim();
    if (!text || /^,|,$|,\s*,/u.test(text)) return false;
    const values = text.split(/[\s,]+/u).map(Number);
    if (!values.every(Number.isFinite)) return false;
    if (match[1] === "matrix") {
      if (
        values.length !== 6 ||
        values[1] !== 0 ||
        values[2] !== 0 ||
        values[0] <= 0 ||
        values[0] !== values[3]
      )
        return false;
    } else if (values.length < 1 || values.length > 2) return false;
    else if (
      match[1] === "scale" &&
      (values[0] <= 0 || (values.length === 2 && values[0] !== values[1]))
    )
      return false;
  }
  return true;
}

function axisMatrix(svg: SVGSVGElement, element: SVGGraphicsElement) {
  const root = svg.getScreenCTM();
  const own = element.getScreenCTM();
  if (!root || !own) return;
  const matrix = root.inverse().multiply(own);
  if (
    ![matrix.a, matrix.b, matrix.c, matrix.d, matrix.e, matrix.f].every(
      Number.isFinite,
    ) ||
    matrix.a <= 0 ||
    matrix.d <= 0 ||
    Math.abs(matrix.a - matrix.d) > 0.00001 ||
    Math.abs(matrix.b) > 0.00001 ||
    Math.abs(matrix.c) > 0.00001
  )
    return;
  return matrix;
}

function rootBox(
  element: SVGGraphicsElement,
  matrix: DOMMatrix,
): HeightBox | undefined {
  const box = element.getBBox();
  if (
    ![box.x, box.y, box.width, box.height].every(Number.isFinite) ||
    box.width < 0 ||
    box.height < 0
  )
    return;
  return {
    x: box.x * matrix.a + matrix.e,
    y: box.y * matrix.d + matrix.f,
    width: box.width * matrix.a,
    height: box.height * matrix.d,
  };
}

function numberAttribute(element: Element, name: string) {
  const text = element.getAttribute(name);
  if (
    text === null ||
    !/^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?(?:px)?$/iu.test(text)
  )
    return;
  const value = Number.parseFloat(text);
  return Number.isFinite(value) ? value : undefined;
}

function plainStyle(element: SVGGraphicsElement): boolean {
  const style = getComputedStyle(element);
  return (
    [style.filter, style.clipPath, style.mask, style.vectorEffect].every(
      (value) => !value || value === "none",
    ) &&
    !(style.transform !== "none" && !element.hasAttribute("transform")) &&
    !element.hasAttribute("clip-path") &&
    !element.hasAttribute("mask") &&
    !element.hasAttribute("filter")
  );
}

/** Referenced marker ink is part of its message's rigid band. Unknown marker
 * coordinate systems are refused, so path ink cannot escape a guessed box. */
function markerPad(
  svg: SVGSVGElement,
  element: SVGGraphicsElement,
  stroke: number,
  rotates = false,
) {
  let pad = 0;
  for (const attribute of ["marker-start", "marker-mid", "marker-end"]) {
    const value = element.getAttribute(attribute);
    if (!value || value === "none") continue;
    const reference = /^url\(#([^\s)]+)\)$/u.exec(value);
    if (!reference) return;
    const marker = [...svg.querySelectorAll<SVGMarkerElement>("marker")].find(
      (item) => item.id === reference[1],
    );
    if (
      !marker ||
      marker.hasAttribute("viewBox") ||
      marker.hasAttribute("transform") ||
      !["auto", "auto-start-reverse"].includes(
        marker.getAttribute("orient") ?? "",
      ) ||
      !["userSpaceOnUse", "strokeWidth"].includes(
        marker.getAttribute("markerUnits") ?? "strokeWidth",
      )
    )
      return;
    const refY = numberAttribute(marker, "refY");
    const refX = numberAttribute(marker, "refX");
    if (refY === undefined || (rotates && refX === undefined)) return;
    const children = [...marker.children];
    if (!children.length || children.length > 8) return;
    const units =
      marker.getAttribute("markerUnits") === "userSpaceOnUse" ? 1 : stroke;
    for (const child of children) {
      if (
        !["path", "polygon", "polyline", "circle", "ellipse", "line"].includes(
          child.localName,
        ) ||
        child.hasAttribute("transform") ||
        !plainStyle(child as SVGGraphicsElement)
      )
        return;
      const graphic = child as SVGGraphicsElement;
      const box = graphic.getBBox();
      const style = getComputedStyle(graphic);
      const rule =
        style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth);
      const join =
        style.strokeLinejoin === "miter"
          ? Number.parseFloat(style.strokeMiterlimit)
          : 1;
      if (
        ![box.x, box.y, box.width, box.height, rule, join, units].every(
          Number.isFinite,
        )
      )
        return;
      const spread = (rule * Math.max(1, join)) / 2;
      const vertical =
        Math.max(Math.abs(box.y - refY), Math.abs(box.y + box.height - refY)) +
        spread;
      // A self-message has a slanted tangent. Its unchanged marker can rotate
      // at either endpoint; the corner radius encloses its ink at every angle.
      const extent = rotates
        ? Math.hypot(
            Math.max(
              Math.abs(box.x - (refX as number)),
              Math.abs(box.x + box.width - (refX as number)),
            ) + spread,
            vertical,
          )
        : vertical;
      pad = Math.max(pad, extent * units);
    }
  }
  return pad;
}

/** Bind every condition to its source order before treating authored rows as
 * one rigid block. In WebKit an empty row has no ink box, so it shares the
 * block's movement anchor instead of using its synthetic (0, 0) box. */
function protectAuthoredConditions(
  svg: SVGSVGElement,
  source: NonNullable<ReturnType<typeof sequenceHeightSource>>,
  shapes: HeightShape[],
  bands: SequenceHeightBand[],
) {
  if (!source.conditions) return true;
  const compact = (text: string) => text.replace(/[\s\u200b]/gu, "");
  const byElement = new Map(shapes.map((shape) => [shape.element, shape]));
  const groups: HeightShape[][] = [];
  for (const frame of svg.querySelectorAll('g[data-et="control-structure"]')) {
    let group: HeightShape[] | undefined;
    for (const text of frame.querySelectorAll<SVGTextElement>(
      "text.loopText,text.sectionTitle",
    )) {
      if (text.closest('g[data-et="control-structure"]') !== frame) continue;
      const shape = byElement.get(text);
      const value = compact(text.textContent ?? "");
      if (!shape) return false;
      if (value.startsWith("[")) {
        if (group) return false;
        group = [];
      }
      if (!group) return false;
      group.push(shape);
      if (value.endsWith("]")) {
        groups.push(group);
        group = undefined;
      }
    }
    if (group) return false;
  }
  const visible = (group: HeightShape[]) =>
    group.filter((shape) => compact(shape.element.textContent ?? ""));
  const top = (group: HeightShape[]) =>
    Math.min(...visible(group).map((shape) => shape.box.y));
  groups.sort((a, b) => top(a) - top(b));
  if (groups.length !== source.conditions.length) return false;
  for (const [index, group] of groups.entries()) {
    const rows = source.conditions[index];
    const rendered = group.map((shape) =>
      compact(shape.element.textContent ?? ""),
    );
    if (rendered.join("") !== compact(rows.join(""))) return false;
    if (rows.length <= 1) continue;
    if (
      rows.length !== group.length ||
      rows.some((row, rowIndex) => compact(row) !== rendered[rowIndex])
    )
      return false;
    const first = top(group);
    const last = Math.max(
      ...visible(group).map((shape) => shape.box.y + shape.box.height),
    );
    if (!Number.isFinite(first) || !Number.isFinite(last) || first >= last)
      return false;
    bands.push({ top: first, bottom: last });
    for (const shape of group) shape.anchorY = first;
  }
  return shapes.every(
    (shape) =>
      shape.element.getAttribute("data-zg-sequence-blank") !== "normalized" ||
      shape.anchorY !== undefined,
  );
}

function heightShapes(
  svg: SVGSVGElement,
  source: NonNullable<ReturnType<typeof sequenceHeightSource>>,
) {
  const participants = [...svg.querySelectorAll('g[data-et="participant"]')];
  const messages = [...svg.querySelectorAll('[data-et="message"]')];
  const activations = [...svg.querySelectorAll('rect[class^="activation"]')];
  if (
    participants.length !== source.participants.length ||
    participants.some(
      (element) =>
        !source.participants.includes(element.getAttribute("data-id") ?? ""),
    ) ||
    new Set(participants.map((element) => element.getAttribute("data-id")))
      .size !== participants.length ||
    messages.length !== source.messages.length ||
    messages.some((element) => !element.getAttribute("data-id")) ||
    new Set(messages.map((element) => element.getAttribute("data-id"))).size !==
      messages.length ||
    messages.some(
      (element, index) =>
        element.getAttribute("data-from") !== source.messages[index].from ||
        element.getAttribute("data-to") !== source.messages[index].to,
    ) ||
    activations.length !== source.activations ||
    svg.querySelectorAll('g[data-et="control-structure"]').length !==
      source.frames
  )
    return;
  const elements = [...svg.querySelectorAll<SVGGraphicsElement>("*")].filter(
    (element) => !element.closest("defs,marker"),
  );
  if (elements.length > 2048) return;
  const shapes: HeightShape[] = [];
  const bands: SequenceHeightBand[] = [];
  const captionEnds: number[] = [];
  let minimumFont = Infinity;
  for (const element of elements) {
    if (["style", "title", "desc"].includes(element.localName)) continue;
    if (!simpleTransform(element) || !plainStyle(element)) return;
    if (element.localName === "g") {
      if (!axisMatrix(svg, element)) return;
      continue;
    }
    if (element.localName === "tspan") {
      if (
        !element.closest("text") ||
        element.hasAttribute("transform") ||
        element.hasAttribute("rotate")
      )
        return;
      continue;
    }
    const matrix = axisMatrix(svg, element);
    if (!matrix) return;
    const box = rootBox(element, matrix);
    if (!box) return;
    const className = element.getAttribute("class") ?? "";
    let mode: HeightShape["mode"] = "rigid";
    if (element.localName === "text") {
      if (
        !/^(?:actor(?: actor-(?:top|bottom|box))?|messageText|labelText|loopText|sectionTitle)$/u.test(
          className,
        ) ||
        element.hasAttribute("rotate")
      )
        return;
      const font =
        Number.parseFloat(getComputedStyle(element).fontSize) * matrix.d;
      if (!Number.isFinite(font) || font <= 0) return;
      minimumFont = Math.min(minimumFont, font);
    } else if (element.localName === "line") {
      const values = ["x1", "y1", "x2", "y2"].map((name) =>
        numberAttribute(element, name),
      );
      if (values.some((value) => value === undefined)) return;
      const [x1, y1, x2, y2] = values as number[];
      if (
        /^actor-line(?: \d+)?$/u.test(className) ||
        (className === "loopLine" && x1 === x2)
      ) {
        if (x1 !== x2 || y1 >= y2) return;
        mode = "line";
      } else if (
        (className === "loopLine" || /^messageLine[01]$/u.test(className)) &&
        y1 === y2 &&
        x1 !== x2
      ) {
        if (
          className.startsWith("messageLine") &&
          (element.getAttribute("data-et") !== "message" ||
            element.getAttribute("data-from") ===
              element.getAttribute("data-to"))
        )
          return;
      } else return;
    } else if (element.localName === "path") {
      if (
        !/^messageLine[01]$/u.test(className) ||
        element.getAttribute("data-et") !== "message" ||
        !element.getAttribute("data-from") ||
        element.getAttribute("data-from") !== element.getAttribute("data-to") ||
        !sequenceHeightSelfCurve(element.getAttribute("d") ?? "")
      )
        return;
    } else if (element.localName === "rect") {
      if (
        ["x", "y", "width", "height"].some(
          (name) => numberAttribute(element, name) === undefined,
        ) ||
        box.width <= 0 ||
        box.height <= 0
      )
        return;
      if (
        /^activation\d*$/u.test(className) ||
        element.getAttribute("data-zg-role") === "paper"
      )
        mode = "rect";
      else if (
        !/^actor(?: actor-(?:top|bottom))?$/u.test(className) &&
        !element.hasAttribute("data-zg-sequence-caption-background")
      )
        return;
    } else if (element.localName === "polygon") {
      if (className !== "labelBox") return;
    } else return;
    const style = getComputedStyle(element);
    const stroke =
      style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth);
    const join =
      style.strokeLinejoin === "miter"
        ? Number.parseFloat(style.strokeMiterlimit)
        : 1;
    if (
      !Number.isFinite(stroke) ||
      stroke < 0 ||
      !Number.isFinite(join) ||
      join < 1
    )
      return;
    const paintPad = (stroke * Math.max(1, join)) / 2;
    if (mode === "rigid") {
      const marker = markerPad(
        svg,
        element,
        stroke,
        element.localName === "path",
      );
      if (marker === undefined) return;
      const pad = Math.max(1, paintPad, marker) * matrix.d;
      if (element.getAttribute("data-zg-sequence-blank") === "normalized") {
        if (!source.conditions || element.textContent !== "\u200b") return;
      } else {
        const bottom = box.y + box.height + pad;
        bands.push({ top: box.y - pad, bottom });
        if (
          (element.localName === "text" &&
            /^(?:loopText|sectionTitle)$/u.test(className) &&
            element.hasAttribute("data-zg-sequence-caption")) ||
          element.hasAttribute("data-zg-sequence-caption-background")
        )
          captionEnds.push(bottom);
      }
    } else if (element.getAttribute("data-zg-role") !== "paper") {
      // Horizontal caps of activations and visible vertical endpoints have
      // ink even though their long sides can follow the map. Preserve the
      // cap's entire stroke band so two ordered endpoints cannot newly touch.
      const pad = Math.max(1, paintPad) * matrix.d;
      const view = svg.viewBox.baseVal;
      for (const y of [box.y, box.y + box.height]) {
        if (y - pad >= view.y && y + pad <= view.y + view.height)
          bands.push({ top: y - pad, bottom: y + pad });
      }
    }
    shapes.push({ element, matrix, box, mode });
  }
  if (!Number.isFinite(minimumFont) || shapes.length < 4) return;
  if (!protectAuthoredConditions(svg, source, shapes, bands)) return;
  return {
    shapes,
    bands,
    captionEnds,
    minimumGap: Math.max(4, minimumFont / 2),
  };
}

/** Fit a known sequence drawing by removing only measured empty horizontal
 * strips. Type, arrowheads and all horizontal geometry retain their shape;
 * vertical lifelines, activation spans and frame edges share one Y map.
 * Authored condition rows move as one block; known self-message curves keep
 * their complete shape. Unknown paint and touching captions leave SVG intact.
 * A capacity-limited plan records its unmet target; the ordinary native paper
 * gate decides whether that bounded candidate fits at the requested type floor.
 * Automatic layout can also remove excessive whitespace left by caption reflow,
 * even when the drawing already fits. The default remains fit-only behavior. */
export function compactSequenceHeight(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
  options: { trimExcessiveCaptionSpace?: boolean } = {},
): SequenceHeightPlan | undefined {
  const parsed = sequenceHeightSource(source);
  if (
    !parsed ||
    ![paper.widthPt, paper.heightPt, paper.plannedScale].every(
      (value) => Number.isFinite(value) && value > 0,
    )
  )
    return;
  const original = svg.innerHTML;
  const originalBox = svg.getAttribute("viewBox");
  const originalHeightMark = svg.getAttribute("data-zg-sequence-height");
  let changed = false;
  try {
    // The viewport itself is the paper coordinate system. A root transform or
    // filter would change its physical interpretation rather than merely move
    // a known child shape, so do not compact that drawing.
    if (svg.hasAttribute("transform") || !plainStyle(svg)) return;
    const view = svg.viewBox.baseVal;
    const viewport = {
      x: view.x,
      y: view.y,
      width: view.width,
      height: view.height,
    };
    if (
      ![viewport.x, viewport.y, viewport.width, viewport.height].every(
        Number.isFinite,
      ) ||
      viewport.width <= 0 ||
      viewport.height <= 0
    )
      return;
    const widthScale = Math.min(
      paper.plannedScale,
      paper.widthPt / (viewport.width * 0.75),
    );
    // Reserve a tiny serialization margin, rather than reporting a rounded
    // exact-height result as physical overflow at the final placement gate.
    const target = paper.heightPt / (widthScale * 0.75) - 0.1;
    if (viewport.height <= target && !options.trimExcessiveCaptionSpace) return;
    const measured = heightShapes(svg, parsed);
    if (!measured) return;
    // Compaction must not make a smaller but touching native candidate outrank
    // a clear layout. The ordinary candidate gate still judges final paper fit.
    if (sequenceCaptionsAvoidSequenceInk(svg) !== true) return;
    const captionPlan = options.trimExcessiveCaptionSpace
      ? planSequenceCaptionSpace(
          viewport.y,
          viewport.height,
          measured.bands,
          measured.captionEnds,
          measured.minimumGap,
        )
      : undefined;
    const plan =
      captionPlan && captionPlan.afterHeight <= target
        ? captionPlan
        : planSequenceHeight(
            viewport.y,
            viewport.height,
            measured.bands,
            target,
            measured.minimumGap,
            true,
          );
    if (!plan) return;
    const map = (y: number) => sequenceHeightY(plan, y);
    changed = true;
    for (const { element, matrix, box, mode, anchorY } of measured.shapes) {
      if (mode === "rigid") {
        const anchor = anchorY ?? box.y;
        const offset = (map(anchor) - anchor) / matrix.d;
        if (Math.abs(offset) > 0.000001)
          element.setAttribute(
            "transform",
            `${element.getAttribute("transform") ?? ""} translate(0,${offset})`.trim(),
          );
      } else if (mode === "line") {
        for (const name of ["y1", "y2"]) {
          const value = numberAttribute(element, name);
          if (value === undefined) throw new Error("invalid vertical endpoint");
          element.setAttribute(
            name,
            String((map(value * matrix.d + matrix.f) - matrix.f) / matrix.d),
          );
        }
      } else {
        const y = numberAttribute(element, "y");
        const height = numberAttribute(element, "height");
        if (y === undefined || height === undefined)
          throw new Error("invalid vertical span");
        const first = map(y * matrix.d + matrix.f);
        const last = map((y + height) * matrix.d + matrix.f);
        element.setAttribute("y", String((first - matrix.f) / matrix.d));
        element.setAttribute("height", String((last - first) / matrix.d));
      }
    }
    svg.setAttribute(
      "viewBox",
      `${viewport.x} ${viewport.y} ${viewport.width} ${plan.afterHeight}`,
    );
    for (const { element, box, mode, anchorY } of measured.shapes) {
      const matrix = axisMatrix(svg, element);
      const next = matrix && rootBox(element, matrix);
      const expected = {
        x: box.x,
        y: anchorY === undefined ? map(box.y) : box.y + map(anchorY) - anchorY,
        width: box.width,
        height:
          mode === "rigid" ? box.height : map(box.y + box.height) - map(box.y),
      };
      if (
        !next ||
        (Object.keys(expected) as (keyof HeightBox)[]).some(
          // WebKit quantizes the same text bbox differently after a viewBox
          // change (observed 1/32 local px). Attributes and linear matrices
          // remain identical; allow only subpixel measurement rounding here.
          (key) => Math.abs(next[key] - expected[key]) > 0.04,
        )
      )
        throw new Error("vertical geometry changed unexpectedly");
    }
    svg.setAttribute("data-zg-sequence-height", "empty-bands");
    return plan;
  } catch {
    if (changed) {
      svg.innerHTML = original;
      if (originalBox === null) svg.removeAttribute("viewBox");
      else svg.setAttribute("viewBox", originalBox);
      if (originalHeightMark === null)
        svg.removeAttribute("data-zg-sequence-height");
      else svg.setAttribute("data-zg-sequence-height", originalHeightMark);
    }
  }
  return;
}
