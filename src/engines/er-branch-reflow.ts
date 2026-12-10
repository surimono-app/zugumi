import { erBranchHub, erBranchRoute } from "../native-er-branch";
import { erMonotoneHorizontalEnds } from "../native-er-clearance";
import { plainErCellRecords } from "../native-er-comments";
import { knownErRelationshipPaint } from "../native-er-visibility";
import type { ErWidthBudgetObserver } from "../native-er-width-budget";
import type { PaperInput } from "../paper";
import { nativeRelativeMatrix, nativeRootBox } from "./class-reflow";
import { reflowErCommentBranch } from "./er-comment-branch-reflow";
import { reflowErPlainBranch } from "./er-plain-branch-reflow";
import {
  type ErTable,
  erTableRuleWidth,
  inspectErTable,
  reshapeErTable,
} from "./er-reflow";

const center = (box: { y: number; height: number }) => box.y + box.height / 2;
const MARK = "data-zg-er-branch-reflow";

function applyBranch(svg: SVGSVGElement, paper: PaperInput, source: string) {
  const directions = [...source.matchAll(/^\s*direction\s+(LR|RL)\s*$/gmu)];
  if (directions.length !== 1) return false;
  const available = paper.widthPt / (0.75 * paper.plannedScale);
  if (!(available > 0) || svg.viewBox.baseVal.width <= available + 0.05)
    return false;
  if (
    svg.querySelector(
      `.cluster,.clusters > g,foreignObject,use,image,svg,[data-zg-er-reflow],[data-zg-er-cell-padding],[${MARK}]`,
    )
  )
    return false;
  const records = plainErCellRecords(source);
  const nodes = [...svg.querySelectorAll<SVGGElement>("g.node")];
  if (records?.size !== 3 || nodes.length !== 3) return false;
  // Comment-bearing cells already have a dedicated padding path. Do not
  // reinterpret authored comment breaks or compete with that width contract.
  if ([...records.values()].some((rows) => rows.some((row) => row.comment)))
    return false;
  const knownChild =
    "g.outer-path,g.label.name,g.label.attribute-type,g.label.attribute-name,g.label.attribute-keys,g.label.attribute-comment,g.row-rect-even,g.row-rect-odd,g.divider";
  if (
    nodes.some((node) =>
      [...node.children].some((child) => !child.matches(knownChild)),
    )
  )
    return false;
  const inspected = nodes.map((node) => inspectErTable(node, svg, records));
  if (inspected.some((table) => !table)) return false;
  const tables = inspected as ErTable[];
  const names = tables.map((table) => table.title.text.textContent ?? "");
  if (new Set(names).size !== 3) return false;
  for (const [i, table] of tables.entries()) {
    const rows = records.get(names[i]);
    if (
      rows?.length !== table.rows.length ||
      table.rows.some(
        (row, index) =>
          row[0].text.textContent !== rows[index].type ||
          row[1].text.textContent !== rows[index].name ||
          row[2].text.textContent?.replace(/\s+/gu, "") !== rows[index].keys ||
          row[3].text.textContent !== "",
      ) ||
      erTableRuleWidth(table) > 3
    )
      return false;
  }
  const paths = [
    ...svg.querySelectorAll<SVGPathElement>('path[data-edge="true"]'),
  ];
  if (
    paths.length !== 2 ||
    paths.some((path) => !path.classList.contains("relationshipLine"))
  )
    return false;
  const nearest = (point: { x: number; y: number }) =>
    tables
      .map((table, index) => ({
        index,
        distance: Math.hypot(
          Math.max(
            table.box.x - point.x,
            0,
            point.x - table.box.x - table.box.width,
          ),
          Math.max(
            table.box.y - point.y,
            0,
            point.y - table.box.y - table.box.height,
          ),
        ),
      }))
      .sort((a, b) => a.distance - b.distance);
  const edges = paths.map((path) => {
    if (!knownErRelationshipPaint(svg, path)) return undefined;
    const stroke = Number.parseFloat(getComputedStyle(path).strokeWidth);
    if (!Number.isFinite(stroke) || stroke <= 0 || stroke > 3) return undefined;
    const ends = erMonotoneHorizontalEnds(path.getAttribute("d") ?? "");
    const matrix = nativeRelativeMatrix(path, svg);
    if (!ends || !matrix) return undefined;
    const points = [ends.start, ends.end].map((point) => ({
      x: point.x + matrix.e,
      y: point.y + matrix.f,
    }));
    const owners = points.map(nearest);
    if (
      owners.some(
        (list) =>
          list[0].distance > 24 || list[1].distance < list[0].distance + 1,
      )
    )
      return undefined;
    const ids = owners.map((list) => list[0].index) as [number, number];
    if (ids[0] === ids[1]) return undefined;
    const sign = Math.sign(points[1].x - points[0].x);
    const offsets = points.map((point, i) => {
      const box = tables[ids[i]].box;
      const side = i === 0 ? sign : -sign;
      return {
        gap: (point.x - box.x - (side > 0 ? box.width : 0)) * side,
        y: (point.y - center(box)) / box.height,
      };
    });
    if (
      offsets.some(
        (offset) =>
          offset.gap < -0.1 || offset.gap > 24 || Math.abs(offset.y) >= 0.48,
      )
    )
      return undefined;
    return {
      path,
      ids,
      offsets,
      sign,
      matrix,
      stroke,
      id: path.getAttribute("data-id"),
    };
  });
  if (edges.some((edge) => !edge)) return false;
  const routes = edges as Array<NonNullable<(typeof edges)[number]>>;
  if (
    routes.some((route) => !route.id) ||
    new Set(routes.map((route) => route.id)).size !== 2
  )
    return false;
  const branch = erBranchHub(
    tables.map((table) => table.box),
    routes.map((route) => route.ids),
  );
  if (!branch || branch.side !== (directions[0][1] === "LR" ? 1 : -1))
    return false;
  const labels = [...svg.querySelectorAll<SVGGElement>("g.edgeLabel")]
    .filter((label) => label.textContent?.trim())
    .map((group) => {
      const owners = group.querySelectorAll("g.label[data-id]");
      const box = nativeRootBox(group, svg);
      if (owners.length !== 1 || !box) return undefined;
      const edge = routes.find(
        (route) => route.id === owners[0].getAttribute("data-id"),
      );
      return edge ? { group, box, edge } : undefined;
    });
  if (
    labels.some((label) => !label) ||
    [...svg.querySelectorAll("text")].some(
      (text) => !text.closest("g.node,g.edgeLabel,defs"),
    )
  )
    return false;
  const captions = labels as Array<NonNullable<(typeof labels)[number]>>;
  if (new Set(captions.map((label) => label.edge.id)).size !== captions.length)
    return false;
  const stroke = Math.max(
    ...tables.map(erTableRuleWidth),
    ...routes.map((route) => route.stroke),
  );
  // Reserve a full cardinality-marker corridor at both table ends. The
  // caption occupies the middle; its opaque background never covers a glyph.
  const gap = Math.max(
    88,
    ...captions.map((label) => label.box.width + 48 * Math.max(1, stroke)),
  );
  const budget = (available - gap - 20) / 2;
  if (budget < 80) return false;
  for (const table of tables) {
    reshapeErTable(table, budget, Math.max(8, stroke + 6));
  }
  const [upper, lower] = branch.leaves.map((index) => tables[index]);
  const leafGap = Math.max(
    32,
    ...captions.map((label) => label.box.height + 16),
  );
  const totalHeight = upper.height + lower.height + leafGap;
  const height = Math.max(totalHeight, tables[branch.hub].height);
  if ((height + 20) * paper.plannedScale * 0.75 > paper.heightPt + 0.01)
    return false;
  const positions = tables.map(() => ({ x: 0, y: 0 }));
  const hub = tables[branch.hub];
  const leafWidth = Math.max(upper.width, lower.width);
  const contentWidth = hub.width + gap + leafWidth;
  if (contentWidth + 20 > available + 0.05) return false;
  const hubX =
    branch.side > 0 ? 10 + hub.width / 2 : 10 + leafWidth + gap + hub.width / 2;
  const leafX =
    branch.side > 0 ? 10 + hub.width + gap + leafWidth / 2 : 10 + leafWidth / 2;
  positions[branch.hub] = { x: hubX, y: 10 + height / 2 };
  positions[branch.leaves[0]] = {
    x: leafX,
    y: 10 + (height - totalHeight) / 2 + upper.height / 2,
  };
  positions[branch.leaves[1]] = {
    x: leafX,
    y:
      10 +
      (height - totalHeight) / 2 +
      upper.height +
      leafGap +
      lower.height / 2,
  };
  for (const [index, table] of tables.entries()) {
    const parent = table.node.parentElement as unknown as SVGGraphicsElement;
    const matrix = nativeRelativeMatrix(parent, svg);
    if (!matrix) throw Error("ER branch parent coordinates changed");
    table.node.setAttribute(
      "transform",
      `translate(${positions[index].x - matrix.e},${positions[index].y - matrix.f})`,
    );
    table.node.removeAttribute("data-zg-er-reflow");
    table.node.setAttribute(MARK, "true");
  }
  const routed = routes.map((route) => {
    const points = route.ids.map((id, i) => {
      const side = i === 0 ? route.sign : -route.sign;
      return {
        x:
          positions[id].x +
          side * (tables[id].width / 2 + route.offsets[i].gap),
        y: positions[id].y + route.offsets[i].y * tables[id].height,
      };
    });
    return { route, points };
  });
  const bands = routed
    .map(({ points }) => ({
      top: Math.min(...points.map((point) => point.y)),
      bottom: Math.max(...points.map((point) => point.y)),
    }))
    .sort((a, b) => a.top - b.top);
  if (bands[0].bottom + 12 * Math.max(1, stroke) > bands[1].top)
    throw Error("ER branch relationships do not have separate marker lanes");
  for (const { route, points } of routed) {
    const path = erBranchRoute(
      { x: points[0].x - route.matrix.e, y: points[0].y - route.matrix.f },
      { x: points[1].x - route.matrix.e, y: points[1].y - route.matrix.f },
    );
    if (!path) throw Error("ER branch relationship space unavailable");
    route.path.setAttribute("d", path);
    route.path.removeAttribute("data-points");
    const label = captions.find((caption) => caption.edge === route);
    if (label)
      label.group.setAttribute(
        "transform",
        `translate(${(points[0].x + points[1].x) / 2 - label.box.x - label.box.width / 2},${(points[0].y + points[1].y) / 2 - center(label.box)}) ${label.group.getAttribute("transform") ?? ""}`,
      );
  }
  const bounds = svg.getBBox();
  // Chromium includes a zero-width empty cell's translated point in getBBox;
  // WebKit omits it. Validate the delivered bounds against the actual page
  // budget, without assuming that empty cells have identical browser bounds.
  if (
    ![bounds.x, bounds.y, bounds.width, bounds.height].every(Number.isFinite) ||
    bounds.width <= 0 ||
    bounds.height <= 0 ||
    bounds.width + 20 > available + 0.05 ||
    bounds.height > height + 0.1
  )
    throw Error("ER branch output escaped its paper budget");
  svg.setAttribute(
    "viewBox",
    `${bounds.x - 10} ${bounds.y - 10} ${bounds.width + 20} ${bounds.height + 20}`,
  );
  return true;
}

/** Reflow only a fully recognized plain horizontal two-leaf ER branch.
 * A refused trial restores every SVG byte and namespace-aware root attribute. */
export function reflowErBranch(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
  allowStackedLayout = false,
  widthBudget?: ErWidthBudgetObserver,
) {
  if (allowStackedLayout && reflowErCommentBranch(svg, paper, source))
    return true;
  if (
    allowStackedLayout &&
    reflowErPlainBranch(svg, paper, source, "long-hub", widthBudget)
  )
    return true;
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  let refused = false;
  try {
    if (applyBranch(svg, paper, source)) return true;
    refused = true;
  } catch {
    // An optional paper-fit candidate must never leak a partial transformation.
  }
  svg.innerHTML = original;
  for (const attribute of [...svg.attributes])
    svg.removeAttributeNode(attribute);
  for (const attribute of attributes) svg.setAttributeNodeNS(attribute);
  // A short compound key can make side-by-side columns too wide even though
  // stacked records fit. Retain successful column layouts, and never retry
  // after an exception or without the existing explicit-setting permission.
  return (
    refused &&
    allowStackedLayout &&
    reflowErPlainBranch(svg, paper, source, "compound-key", widthBudget)
  );
}
