import { erBranchHub, erBranchRoute } from "../native-er-branch";
import {
  erBoxesTouch,
  erExpanded,
  erMonotoneHorizontalEnds,
} from "../native-er-clearance";
import { plainErCellRecords } from "../native-er-comments";
import { erRelationshipMarkerBounds } from "../native-er-visibility";
import type { PaperInput } from "../paper";
import { nativeRelativeMatrix, nativeRootBox } from "./class-reflow";
import { erCommentBranchIdentity } from "./er-comment-branch-identity";
import { inspectErRecordGraph } from "./er-record-graph";
import { erTableRuleWidth, reshapeErRecords } from "./er-reflow";

const MARK = "data-zg-er-comment-branch";
const center = (box: { y: number; height: number }) => box.y + box.height / 2;
class CommentBranchCaptionContact extends Error {}

function applyCommentBranch(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
  extraHubPadding = 0,
) {
  const records = plainErCellRecords(source);
  if (
    !/^\s*direction\s+LR\s*$/mu.test(source) ||
    (records?.size !== 3 && records?.size !== 4) ||
    ![...records.values()].some((rows) =>
      rows.some((row) => row.comment.trim()),
    ) ||
    svg.querySelector("[data-zg-er-row-padding],[data-zg-er-branch-reflow]")
  )
    return false;
  const graph = inspectErRecordGraph(
    svg,
    paper,
    source,
    records.size,
    MARK,
    erMonotoneHorizontalEnds,
    records.size === 3 ? 2 : 3,
  );
  if (!graph) return false;
  if (graph.side !== 1) return false;
  const { tables, routes, captions, available, stroke } = graph;
  // Try a different record structure only after ordinary automatic comment
  // wrapping proved necessary. Comments remain optional on other records:
  // their empty fields retain the same source ownership and paint audit.
  // Earlier natural candidates may already fit on a wider page.
  if (
    !tables.some((table) =>
      table.rows.some(
        (row) => row[3].text.querySelectorAll(":scope > tspan.row").length > 1,
      ),
    )
  )
    return false;
  const branch = erBranchHub(
    tables.map((table) => table.box),
    routes.map((route) => route.ids),
    records.size === 3 ? 2 : 3,
  );
  if (branch?.side !== 1) return false;
  const mutable = new Map<Element, Set<string>>([
    [svg, new Set(["viewBox"])],
    ...routes.map(
      (route) =>
        [route.path, new Set(["d", "data-points"])] as [Element, Set<string>],
    ),
    ...captions.map(
      (caption) =>
        [caption.group, new Set(["transform"])] as [Element, Set<string>],
    ),
  ]);
  for (const table of tables) {
    mutable.set(
      table.node,
      new Set(["transform", MARK, "data-zg-er-row-layout"]),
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
  const identityUnchanged = erCommentBranchIdentity(svg, mutable);
  // Keep the existing branch's conservative glyph corridor. Vertical record
  // content frees table width without rotating the source's horizontal ranks.
  const gap = Math.max(
    88,
    ...captions.map((label) => label.box.width + 48 * Math.max(1, stroke)),
  );
  const budget = (available - gap - 20) / 2;
  if (budget < 80) return false;
  const pad = Math.max(8, stroke + 6);
  const hub = tables[branch.hub];
  for (const table of tables)
    reshapeErRecords(
      table,
      budget,
      pad + (table === hub ? extraHubPadding : 0),
    );
  const leaves = branch.leaves.map((id) => tables[id]);
  let leafWidth = Math.max(...leaves.map((table) => table.width));
  // Equal budgets are only a first trial. A complete indivisible name can
  // require a slightly wider leaf rank while the hub still has unused width.
  // Reallocate between ranks; never shrink the word or lower its type size.
  if (hub.width + gap + leafWidth + 20 > available + 0.05) {
    const hubBudget = available - gap - leafWidth - 20 - 0.05;
    if (hubBudget < 48) return false;
    reshapeErRecords(hub, hubBudget, pad + extraHubPadding);
  }
  if (hub.width + gap + leafWidth + 20 > available + 0.05) {
    const leafBudget = available - gap - hub.width - 20 - 0.05;
    if (leafBudget < 48) return false;
    for (const table of leaves) reshapeErRecords(table, leafBudget, pad);
    leafWidth = Math.max(...leaves.map((table) => table.width));
  }
  const contentWidth = hub.width + gap + leafWidth;
  if (contentWidth + 20 > available + 0.05) return false;
  // Height is measured after every width decision, including a donor that
  // gained a text line. Earlier equal-budget heights are never reused.
  const leafGap = Math.max(
    32,
    ...captions.map((label) => label.box.height + 16),
  );
  const totalHeight =
    leaves.reduce((sum, table) => sum + table.height, 0) +
    leafGap * (leaves.length - 1);
  // With three leaves the middle route needs its own horizontal lane. The
  // center of the entire stack moves when an outer leaf gains a record;
  // align the hub with the middle leaf instead, retaining every port offset.
  // The two-leaf layout keeps its existing centered placement.
  const hubCenter =
    leaves.length === 3
      ? leaves[0].height + leafGap + leaves[1].height / 2
      : totalHeight / 2;
  const top = Math.min(0, hubCenter - hub.height / 2);
  const bottom = Math.max(totalHeight, hubCenter + hub.height / 2);
  const height = bottom - top;
  if ((height + 20) * paper.plannedScale * 0.75 > paper.heightPt + 0.01)
    return false;
  const positions = tables.map(() => ({ x: 0, y: 0 }));
  positions[branch.hub] = {
    x: 10 + hub.width / 2,
    y: 10 - top + hubCenter,
  };
  const leafX = 10 + hub.width + gap + leafWidth / 2;
  let leafTop = 10 - top;
  for (const id of branch.leaves) {
    positions[id] = { x: leafX, y: leafTop + tables[id].height / 2 };
    leafTop += tables[id].height + leafGap;
  }
  for (const [index, table] of tables.entries()) {
    const parent = table.node.parentElement as unknown as SVGGraphicsElement;
    const matrix = nativeRelativeMatrix(parent, svg);
    if (!matrix) throw Error("ER comment branch parent changed");
    table.node.setAttribute(
      "transform",
      `translate(${positions[index].x - matrix.e},${positions[index].y - matrix.f})`,
    );
    table.node.setAttribute(MARK, "true");
  }
  const routed = routes.map((route) => ({
    route,
    points: route.ids.map((id, i) => ({
      x:
        positions[id].x +
        (i === 0 ? route.sign : -route.sign) *
          (tables[id].width / 2 + route.offsets[i].gap),
      y: positions[id].y + route.offsets[i].y * tables[id].height,
    })),
  }));
  const bands = routed
    .map(({ points }) => ({
      top: Math.min(...points.map((point) => point.y)),
      bottom: Math.max(...points.map((point) => point.y)),
    }))
    .sort((a, b) => a.top - b.top);
  if (
    bands
      .slice(1)
      .some(
        (band, index) =>
          bands[index].bottom + 12 * Math.max(1, stroke) > band.top,
      )
  )
    throw Error("ER comment branch marker lanes overlap");
  const markerInk = [];
  const finalPaths = new Map<SVGPathElement, string>();
  for (const { route, points } of routed) {
    const path = erBranchRoute(
      { x: points[0].x - route.matrix.e, y: points[0].y - route.matrix.f },
      { x: points[1].x - route.matrix.e, y: points[1].y - route.matrix.f },
    );
    if (!path) throw Error("ER comment branch route unavailable");
    route.path.setAttribute("d", path);
    if (route.path.getAttribute("d") !== path)
      throw Error("ER comment branch route write changed");
    finalPaths.set(route.path, path);
    route.path.removeAttribute("data-points");
    const starts = erRelationshipMarkerBounds(
      svg,
      route.path,
      "start",
      points[0],
      route.sign,
    );
    const ends = erRelationshipMarkerBounds(
      svg,
      route.path,
      "end",
      points[1],
      route.sign,
    );
    if (!starts || !ends)
      throw Error("ER comment branch marker measurement unavailable");
    const ink = [...starts, ...ends];
    markerInk.push(...ink);
    const label = captions.find((caption) => caption.edge === route);
    if (!label)
      throw Error("ER comment branch caption lost its source relation");
    const leaf = route.ids.find((id) => id !== branch.hub);
    if (leaf === undefined) throw Error("ER comment branch lost its leaf");
    const lowerBranch = positions[leaf].y > positions[branch.hub].y;
    const y = lowerBranch
      ? Math.max(
          ...ink.map((box) => box.bottom),
          ...points.map((point) => point.y),
        ) +
        label.box.height / 2 +
        4
      : Math.min(
          ...ink.map((box) => box.top),
          ...points.map((point) => point.y),
        ) -
        label.box.height / 2 -
        4;
    label.group.setAttribute(
      "transform",
      `translate(${(points[0].x + points[1].x) / 2 - label.box.x - label.box.width / 2},${y - center(label.box)}) ${label.group.getAttribute("transform") ?? ""}`,
    );
  }
  // Layout-owned attributes are excluded from the source identity snapshot.
  // Bind them before any geometry audit so a measurement cannot silently
  // replace a relationship, nor let a later padding retry hide that change.
  const drawnContent = svg.innerHTML;
  const geometryUnchanged = () =>
    svg.innerHTML === drawnContent &&
    [...finalPaths].every(
      ([path, expected]) => path.getAttribute("d") === expected,
    );
  const box = (element: SVGGraphicsElement, padding = 0) => {
    const b = nativeRootBox(element, svg);
    if (!b || !Object.values(b).every(Number.isFinite))
      throw Error("ER comment branch final measurement unavailable");
    return erExpanded(
      { left: b.x, top: b.y, right: b.x + b.width, bottom: b.y + b.height },
      padding,
    );
  };
  const obstacles = [
    ...tables.map((table) => box(table.outer, erTableRuleWidth(table) / 2)),
    ...routes.map((route) => box(route.path, route.stroke / 2)),
    ...markerInk,
  ];
  const labels = captions.map((label) => box(label.group));
  if (
    labels.some((label, i) =>
      [...obstacles, ...labels.filter((_, j) => i !== j)].some((other) =>
        erBoxesTouch(label, other, 2),
      ),
    )
  ) {
    // A new padding trial may recover geometry, but must never hide a source,
    // ownership or paint mutation that happened before this contact audit.
    if (!identityUnchanged() || !geometryUnchanged())
      throw Error("ER comment branch source, paint or geometry changed");
    throw new CommentBranchCaptionContact(
      "ER comment branch caption touches ink",
    );
  }
  for (const table of tables) {
    const half = erTableRuleWidth(table) / 2;
    for (const [i, row] of table.rows.entries()) {
      const record = box(table.fills[i]);
      const cells = row
        .filter((cell) => cell.text.textContent?.trim())
        .map((cell) => box(cell.text));
      for (const [index, cell] of cells.entries()) {
        if (
          Math.min(
            cell.left - record.left,
            record.right - cell.right,
            cell.top - record.top,
            record.bottom - cell.bottom,
          ) <
          half + 2 / paper.plannedScale - 0.05
        )
          throw Error("ER comment record lost its physical gutter");
        if (
          cells.slice(index + 1).some((other) => erBoxesTouch(cell, other, 0))
        )
          throw Error("ER comment record labels overlap");
      }
    }
  }
  // Keep the same geometry snapshot through the final bounds and root write.
  const bounds = svg.getBBox();
  if (
    ![bounds.x, bounds.y, bounds.width, bounds.height].every(Number.isFinite) ||
    bounds.width <= 0 ||
    bounds.height <= 0 ||
    bounds.width + 20 > available + 0.05 ||
    (bounds.height + 20) * paper.plannedScale * 0.75 > paper.heightPt + 0.01
  )
    throw Error("ER comment branch escaped its paper budget");
  const viewBox = `${bounds.x - 10} ${bounds.y - 10} ${bounds.width + 20} ${bounds.height + 20}`;
  svg.setAttribute("viewBox", viewBox);
  if (
    !identityUnchanged() ||
    !geometryUnchanged() ||
    svg.getAttribute("viewBox") !== viewBox
  )
    throw Error("ER comment branch source, ownership or paint changed");
  return true;
}

/** Optional stacked records for an explicitly preserved LR comment branch.
 * The caller protects fixed layouts and explicit settings before admission. */
export function reflowErCommentBranch(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
) {
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  const records = plainErCellRecords(source);
  const mixedFourTables =
    records?.size === 4 &&
    [...records.values()].some((rows) =>
      rows.some((row) => !row.comment.trim()),
    );
  // Omitting a comment can shorten the hub enough that its middle caption
  // touches a neighbouring route. Try two larger inner gutters only for that
  // measured contact. Every trial starts from the original SVG and retains
  // the same source, marker, type, paper-budget and final-geometry checks.
  for (const extra of mixedFourTables ? [0, 4, 8] : [0]) {
    let retry = false;
    try {
      if (applyCommentBranch(svg, paper, source, extra)) return true;
    } catch (error) {
      retry = error instanceof CommentBranchCaptionContact;
    }
    svg.innerHTML = original;
    for (const attribute of [...svg.attributes])
      svg.removeAttributeNode(attribute);
    // Keep the snapshot detached: a later trial may update the restored
    // viewBox attribute before failing its final write or identity check.
    for (const attribute of attributes)
      svg.setAttributeNodeNS(attribute.cloneNode() as Attr);
    if (!retry) break;
  }
  return false;
}
