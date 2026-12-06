import { erMonotoneHorizontalEnds } from "../native-er-clearance";
import {
  type ErCommentRecord,
  plainErCommentRecords,
  preparePlainErComment,
} from "../native-er-comments";
import {
  authoredErTitleRows,
  matchesAuthoredErTitle,
} from "../native-er-title";
import { knownErRelationshipPaint } from "../native-er-visibility";
import type { PaperInput } from "../paper";
import {
  nativeLabelWordWidth,
  nativeRelativeMatrix,
  nativeRootBox,
  prepareStyledNativeText,
  wrapStyledNativeText,
} from "./class-reflow";

type Box = { x: number; y: number; width: number; height: number };
type Prepared = NonNullable<ReturnType<typeof prepareStyledNativeText>>;
interface Cell {
  group: SVGGElement;
  text: SVGTextElement;
  data?: Prepared;
  fixedTitle?: boolean;
}
interface Table {
  node: SVGGElement;
  outer: SVGGElement;
  title: Cell;
  rows: Cell[][];
  fills: SVGGElement[];
  rules: SVGGElement[];
  box: Box;
  widths: number[];
  width: number;
  height: number;
  x: number;
}
interface Edge {
  path: SVGPathElement;
  first: number;
  last: number;
  gap: number;
  startGap: number;
  endGap: number;
  offsetY: number;
  label?: { group: SVGGElement; box: Box };
}
const middle = (b: Box) => b.x + b.width / 2;
const verticalMiddle = (b: Box) => b.y + b.height / 2;
function pathGroup(group: SVGGElement, d: string) {
  for (const path of group.querySelectorAll<SVGPathElement>(":scope > path"))
    path.setAttribute("d", d);
}
function rectangle(x: number, y: number, width: number, height: number) {
  return `M${x},${y} H${x + width} V${y + height} H${x} Z`;
}
function cell(
  group: SVGGElement,
  originalComment?: string,
  titleRows?: string[],
): Cell | undefined {
  const text = group.querySelector<SVGTextElement>(":scope > text");
  if (!text || group.querySelector("foreignObject")) return;
  const data = text.textContent?.trim()
    ? (prepareStyledNativeText(text) ??
      (originalComment
        ? preparePlainErComment(text, originalComment)
        : undefined))
    : undefined;
  const fixedTitle = matchesAuthoredErTitle(text, titleRows);
  if (text.textContent?.trim() && !data && !fixedTitle) return;
  return { group, text, data, fixedTitle };
}
function inspectTable(
  node: SVGGElement,
  svg: SVGSVGElement,
  comments?: Map<string, ErCommentRecord[]>,
  titles?: Map<string, string[]>,
): Table | undefined {
  if (node.getAttribute("data-look") !== "classic") return;
  const outer = node.querySelector<SVGGElement>(":scope > g.outer-path");
  const titleGroup = node.querySelector<SVGGElement>(":scope > g.label.name");
  if (!outer || !titleGroup) return;
  const title = cell(
      titleGroup,
      undefined,
      titles?.get(titleGroup.querySelector("text")?.textContent ?? ""),
    ),
    box = nativeRootBox(outer, svg);
  if (
    (!title?.data && !title?.fixedTitle) ||
    !box ||
    !nativeRelativeMatrix(node, svg)
  )
    return;
  const kinds = [
    "attribute-type",
    "attribute-name",
    "attribute-keys",
    "attribute-comment",
  ];
  const columns = kinds.map((kind) => [
    ...node.querySelectorAll<SVGGElement>(`:scope > g.label.${kind}`),
  ]);
  const count = columns[0].length;
  if (!count || count > 12 || columns.some((column) => column.length !== count))
    return;
  const rows: Cell[][] = [];
  const original = comments?.get(title.text.textContent ?? "");
  const matchedComments =
    original?.length === count &&
    original.every(
      (record, row) =>
        columns[0][row].textContent === record.type &&
        columns[1][row].textContent === record.name &&
        columns[2][row].textContent?.replace(/\s+/gu, "") === record.keys &&
        columns[3][row].textContent === record.comment,
    )
      ? original
      : undefined;
  for (let row = 0; row < count; row++) {
    const cells = columns.map((column, index) =>
      cell(
        column[row],
        index === 3 ? matchedComments?.[row].comment : undefined,
      ),
    );
    if (cells.some((item) => !item)) return;
    rows.push(cells as Cell[]);
  }
  const fills = [
    ...node.querySelectorAll<SVGGElement>(
      ":scope > g.row-rect-even,:scope > g.row-rect-odd",
    ),
  ];
  const rules = [...node.querySelectorAll<SVGGElement>(":scope > g.divider")];
  const widths = kinds.map((_, index) =>
    Math.max(0, ...rows.map((row) => row[index].text.getBBox().width)),
  );
  if (
    fills.length !== count ||
    rules.length !== 3 + Number(widths[2] > 0) + Number(widths[3] > 0)
  )
    return;
  if (
    [outer, ...fills, ...rules].some(
      (group) => !group.querySelector(":scope > path"),
    )
  )
    return;
  if (node.querySelectorAll("text").length !== count * 4 + 1) return;
  return {
    node,
    outer,
    title,
    rows,
    fills,
    rules,
    box,
    widths,
    width: box.width,
    height: box.height,
    x: 0,
  };
}
function reshape(table: Table, budget: number, pad = 6) {
  const present = table.widths.map((width, i) => width > 0 || i < 2);
  // Type and key columns never wrap. A camelCase/underscore segment keeps its
  // natural width even when the requested paper cannot accommodate the chain.
  const fixed = table.widths[0] + table.widths[2] + table.widths[3];
  const word = Math.max(
    ...table.rows.map((row) =>
      row[1].data ? nativeLabelWordWidth(row[1].data) : 0,
    ),
  );
  const nameWidth = Math.max(
    word + 1,
    budget - fixed - pad * present.filter(Boolean).length,
  );
  for (const row of table.rows) {
    const name = row[1];
    if (!name.data || !wrapStyledNativeText(name.text, nameWidth, name.data))
      throw Error("ER name wrapping failed");
  }
  table.widths = table.widths.map((_, i) =>
    present[i]
      ? Math.max(...table.rows.map((row) => row[i].text.getBBox().width)) + pad
      : 0,
  );
  table.width = Math.max(
    48,
    table.widths.reduce((a, b) => a + b, 0),
  );
  if (
    !table.title.fixedTitle &&
    (!table.title.data ||
      !wrapStyledNativeText(
        table.title.text,
        table.width - 4,
        table.title.data,
      ))
  )
    throw Error("ER title wrapping failed");
  table.width = Math.max(table.width, table.title.text.getBBox().width + pad);
  const header = table.title.text.getBBox().height + pad;
  const heights = table.rows.map(
    (row) => Math.max(...row.map((c) => c.text.getBBox().height)) + pad,
  );
  table.height = header + heights.reduce((a, b) => a + b, 0);
  const left = -table.width / 2,
    top = -table.height / 2;
  const titleBox = table.title.text.getBBox();
  table.title.group.setAttribute(
    "transform",
    `translate(${-titleBox.width / 2 - titleBox.x},${top + pad / 2 - titleBox.y})`,
  );
  pathGroup(table.outer, rectangle(left, top, table.width, table.height));
  let y = top + header;
  for (const [index, row] of table.rows.entries()) {
    let x = left;
    for (const [i, item] of row.entries()) {
      const b = item.text.getBBox();
      item.group.setAttribute(
        "transform",
        `translate(${x + pad / 2 - b.x},${y + pad / 2 - b.y})`,
      );
      x += table.widths[i];
    }
    pathGroup(
      table.fills[index],
      rectangle(left, y, table.width, heights[index]),
    );
    y += heights[index];
  }
  const lines = [`M${left},${top + header} H${-left}`];
  let x = left;
  for (let i = 0; i < 3; i++) {
    x += table.widths[i];
    if (
      table.widths.slice(i + 1).some((width) => width > 0) &&
      table.widths[i] > 0
    )
      lines.push(`M${x},${top + header} V${-top}`);
  }
  lines.push(lines[0]);
  if (lines.length !== table.rules.length)
    throw Error("ER table structure changed");
  for (const [index, group] of table.rules.entries())
    pathGroup(group, lines[index]);
  table.node.setAttribute("data-zg-er-reflow", "true");
}

function tableRuleWidth(table: Table) {
  const stroke = Math.max(
    ...[table.outer, ...table.rules].flatMap((group) =>
      [...group.querySelectorAll<SVGPathElement>(":scope > path")].map(
        (path) => {
          const style = getComputedStyle(path);
          return style.stroke === "none"
            ? 0
            : Number.parseFloat(style.strokeWidth);
        },
      ),
    ),
  );
  if (!Number.isFinite(stroke) || stroke < 0)
    throw Error("Unknown ER rule width");
  return stroke;
}

/** A narrow attribute remains one record. Its type and key share the first
 * line, the complete name follows, and an optional comment stays in that same
 * record. This avoids adding three independent column widths to every rank.
 * Existing text elements, styles, row fills and relationship ends are reused. */
function reshapeStacked(table: Table, budget: number, minimumPad = 3) {
  const stroke = tableRuleWidth(table);
  const pad = Math.max(minimumPad, stroke * 2 + 1),
    leading = 3;
  const word = (item: Cell) =>
    item.data
      ? nativeLabelWordWidth(item.data) + 2
      : item.fixedTitle
        ? item.text.getBBox().width
        : 0;
  // Commas explicitly separate key roles. Keep each PK/FK/UK intact and keep
  // the original comma/space bytes when a compound key needs a second line.
  for (const row of table.rows) {
    const keys = row[2];
    if (
      keys.data &&
      /^(?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))+$/u.test(keys.data.original) &&
      !wrapStyledNativeText(keys.text, word(keys), keys.data)
    )
      throw Error("ER compound key wrapping failed");
  }
  const metaWidth = Math.max(
    ...table.rows.map(
      (row) =>
        row[0].text.getBBox().width +
        row[2].text.getBBox().width +
        (row[2].data ? 6 : 0),
    ),
  );
  const width = Math.max(
    48,
    Math.min(160, budget),
    word(table.title) + pad,
    metaWidth + pad,
    ...table.rows.flatMap((row) => [word(row[1]) + pad, word(row[3]) + pad]),
  );
  for (const item of [
    table.title,
    ...table.rows.flatMap((row) => [row[1], row[3]]),
  ]) {
    if (item.data && !wrapStyledNativeText(item.text, width - pad, item.data))
      throw Error("ER stacked record wrapping failed");
  }
  table.width = Math.max(
    width,
    table.title.text.getBBox().width + pad,
    ...table.rows.flatMap((row) => [
      row[1].text.getBBox().width + pad,
      row[3].text.getBBox().width + pad,
    ]),
  );
  const header = table.title.text.getBBox().height + pad;
  const heights = table.rows.map((row) => {
    const meta = Math.max(
      row[0].text.getBBox().height,
      row[2].text.getBBox().height,
    );
    return (
      pad +
      meta +
      leading +
      row[1].text.getBBox().height +
      (row[3].data ? leading + row[3].text.getBBox().height : 0)
    );
  });
  table.height = header + heights.reduce((sum, height) => sum + height, 0);
  const left = -table.width / 2,
    top = -table.height / 2;
  const place = (item: Cell, x: number, y: number) => {
    const box = item.text.getBBox();
    item.group.setAttribute(
      "transform",
      `translate(${x - box.x},${y - box.y})`,
    );
  };
  place(table.title, -table.title.text.getBBox().width / 2, top + pad / 2);
  pathGroup(table.outer, rectangle(left, top, table.width, table.height));
  let y = top + header;
  for (const [index, row] of table.rows.entries()) {
    const typeBox = row[0].text.getBBox(),
      keyBox = row[2].text.getBBox();
    const nameY =
      y + pad / 2 + Math.max(typeBox.height, keyBox.height) + leading;
    place(row[0], left + pad / 2, y + pad / 2);
    place(row[2], left + pad / 2 + typeBox.width + 6, y + pad / 2);
    place(row[1], left + pad / 2, nameY);
    place(
      row[3],
      left + pad / 2,
      nameY + row[1].text.getBBox().height + leading,
    );
    pathGroup(
      table.fills[index],
      rectangle(left, y, table.width, heights[index]),
    );
    y += heights[index];
  }
  // A vertical divider must not cross a full-width identifier. Keep exactly
  // the existing two header rules: duplicating more rules would darken an
  // author's translucent stroke. The old column dividers paint no ink.
  for (const [index, rule] of table.rules.entries())
    pathGroup(
      rule,
      index === 0 || index === table.rules.length - 1
        ? `M${left},${top + header} H${-left}`
        : "",
    );
  table.node.setAttribute("data-zg-er-row-layout", "stacked");
}

/** Reflow a horizontal, aligned chain or two parallel relationships between
 * two plain ER tables. Native Mermaid
 * continues to parse the model and draw every relationship marker. Branches,
 * cycles, namespaces, authored multiline attribute cells and unknown shapes
 * stay native. Matched plain multiline headings retain every authored row. */
function reflowKnownErChain(
  svg: SVGSVGElement,
  paper: PaperInput,
  source?: string,
): boolean {
  if (svg.querySelector(".cluster,.clusters > g")) return false;
  const nodes = [...svg.querySelectorAll<SVGGElement>("g.node")];
  if (nodes.length < 2 || nodes.length > 6) return false;
  const paths = [
    ...svg.querySelectorAll<SVGPathElement>(
      'path.relationshipLine[data-edge="true"]',
    ),
  ];
  const parallel = nodes.length === 2 && paths.length === 2;
  const sourceComments =
    parallel && source ? plainErCommentRecords(source) : undefined;
  const titles = nodes.map(
    (node) => node.querySelector(":scope > g.label.name")?.textContent ?? "",
  );
  const comments =
    sourceComments &&
    new Set(titles).size === nodes.length &&
    titles.every((title) => sourceComments.has(title))
      ? sourceComments
      : undefined;
  const authoredTitles = source ? authoredErTitleRows(source) : undefined;
  const inspected = nodes.map((node) =>
    inspectTable(node, svg, comments, authoredTitles),
  );
  if (inspected.some((item) => !item)) return false;
  const tables = (inspected as Table[]).sort(
    (a, b) => middle(a.box) - middle(b.box),
  );
  if (
    tables.some(
      (t) =>
        Math.abs(verticalMiddle(t.box) - verticalMiddle(tables[0].box)) > 1,
    )
  )
    return false;
  if (paths.length !== tables.length - 1 && !parallel) return false;
  if (parallel) {
    const ids = tables.map((table) => table.node.id);
    if (ids.some((id) => !id) || new Set(ids).size !== ids.length) return false;
    if (svg.querySelector("foreignObject,use,image,svg")) return false;
    const knownChild =
      "g.outer-path,g.label.name,g.label.attribute-type,g.label.attribute-name,g.label.attribute-keys,g.label.attribute-comment,g.row-rect-even,g.row-rect-odd,g.divider";
    if (
      tables.some((table) =>
        [...table.node.children].some((child) => !child.matches(knownChild)),
      )
    )
      return false;
  }
  const edgeIds = paths.map((path) => path.getAttribute("data-id"));
  if (edgeIds.some((id) => !id) || new Set(edgeIds).size !== edgeIds.length)
    return false;
  const edges: Edge[] = [];
  const parallelBands: Array<[number, number]> = [];
  const pairs = new Set<number>();
  for (const path of paths) {
    if (
      parallel &&
      (!erMonotoneHorizontalEnds(path.getAttribute("d") ?? "") ||
        !knownErRelationshipPaint(svg, path))
    )
      return false;
    const matrix = nativeRelativeMatrix(path, svg);
    if (!matrix) return false;
    const length = path.getTotalLength(),
      a = path.getPointAtLength(0).matrixTransform(matrix),
      b = path.getPointAtLength(length).matrixTransform(matrix);
    if (
      !parallel &&
      (Math.abs(length - Math.hypot(a.x - b.x, a.y - b.y)) > 0.2 ||
        Math.abs(a.y - b.y) > 0.2)
    )
      return false;
    const nearest = (p: DOMPoint) =>
      tables
        .map((table, i) => ({
          i,
          d: Math.hypot(
            Math.max(table.box.x - p.x, 0, p.x - table.box.x - table.box.width),
            Math.max(
              table.box.y - p.y,
              0,
              p.y - table.box.y - table.box.height,
            ),
          ),
        }))
        .sort((x, y) => x.d - y.d);
    const first = nearest(a),
      last = nearest(b);
    if (
      first[0].d > 24 ||
      last[0].d > 24 ||
      first[1].d < first[0].d + 1 ||
      last[1].d < last[0].d + 1 ||
      Math.abs(first[0].i - last[0].i) !== 1
    )
      return false;
    const f = first[0].i,
      l = last[0].i,
      pair = Math.min(f, l);
    if (pairs.has(pair) && !parallel) return false;
    pairs.add(pair);
    const sign = Math.sign(l - f),
      from = tables[f].box,
      to = tables[l].box;
    const startGap = (a.x - from.x - (sign > 0 ? from.width : 0)) * sign,
      endGap = (to.x + (sign > 0 ? 0 : to.width) - b.x) * sign;
    if (startGap < -0.1 || endGap < -0.1 || startGap > 24 || endGap > 24)
      return false;
    if (
      parallel &&
      (a.y <= from.y + 1 ||
        a.y >= from.y + from.height - 1 ||
        b.y <= to.y + 1 ||
        b.y >= to.y + to.height - 1)
    )
      return false;
    const offsetY = (a.y + b.y) / 2 - verticalMiddle(tables[0].box);
    if (
      parallel &&
      tables.some((table) => Math.abs(offsetY) + 1 >= table.box.height / 2)
    )
      return false;
    if (parallel) parallelBands.push([Math.min(a.y, b.y), Math.max(a.y, b.y)]);
    edges.push({
      path,
      first: f,
      last: l,
      startGap,
      endGap,
      gap: 36,
      offsetY: parallel ? offsetY : 0,
    });
  }
  if (parallel && Math.abs(edges[0].offsetY - edges[1].offsetY) < 1)
    return false;
  if (parallel) {
    parallelBands.sort((a, b) => a[0] - b[0]);
    if (parallelBands[0][1] + 2 >= parallelBands[1][0]) return false;
  }
  const labels = [...svg.querySelectorAll<SVGGElement>("g.edgeLabel")].filter(
    (label) => label.textContent?.trim(),
  );
  for (const group of labels) {
    const box = nativeRootBox(group, svg);
    if (!box) return false;
    const ids = group.querySelectorAll("g.label[data-id]");
    if (ids.length !== 1) return false;
    const id = ids[0].getAttribute("data-id");
    const matches = edges.filter((e) => {
      if (e.path.getAttribute("data-id") !== id) return false;
      const left = tables[Math.min(e.first, e.last)].box,
        right = tables[Math.max(e.first, e.last)].box;
      return middle(box) > left.x + left.width && middle(box) < right.x;
    });
    if (matches.length !== 1 || matches[0].label) return false;
    matches[0].label = { group, box };
  }
  if (
    [...svg.querySelectorAll("text")].some(
      (text) => !text.closest("g.node,g.edgeLabel,defs"),
    )
  )
    return false;
  for (const edge of edges)
    edge.gap = Math.max(
      36,
      (edge.label?.box.width ?? 0) + 28,
      edge.startGap + edge.endGap + 28,
    );
  // Parallel relationships occupy one physical gap. Keep enough room for the
  // wider caption without charging the same inter-table space twice.
  const gaps = [...pairs].map((pair) => ({
    pair,
    width: Math.max(
      ...edges
        .filter((edge) => Math.min(edge.first, edge.last) === pair)
        .map((edge) => edge.gap),
    ),
  }));
  const available = paper.widthPt / (0.75 * paper.plannedScale) - 18;
  const budget =
    (available - gaps.reduce((sum, gap) => sum + gap.width, 0)) / tables.length;
  if (budget < 48) return false;
  for (const table of tables)
    reshape(
      table,
      Math.min(240, budget),
      parallel ? Math.max(6, tableRuleWidth(table) * 2 + 1) : 6,
    );
  const columnWidth =
    tables.reduce((sum, table) => sum + table.width, 0) +
    gaps.reduce((sum, gap) => sum + gap.width, 0) +
    16;
  const stacked = columnWidth > available + 18;
  if (stacked)
    for (const table of tables) reshapeStacked(table, budget, parallel ? 6 : 3);
  if (
    parallel &&
    edges.some((edge) =>
      tables.some((table) => Math.abs(edge.offsetY) + 1 >= table.height / 2),
    )
  )
    throw Error("ER parallel endpoint would leave its table side");
  const cross = Math.max(...tables.map((table) => table.height)) / 2 + 12;
  let x = 12;
  for (const [i, table] of tables.entries()) {
    x += table.width / 2;
    table.x = x;
    const parent = table.node.parentElement as unknown as SVGGraphicsElement,
      m = nativeRelativeMatrix(parent, svg);
    if (!m) throw Error("ER coordinate system changed");
    table.node.setAttribute(
      "transform",
      `translate(${x - m.e},${cross - m.f})`,
    );
    x += table.width / 2 + (gaps.find((gap) => gap.pair === i)?.width ?? 0);
  }
  for (const edge of edges) {
    const a = tables[edge.first],
      b = tables[edge.last],
      sign = Math.sign(edge.last - edge.first);
    const start = a.x + (sign * a.width) / 2,
      end = b.x - (sign * b.width) / 2;
    const m = nativeRelativeMatrix(edge.path, svg);
    if (!m) throw Error("ER relationship coordinates changed");
    edge.path.setAttribute(
      "d",
      `M${start + sign * edge.startGap - m.e},${cross + edge.offsetY - m.f} L${end - sign * edge.endGap - m.e},${cross + edge.offsetY - m.f}`,
    );
    edge.path.removeAttribute("data-points");
    if (edge.label) {
      const { group, box } = edge.label;
      group.setAttribute(
        "transform",
        `translate(${(start + end) / 2 - middle(box)},${cross - verticalMiddle(tables[0].box)}) ${group.getAttribute("transform") ?? ""}`,
      );
    }
  }
  const box = svg.getBBox();
  const margin = stacked
    ? Math.max(
        3,
        ...tables.flatMap((table) =>
          [
            ...table.outer.querySelectorAll<SVGPathElement>(":scope > path"),
          ].map(
            (path) =>
              Number.parseFloat(getComputedStyle(path).strokeWidth) / 2 + 1,
          ),
        ),
      )
    : 8;
  if (!Number.isFinite(margin)) throw Error("Unknown ER outer rule width");
  svg.setAttribute(
    "viewBox",
    `${box.x - margin} ${box.y - margin} ${box.width + margin * 2} ${box.height + margin * 2}`,
  );
  return true;
}

/** An optional adapter must not discard a valid upstream candidate when a
 * runtime has an unfamiliar text/geometry structure. Restore the previously rendered
 * content if a late measurement fails after reshaping a table. */
export function reflowErChain(
  svg: SVGSVGElement,
  paper: PaperInput,
  source?: string,
): boolean {
  const original = svg.innerHTML;
  const viewBox = svg.getAttribute("viewBox");
  try {
    return reflowKnownErChain(svg, paper, source);
  } catch {
    svg.innerHTML = original;
    if (viewBox === null) svg.removeAttribute("viewBox");
    else svg.setAttribute("viewBox", viewBox);
    return false;
  }
}

export type { Cell as ErCell, Table as ErTable };
export {
  inspectTable as inspectErTable,
  pathGroup as paintErPathGroup,
  rectangle as erRectangle,
  reshape as reshapeErTable,
  reshapeStacked as reshapeErRecords,
  tableRuleWidth as erTableRuleWidth,
};
