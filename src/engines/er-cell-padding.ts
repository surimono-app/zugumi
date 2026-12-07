import { plainErCellRecords } from "../native-er-comments";
import { stretchErPathY } from "../native-er-padding";
import { knownErRelationshipPaint } from "../native-er-visibility";
import type { PaperInput } from "../paper";
import {
  nativeLabelWordWidth,
  nativeRelativeMatrix,
  nativeRootBox,
  wrapStyledNativeText,
} from "./class-reflow";
import {
  type ErCell,
  type ErTable,
  erRectangle,
  erTableRuleWidth,
  inspectErTable,
  paintErPathGroup,
} from "./er-reflow";

interface CellPlan {
  widths: number[];
  header: number;
  heights: number[];
  minimumHeight: number;
  pad: number;
}

function width(item: ErCell) {
  return item.data?.measure(item.data.original, 0) ?? item.text.getBBox().width;
}

/** Reuse existing table widths. Natural identifier boundaries free space for
 * comments and column gutters, while measured row heights retain every word. */
function planCells(table: ErTable, pad: number): CellPlan | undefined {
  const present = table.widths.map((value, i) => value > 0 || i < 2);
  const fixed = [0, 2].map((i) =>
    present[i] ? Math.max(...table.rows.map((row) => width(row[i]))) + pad : 0,
  );
  const fullName = Math.max(...table.rows.map((row) => width(row[1])));
  const minName = Math.max(
    ...table.rows.map((row) =>
      row[1].data
        ? nativeLabelWordWidth(row[1].data) + 1
        : Number.POSITIVE_INFINITY,
    ),
  );
  const minComment = present[3]
    ? Math.max(
        ...table.rows.map((row) =>
          row[3].data ? nativeLabelWordWidth(row[3].data) + 1 : 0,
        ),
      )
    : 0;
  const available =
    table.box.width - fixed[0] - fixed[1] - pad * (1 + Number(present[3]));
  // An unbroken identifier can occupy its whole natural width. Include the
  // same measurement allowance used by minName; otherwise its lower bound
  // exceeds this upper bound even when the table has ample comment space.
  const largestName = Math.min(
    Math.max(fullName, minName),
    available - minComment,
  );
  if (!(largestName >= minName)) return;
  const trials = new Set([minName, largestName]);
  for (let i = 1; i < 12; i++)
    trials.add(minName + ((largestName - minName) * i) / 12);
  const header = table.title.text.getBBox().height + pad;
  let best: CellPlan | undefined;
  for (const nameWidth of trials) {
    const commentWidth = available - nameWidth;
    let valid = true;
    for (const row of table.rows) {
      if (
        !row[1].data ||
        !wrapStyledNativeText(row[1].text, nameWidth, row[1].data)
      )
        valid = false;
      if (
        row[3].data &&
        !wrapStyledNativeText(row[3].text, commentWidth, row[3].data)
      )
        valid = false;
    }
    if (!valid) continue;
    const heights = table.rows.map(
      (row) => Math.max(...row.map((item) => item.text.getBBox().height)) + pad,
    );
    const minimumHeight =
      header + heights.reduce((sum, value) => sum + value, 0);
    const widths = [
      fixed[0],
      nameWidth + pad,
      fixed[1],
      present[3] ? commentWidth + pad : 0,
    ];
    if (
      !best ||
      minimumHeight < best.minimumHeight - 0.05 ||
      (Math.abs(minimumHeight - best.minimumHeight) < 0.05 &&
        nameWidth > best.widths[1] - pad)
    )
      best = { widths, header, heights, minimumHeight, pad };
  }
  if (!best) return;
  for (const row of table.rows) {
    if (
      !row[1].data ||
      !wrapStyledNativeText(row[1].text, best.widths[1] - pad, row[1].data)
    )
      return;
    if (
      row[3].data &&
      !wrapStyledNativeText(row[3].text, best.widths[3] - pad, row[3].data)
    )
      return;
  }
  return best;
}

function applyCells(
  table: ErTable,
  plan: CellPlan,
  scale: number,
  svg: SVGSVGElement,
) {
  const original = table.outer.getBBox();
  const height = original.height * scale;
  const center = original.y + original.height / 2;
  const top = center - height / 2;
  const spare = Math.max(0, height - plan.minimumHeight) / table.rows.length;
  const parent = table.node.parentElement as unknown as SVGGraphicsElement;
  const parentMatrix = nativeRelativeMatrix(parent, svg);
  if (!parentMatrix) throw Error("Unknown ER parent coordinates");
  table.node.setAttribute(
    "transform",
    `translate(${table.box.x - original.x - parentMatrix.e},${(table.box.y + table.box.height / 2) * scale - center - parentMatrix.f})`,
  );
  const place = (item: ErCell, x: number, y: number) => {
    const box = item.text.getBBox();
    item.group.setAttribute(
      "transform",
      `translate(${x - box.x},${y - box.y})`,
    );
  };
  place(
    table.title,
    original.x + (original.width - table.title.text.getBBox().width) / 2,
    top + plan.pad / 2,
  );
  paintErPathGroup(
    table.outer,
    erRectangle(original.x, top, original.width, height),
  );
  let y = top + plan.header;
  for (const [index, row] of table.rows.entries()) {
    let x = original.x;
    for (const [column, item] of row.entries()) {
      place(item, x + plan.pad / 2, y + plan.pad / 2);
      x += plan.widths[column];
    }
    paintErPathGroup(
      table.fills[index],
      erRectangle(original.x, y, original.width, plan.heights[index] + spare),
    );
    y += plan.heights[index] + spare;
  }
  const rules = [
    `M${original.x},${top + plan.header} H${original.x + original.width}`,
  ];
  let x = original.x;
  for (let i = 0; i < 3; i++) {
    x += plan.widths[i];
    if (
      plan.widths[i] > 0 &&
      plan.widths.slice(i + 1).some((value) => value > 0)
    )
      rules.push(`M${x},${top + plan.header} V${top + height}`);
  }
  rules.push(rules[0]);
  if (rules.length !== table.rules.length)
    throw Error("ER divider ownership changed");
  for (const [index, rule] of table.rules.entries())
    paintErPathGroup(rule, rules[index]);
  table.node.setAttribute("data-zg-er-cell-padding", "true");
}

function verifyCells(
  table: ErTable,
  plan: CellPlan,
  outputScale: number,
  svg: SVGSVGElement,
) {
  const outer = nativeRootBox(table.outer, svg);
  const title = nativeRootBox(table.title.text, svg);
  const firstRow = nativeRootBox(table.fills[0], svg);
  if (!outer || !title || !firstRow) throw Error("ER cell bounds unavailable");
  const minimum = 2.5 / outputScale + erTableRuleWidth(table) / 2;
  const clear = (gaps: number[]) =>
    gaps.every((gap) => Number.isFinite(gap) && gap >= minimum - 0.05);
  if (!clear([title.y - outer.y, firstRow.y - title.y - title.height]))
    throw Error("ER heading lost its vertical clearance");
  for (const [index, row] of table.rows.entries()) {
    const bounds = nativeRootBox(table.fills[index], svg);
    if (!bounds) throw Error("ER row bounds unavailable");
    let x = outer.x;
    for (const [column, item] of row.entries()) {
      const right = plan.widths.slice(column + 1).some((value) => value > 0)
        ? x + plan.widths[column]
        : outer.x + outer.width;
      if (item.text.textContent?.trim()) {
        const ink = nativeRootBox(item.text, svg);
        if (
          !ink ||
          !clear([
            ink.x - x,
            right - ink.x - ink.width,
            ink.y - bounds.y,
            bounds.y + bounds.height - ink.y - ink.height,
          ])
        )
          throw Error("ER cell lost its measured clearance");
      }
      x += plan.widths[column];
    }
  }
}

function applyKnownCells(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
) {
  if (
    svg.querySelector(
      ".cluster,.clusters > g,foreignObject,use,image,svg,[data-zg-er-reflow],[data-zg-er-cell-padding]",
    )
  )
    return false;
  const records = plainErCellRecords(source);
  const nodes = [...svg.querySelectorAll<SVGGElement>("g.node")];
  if (!records || !nodes.length || nodes.length !== records.size) return false;
  const names = nodes.map(
    (node) => node.querySelector(":scope > g.label.name")?.textContent ?? "",
  );
  if (
    new Set(names).size !== names.length ||
    names.some((name) => !records.has(name))
  )
    return false;
  const knownChild =
    "g.outer-path,g.label.name,g.label.attribute-type,g.label.attribute-name,g.label.attribute-keys,g.label.attribute-comment,g.row-rect-even,g.row-rect-odd,g.divider";
  if (
    nodes.some((node) =>
      [...node.children].some((child) => !child.matches(knownChild)),
    )
  )
    return false;
  const tables = nodes.map((node) => inspectErTable(node, svg, records));
  if (tables.some((table) => !table)) return false;
  if (
    tables.some((table) => {
      if (!table) return true;
      const expected = records.get(table.title.text.textContent ?? "");
      return (
        expected?.length !== table.rows.length ||
        table.rows.some((row, i) => {
          const record = expected[i];
          return (
            row[0].text.textContent !== record.type ||
            row[1].text.textContent !== record.name ||
            row[2].text.textContent?.replace(/\s+/gu, "") !== record.keys ||
            row[3].text.textContent !== record.comment
          );
        })
      );
    })
  )
    return false;
  const paths = [
    ...svg.querySelectorAll<SVGPathElement>(
      'path.relationshipLine[data-edge="true"]',
    ),
  ];
  if (
    [...svg.querySelectorAll('path[data-edge="true"]')].length !== paths.length
  )
    return false;
  const routes = paths.map((path) => ({
    path,
    matrix: nativeRelativeMatrix(path, svg),
    d: path.getAttribute("d") ?? "",
  }));
  if (
    routes.some(
      (route) =>
        !route.matrix ||
        !knownErRelationshipPaint(svg, route.path) ||
        !stretchErPathY(route.d, 1, route.matrix.f),
    )
  )
    return false;
  const labels = [...svg.querySelectorAll<SVGGElement>("g.edgeLabel")].map(
    (group) => ({ group, box: nativeRootBox(group, svg) }),
  );
  if (
    labels.some((label) => !label.box) ||
    [...svg.querySelectorAll("text")].some(
      (text) => !text.closest("g.node,g.edgeLabel,defs"),
    )
  )
    return false;
  const view = svg.viewBox.baseVal;
  const viewport = {
    x: view.x,
    y: view.y,
    width: view.width,
    height: view.height,
  };
  if (!(viewport.width > 0 && viewport.height > 0)) return false;
  const outputScale = Math.min(
    paper.plannedScale,
    paper.widthPt / (0.75 * viewport.width),
    paper.heightPt / (0.75 * viewport.height),
  );
  if (!(outputScale > 0)) return false;
  const beforeWidth = svg.getBBox().width;
  const inspected = tables as ErTable[];
  const plans: CellPlan[] = [];
  for (const table of inspected) {
    const stroke = erTableRuleWidth(table);
    if (stroke > 3) return false;
    // Reserve 2.25 pt before final font rasterization. The delivered SVG can
    // round its scaled font metrics differently; retain at least 1.5 pt then.
    const plan = planCells(table, 2 * (3 / outputScale + stroke / 2));
    if (!plan) return false;
    plans.push(plan);
  }
  const scale = Math.max(
    1,
    ...plans.map((plan, i) => plan.minimumHeight / inspected[i].box.height),
  );
  if (
    !Number.isFinite(scale) ||
    scale > 2 ||
    viewport.height * scale * outputScale * 0.75 > paper.heightPt + 0.01
  )
    return false;
  for (const [i, table] of inspected.entries())
    applyCells(table, plans[i], scale, svg);
  for (const route of routes) {
    const path = stretchErPathY(route.d, scale, route.matrix?.f ?? 0);
    if (!path) throw Error("Unknown ER route after spacing");
    route.path.setAttribute("d", path);
    route.path.removeAttribute("data-points");
  }
  for (const { group, box } of labels) {
    if (!box) throw Error("ER caption bounds changed");
    const dy = (box.y + box.height / 2) * (scale - 1);
    group.setAttribute(
      "transform",
      `translate(0,${dy}) ${group.getAttribute("transform") ?? ""}`,
    );
  }
  for (const [index, table] of inspected.entries())
    verifyCells(table, plans[index], outputScale, svg);
  svg.setAttribute(
    "viewBox",
    `${viewport.x} ${viewport.y * scale} ${viewport.width} ${viewport.height * scale}`,
  );
  const after = svg.getBBox();
  if (Math.abs(after.width - beforeWidth) > 0.1)
    throw Error("ER padding changed the width budget");
  return true;
}

/** Improve cell spacing only when the entire recognized drawing can retain
 * its width, type size, source-bound records, relationship paint and paper fit.
 * Optional trials restore the full previous SVG after any refusal or failure. */
export function padErTableCells(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
) {
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  try {
    if (applyKnownCells(svg, source, paper)) return true;
  } catch {
    // Restore below, including text already wrapped by a rejected width trial.
  }
  svg.innerHTML = original;
  for (const attribute of [...svg.attributes])
    svg.removeAttributeNode(attribute);
  for (const attribute of attributes) svg.setAttributeNodeNS(attribute);
  return false;
}
