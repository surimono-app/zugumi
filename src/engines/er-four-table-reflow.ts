import { erBranchRoute } from "../native-er-branch";
import {
  erBoxesTouch,
  erExpanded,
  erMonotoneHorizontalEnds,
} from "../native-er-clearance";
import { erFourTableBranch } from "../native-er-four-table";
import { erRelationshipMarkerBounds } from "../native-er-visibility";
import type { PaperInput } from "../paper";
import { nativeRelativeMatrix, nativeRootBox } from "./class-reflow";
import { inspectErRecordGraph } from "./er-record-graph";
import { erTableRuleWidth, reshapeErRecords } from "./er-reflow";

const center = (box: { y: number; height: number }) => box.y + box.height / 2;
const MARK = "data-zg-er-four-table-reflow";

function applyFourTable(svg: SVGSVGElement, paper: PaperInput, source: string) {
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
  for (const table of tables)
    reshapeErRecords(table, budget, Math.max(8, stroke + 6));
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
  if (contentWidth + 20 > available + 0.05) return false;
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
  for (const { route, points } of routed) {
    const path = erBranchRoute(
      { x: points[0].x - route.matrix.e, y: points[0].y - route.matrix.f },
      { x: points[1].x - route.matrix.e, y: points[1].y - route.matrix.f },
    );
    if (!path) throw Error("ER four-table relationship space unavailable");
    route.path.setAttribute("d", path);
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
  // Re-measure painted caption boxes after all mutations. A caption must
  // remain clear of every table, glyph and route, including the other fork.
  const rootBox = (element: SVGGraphicsElement, pad = 0) => {
    const box = nativeRootBox(element, svg);
    if (!box) throw Error("ER four-table final geometry unavailable");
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
  svg.setAttribute(
    "viewBox",
    `${bounds.x - 10} ${bounds.y - 10} ${bounds.width + 20} ${bounds.height + 20}`,
  );
  return true;
}

/** Reflow only a fully recognized horizontal four-table branch with one continuation.
 * A refused trial restores every SVG byte and namespace-aware root attribute. */
export function reflowErFourTable(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
) {
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  try {
    if (applyFourTable(svg, paper, source)) return true;
  } catch {
    // An optional paper-fit candidate must never leak a partial transformation.
  }
  svg.innerHTML = original;
  for (const attribute of [...svg.attributes])
    svg.removeAttributeNode(attribute);
  for (const attribute of attributes) svg.setAttributeNodeNS(attribute);
  return false;
}
