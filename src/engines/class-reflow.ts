import {
  authoredClassTitleRows,
  matchesAuthoredClassTitle,
  nativeClassIdentifier,
} from "../native-class-title";
import type { PaperInput } from "../paper";

import { type ClassFieldPairs, recordClassFieldPair } from "./class-labels";

const segmenter = new Intl.Segmenter("ja", { granularity: "grapheme" });

function classBreak(letters: string[], at: number): number {
  const before = letters[at - 1],
    after = letters[at],
    next = letters[at + 1];
  if (!before || !after) return 0;
  if (/[\s,(:_-]$/u.test(before)) return 3;
  if (
    (/[\p{Ll}\p{N}]$/u.test(before) && /^\p{Lu}/u.test(after)) ||
    (/\p{Lu}$/u.test(before) &&
      /^\p{Lu}/u.test(after) &&
      /^\p{Ll}/u.test(next ?? ""))
  )
    return 2;
  // East Asian characters may wrap between graphemes. Keep Latin identifiers
  // and a closing array/type delimiter together whenever a better break fits.
  if (
    /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u.test(
      before + after,
    ) &&
    !/^[、。，．！？：；）］｝」』】〉》ぁぃぅぇぉっゃゅょァィゥェォッャュョー)\]}]/u.test(
      after,
    ) &&
    !/[（［｛「『【〈《([{]$/u.test(before)
  )
    return 1;
  return 0;
}

/** Spend only otherwise unused column space. A column with a feasible word
 * width receives it in one step; an infeasible long token cannot consume the
 * budget needed to keep several shorter words intact. */
export function classColumnWidths(
  available: number,
  columns: Array<{ used: number; preferred: number }>,
): number[] {
  const widths = columns.map((column) => column.used);
  let remaining = available - widths.reduce((a, b) => a + b, 0);
  const claims = columns
    .map((column, index) => ({
      index,
      extra: Math.max(0, Math.min(320, column.preferred) - column.used),
    }))
    .sort((a, b) => a.extra - b.extra || a.index - b.index);
  for (const claim of claims)
    if (claim.extra > 0 && claim.extra <= remaining) {
      widths[claim.index] += claim.extra;
      remaining -= claim.extra;
    }
  return widths;
}

/** Display-only wrapping preserves every character, including whitespace and
 * visibility/modifier symbols. No syntax is injected into the manuscript. */
export function classSoftLines(
  text: string,
  width: number,
  measure: (value: string, offset: number) => number,
): string[] | undefined {
  if (text.length > 512 || !(width > 0)) return;
  const letters = [...segmenter.segment(text)].map((part) => part.segment);
  const lines: string[] = [];
  let offset = 0;
  while (offset < letters.length) {
    if (lines.length === 8) return;
    let low = offset,
      high = letters.length;
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if (
        measure(
          letters.slice(offset, middle).join(""),
          letters.slice(0, offset).join("").length,
        ) <= width
      )
        low = middle;
      else high = middle - 1;
    }
    if (low === offset) return;
    let end = low;
    if (low < letters.length) {
      let best = 0;
      for (let i = low; i > offset; i--) {
        const priority = classBreak(letters, i);
        if (priority > best) {
          end = i;
          best = priority;
        }
      }
    }
    lines.push(letters.slice(offset, end).join(""));
    offset = end;
  }
  return lines.length ? lines : [""];
}

type Point = { x: number; y: number };
type Box = { x: number; y: number; width: number; height: number };
interface ClassBox {
  node: SVGGElement;
  outer: SVGGElement;
  rules: SVGGElement[];
  box: Box;
  sections: SVGGElement[][];
  width: number;
  height: number;
  x: number;
  y: number;
  padding?: number;
}
interface Relation {
  path: SVGPathElement;
  first: number;
  last: number;
  startGap: number;
  endGap: number;
  labels: { element: SVGGElement; box: Box; center: number }[];
  oldStart: number;
  oldEnd: number;
}

function relativeMatrix(el: SVGGraphicsElement, svg: SVGSVGElement) {
  const root = svg.getScreenCTM(),
    own = el.getScreenCTM();
  if (!root || !own) return;
  const matrix = root.inverse().multiply(own);
  if (
    Math.abs(matrix.a - 1) > 0.001 ||
    Math.abs(matrix.d - 1) > 0.001 ||
    Math.abs(matrix.b) > 0.001 ||
    Math.abs(matrix.c) > 0.001
  )
    return;
  return matrix;
}
function rootBox(el: SVGGraphicsElement, svg: SVGSVGElement): Box | undefined {
  const m = relativeMatrix(el, svg);
  if (!m) return;
  const b = el.getBBox();
  return { x: b.x + m.e, y: b.y + m.f, width: b.width, height: b.height };
}
function center(b: Box, horizontal: boolean) {
  return horizontal ? b.x + b.width / 2 : b.y + b.height / 2;
}
function minimum(b: Box, horizontal: boolean) {
  return horizontal ? b.x : b.y;
}
function length(b: Box, horizontal: boolean) {
  return horizontal ? b.width : b.height;
}
function outsideDistance(p: Point, b: Box) {
  return Math.hypot(
    Math.max(b.x - p.x, 0, p.x - b.x - b.width),
    Math.max(b.y - p.y, 0, p.y - b.y - b.height),
  );
}

interface StyledRun {
  start: number;
  text: string;
  element: SVGTSpanElement;
  font: string;
}

interface PreparedText {
  original: string;
  row: SVGTSpanElement;
  runs: StyledRun[];
  size: number;
  measure: (value: string, start: number) => number;
}

/** Keep leaf span attributes, including italic/underline/bold class modifiers. */
function prepareText(text: SVGTextElement): PreparedText | undefined {
  const original = text.textContent ?? "";
  const rows = [...text.children];
  if (
    rows.length !== 1 ||
    rows[0].localName !== "tspan" ||
    rows[0].children.length === 0
  )
    return;
  const leaves = [...rows[0].children];
  if (leaves.some((el) => el.localName !== "tspan" || el.children.length))
    return;
  let index = 0;
  const runs: StyledRun[] = leaves.map((el) => {
    const value = el.textContent ?? "",
      style = getComputedStyle(el),
      start = index;
    index += value.length;
    return {
      start,
      text: value,
      element: el as SVGTSpanElement,
      font: `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`,
    };
  });
  if (runs.map((run) => run.text).join("") !== original) return;
  const canvas = text.ownerDocument.createElement("canvas"),
    context = canvas.getContext("2d");
  if (!context) return;
  // Measure each slice at its original offset so mixed font styles remain
  // intact on every wrapped line, including continuation lines.
  const measure = (value: string, start: number) => {
    const end = start + value.length;
    let sum = 0;
    for (const run of runs) {
      const a = Math.max(start, run.start),
        b = Math.min(end, run.start + run.text.length);
      if (a >= b) continue;
      context.font = run.font;
      sum += context.measureText(
        run.text.slice(a - run.start, b - run.start),
      ).width;
    }
    return sum;
  };
  const size = Number.parseFloat(getComputedStyle(text).fontSize);
  if (!(size > 0)) return;
  return { original, row: rows[0] as SVGTSpanElement, runs, size, measure };
}

function wordWidth(prepared: PreparedText) {
  const letters = [...segmenter.segment(prepared.original)].map(
    (part) => part.segment,
  );
  let start = 0,
    offset = 0,
    width = 0;
  for (let at = 1; at <= letters.length; at++)
    if (at === letters.length || classBreak(letters, at)) {
      const token = letters.slice(start, at).join("");
      width = Math.max(width, prepared.measure(token, offset));
      offset += token.length;
      start = at;
    }
  return width;
}

function wrapText(
  text: SVGTextElement,
  width: number,
  prepared: PreparedText,
  classFields?: ClassFieldPairs,
) {
  const { original, row, runs, size, measure } = prepared;
  const measuredLines = classSoftLines(original, width - 1, measure);
  if (!measuredLines || measuredLines.join("") !== original) return false;
  let at = 0;
  const replacement = measuredLines.map((line, i) => {
    const outer = row.cloneNode(false) as SVGTSpanElement;
    outer.setAttribute("x", "0");
    outer.setAttribute("y", String(i * size * 1.35));
    outer.removeAttribute("dy");
    let last: { run: StyledRun; span: SVGTSpanElement } | undefined;
    for (const run of runs) {
      const a = Math.max(at, run.start),
        b = Math.min(at + line.length, run.start + run.text.length);
      if (a >= b) continue;
      const span = run.element.cloneNode(false) as SVGTSpanElement;
      span.textContent = run.text.slice(a - run.start, b - run.start);
      outer.append(span);
      if (classFields) {
        if (last)
          recordClassFieldPair(
            classFields,
            text,
            last.run.element,
            run.element,
            last.span,
            span,
          );
        last = { run, span };
      }
    }
    at += line.length;
    return outer;
  });
  text.replaceChildren(...replacement);
  text.removeAttribute("y");
  text.style.setProperty("white-space", "pre", "important");
  if (text.getBBox().width > width + 1)
    throw new Error("Class reflow exceeded the measured line width");
  return true;
}

function reshapeClass(
  item: ClassBox,
  maximumWidth: number,
  texts: Map<SVGTextElement, PreparedText>,
  headings: Map<SVGTextElement, Box>,
  inset: number,
  classFields?: ClassFieldPairs,
) {
  const horizontalPadding = item.padding ?? inset;
  const verticalPadding = item.padding ?? 4;
  const parts = item.sections.map((groups) =>
    groups.flatMap((group) =>
      [...group.querySelectorAll<SVGGElement>(":scope > g.label")].map(
        (label) => {
          const text = label.querySelector<SVGTextElement>("text");
          const prepared = text && texts.get(text);
          if (!text)
            throw new Error("Class reflow needs plain styled text rows");
          if (headings.has(text)) {
            if (
              text.getBBox().width >
              maximumWidth - 2 * horizontalPadding + 0.01
            )
              throw new Error("Class reflow cannot shrink an authored heading");
          } else if (
            !prepared ||
            !wrapText(
              text,
              maximumWidth - 2 * horizontalPadding,
              prepared,
              group.matches("g.members-group") ? classFields : undefined,
            )
          )
            throw new Error("Class reflow needs plain styled text rows");
          return { group, label, box: text.getBBox() };
        },
      ),
    ),
  );
  const widths = parts.flat().map((part) => part.box.width);
  item.width = Math.max(
    48,
    ...widths.map((value) => value + 2 * horizontalPadding),
  );
  const heights = parts.map((section, i) =>
    Math.max(
      i === 0 ? 24 : 8,
      item.padding === undefined
        ? section.reduce((sum, part) => sum + part.box.height + 6, 8)
        : section.reduce((sum, part) => sum + part.box.height, 0) +
            Math.max(0, section.length - 1) * 6 +
            2 * verticalPadding,
    ),
  );
  item.height = heights.reduce((a, b) => a + b, 0);
  for (const groups of item.sections)
    for (const group of groups) group.removeAttribute("transform");
  let top = -item.height / 2;
  for (const [i, section] of parts.entries()) {
    let y = top + verticalPadding;
    for (const { label, box } of section) {
      const x =
        i === 0
          ? -(box.width / 2) - box.x
          : -item.width / 2 + horizontalPadding - box.x;
      label.setAttribute("transform", `translate(${x},${y - box.y})`);
      y += box.height + 6;
    }
    top += heights[i];
  }
  const x = -item.width / 2,
    y = -item.height / 2;
  for (const path of item.outer.querySelectorAll<SVGPathElement>(
    ":scope > path",
  ))
    path.setAttribute("d", `M${x},${y} H${-x} V${-y} H${x} Z`);
  let line = y;
  for (const [i, rule] of item.rules.entries()) {
    line += heights[i];
    for (const path of rule.querySelectorAll<SVGPathElement>(":scope > path"))
      path.setAttribute("d", `M${x},${line} H${-x}`);
  }
  item.node.setAttribute("data-zg-class-reflow", "true");
  if (item.padding !== undefined)
    item.node.setAttribute("data-zg-class-padding", "explicit");
}

/** A bounded alternative for a plain, aligned class chain. It keeps the chain's
 * axis/order and all relationship markers. Branches, cycles, namespaces, notes,
 * curves and unknown SVG structures retain the renderer's native placement. */
function reflowKnownClassChain(
  svg: SVGSVGElement,
  paper: PaperInput,
  authoredTitles?: Map<string, string[]>,
  paddingPx?: number,
  wholeWords = false,
  classFields?: ClassFieldPairs,
): boolean {
  if (paddingPx !== undefined && (!Number.isFinite(paddingPx) || paddingPx < 0))
    return false;
  if (svg.querySelector(".cluster,.clusters > g")) return false;
  const nodes = [...svg.querySelectorAll<SVGGElement>("g.node")];
  if (!nodes.length || nodes.length > 12) return false;
  const items: ClassBox[] = [];
  for (const node of nodes) {
    const outer = node.querySelector<SVGGElement>(":scope > g.label-container"),
      rules = [...node.querySelectorAll<SVGGElement>(":scope > g.divider")];
    if (!outer || rules.length !== 2 || !outer.querySelector(":scope > path"))
      return false;
    const box = rootBox(outer, svg);
    if (!box || !relativeMatrix(node, svg)) return false;
    let padding: number | undefined;
    if (paddingPx !== undefined) {
      const widths = [outer, ...rules].flatMap((group) =>
        [...group.querySelectorAll<SVGPathElement>(":scope > path")].map(
          (path) => {
            const style = getComputedStyle(path);
            return style.stroke === "none"
              ? 0
              : Number.parseFloat(style.strokeWidth);
          },
        ),
      );
      if (!widths.length || widths.some((width) => !Number.isFinite(width)))
        return false;
      // The explicit native class padding applies to both axes. Reserve it
      // inside the painted rule, including source-authored thick borders.
      // A further pixel covers glyph bearings and the fractional change in
      // native text bounds when computed styles become standalone attributes.
      padding = paddingPx + Math.max(...widths) / 2 + 1;
    }
    const sections = [
      [".annotation-group", ".label-group"],
      [".members-group"],
      [".methods-group"],
    ].map((selectors) =>
      selectors.flatMap((selector) => [
        ...node.querySelectorAll<SVGGElement>(`:scope > ${selector}`),
      ]),
    );
    if (
      sections.flatMap((groups) =>
        groups.flatMap((group) => [...group.querySelectorAll("text")]),
      ).length > 24
    )
      return false;
    items.push({
      node,
      outer,
      rules,
      box,
      sections,
      width: box.width,
      height: box.height,
      x: 0,
      y: 0,
      padding,
    });
  }
  const horizontal =
    items.length > 1 &&
    Math.abs(center(items[0].box, true) - center(items[1].box, true)) > 1;
  if (
    items.some(
      (item) =>
        Math.abs(
          center(item.box, !horizontal) - center(items[0].box, !horizontal),
        ) > 1,
    )
  )
    return false;
  items.sort((a, b) => center(a.box, horizontal) - center(b.box, horizontal));
  const paths = [...svg.querySelectorAll<SVGPathElement>("path.relation")];
  if (paths.length !== items.length - 1) return false;
  const relations: Relation[] = [];
  const pairs = new Set<number>();
  for (const path of paths) {
    const matrix = relativeMatrix(path, svg);
    if (!matrix) return false;
    const distance = path.getTotalLength(),
      start = path.getPointAtLength(0).matrixTransform(matrix),
      end = path.getPointAtLength(distance).matrixTransform(matrix);
    if (
      Math.abs(distance - Math.hypot(start.x - end.x, start.y - end.y)) > 0.2 ||
      Math.abs(horizontal ? start.y - end.y : start.x - end.x) > 0.2
    )
      return false;
    const closest = (p: Point) =>
      items
        .map((item, i) => ({ i, distance: outsideDistance(p, item.box) }))
        .sort((a, b) => a.distance - b.distance);
    const first = closest(start),
      last = closest(end);
    if (
      // Inheritance triangles can shorten the painted line by more than
      // 20 px. The adjacent, unique endpoint and straight-axis checks below
      // still bind the line to the same authored class pair.
      first[0].distance > 36 ||
      last[0].distance > 36 ||
      (first[1] && first[1].distance < first[0].distance + 1) ||
      (last[1] && last[1].distance < last[0].distance + 1) ||
      Math.abs(first[0].i - last[0].i) !== 1
    )
      return false;
    const a = first[0].i,
      b = last[0].i,
      pair = Math.min(a, b);
    if (pairs.has(pair)) return false;
    pairs.add(pair);
    const sign = Math.sign(b - a),
      firstBox = items[a].box,
      lastBox = items[b].box;
    const oldStart =
      minimum(firstBox, horizontal) +
      (sign > 0 ? length(firstBox, horizontal) : 0);
    const oldEnd =
      minimum(lastBox, horizontal) +
      (sign > 0 ? 0 : length(lastBox, horizontal));
    relations.push({
      path,
      first: a,
      last: b,
      startGap: ((horizontal ? start.x : start.y) - oldStart) * sign,
      endGap: (oldEnd - (horizontal ? end.x : end.y)) * sign,
      labels: [],
      oldStart,
      oldEnd,
    });
  }
  const labels = [
    ...svg.querySelectorAll<SVGGElement>("g.edgeLabel,g.edgeTerminals"),
  ].filter((label) => label.textContent?.trim());
  for (const element of labels) {
    const box = rootBox(element, svg);
    if (!box) return false;
    const position = center(box, horizontal);
    const matching = relations.filter(
      (edge) =>
        position >= Math.min(edge.oldStart, edge.oldEnd) - 20 &&
        position <= Math.max(edge.oldStart, edge.oldEnd) + 20,
    );
    if (matching.length !== 1) return false;
    matching[0].labels.push({ element, box, center: position });
  }
  // Any visible text outside the known boxes/relationship groups needs a
  // different layout contract (for example a diagram title or class note).
  if (
    [...svg.querySelectorAll("text")].some(
      (text) => !text.closest("g.node,g.edgeLabel,g.edgeTerminals,defs"),
    )
  )
    return false;
  if (wholeWords && (!horizontal || paddingPx !== undefined)) return false;
  const inset = wholeWords ? 3.5 : 8;
  const gaps = relations
    .map((edge) => ({
      index: Math.min(edge.first, edge.last),
      gap: Math.min(
        Math.abs(edge.oldEnd - edge.oldStart),
        Math.max(
          36,
          edge.labels.reduce(
            (sum, label) => sum + length(label.box, horizontal),
            0,
          ) + 24,
          edge.startGap + edge.endGap + 24,
        ),
      ),
    }))
    .sort((a, b) => a.index - b.index);
  // The finished SVG adds 8 px on both sides. Keep another 2 px for fractional
  // glyph/outline bounds; the initial 12 px translation does not consume width.
  const available = paper.widthPt / (0.75 * paper.plannedScale) - 18;
  const columnSpace = available - gaps.reduce((sum, edge) => sum + edge.gap, 0);
  const maximumWidth = horizontal
    ? Math.min(320, columnSpace / items.length)
    : Math.min(320, available);
  if (maximumWidth < 72) return false;
  const prepared = new Map<SVGTextElement, PreparedText>();
  const headings = new Map<SVGTextElement, Box>();
  const columns: Array<{ used: number; preferred: number }> = [];
  for (const item of items) {
    const padding = 2 * (item.padding ?? inset) + 1;
    let used = 48,
      preferred = 48;
    for (const text of item.node.querySelectorAll<SVGTextElement>("text")) {
      const data = prepareText(text);
      if (!data) {
        const group = text.closest(".label-group");
        const identifier = nativeClassIdentifier(item.node);
        if (
          group?.parentNode !== item.node ||
          !identifier ||
          !matchesAuthoredClassTitle(text, authoredTitles?.get(identifier)) ||
          !relativeMatrix(text, svg)
        )
          return false;
        const box = text.getBBox();
        if (
          ![box.x, box.y, box.width, box.height].every(Number.isFinite) ||
          !(box.width > 0 && box.height > 0) ||
          box.width + padding > maximumWidth
        )
          return false;
        headings.set(text, box);
        used = Math.max(used, box.width + padding);
        preferred = Math.max(preferred, box.width + padding);
        continue;
      }
      prepared.set(text, data);
      const lines = classSoftLines(
        data.original,
        maximumWidth - padding,
        data.measure,
      );
      if (!lines) return false;
      let offset = 0;
      for (const line of lines) {
        used = Math.max(used, data.measure(line, offset) + padding);
        offset += line.length;
      }
      preferred = Math.max(preferred, wordWidth(data) + padding);
    }
    columns.push({ used, preferred });
  }
  // Keep all relation lanes at their previous lengths. Reuse only the
  // default horizontal cell inset, reserving enough width for each measured
  // word. Actual SVG extents decide whether this trial fits, not canvas sums.
  const widths = wholeWords
    ? columns.map(({ used, preferred }) => Math.max(used, preferred) + 0.01)
    : horizontal
      ? classColumnWidths(columnSpace, columns)
      : items.map(() => maximumWidth);
  if (wholeWords && (headings.size || widths.some((width) => width > 320)))
    return false;
  for (const [index, item] of items.entries())
    reshapeClass(
      item,
      widths[index],
      prepared,
      headings,
      inset,
      horizontal ? undefined : classFields,
    );
  const cross =
    Math.max(...items.map((item) => (horizontal ? item.height : item.width))) /
      2 +
    12;
  let position = 12;
  for (const [i, item] of items.entries()) {
    const span = horizontal ? item.width : item.height;
    position += span / 2;
    item.x = horizontal ? position : cross;
    item.y = horizontal ? cross : position;
    const parent = item.node.parentElement as unknown as SVGGraphicsElement;
    const m = relativeMatrix(parent, svg);
    if (!m) throw new Error("Class reflow lost its coordinate system");
    item.node.setAttribute(
      "transform",
      `translate(${item.x - m.e},${item.y - m.f})`,
    );
    position += span / 2 + (gaps[i]?.gap ?? 0);
  }
  for (const edge of relations) {
    const a = items[edge.first],
      b = items[edge.last],
      sign = Math.sign(edge.last - edge.first);
    const start = horizontal
      ? a.x + (sign * a.width) / 2
      : a.y + (sign * a.height) / 2;
    const end = horizontal
      ? b.x - (sign * b.width) / 2
      : b.y - (sign * b.height) / 2;
    const m = relativeMatrix(edge.path, svg);
    if (!m) throw new Error("Class reflow lost its relationship coordinates");
    const p = horizontal
      ? { x: start + sign * edge.startGap, y: cross }
      : { x: cross, y: start + sign * edge.startGap };
    const q = horizontal
      ? { x: end - sign * edge.endGap, y: cross }
      : { x: cross, y: end - sign * edge.endGap };
    edge.path.setAttribute(
      "d",
      `M${p.x - m.e},${p.y - m.f} L${q.x - m.e},${q.y - m.f}`,
    );
    edge.path.removeAttribute("data-points");
    for (const label of edge.labels) {
      const ratio =
        (label.center - edge.oldStart) / (edge.oldEnd - edge.oldStart);
      const target =
        ratio < 0.25
          ? start + (label.center - edge.oldStart)
          : ratio > 0.75
            ? end + (label.center - edge.oldEnd)
            : (start + end) / 2 +
              label.center -
              (edge.oldStart + edge.oldEnd) / 2;
      const shift = target - label.center;
      const crossShift = cross - center(items[0].box, !horizontal);
      label.element.setAttribute(
        "transform",
        `translate(${horizontal ? shift : crossShift},${horizontal ? crossShift : shift}) ${label.element.getAttribute("transform") ?? ""}`,
      );
    }
  }
  const box = svg.getBBox();
  svg.setAttribute(
    "viewBox",
    `${box.x - 8} ${box.y - 8} ${box.width + 16} ${box.height + 16}`,
  );
  return true;
}

/** Extend the existing class-chain candidate only for source-bound headings.
 * A failed extension restores the complete native SVG for other candidates. */
export function reflowClassChain(
  svg: SVGSVGElement,
  paper: PaperInput,
  source?: string,
  paddingPx?: number,
  wholeWords = false,
  classFields?: ClassFieldPairs,
): boolean {
  const titles =
    source === undefined ? undefined : authoredClassTitleRows(source);
  if (!titles?.size && paddingPx === undefined)
    return reflowKnownClassChain(
      svg,
      paper,
      undefined,
      paddingPx,
      wholeWords,
      classFields,
    );
  const markup = svg.innerHTML;
  const attributes = [...svg.attributes].map((attribute) =>
    attribute.cloneNode(),
  );
  try {
    return reflowKnownClassChain(
      svg,
      paper,
      titles,
      paddingPx,
      wholeWords,
      classFields,
    );
  } catch {
    svg.innerHTML = markup;
    for (const attribute of [...svg.attributes])
      svg.removeAttributeNode(attribute);
    for (const attribute of attributes)
      svg.setAttributeNodeNS(attribute as Attr);
    return false;
  }
}

// Shared with the bounded ER table adapter; keep the original painted runs
// and translation-only coordinate checks in one implementation.
export {
  prepareText as prepareStyledNativeText,
  relativeMatrix as nativeRelativeMatrix,
  rootBox as nativeRootBox,
  wordWidth as nativeLabelWordWidth,
  wrapText as wrapStyledNativeText,
};
