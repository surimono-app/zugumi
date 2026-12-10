import { erBranchHub, erBranchRoute } from "../native-er-branch";
import {
  erBoxesTouch,
  erExpanded,
  erMonotoneHorizontalEnds,
} from "../native-er-clearance";
import { allocateErPlainBranchWidths } from "../native-er-plain-branch";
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
const MARK = "data-zg-er-plain-branch";

function applyPlainBranch(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
  mode: "long-hub" | "compound-key",
  widthBudget?: ErWidthBudgetObserver,
) {
  const graph = inspectErRecordGraph(
    svg,
    paper,
    source,
    3,
    MARK,
    erMonotoneHorizontalEnds,
    2,
  );
  if (!graph) return false;
  const { tables, routes, captions, side, available, stroke } = graph;
  const branch = erBranchHub(
    tables.map((table) => table.box),
    routes.map((route) => route.ids),
  );
  if (
    branch?.side !== 1 ||
    side !== 1 ||
    tables.some((table) =>
      table.rows.some((row) => row[3].text.textContent !== ""),
    )
  )
    return false;
  if (
    mode === "compound-key" &&
    !tables.some((table) =>
      table.rows.some((row) =>
        /^(?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))+$/u.test(
          row[2].text.textContent ?? "",
        ),
      ),
    )
  )
    return false;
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
  // Keep the older branch's conservative caption corridor. This change
  // obtains room from the record columns, without narrowing marker lanes.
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
    if (!start || !end)
      throw Error("ER plain branch marker bounds unavailable");
    const forward = Math.max(0, ...start.map((box) => box.right));
    const backward = Math.max(0, ...end.map((box) => -box.left));
    return {
      route,
      width:
        forward + backward + route.offsets[0].gap + route.offsets[1].gap + 8,
    };
  });
  const gap = Math.max(
    88,
    ...captions.map((label) => label.box.width + 48 * Math.max(1, stroke)),
    ...markerWidths.map((item) => item.width),
  );
  const equalBudget = (available - gap - 20) / 2;
  if (equalBudget < 48) return false;
  const pad = Math.max(8, stroke + 6);
  for (const table of tables) reshapeErRecords(table, 48, pad);
  if (!identityUnchanged())
    throw Error("ER plain branch source, ownership or paint changed");
  const hub = tables[branch.hub];
  const leaves = branch.leaves.map((id) => tables[id]);
  // The ordinary entry only admits a long hub. A compound key may instead
  // spend height after the complete column-layout attempt has refused; that
  // separate entry cannot replace an already successful short-record layout.
  if (mode === "long-hub" && hub.width <= equalBudget + 0.05) return false;
  const widths = allocateErPlainBranchWidths(
    [hub.width, Math.max(...leaves.map((table) => table.width))],
    available - gap - 21,
  );
  if (!widths) {
    if (widthBudget) {
      const budget = measureErWidthBudget(
        source,
        paper,
        widthBudget.requestedMinFontSizePt,
        "three-table-branch",
        tables,
        tables.map((_, index) => (index === branch.hub ? 0 : 1)),
        [
          {
            index: 0,
            minimumWidthPt: gap,
            policyMinimumPt: 88,
            captionMinimumPt: Math.max(
              0,
              ...captions.map(
                (label) => label.box.width + 48 * Math.max(1, stroke),
              ),
            ),
            markerMinimumPt: Math.max(
              0,
              ...markerWidths.map((item) => item.width),
            ),
          },
        ],
      );
      if (budget && identityUnchanged()) widthBudget.record(budget);
    }
    return false;
  }
  for (const [index, table] of tables.entries())
    reshapeErRecords(table, widths[index === branch.hub ? 0 : 1], pad);
  if (!identityUnchanged())
    throw Error("ER plain branch source, ownership or paint changed");
  const [upper, lower] = leaves;
  const leafGap = Math.max(
    32,
    ...captions.map((label) => label.box.height + 16),
  );
  const totalHeight = upper.height + lower.height + leafGap;
  const height = Math.max(totalHeight, hub.height);
  if ((height + 20) * paper.plannedScale * 0.75 > paper.heightPt + 0.01)
    return false;
  const leafWidth = Math.max(upper.width, lower.width);
  const contentWidth = hub.width + gap + leafWidth;
  if (contentWidth + 20 > available + 0.05) return false;
  const positions = tables.map(() => ({ x: 0, y: 0 }));
  positions[branch.hub] = { x: 10 + hub.width / 2, y: 10 + height / 2 };
  const leafX = 10 + hub.width + gap + leafWidth / 2;
  const top = 10 + (height - totalHeight) / 2;
  positions[branch.leaves[0]] = { x: leafX, y: top + upper.height / 2 };
  positions[branch.leaves[1]] = {
    x: leafX,
    y: top + upper.height + leafGap + lower.height / 2,
  };
  const finalTransforms = new Map<SVGElement, string>();
  const place = (element: SVGElement, transform: string) => {
    element.setAttribute("transform", transform);
    if (element.getAttribute("transform") !== transform)
      throw Error("ER plain branch placement write changed");
    finalTransforms.set(element, transform);
  };
  for (const [index, table] of tables.entries()) {
    const parent = table.node.parentElement as unknown as SVGGraphicsElement;
    const matrix = nativeRelativeMatrix(parent, svg);
    if (!matrix) throw Error("ER plain branch parent coordinates changed");
    place(
      table.node,
      `translate(${positions[index].x - matrix.e},${positions[index].y - matrix.f})`,
    );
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
    throw Error(
      "ER plain branch relationships do not have separate marker lanes",
    );
  const finalPaths = new Map<SVGPathElement, string>();
  for (const { route, points } of routed) {
    const path = erBranchRoute(
      { x: points[0].x - route.matrix.e, y: points[0].y - route.matrix.f },
      { x: points[1].x - route.matrix.e, y: points[1].y - route.matrix.f },
    );
    if (!path) throw Error("ER plain branch relationship space unavailable");
    route.path.setAttribute("d", path);
    if (route.path.getAttribute("d") !== path)
      throw Error("ER plain branch route write changed");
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
        throw Error("ER plain branch final marker bounds unavailable");
      const ink = [...starts, ...ends];
      const lower = route.ids.includes(branch.leaves[1]);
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
      place(
        label.group,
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
      throw Error("ER plain branch final geometry unavailable");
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
        throw Error("ER plain branch marker inspection changed");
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
    throw Error("ER plain branch caption touches unrelated ink");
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
      throw Error("ER plain branch heading lost its physical gutter");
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
          throw Error("ER plain branch record lost its physical gutter");
        if (
          cells
            .slice(cellIndex + 1)
            .some((other) => erBoxesTouch(cell, other, 0))
        )
          throw Error("ER plain branch record labels overlap");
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
    throw Error("ER plain branch output escaped its paper budget");
  const viewBox = `${bounds.x - 10} ${bounds.y - 10} ${bounds.width + 20} ${bounds.height + 20}`;
  svg.setAttribute("viewBox", viewBox);
  if (
    !identityUnchanged() ||
    svg.innerHTML !== drawnContent ||
    svg.getAttribute("viewBox") !== viewBox ||
    [...finalTransforms].some(
      ([element, expected]) => element.getAttribute("transform") !== expected,
    ) ||
    [...finalPaths].some(
      ([path, expected]) => path.getAttribute("d") !== expected,
    )
  )
    throw Error("ER plain branch final identity changed");
  return true;
}

/** Stack a source-bound plain LR branch with a long hub, or a compound key
 * after column-layout refusal. Refused candidates restore the complete SVG. */
export function reflowErPlainBranch(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
  mode: "long-hub" | "compound-key" = "long-hub",
  widthBudget?: ErWidthBudgetObserver,
) {
  const original = svg.innerHTML;
  const serialized = widthBudget ? svg.outerHTML : undefined;
  let refusedBudget: ErWidthBudget | undefined;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  try {
    if (
      applyPlainBranch(
        svg,
        paper,
        source,
        mode,
        widthBudget && {
          requestedMinFontSizePt: widthBudget.requestedMinFontSizePt,
          record: (budget) => {
            refusedBudget = budget;
          },
        },
      )
    )
      return true;
  } catch {
    // This optional candidate must not leak mutations after any failed audit.
    refusedBudget = undefined;
  }
  svg.innerHTML = original;
  for (const attribute of [...svg.attributes])
    svg.removeAttributeNode(attribute);
  for (const attribute of attributes)
    svg.setAttributeNodeNS(attribute.cloneNode() as Attr);
  try {
    // Measurements describe only a safely refused trial. A later restore
    // failure or mutation cannot leave behind a credible-looking record.
    if (refusedBudget && svg.outerHTML === serialized)
      widthBudget?.record(refusedBudget);
  } catch {
    // An optional diagnostic observer cannot turn a refusal into a failure.
  }
  return false;
}
