import { erInnerTableSpace, erJointTableWidths } from "../native-er-cell-space";
import {
  type ErBox,
  erAbsoluteControlPoints,
  erBoxesTouch,
  erExpanded,
} from "../native-er-clearance";
import { plainErCellRecords } from "../native-er-comments";
import { stretchErPathY } from "../native-er-padding";
import {
  erRelationshipMarkerBounds,
  knownErRelationshipPaint,
} from "../native-er-visibility";
import type { PaperInput } from "../paper";
import {
  nativeLabelWordWidth,
  nativeRelativeMatrix,
  nativeRootBox,
  wrapStyledNativeText,
} from "./class-reflow";
import { erCommentBranchIdentity } from "./er-comment-branch-identity";
import { hasUnmeasuredErLayoutPaint } from "./er-layout-paint";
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
  expanded?: { x: number; width: number };
  joint?: boolean;
  horizontal?: {
    title: number;
    titleWidth: number;
    rows: number[][];
    widths: number[][];
  };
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

/** When whole identifiers leave no safe width for additional gutters, retain
 * every existing text row and horizontal coordinate. Only the row heights and
 * their surrounding vertical space may change. Column boundaries come from
 * the drawn rules, rather than inferred text widths. */
function planRows(
  table: ErTable,
  pad: number,
  svg: SVGSVGElement,
): CellPlan | undefined {
  const outer = nativeRootBox(table.outer, svg);
  const title = nativeRootBox(table.title.text, svg);
  const known = (box: ReturnType<typeof nativeRootBox>) =>
    box &&
    [box.x, box.y, box.width, box.height].every(Number.isFinite) &&
    box.width >= 0 &&
    box.height >= 0;
  if (!outer || !title || !known(outer) || !known(title)) return;
  const present = table.widths.map((value, i) => value > 0 || i < 2);
  const vertical = table.rules.map((rule) => nativeRootBox(rule, svg));
  if (vertical.some((box) => !known(box))) return;
  const cuts = [
    outer.x,
    ...vertical
      .filter((box) => box && box.width < 0.1 && box.height > 1)
      .map((box) => box?.x ?? NaN)
      .sort((a, b) => a - b),
    outer.x + outer.width,
  ];
  if (
    cuts.length !== present.filter(Boolean).length + 1 ||
    cuts.some(
      (value, i) => !Number.isFinite(value) || (i > 0 && value <= cuts[i - 1]),
    )
  )
    return;
  let index = 0;
  const widths = present.map((value) =>
    value ? cuts[++index] - cuts[index - 1] : 0,
  );
  const boxes = table.rows.map((row) =>
    row.map((item) => nativeRootBox(item.text, svg)),
  );
  if (boxes.some((row) => row.some((box) => !known(box)))) return;
  const header = title.height + pad;
  const heights = boxes.map(
    (row) => Math.max(...row.map((box) => box?.height ?? NaN)) + pad,
  );
  const horizontal = {
    title: title.x - outer.x,
    titleWidth: title.width,
    widths: boxes.map((row) => row.map((box) => box?.width ?? NaN)),
    rows: boxes.map((row) => row.map((box) => (box?.x ?? NaN) - outer.x)),
  };
  return {
    widths,
    header,
    heights,
    minimumHeight: header + heights.reduce((sum, value) => sum + value, 0),
    pad,
    horizontal,
  };
}

/** Include the complete cardinality ink, not only the path's unpainted box.
 * A borrowed cell strip must not cover a route, marker, or relationship label. */
function occupiedErInk(svg: SVGSVGElement, paths: SVGPathElement[]) {
  const occupied: ErBox[] = [];
  for (const path of paths) {
    const matrix = nativeRelativeMatrix(path, svg);
    const points = erAbsoluteControlPoints(path.getAttribute("d") ?? "");
    const bounds = nativeRootBox(path, svg);
    const stroke = Number.parseFloat(getComputedStyle(path).strokeWidth);
    if (!matrix || !points || !bounds || !Number.isFinite(stroke)) return;
    occupied.push(
      erExpanded(
        {
          left: bounds.x,
          top: bounds.y,
          right: bounds.x + bounds.width,
          bottom: bounds.y + bounds.height,
        },
        stroke / 2,
      ),
    );
    for (const side of ["start", "end"] as const) {
      const ordered = side === "start" ? points : [...points].reverse();
      const end = ordered[0];
      const next = ordered.find(
        (point) => Math.hypot(point.x - end.x, point.y - end.y) > 0.01,
      );
      if (!next) return;
      // Borrowing a horizontal gutter never moves an endpoint. Restrict this
      // fallback to vertical endpoint tangents, which remain on the same side.
      if (Math.abs(next.x - end.x) > 0.01) return;
      const direction = side === "start" ? next.y - end.y : end.y - next.y;
      const rotation = direction > 0 ? 1 : -1;
      const ink = erRelationshipMarkerBounds(
        svg,
        path,
        side,
        { x: 0, y: 0 },
        1,
      );
      if (!ink) return;
      for (const box of ink) {
        const corners = [
          [box.left, box.top],
          [box.left, box.bottom],
          [box.right, box.top],
          [box.right, box.bottom],
        ].map(([x, y]) => ({
          x: end.x + matrix.e - rotation * y,
          y: end.y + matrix.f + rotation * x,
        }));
        occupied.push({
          left: Math.min(...corners.map((point) => point.x)),
          right: Math.max(...corners.map((point) => point.x)),
          top: Math.min(...corners.map((point) => point.y)),
          bottom: Math.max(...corners.map((point) => point.y)),
        });
      }
    }
  }
  for (const label of svg.querySelectorAll<SVGGElement>("g.edgeLabel")) {
    const box = nativeRootBox(label, svg);
    if (!box) return;
    occupied.push({
      left: box.x,
      top: box.y,
      right: box.x + box.width,
      bottom: box.y + box.height,
    });
  }
  return occupied.every((box) => Object.values(box).every(Number.isFinite))
    ? occupied
    : undefined;
}

/** Decide sibling widths on the original vertical layout. Reducing an already
 * expanded drawing would also shrink marker offsets and label clearances; the
 * selected width plan instead lowers the expansion needed by the existing
 * common vertical transform. A donor may gain at most one comment row. */
function denserSiblingPlans(
  svg: SVGSVGElement,
  tables: ErTable[],
  plans: CellPlan[],
  paths: SVGPathElement[],
  outputScale: number,
) {
  const heightScale = (values: CellPlan[]) =>
    Math.max(
      1,
      ...values.map((plan, i) => plan.minimumHeight / tables[i].box.height),
    );
  const originalScale = heightScale(plans);
  if (originalScale <= 1.01) return plans;
  const occupied = occupiedErInk(svg, paths);
  if (!occupied) return plans;
  const boxes = tables.map((table, i) => ({
    ...table.box,
    ...plans[i].expanded,
  }));
  const fonts = tables.flatMap((table) =>
    table.rows.flatMap((row) =>
      row.map((cell) =>
        Number.parseFloat(getComputedStyle(cell.text).fontSize),
      ),
    ),
  );
  if (fonts.some((size) => !Number.isFinite(size) || size <= 0)) return plans;
  const gap = Math.max(12 / outputScale, ...fonts);
  const rows = (table: ErTable) =>
    table.rows.map(
      (row) => row[3].text.querySelectorAll(":scope > tspan.row").length,
    );
  const previousRows = tables.map(rows);
  let selected = plans;
  let selectedScale = originalScale;
  for (let receiver = 0; receiver < tables.length; receiver++) {
    // Search at most six estimated physical points, in 0.1875 pt steps.
    // The first equally good plan wins, so a sibling never donates extra width
    // without a further measurable reduction in the whole drawing's height.
    for (let step = 0; step <= 32; step++) {
      const trade = erJointTableWidths(
        boxes,
        receiver,
        gap,
        step / 4 / outputScale,
      );
      if (!trade) continue;
      const changes = [trade.receiver, trade.donor];
      const strips = changes.map((next) => {
        const prior = boxes[next.index];
        const changedLeft = Math.abs(next.x - prior.x) > 0.01;
        return {
          left: changedLeft
            ? Math.min(next.x, prior.x)
            : Math.min(next.x + next.width, prior.x + prior.width),
          right: changedLeft
            ? Math.max(next.x, prior.x)
            : Math.max(next.x + next.width, prior.x + prior.width),
          top: prior.y,
          bottom: prior.y + prior.height,
        };
      });
      if (
        strips.some(
          (strip) =>
            strip.right - strip.left > 0.01 &&
            occupied.some((ink) => erBoxesTouch(strip, ink, 2 / outputScale)),
        )
      )
        continue;
      const candidate = [...plans];
      let valid = true;
      for (const next of changes) {
        const table = tables[next.index],
          pad = plans[next.index].pad;
        if (table.title.text.getBBox().width + pad > next.width) {
          valid = false;
          break;
        }
        const plan = planCells(
          { ...table, box: { ...table.box, x: next.x, width: next.width } },
          pad,
        );
        if (!plan) {
          valid = false;
          break;
        }
        candidate[next.index] = {
          ...plan,
          expanded: { x: next.x, width: next.width },
          joint: true,
        };
      }
      if (!valid) continue;
      const donorRows = rows(tables[trade.donor.index]);
      if (
        donorRows.some(
          (count, i) => count > previousRows[trade.donor.index][i] + 1,
        )
      )
        continue;
      const scale = heightScale(candidate);
      if (scale < selectedScale - 0.01) {
        selected = candidate;
        selectedScale = scale;
      }
    }
  }
  // Width trials share text nodes. Restore every selected row, including the
  // unchanged plan when all joint proposals were refused.
  return selected.map((plan, i) => {
    const restored = planCells(
      { ...tables[i], box: { ...tables[i].box, ...plan.expanded } },
      plan.pad,
    );
    if (
      !restored ||
      Math.abs(restored.minimumHeight - plan.minimumHeight) > 0.05
    )
      throw Error("ER joint width plan could not restore its measured rows");
    return { ...restored, expanded: plan.expanded, joint: plan.joint };
  });
}

function applyCells(
  table: ErTable,
  plan: CellPlan,
  scale: number,
  svg: SVGSVGElement,
) {
  const original = table.outer.getBBox();
  const left = original.x + (plan.expanded ? plan.expanded.x - table.box.x : 0);
  const tableWidth = plan.expanded?.width ?? original.width;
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
    left +
      (plan.horizontal?.title ??
        (tableWidth - table.title.text.getBBox().width) / 2),
    top + plan.pad / 2,
  );
  paintErPathGroup(table.outer, erRectangle(left, top, tableWidth, height));
  let y = top + plan.header;
  for (const [index, row] of table.rows.entries()) {
    let x = left;
    for (const [column, item] of row.entries()) {
      place(
        item,
        plan.horizontal
          ? left + plan.horizontal.rows[index][column]
          : x + plan.pad / 2,
        y + plan.pad / 2,
      );
      x += plan.widths[column];
    }
    paintErPathGroup(
      table.fills[index],
      erRectangle(left, y, tableWidth, plan.heights[index] + spare),
    );
    y += plan.heights[index] + spare;
  }
  const rules = [`M${left},${top + plan.header} H${left + tableWidth}`];
  let x = left;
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
  table.node.setAttribute(
    plan.horizontal ? "data-zg-er-row-padding" : "data-zg-er-cell-padding",
    "true",
  );
  if (plan.expanded) table.node.setAttribute("data-zg-er-inner-gap", "true");
  if (plan.joint) table.node.setAttribute("data-zg-er-joint-width", "true");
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
  if (
    plan.horizontal &&
    (![title.x, title.width].every(Number.isFinite) ||
      Math.abs(title.x - outer.x - plan.horizontal.title) > 0.05 ||
      Math.abs(title.width - plan.horizontal.titleWidth) > 0.05)
  )
    throw Error("ER row padding changed horizontal heading placement");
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
            ...(plan.horizontal ? [] : [ink.x - x, right - ink.x - ink.width]),
            ink.y - bounds.y,
            bounds.y + bounds.height - ink.y - ink.height,
          ])
        )
          throw Error("ER cell lost its measured clearance");
        if (
          plan.horizontal &&
          ink &&
          (![ink.x, ink.width].every(Number.isFinite) ||
            Math.abs(ink.x - outer.x - plan.horizontal.rows[index][column]) >
              0.05 ||
            Math.abs(ink.width - plan.horizontal.widths[index][column]) > 0.05)
        )
          throw Error("ER row padding changed horizontal text placement");
      }
      x += plan.widths[column];
    }
  }
}

/** Wrapping changes row ancestry, so retained span attributes alone do not
 * preserve CSS-dependent character paint. Use the same effective-paint and
 * ownership contract as the optional record branch, with only cell geometry
 * and automatic whitespace presentation allowed to change. */
function cellIdentity(
  svg: SVGSVGElement,
  tables: ErTable[],
  paths: SVGPathElement[],
  labels: SVGGElement[],
) {
  const mutable = new Map<Element, Set<string>>([
    [svg, new Set(["viewBox"])],
    ...paths.map(
      (path) => [path, new Set(["d", "data-points"])] as [Element, Set<string>],
    ),
    ...labels.map(
      (group) => [group, new Set(["transform"])] as [Element, Set<string>],
    ),
  ]);
  for (const table of tables) {
    mutable.set(
      table.node,
      new Set([
        "transform",
        "data-zg-er-cell-padding",
        "data-zg-er-row-padding",
        "data-zg-er-inner-gap",
        "data-zg-er-joint-width",
      ]),
    );
    for (const cell of [table.title, ...table.rows.flat()]) {
      mutable.set(cell.group, new Set(["transform"]));
      mutable.set(
        cell.text,
        new Set([
          "y",
          "style.white-space",
          "style.white-space-collapse",
          "style.text-wrap-mode",
          "style.white-space-trim",
        ]),
      );
    }
    for (const group of [table.outer, ...table.fills, ...table.rules])
      for (const path of group.querySelectorAll(":scope > path"))
        mutable.set(path, new Set(["d"]));
  }
  return erCommentBranchIdentity(svg, mutable);
}

function applyKnownCells(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
  verticalOnly = false,
) {
  if (
    svg.querySelector(
      ".cluster,.clusters > g,foreignObject,use,image,svg,[data-zg-er-reflow],[data-zg-er-cell-padding],[data-zg-er-row-padding]",
    )
  )
    return false;
  if (
    hasUnmeasuredErLayoutPaint(
      svg,
      svg.querySelectorAll<SVGElement>(
        "g.node, g.node *, g.edgeLabel, g.edgeLabel *",
      ),
    )
  )
    return false;
  const records = plainErCellRecords(source);
  const nodes = [...svg.querySelectorAll<SVGGElement>("g.node")];
  if (!records || !nodes.length || nodes.length !== records.size) return false;
  // The vertical-only fallback is verified for a three-table layout whose
  // attributes all carry descriptive comments. Other topologies and plain
  // records retain the established full-padding and dedicated fit candidates.
  if (
    verticalOnly &&
    (records.size !== 3 ||
      [...records.values()].some((rows) =>
        rows.some((row) => !row.comment.trim()),
      ))
  )
    return false;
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
  const before = svg.getBBox();
  if (
    ![before.x, before.y, before.width, before.height].every(Number.isFinite) ||
    before.width <= 0 ||
    before.height <= 0
  )
    return false;
  const inspected = tables as ErTable[];
  const identityUnchanged = cellIdentity(
    svg,
    inspected,
    paths,
    labels.map((label) => label.group),
  );
  let plans: CellPlan[] = [];
  const descriptiveBranch =
    records.size === 3 &&
    paths.length === 2 &&
    [...records.values()].every((rows) =>
      rows.every((row) => row.comment.trim()),
    );
  for (const [index, table] of inspected.entries()) {
    const stroke = erTableRuleWidth(table);
    if (stroke > 3) return false;
    // Reserve 2.25 pt before final font rasterization. The delivered SVG can
    // round its scaled font metrics differently; retain at least 1.5 pt then.
    const pad = 2 * (3 / outputScale + stroke / 2);
    let plan = verticalOnly ? planRows(table, pad, svg) : planCells(table, pad);
    if (!plan && !verticalOnly && descriptiveBranch) {
      const boxes = inspected.map((item, i) => ({
        ...item.box,
        ...plans[i]?.expanded,
      }));
      const fontSizes = inspected.flatMap((item) =>
        item.rows.flatMap((row) =>
          row.map((cell) =>
            Number.parseFloat(getComputedStyle(cell.text).fontSize),
          ),
        ),
      );
      // Keep at least one body em and 9 physical points between sibling
      // tables. Ink exclusions below additionally protect the actual routes,
      // cardinalities and captions; the gap is never treated as empty by name.
      const gap = Math.max(12 / outputScale, ...fontSizes);
      const space = fontSizes.every((size) => Number.isFinite(size) && size > 0)
        ? erInnerTableSpace(boxes, index, gap)
        : undefined;
      const occupied = space ? occupiedErInk(svg, paths) : undefined;
      if (space && occupied) {
        const trials = Array.from(
          { length: Math.ceil(space.maximum / 2) },
          (_, i) => Math.min((i + 1) * 2, space.maximum),
        );
        let best: CellPlan | undefined;
        for (const extra of trials) {
          const expanded = {
            x: table.box.x - (space.side < 0 ? extra : 0),
            width: table.box.width + extra,
          };
          const strip = {
            left: space.side < 0 ? expanded.x : table.box.x + table.box.width,
            right: space.side < 0 ? table.box.x : expanded.x + expanded.width,
            top: table.box.y,
            bottom: table.box.y + table.box.height,
          };
          if (occupied.some((box) => erBoxesTouch(strip, box, 2 / outputScale)))
            continue;
          const candidate = planCells(
            { ...table, box: { ...table.box, ...expanded } },
            pad,
          );
          if (
            candidate &&
            (!best || candidate.minimumHeight < best.minimumHeight - 0.05)
          )
            best = { ...candidate, expanded };
        }
        if (best?.expanded) {
          // Trials wrap the same text nodes. Restore the selected width's
          // rows before applying its measurements, including a smaller tie.
          const selected = planCells(
            { ...table, box: { ...table.box, ...best.expanded } },
            pad,
          );
          if (selected) plan = { ...selected, expanded: best.expanded };
        }
      }
    }
    if (!plan) return false;
    plans.push(plan);
  }
  if (!verticalOnly && descriptiveBranch && paper.plannedScale < 1)
    plans = denserSiblingPlans(svg, inspected, plans, paths, outputScale);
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
  const finishedContent = svg.innerHTML;
  const viewBox = `${viewport.x} ${viewport.y * scale} ${viewport.width} ${viewport.height * scale}`;
  svg.setAttribute("viewBox", viewBox);
  const after = svg.getBBox();
  if (
    ![after.x, after.y, after.width, after.height].every(Number.isFinite) ||
    after.width <= 0 ||
    after.height <= 0 ||
    Math.abs(after.width - before.width) > 0.1
  )
    throw Error("ER padding changed the width budget");
  if (
    !identityUnchanged() ||
    svg.innerHTML !== finishedContent ||
    svg.getAttribute("viewBox") !== viewBox
  )
    throw Error("ER padding changed source, ownership or paint");
  return true;
}

/** Improve cell spacing only when the entire recognized drawing can retain
 * its width, type size, source-bound records, relationship paint and paper fit.
 * Optional trials restore the full previous SVG after any refusal or failure. */
function padKnownErCells(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
  verticalOnly = false,
) {
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  try {
    if (applyKnownCells(svg, source, paper, verticalOnly)) return true;
  } catch {
    // Restore below, including text already wrapped by a rejected width trial.
  }
  svg.innerHTML = original;
  for (const attribute of [...svg.attributes])
    svg.removeAttributeNode(attribute);
  for (const attribute of attributes) svg.setAttributeNodeNS(attribute);
  return false;
}

export function padErTableCells(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
) {
  return padKnownErCells(svg, source, paper);
}

/** A vertical-only fallback for three descriptive tables. Horizontal gutters
 * are retained, not certified. Full cell padding remains preferred. */
export function padErTableRows(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
) {
  return padKnownErCells(svg, source, paper, true);
}
