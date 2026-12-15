import {
  type ErBox,
  erBoxesTouch,
  erExpanded,
  erMonotoneHorizontalEnds,
  erPathTokens,
} from "../native-er-clearance";
import { plainErCellRecords } from "../native-er-comments";
import { erSegmentHitsBox } from "../native-er-staggered-branch";
import {
  type ErContinuationSide,
  erContinuationClipPreserved,
  erContinuationEndpoint,
  erContinuationSourceEndpoint,
  inspectErContinuation,
  planErStaggeredContinuation,
} from "../native-er-staggered-continuation";
import { erRelationshipMarkerBounds } from "../native-er-visibility";
import type { PaperInput } from "../paper";
import { nativeRelativeMatrix, nativeRootBox } from "./class-reflow";
import { erCommentBranchIdentity } from "./er-comment-branch-identity";
import { inspectErRecordGraph } from "./er-record-graph";
import { erTableRuleWidth, reshapeErRecords } from "./er-reflow";

const MARK = "data-zg-er-staggered-continuation";

function applyStaggeredContinuation(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
  outer: number,
  leg: number,
  continuation: ErContinuationSide,
  allowSourceMidpoint: boolean,
) {
  const records = plainErCellRecords(source);
  if (
    records?.size !== 4 ||
    paper.plannedScale !== 1 ||
    [...records.values()].some((rows) =>
      rows.some((row) => row.comment.trim()),
    ) ||
    !/^\s*direction\s+LR\s*$/mu.test(source) ||
    svg.querySelector("[data-zg-er-row-padding],[data-zg-er-branch-reflow]")
  )
    return false;
  const graph = inspectErRecordGraph(
    svg,
    paper,
    source,
    4,
    MARK,
    erMonotoneHorizontalEnds,
    3,
  );
  if (graph === false || graph.side !== 1) return false;
  const { tables, routes, captions, available } = graph;
  // Rerouting preserves stroke and markers. A filled open path also paints
  // its implicit closing polygon, which is outside that proven contract.
  if (routes.some((route) => getComputedStyle(route.path).fill !== "none"))
    return false;
  const branch = inspectErContinuation(
    tables.map((table) => table.box),
    routes.map((route) => route.ids),
    continuation,
  );
  if (branch?.side !== 1 || routes.some((route) => route.sign !== 1))
    return false;
  const factor = 0.75 * paper.plannedScale;
  const rule = Math.max(...tables.map(erTableRuleWidth));
  // The ordinary exterior allowance retains 2 pt around table/route ink
  // and between a marker bound and its following vertical leg.
  if (
    (outer - Math.max(rule, graph.stroke) / 2) * factor < 2 ||
    (leg - graph.stroke / 2) * factor < 2
  )
    return false;
  const box = (element: SVGGraphicsElement, padding = 0): ErBox => {
    const b = nativeRootBox(element, svg);
    if (!b || !Object.values(b).every(Number.isFinite))
      throw Error("Staggered ER continuation measurement is incomplete");
    return erExpanded(
      { left: b.x, top: b.y, right: b.x + b.width, bottom: b.y + b.height },
      padding,
    );
  };
  // Retain source-owned marker clipping within the endpoint-specific Float32
  // rounding band proved below. Transparent tables cannot supply that mask.
  for (const table of tables) {
    const fill = table.outer.querySelector<SVGPathElement>(":scope > path");
    if (!fill) return false;
    for (
      let ancestor: Element | null = fill;
      ancestor;
      ancestor = ancestor.parentElement
    ) {
      const paint = getComputedStyle(ancestor);
      if (
        Number(paint.opacity) !== 1 ||
        paint.display === "none" ||
        paint.visibility !== "visible"
      )
        return false;
      if (ancestor === svg) break;
    }
    const style = getComputedStyle(fill);
    if (
      !/^rgb\(\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*\)$/u.test(style.fill) ||
      Number(style.fillOpacity) !== 1 ||
      Number(style.opacity) !== 1
    )
      return false;
    if (
      [table.title, ...table.rows.flat()].some((cell) => {
        const paint = getComputedStyle(cell.text);
        return (
          paint.stroke !== "none" && Number.parseFloat(paint.strokeWidth) > 0
        );
      })
    )
      return false;
  }
  if (
    [...svg.querySelectorAll<SVGTextContentElement>("text,tspan")].some(
      (text) => {
        if (text.closest("defs")) return false;
        const style = getComputedStyle(text);
        return (
          style.stroke !== "none" && Number.parseFloat(style.strokeWidth) > 0
        );
      },
    )
  )
    return false;
  const unitTranslation = (element: SVGGraphicsElement) => {
    const matrix = nativeRelativeMatrix(element, svg);
    if (
      !matrix ||
      ![matrix.e, matrix.f].every(Number.isFinite) ||
      Math.abs(matrix.a - 1) > 1e-12 ||
      Math.abs(matrix.d - 1) > 1e-12 ||
      Math.abs(matrix.b) > 1e-12 ||
      Math.abs(matrix.c) > 1e-12
    )
      throw Error("Staggered ER continuation requires unit translations");
    return matrix;
  };
  for (const table of tables) unitTranslation(table.outer);
  for (const route of routes) unitTranslation(route.path);
  const localEndpoint = (route: (typeof routes)[number], side: number) =>
    route.path.getPointAtLength(side === 0 ? 0 : route.path.getTotalLength());
  const endpoint = (route: (typeof routes)[number], side: number) => {
    const point = localEndpoint(route, side);
    return { x: point.x + route.matrix.e, y: point.y + route.matrix.f };
  };
  const oldBoxes = tables.map((table) => box(table.outer));
  let usedSourceMidpoint = false;
  const measured = routes.map((route) => {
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
    const caption = captions.find((label) => label.edge === route);
    if (!start || !end || !caption)
      throw Error(
        "Staggered ER continuation marker or caption ownership is incomplete",
      );
    const original = route.ids.map((owner, side) => {
      const local = localEndpoint(route, side);
      const point = {
        x: local.x + route.matrix.e,
        y: local.y + route.matrix.f,
      };
      const preceding = route.original[side];
      if (
        !erContinuationEndpoint(
          { x: preceding.x - route.matrix.e, y: preceding.y - route.matrix.f },
          route.matrix,
          point,
        )
      ) {
        const parsed = route.originalLocal[side];
        const usedOtherFloat32 =
          local.x !== Math.fround(parsed.x) ||
          local.y !== Math.fround(parsed.y);
        if (
          !allowSourceMidpoint ||
          !usedOtherFloat32 ||
          !erContinuationSourceEndpoint(parsed, local)
        )
          throw Error("Staggered ER continuation source endpoint is unproved");
        usedSourceMidpoint = true;
      }
      const owned = oldBoxes[owner],
        height = owned.bottom - owned.top;
      const gap = side === 0 ? point.x - owned.right : owned.left - point.x;
      const y = (point.y - (owned.top + owned.bottom) / 2) / height;
      if (
        ![gap, y].every(Number.isFinite) ||
        gap < 0 ||
        gap > 24 ||
        Math.abs(y) >= 0.48
      )
        throw Error("Staggered ER continuation source port is unproved");
      return { point, gap, y };
    });
    return {
      route,
      caption,
      start,
      end,
      original,
      forward: Math.max(0, ...start.map((part) => part.right)),
      backward: Math.max(0, ...end.map((part) => -part.left)),
    };
  });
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
  const expected = new Map<Element, Map<string, string | null>>();
  const write = (element: Element, name: string, value: string | null) => {
    if (!expected.has(element)) expected.set(element, new Map());
    expected.get(element)?.set(name, value);
    if (value === null) element.removeAttribute(name);
    else element.setAttribute(name, value);
  };
  const geometryUnchanged = () =>
    [...expected].every(([element, attributes]) =>
      [...attributes].every(
        ([name, value]) => element.getAttribute(name) === value,
      ),
    );
  // Keep a little measured reserve for fractional-scale glyph bounds. A wider
  // leaf spends unused horizontal overlap instead of needlessly adding rows.
  const pad = Math.max(8.25, 2 * (2.1 / factor + rule / 2));
  for (const [index, table] of tables.entries())
    reshapeErRecords(table, index === branch.hub ? 48 : 160, pad);
  // Verify that reshaping actually produced complete, contiguous rectangles,
  // then retain those exact drawing attributes through all later measurements.
  for (const table of tables) {
    const rectangle = (group: SVGGElement) => {
      const paths = [
        ...group.querySelectorAll<SVGPathElement>(":scope > path"),
      ];
      const d = paths[0]?.getAttribute("d"),
        tokens = erPathTokens(d ?? "");
      if (
        paths.length !== 2 ||
        paths[1].getAttribute("d") !== d ||
        !tokens ||
        tokens.length !== 10 ||
        tokens[0] !== "M" ||
        tokens[3] !== "H" ||
        tokens[5] !== "V" ||
        tokens[7] !== "H" ||
        tokens[9] !== "Z"
      )
        throw Error("Staggered ER continuation rectangle paint changed");
      const [left, top, right, bottom, close] = [1, 2, 4, 6, 8].map((i) =>
        Number(tokens[i]),
      );
      if (
        ![left, top, right, bottom, close].every(Number.isFinite) ||
        right <= left ||
        bottom <= top ||
        left !== close
      )
        throw Error("Staggered ER continuation rectangle is invalid");
      return { left, top, right, bottom };
    };
    const outerBox = rectangle(table.outer);
    if (
      Math.abs(outerBox.left + table.width / 2) > 1e-7 ||
      Math.abs(outerBox.top + table.height / 2) > 1e-7 ||
      Math.abs(outerBox.right - table.width / 2) > 1e-7 ||
      Math.abs(outerBox.bottom - table.height / 2) > 1e-7
    )
      throw Error(
        "Staggered ER continuation outer rectangle differs from its plan",
      );
    const rows = table.fills.map(rectangle),
      header = rows[0].top;
    for (const [index, row] of rows.entries())
      if (
        row.left !== outerBox.left ||
        row.right !== outerBox.right ||
        (index > 0 && Math.abs(rows[index - 1].bottom - row.top) > 1e-7) ||
        (index === rows.length - 1 &&
          Math.abs(row.bottom - outerBox.bottom) > 1e-7)
      )
        throw Error(
          "Staggered ER continuation records no longer tile their table",
        );
    for (const [index, group] of table.rules.entries()) {
      const value =
        index === 0 || index === table.rules.length - 1
          ? `M${outerBox.left},${header} H${outerBox.right}`
          : "";
      if (
        [...group.querySelectorAll<SVGPathElement>(":scope > path")].some(
          (path) => path.getAttribute("d") !== value,
        )
      )
        throw Error("Staggered ER continuation header rule changed");
    }
  }
  for (const [element, fields] of mutable) {
    const attributes = new Map<string, string | null>();
    for (const name of fields)
      if (!name.startsWith("style."))
        attributes.set(name, element.getAttribute(name));
    expected.set(element, attributes);
  }
  const plan = planErStaggeredContinuation({
    tables,
    hub: branch.hub,
    upper: branch.branches[0],
    lower: branch.branches[1],
    terminal: branch.end,
    continuation,
    edges: measured.map(({ route, caption, forward, backward, original }) => ({
      from: route.ids[0],
      to: route.ids[1],
      startGap: original[0].gap,
      startY: original[0].y,
      endGap: original[1].gap,
      endY: original[1].y,
      forward,
      backward,
      captionWidth: caption.box.width,
      captionHeight: caption.box.height,
    })),
    availableWidth: available,
    availableHeight: paper.heightPt / factor,
    outer,
    leg,
  });
  if (!plan) {
    if (!identityUnchanged())
      throw Error(
        "Staggered ER continuation identity changed during an infeasible trial",
      );
    return false;
  }
  for (const [index, table] of tables.entries()) {
    const matrix = nativeRelativeMatrix(
      table.node.parentElement as unknown as SVGGraphicsElement,
      svg,
    );
    if (!matrix)
      throw Error("Staggered ER continuation parent coordinates changed");
    write(
      table.node,
      "transform",
      `translate(${plan.positions[index].x - matrix.e},${plan.positions[index].y - matrix.f})`,
    );
    write(table.node, MARK, continuation === "lower" ? "lower" : "true");
  }
  const markers: Array<{ owner: number; edge: number; bounds: ErBox }> = [];
  // Construct from the actual new rectangle and the source's measured ports.
  // Every later clipping comparison is bound to its actual Float32 path write.
  const currentBoxes = tables.map((table) => box(table.outer));
  for (const [index, item] of measured.entries()) {
    const { route, caption } = item;
    const geometry = plan.routes[index];
    const points = geometry.points;
    for (const [side, owner] of route.ids.entries()) {
      const owned = currentBoxes[owner],
        port = item.original[side];
      const point = {
        x: side === 0 ? owned.right + port.gap : owned.left - port.gap,
        y: (owned.top + owned.bottom) / 2 + port.y * (owned.bottom - owned.top),
      };
      const at = side === 0 ? 0 : points.length - 1;
      points[at] = point;
      points[side === 0 ? 1 : points.length - 2].y = point.y;
    }
    write(
      route.path,
      "d",
      points
        .map(
          (point, i) =>
            `${i ? "L" : "M"}${point.x - route.matrix.e},${point.y - route.matrix.f}`,
        )
        .join(" "),
    );
    write(route.path, "data-points", null);
    const observedPorts = [0, 1].map((side) => {
      const wanted = points[side === 0 ? 0 : points.length - 1];
      const observed = erContinuationEndpoint(
        { x: wanted.x - route.matrix.e, y: wanted.y - route.matrix.f },
        route.matrix,
        endpoint(route, side),
      );
      if (!observed)
        throw Error("Staggered ER continuation written endpoint is unproved");
      return observed;
    });
    // All six coordinates use the same SVG path number representation.
    // Audits below inspect those values rather than an unrounded plan.
    geometry.points = points.map((point) => ({
      x: Math.fround(point.x - route.matrix.e) + route.matrix.e,
      y: Math.fround(point.y - route.matrix.f) + route.matrix.f,
    }));
    write(
      caption.group,
      "transform",
      `translate(${geometry.caption.x - caption.box.x - caption.box.width / 2},${geometry.caption.y - caption.box.y - caption.box.height / 2}) ${caption.group.getAttribute("transform") ?? ""}`,
    );
    for (const [side, parts] of [item.start, item.end].entries()) {
      const owner = route.ids[side],
        point = observedPorts[side].observed;
      if (
        !(
          route.path.compareDocumentPosition(tables[owner].outer) &
          Node.DOCUMENT_POSITION_FOLLOWING
        )
      )
        throw Error(
          "Staggered ER continuation table no longer paints after its marker",
        );
      for (const part of parts) {
        if (
          !erContinuationClipPreserved(
            part,
            { owner: oldBoxes[owner], point: item.original[side].point },
            {
              owner: currentBoxes[owner],
              point,
              rounding: observedPorts[side].rounding,
            },
          )
        )
          throw Error(
            "Staggered ER continuation own-table clipping exceeds the endpoint rounding band",
          );
        markers.push({
          owner,
          edge: index,
          bounds: {
            left: point.x + part.left,
            top: point.y + part.top,
            right: point.x + part.right,
            bottom: point.y + part.bottom,
          },
        });
      }
    }
  }
  const clearance = 2 / factor;
  const tableInk = tables.map((table) =>
    box(table.outer, erTableRuleWidth(table) / 2),
  );
  const captionInk = captions.map((caption) => box(caption.group));
  const routeSegments = plan.routes.map((route, edge) =>
    route.points.slice(1).map((point, i) => ({
      start: route.points[i],
      end: point,
      edge,
      segment: i,
    })),
  );
  for (const [i, table] of tableInk.entries())
    if (
      tableInk
        .slice(i + 1)
        .some((other) => erBoxesTouch(table, other, clearance))
    )
      throw Error("Staggered ER continuation table bands overlap");
  for (const [i, caption] of captionInk.entries()) {
    if (
      [
        ...tableInk,
        ...markers.map((marker) => marker.bounds),
        ...captionInk.filter((_, j) => i !== j),
      ].some((other) => erBoxesTouch(caption, other, clearance)) ||
      routeSegments
        .flat()
        .some((segment) =>
          erSegmentHitsBox(
            segment.start,
            segment.end,
            caption,
            clearance + routes[segment.edge].stroke / 2,
          ),
        )
    )
      throw Error("Staggered ER continuation caption touches ink");
  }
  for (const [edge, segments] of routeSegments.entries()) {
    const route = routes[edge];
    for (const segment of segments) {
      for (const [index, table] of tableInk.entries()) {
        const ownStart = segment.segment === 0 && index === route.ids[0];
        const ownEnd = segment.segment === 4 && index === route.ids[1];
        // These horizontal legs retain the measured source port subject only
        // to their proved write rounding; a zero-gap port meets its border.
        if (
          !ownStart &&
          !ownEnd &&
          erSegmentHitsBox(segment.start, segment.end, table, route.stroke / 2)
        )
          throw Error("Staggered ER continuation route crosses a table");
      }
      for (const other of routeSegments.filter((_, i) => i !== edge).flat()) {
        const otherBox = {
          left: Math.min(other.start.x, other.end.x),
          right: Math.max(other.start.x, other.end.x),
          top: Math.min(other.start.y, other.end.y),
          bottom: Math.max(other.start.y, other.end.y),
        };
        if (
          erSegmentHitsBox(
            segment.start,
            segment.end,
            otherBox,
            clearance + (route.stroke + routes[other.edge].stroke) / 2,
          )
        )
          throw Error("Staggered ER continuation relationships cross");
      }
    }
  }
  for (const [index, marker] of markers.entries()) {
    if (
      tableInk.some(
        (table, owner) =>
          owner !== marker.owner &&
          erBoxesTouch(marker.bounds, table, clearance),
      ) ||
      markers
        .slice(index + 1)
        .some(
          (other) =>
            other.edge !== marker.edge &&
            erBoxesTouch(marker.bounds, other.bounds, clearance),
        ) ||
      routeSegments.flat().some((segment) => {
        const ownEndpointLeg =
          segment.edge === marker.edge &&
          (segment.segment === 0 || segment.segment === 4);
        return (
          !ownEndpointLeg &&
          erSegmentHitsBox(
            segment.start,
            segment.end,
            marker.bounds,
            clearance + routes[segment.edge].stroke / 2,
          )
        );
      })
    )
      throw Error("Staggered ER continuation marker touches unrelated ink");
  }
  for (const table of tables) {
    const half = erTableRuleWidth(table) / 2;
    const title = box(table.title.text),
      outerBox = box(table.outer),
      first = box(table.fills[0]);
    if (
      Math.min(
        title.left - outerBox.left,
        outerBox.right - title.right,
        title.top - outerBox.top,
        first.top - title.bottom,
      ) <
      half + clearance - 0.02
    )
      throw Error("Staggered ER continuation title lost its physical gutter");
    for (const [index, row] of table.rows.entries()) {
      const record = box(table.fills[index]);
      const cells = row
        .filter((cell) => cell.text.textContent?.trim())
        .map((cell) => box(cell.text));
      for (const [i, cell] of cells.entries()) {
        if (
          Math.min(
            cell.left - record.left,
            record.right - cell.right,
            cell.top - record.top,
            record.bottom - cell.bottom,
          ) <
            half + clearance - 0.02 ||
          cells.slice(i + 1).some((other) => erBoxesTouch(cell, other, 0))
        )
          throw Error(
            "Staggered ER continuation record lost its physical gutter",
          );
      }
    }
  }
  const finished = svg.innerHTML;
  const bounds = svg.getBBox();
  if (
    ![bounds.x, bounds.y, bounds.width, bounds.height].every(Number.isFinite) ||
    bounds.width <= 0 ||
    bounds.height <= 0 ||
    bounds.width + outer * 2 > available + 0.01 ||
    (bounds.height + outer * 2) * factor > paper.heightPt + 0.01
  )
    throw Error("Staggered ER continuation result escaped its measured paper");
  const viewport = {
    left: bounds.x - outer,
    top: bounds.y - outer,
    right: bounds.x + bounds.width + outer,
    bottom: bounds.y + bounds.height + outer,
  };
  if (
    [
      ...tableInk,
      ...captionInk,
      ...markers.map((marker) => marker.bounds),
    ].some(
      (ink) =>
        ink.left < viewport.left ||
        ink.right > viewport.right ||
        ink.top < viewport.top ||
        ink.bottom > viewport.bottom,
    )
  )
    throw Error("Staggered ER continuation ink escaped its view box");
  const viewBox = `${viewport.left} ${viewport.top} ${bounds.width + outer * 2} ${bounds.height + outer * 2}`;
  write(svg, "viewBox", viewBox);
  if (
    !identityUnchanged() ||
    !geometryUnchanged() ||
    svg.innerHTML !== finished ||
    svg.getAttribute("viewBox") !== viewBox
  )
    throw Error("Staggered ER continuation source, ownership or paint changed");
  return { usedSourceMidpoint };
}

/** Called only by an explicit automatic-layout policy. Every refusal restores
 * all original content and namespaced root attributes, including late faults. */
export function reflowErStaggeredContinuation(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
  options:
    | {
        continuation?: "upper";
        allowSourceMidpoint?: boolean;
        onAppliedMidpoint?: () => void;
      }
    | {
        continuation: "lower";
        allowSourceMidpoint?: never;
        onAppliedMidpoint?: never;
      } = {},
) {
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  const restore = () => {
    svg.innerHTML = original;
    for (const attribute of [...svg.attributes])
      svg.removeAttributeNode(attribute);
    for (const attribute of attributes)
      svg.setAttributeNodeNS(attribute.cloneNode() as Attr);
  };
  for (const [outer, leg] of [[10, 8]]) {
    try {
      const continuation = options.continuation ?? "upper";
      const applied = applyStaggeredContinuation(
        svg,
        paper,
        source,
        outer,
        leg,
        continuation,
        continuation === "upper" && options.allowSourceMidpoint !== false,
      );
      if (applied) {
        if (applied.usedSourceMidpoint) options.onAppliedMidpoint?.();
        return true;
      }
    } catch {
      restore();
      return false;
    }
    restore();
  }
  return false;
}
