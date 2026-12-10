import { erBranchRoute } from "../native-er-branch";
import {
  erBoxesTouch,
  erExpanded,
  erMonotoneHorizontalEnds,
} from "../native-er-clearance";
import { erFourTableBranch } from "../native-er-four-table";
import { allocateErRankWidths } from "../native-er-rank-width";
import { erRelationshipMarkerBounds } from "../native-er-visibility";
import type {
  ErWidthBudget,
  ErWidthBudgetObserver,
} from "../native-er-width-budget";
import type { PaperInput } from "../paper";
import { nativeRelativeMatrix, nativeRootBox } from "./class-reflow";
import { erCommentBranchIdentity } from "./er-comment-branch-identity";
import { inspectErRecordGraph } from "./er-record-graph";
import { erTableRuleWidth, reshapeErRecords } from "./er-reflow";
import { measureErWidthBudget } from "./er-width-budget";

const center = (box: { y: number; height: number }) => box.y + box.height / 2;
const MARK = "data-zg-er-four-table-reflow";
const WIDTH_MARK = "data-zg-er-rank-width";
class FourTableWidthOverflow extends Error {}

function applyFourTable(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
  allocateRanks = false,
  widthBudget?: ErWidthBudgetObserver,
) {
  const graph = inspectErRecordGraph(
    svg,
    paper,
    source,
    4,
    MARK,
    erMonotoneHorizontalEnds,
  );
  if (!graph) return false;
  const { tables, routes, captions, side, available, stroke } = graph;
  const branch = erFourTableBranch(
    tables.map((table) => table.box),
    routes.map((route) => route.ids),
    side,
  );
  if (!branch) return false;
  // The second allocation is limited to the measured plain LR continuation.
  // Existing comments, reverse direction and already successful trials retain
  // their ordinary candidate and width policy.
  const canAllocate =
    side === 1 &&
    tables.every((table) =>
      table.rows.every((row) => row[3].text.textContent === ""),
    );
  if (allocateRanks && !canAllocate) return false;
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
      new Set(["transform", MARK, WIDTH_MARK, "data-zg-er-row-layout"]),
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
  // Put captions outside the relation's vertical ink band. Horizontal room
  // then pays for actual marker projections, not a label between two glyphs.
  const continuation = routes.find((route) => route.ids.includes(branch.end));
  if (!continuation) return false;
  const markerWidths = routes.map((route) => {
    const start = erRelationshipMarkerBounds(
      svg,
      route.path,
      "start",
      { x: 0, y: 0 },
      1,
    );
    const end = erRelationshipMarkerBounds(
      svg,
      route.path,
      "end",
      { x: 0, y: 0 },
      1,
    );
    if (!start || !end) throw Error("ER four-table marker bounds unavailable");
    const forward = Math.max(0, ...start.map((box) => box.right));
    const backward = Math.max(0, ...end.map((box) => -box.left));
    return {
      route,
      width:
        forward + backward + route.offsets[0].gap + route.offsets[1].gap + 8,
    };
  });
  const corridor = (continuing: boolean) =>
    Math.max(
      64,
      ...captions
        .filter((label) => (label.edge === continuation) === continuing)
        .map((label) => label.box.width + 12),
      ...markerWidths
        .filter((item) => (item.route === continuation) === continuing)
        .map((item) => item.width),
    );
  const gaps = [corridor(false), corridor(true)];
  const budget = (available - gaps[0] - gaps[1] - 20) / 3;
  if (budget < 48) return false;
  const pad = Math.max(8, stroke + 6);
  for (const table of tables)
    reshapeErRecords(table, allocateRanks ? 48 : budget, pad);
  if (!identityUnchanged())
    throw Error("ER four-table source, ownership or paint changed");
  if (allocateRanks) {
    // At the existing 48-unit floor, the record helper measures complete word,
    // title and type/key requirements. It never splits a source word to fit.
    const minimum = [
      tables[branch.hub].width,
      Math.max(...branch.branches.map((id) => tables[id].width)),
      tables[branch.end].width,
    ];
    const widths = allocateErRankWidths(
      minimum,
      available - gaps[0] - gaps[1] - 21,
    );
    if (!widths) {
      if (widthBudget) {
        const measured = measureErWidthBudget(
          source,
          paper,
          widthBudget.requestedMinFontSizePt,
          "four-table-continuation",
          tables,
          tables.map((_, index) =>
            index === branch.hub ? 0 : index === branch.end ? 2 : 1,
          ),
          gaps.map((gap, index) => ({
            index,
            minimumWidthPt: gap,
            policyMinimumPt: 64,
            captionMinimumPt: Math.max(
              0,
              ...captions
                .filter(
                  (label) => (label.edge === continuation) === (index === 1),
                )
                .map((label) => label.box.width + 12),
            ),
            markerMinimumPt: Math.max(
              0,
              ...markerWidths
                .filter(
                  (item) => (item.route === continuation) === (index === 1),
                )
                .map((item) => item.width),
            ),
          })),
        );
        if (measured && identityUnchanged()) widthBudget.record(measured);
      }
      return false;
    }
    for (const [index, table] of tables.entries())
      reshapeErRecords(
        table,
        widths[index === branch.hub ? 0 : index === branch.end ? 2 : 1],
        pad,
      );
    if (!identityUnchanged())
      throw Error("ER four-table source, ownership or paint changed");
  }
  const [upper, lower] = branch.branches.map((id) => tables[id]);
  const leafGap = Math.max(
    32,
    ...captions.map((label) => label.box.height + 16),
  );
  const totalHeight = upper.height + lower.height + leafGap;
  const hub = tables[branch.hub],
    end = tables[branch.end];
  const height = Math.max(
    totalHeight,
    hub.height,
    end.height + totalHeight - tables[branch.through].height,
  );
  if ((height + 20) * paper.plannedScale * 0.75 > paper.heightPt + 0.01)
    return false;
  const ranks = [hub.width, Math.max(upper.width, lower.width), end.width];
  const contentWidth =
    ranks.reduce((sum, width) => sum + width, 0) + gaps[0] + gaps[1];
  if (contentWidth + 20 > available + 0.05) {
    if (!identityUnchanged())
      throw Error("ER four-table source, ownership or paint changed");
    if (!allocateRanks && canAllocate)
      throw new FourTableWidthOverflow(
        "ER four-table equal ranks exceed paper width",
      );
    return false;
  }
  const centers = [
    ranks[0] / 2,
    ranks[0] + gaps[0] + ranks[1] / 2,
    ranks[0] + gaps[0] + ranks[1] + gaps[1] + ranks[2] / 2,
  ].map((x) => 10 + (side > 0 ? x : contentWidth - x));
  const positions = tables.map(() => ({ x: 0, y: 0 }));
  const upperHeight = Math.max(
    upper.height,
    branch.through === branch.branches[0] ? end.height : 0,
  );
  const lowerHeight = Math.max(
    lower.height,
    branch.through === branch.branches[1] ? end.height : 0,
  );
  const spread = upperHeight + leafGap + lowerHeight;
  const top = 10 + (height - spread) / 2;
  positions[branch.hub] = { x: centers[0], y: 10 + height / 2 };
  positions[branch.branches[0]] = { x: centers[1], y: top + upperHeight / 2 };
  positions[branch.branches[1]] = {
    x: centers[1],
    y: top + upperHeight + leafGap + lowerHeight / 2,
  };
  positions[branch.end] = { x: centers[2], y: positions[branch.through].y };
  for (const [index, table] of tables.entries()) {
    const parent = table.node.parentElement as unknown as SVGGraphicsElement;
    const matrix = nativeRelativeMatrix(parent, svg);
    if (!matrix) throw Error("ER four-table parent coordinates changed");
    table.node.setAttribute(
      "transform",
      `translate(${positions[index].x - matrix.e},${positions[index].y - matrix.f})`,
    );
    table.node.removeAttribute("data-zg-er-reflow");
    table.node.setAttribute(MARK, "true");
    if (allocateRanks) table.node.setAttribute(WIDTH_MARK, "true");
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
    .filter(({ route }) => route !== continuation)
    .map(({ points }) => ({
      top: Math.min(...points.map((point) => point.y)),
      bottom: Math.max(...points.map((point) => point.y)),
    }))
    .sort((a, b) => a.top - b.top);
  if (bands[0].bottom + 12 * Math.max(1, stroke) > bands[1].top)
    throw Error(
      "ER four-table relationships do not have separate marker lanes",
    );
  const finalPaths = new Map<SVGPathElement, string>();
  for (const { route, points } of routed) {
    const path = erBranchRoute(
      { x: points[0].x - route.matrix.e, y: points[0].y - route.matrix.f },
      { x: points[1].x - route.matrix.e, y: points[1].y - route.matrix.f },
    );
    if (!path) throw Error("ER four-table relationship space unavailable");
    route.path.setAttribute("d", path);
    if (route.path.getAttribute("d") !== path)
      throw Error("ER four-table route write changed");
    finalPaths.set(route.path, path);
    route.path.removeAttribute("data-points");
    const label = captions.find((caption) => caption.edge === route);
    if (label) {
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
        throw Error("ER four-table final marker bounds unavailable");
      const ink = [...starts, ...ends];
      const lower =
        route !== continuation && route.ids.includes(branch.branches[1]);
      const y = lower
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
  }
  const drawnContent = svg.innerHTML;
  // Re-measure painted caption boxes after all mutations. A caption must
  // remain clear of every table, glyph and route, including the other fork.
  const rootBox = (element: SVGGraphicsElement, pad = 0) => {
    const box = nativeRootBox(element, svg);
    if (
      !box ||
      ![box.x, box.y, box.width, box.height].every(Number.isFinite) ||
      box.width < 0 ||
      box.height < 0
    )
      throw Error("ER four-table final geometry unavailable");
    return erExpanded(
      {
        left: box.x,
        top: box.y,
        right: box.x + box.width,
        bottom: box.y + box.height,
      },
      pad,
    );
  };
  const obstacles = [
    ...tables.map((table) => rootBox(table.outer, erTableRuleWidth(table) / 2)),
    ...routes.map((route) => rootBox(route.path, route.stroke / 2)),
    ...routed.flatMap(({ route, points }) => {
      const start = erRelationshipMarkerBounds(
        svg,
        route.path,
        "start",
        points[0],
        route.sign,
      );
      const end = erRelationshipMarkerBounds(
        svg,
        route.path,
        "end",
        points[1],
        route.sign,
      );
      if (!start || !end)
        throw Error("ER four-table marker inspection changed");
      return [...start, ...end];
    }),
  ];
  const captionBoxes = captions.map((caption) => rootBox(caption.group));
  if (
    captionBoxes.some((box, i) =>
      [...obstacles, ...captionBoxes.filter((_, j) => j !== i)].some((other) =>
        erBoxesTouch(box, other, 2),
      ),
    )
  )
    throw Error("ER four-table caption touches unrelated ink");
  for (const table of tables) {
    const half = erTableRuleWidth(table) / 2;
    const title = rootBox(table.title.text),
      outline = rootBox(table.outer),
      firstRecord = rootBox(table.fills[0]);
    if (
      Math.min(
        title.left - outline.left,
        outline.right - title.right,
        title.top - outline.top,
        firstRecord.top - title.bottom,
      ) <
      half + 2 / (0.75 * paper.plannedScale) - 0.05
    )
      throw Error("ER four-table heading lost its physical gutter");
    for (const [index, row] of table.rows.entries()) {
      const record = rootBox(table.fills[index]);
      const cells = row
        .filter((cell) => cell.text.textContent?.trim())
        .map((cell) => rootBox(cell.text));
      for (const [cellIndex, cell] of cells.entries()) {
        if (
          Math.min(
            cell.left - record.left,
            record.right - cell.right,
            cell.top - record.top,
            record.bottom - cell.bottom,
          ) <
          half + 2 / (0.75 * paper.plannedScale) - 0.05
        )
          throw Error("ER four-table record lost its physical gutter");
        if (
          cells
            .slice(cellIndex + 1)
            .some((other) => erBoxesTouch(cell, other, 0))
        )
          throw Error("ER four-table record labels overlap");
      }
    }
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
    (bounds.height + 20) * paper.plannedScale * 0.75 > paper.heightPt + 0.01
  )
    throw Error("ER four-table output escaped its paper budget");
  const viewBox = `${bounds.x - 10} ${bounds.y - 10} ${bounds.width + 20} ${bounds.height + 20}`;
  svg.setAttribute("viewBox", viewBox);
  if (
    !identityUnchanged() ||
    svg.innerHTML !== drawnContent ||
    svg.getAttribute("viewBox") !== viewBox ||
    [...finalPaths].some(
      ([path, expected]) => path.getAttribute("d") !== expected,
    )
  )
    throw Error("ER four-table final identity changed");
  return true;
}

/** Reflow only a fully recognized horizontal four-table branch with one continuation.
 * A refused trial restores every SVG byte and namespace-aware root attribute. */
export function reflowErFourTable(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
  widthBudget?: ErWidthBudgetObserver,
) {
  const original = svg.innerHTML;
  const serialized = widthBudget ? svg.outerHTML : undefined;
  let refusedBudget: ErWidthBudget | undefined;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  for (const allocateRanks of [false, true]) {
    let retry = false;
    try {
      if (
        applyFourTable(
          svg,
          paper,
          source,
          allocateRanks,
          widthBudget && {
            requestedMinFontSizePt: widthBudget.requestedMinFontSizePt,
            record: (budget) => {
              refusedBudget = budget;
            },
          },
        )
      )
        return true;
    } catch (error) {
      refusedBudget = undefined;
      retry = !allocateRanks && error instanceof FourTableWidthOverflow;
    }
    svg.innerHTML = original;
    for (const attribute of [...svg.attributes])
      svg.removeAttributeNode(attribute);
    // Every attempt receives new Attr nodes; a later write must not mutate
    // the detached snapshot used to restore a failed second allocation.
    for (const attribute of attributes)
      svg.setAttributeNodeNS(attribute.cloneNode() as Attr);
    if (!retry) break;
  }
  try {
    if (refusedBudget && svg.outerHTML === serialized)
      widthBudget?.record(refusedBudget);
  } catch {
    // Width explanations are optional and cannot invalidate the retained SVG.
  }
  return false;
}
