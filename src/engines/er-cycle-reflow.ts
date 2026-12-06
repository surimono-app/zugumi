import { erBranchRoute } from "../native-er-branch";
import { erBoxesTouch, erExpanded } from "../native-er-clearance";
import {
  erCycleReturnRoute,
  erCycleRouteEnds,
  erThreeTableCycle,
} from "../native-er-cycle";
import { erRelationshipMarkerBounds } from "../native-er-visibility";
import type { PaperInput } from "../paper";
import { nativeRelativeMatrix, nativeRootBox } from "./class-reflow";
import { inspectErRecordGraph } from "./er-record-graph";
import { erTableRuleWidth, reshapeErRecords } from "./er-reflow";

const center = (box: { y: number; height: number }) => box.y + box.height / 2;
const MARK = "data-zg-er-cycle-reflow";

function applyCycle(svg: SVGSVGElement, paper: PaperInput, source: string) {
  const graph = inspectErRecordGraph(
    svg,
    paper,
    source,
    3,
    MARK,
    erCycleRouteEnds,
  );
  if (!graph) return false;
  const { tables, routes, captions, side, available, stroke } = graph;
  const cycle = erThreeTableCycle(
    tables.map((table) => table.box),
    routes.map((route) => route.ids),
    routes.map((route) => !!route.detour),
    side,
  );
  if (!cycle) return false;
  const [firstRoute, secondRoute, returning] = cycle.routeIndexes.map(
    (i) => routes[i],
  );
  // The original upper/lower ports remain ordered. Do not move a return
  // across a forward relation or infer a lower route from ambiguous ports.
  if (
    firstRoute.offsets[0].y >= -0.02 ||
    secondRoute.offsets[1].y >= -0.02 ||
    returning.offsets.some((offset) => offset.y <= 0.02) ||
    !returning.detour ||
    returning.detour.level + returning.matrix.f <
      tables[cycle.ranks[1]].box.y + tables[cycle.ranks[1]].box.height + 2
  )
    return false;
  const forwards = [firstRoute, secondRoute];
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
    if (!start || !end) throw Error("ER cycle marker geometry unavailable");
    return {
      route,
      start: Math.max(0, ...start.map((box) => box.right)),
      end: Math.max(0, ...end.map((box) => -box.left)),
    };
  });
  const returnMarkers = markerWidths.find((item) => item.route === returning);
  if (!returnMarkers) return false;
  const gaps = forwards.map((route, i) => {
    const label = captions.find((label) => label.edge === route);
    if (!label) throw Error("ER cycle caption binding changed");
    const markers = markerWidths.find((item) => item.route === route);
    if (!markers) throw Error("ER cycle marker binding changed");
    // The return turns within each gap, beyond both actual glyph projections.
    const returnEnd = i === 0 ? returnMarkers.end : returnMarkers.start;
    return Math.max(
      72,
      label.box.width + 12,
      markers.start +
        markers.end +
        route.offsets[0].gap +
        route.offsets[1].gap +
        8,
      2 * (returnEnd + returning.offsets[i === 0 ? 1 : 0].gap + 14),
    );
  });
  const budget = (available - gaps[0] - gaps[1] - 20) / 3;
  if (budget < 48) return false;
  for (const table of tables)
    reshapeErRecords(table, budget, Math.max(8, stroke + 6));
  const ranked = cycle.ranks.map((i) => tables[i]);
  const width =
    ranked.reduce((sum, table) => sum + table.width, 0) + gaps[0] + gaps[1];
  if (width + 20 > available + 0.05) return false;
  const rankX = [
    ranked[0].width / 2,
    ranked[0].width + gaps[0] + ranked[1].width / 2,
    ranked[0].width + gaps[0] + ranked[1].width + gaps[1] + ranked[2].width / 2,
  ].map((x) => 10 + (side > 0 ? x : width - x));
  const tall = Math.max(...tables.map((table) => table.height));
  const positions = tables.map(() => ({ x: 0, y: 0 }));
  cycle.ranks.forEach((id, i) => {
    positions[id] = { x: rankX[i], y: 10 + tall / 2 + (i === 1 ? 0 : 32) };
  });
  for (const [i, table] of tables.entries()) {
    const matrix = nativeRelativeMatrix(
      table.node.parentElement as unknown as SVGGraphicsElement,
      svg,
    );
    if (!matrix) throw Error("ER cycle parent geometry changed");
    table.node.setAttribute(
      "transform",
      `translate(${positions[i].x - matrix.e},${positions[i].y - matrix.f})`,
    );
    table.node.removeAttribute("data-zg-er-reflow");
    table.node.setAttribute(MARK, "true");
  }
  const routed = routes.map((route) => ({
    route,
    points: route.ids.map((id, i) => {
      const sign = i === 0 ? route.sign : -route.sign;
      return {
        x:
          positions[id].x +
          sign * (tables[id].width / 2 + route.offsets[i].gap),
        y: positions[id].y + route.offsets[i].y * tables[id].height,
      };
    }),
  }));
  const returned = routed.find((item) => item.route === returning);
  const firstForward = routed.find((item) => item.route === firstRoute);
  const secondForward = routed.find((item) => item.route === secondRoute);
  if (!returned || !firstForward || !secondForward)
    throw Error("ER cycle route binding changed");
  // Protect the entire forward band, including the central-table port.
  // A tall central table with a low port must not share its turn corridor
  // with the return, even when the outer-table ports remain well separated.
  const forwardBands = [firstForward, secondForward].map((item) =>
    Math.max(...item.points.map((point) => point.y)),
  );
  if (
    forwardBands.some(
      (bottom, i) =>
        returned.points[1 - i].y - bottom < 12 * Math.max(1, stroke),
    )
  )
    throw Error("ER cycle marker lanes overlap");
  const lane =
    Math.max(...tables.map((table, i) => positions[i].y + table.height / 2)) +
    20 +
    stroke;
  const between = (rank: number) =>
    (rankX[rank] +
      (side * ranked[rank].width) / 2 +
      rankX[rank + 1] -
      (side * ranked[rank + 1].width) / 2) /
    2;
  for (const { route, points } of routed) {
    const local = points.map((point) => ({
      x: point.x - route.matrix.e,
      y: point.y - route.matrix.f,
    }));
    const path =
      route === returning
        ? erCycleReturnRoute(
            local[0],
            local[1],
            between(1) - route.matrix.e,
            between(0) - route.matrix.e,
            lane - route.matrix.f,
          )
        : erBranchRoute(local[0], local[1]);
    if (!path) throw Error("ER cycle route corridor unavailable");
    route.path.setAttribute("d", path);
    route.path.removeAttribute("data-points");
    const label = captions.find((label) => label.edge === route);
    if (!label) throw Error("ER cycle caption binding changed");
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
      throw Error("ER cycle final marker geometry unavailable");
    const ink = [...starts, ...ends];
    const y =
      route === returning
        ? lane + label.box.height / 2 + 4 + stroke / 2
        : Math.min(
            ...ink.map((box) => box.top),
            ...points.map((point) => point.y),
          ) -
          label.box.height / 2 -
          4;
    const x =
      route === returning
        ? (between(0) + between(1)) / 2
        : (points[0].x + points[1].x) / 2;
    label.group.setAttribute(
      "transform",
      `translate(${x - label.box.x - label.box.width / 2},${y - center(label.box)}) ${label.group.getAttribute("transform") ?? ""}`,
    );
  }
  // Re-measure painted caption boxes after all mutations. A caption must
  // remain clear of every table, glyph and route, including the other fork.
  const rootBox = (element: SVGGraphicsElement, pad = 0) => {
    const box = nativeRootBox(element, svg);
    if (!box) throw Error("ER cycle final geometry unavailable");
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
      if (!start || !end) throw Error("ER cycle marker inspection changed");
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
    throw Error("ER cycle caption touches unrelated ink");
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
    throw Error("ER cycle output escaped its paper budget");
  svg.setAttribute(
    "viewBox",
    `${bounds.x - 10} ${bounds.y - 10} ${bounds.width + 20} ${bounds.height + 20}`,
  );
  return true;
}

/** Reflow only a fully recognized horizontal three-table cycle with one lower return.
 * A refused trial restores every SVG byte and namespace-aware root attribute. */
export function reflowErCycle(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
) {
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  try {
    if (applyCycle(svg, paper, source)) return true;
  } catch {
    // An optional paper-fit candidate must never leak a partial transformation.
  }
  svg.innerHTML = original;
  for (const attribute of [...svg.attributes])
    svg.removeAttributeNode(attribute);
  for (const attribute of attributes) svg.setAttributeNodeNS(attribute);
  return false;
}
