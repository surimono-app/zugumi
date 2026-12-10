import { erBranchHub } from "../native-er-branch";
import {
  type ErBox,
  erBoxesTouch,
  erExpanded,
  erMonotoneHorizontalEnds,
  erPathTokens,
} from "../native-er-clearance";
import { plainErCellRecords } from "../native-er-comments";
import {
  erSegmentHitsBox,
  planErStaggeredBranch,
} from "../native-er-staggered-branch";
import { erRelationshipMarkerBounds } from "../native-er-visibility";
import type { PaperInput } from "../paper";
import { nativeRelativeMatrix, nativeRootBox } from "./class-reflow";
import { erCommentBranchIdentity } from "./er-comment-branch-identity";
import { inspectErRecordGraph } from "./er-record-graph";
import { erTableRuleWidth, reshapeErRecords } from "./er-reflow";

const MARK = "data-zg-er-staggered-branch";

function applyStaggeredBranch(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
  outer: number,
  leg: number,
) {
  const records = plainErCellRecords(source);
  if (
    records?.size !== 3 ||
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
    3,
    MARK,
    erMonotoneHorizontalEnds,
    2,
  );
  if (graph === false || graph.side !== 1) return false;
  const { tables, routes, captions, available } = graph;
  const branch = erBranchHub(
    tables.map((table) => table.box),
    routes.map((route) => route.ids),
  );
  if (
    branch?.side !== 1 ||
    routes.some((route) => route.ids[0] !== branch.hub || route.sign !== 1)
  )
    return false;
  const factor = 0.75 * paper.plannedScale;
  const rule = Math.max(...tables.map(erTableRuleWidth));
  // The compact trial still has more than 2 pt outside the table/route ink,
  // and more than 2 pt between a marker bound and its following vertical leg.
  if (
    (outer - Math.max(rule, graph.stroke) / 2) * factor < 2 ||
    (leg - graph.stroke / 2) * factor < 2
  )
    return false;
  const box = (element: SVGGraphicsElement, padding = 0): ErBox => {
    const b = nativeRootBox(element, svg);
    if (!b || !Object.values(b).every(Number.isFinite))
      throw Error("Staggered ER measurement is incomplete");
    return erExpanded(
      { left: b.x, top: b.y, right: b.x + b.width, bottom: b.y + b.height },
      padding,
    );
  };
  // Retain the exact existing own-table marker clipping. Transparent outer
  // tables cannot provide the rectangular opaque mask proved below.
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
  const oldBoxes = tables.map((table) => box(table.outer));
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
      throw Error("Staggered ER marker or caption ownership is incomplete");
    return {
      route,
      caption,
      start,
      end,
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
        throw Error("Staggered ER rectangle paint changed");
      const [left, top, right, bottom, close] = [1, 2, 4, 6, 8].map((i) =>
        Number(tokens[i]),
      );
      if (
        ![left, top, right, bottom, close].every(Number.isFinite) ||
        right <= left ||
        bottom <= top ||
        left !== close
      )
        throw Error("Staggered ER rectangle is invalid");
      return { left, top, right, bottom };
    };
    const outerBox = rectangle(table.outer);
    if (
      Math.abs(outerBox.left + table.width / 2) > 1e-7 ||
      Math.abs(outerBox.top + table.height / 2) > 1e-7 ||
      Math.abs(outerBox.right - table.width / 2) > 1e-7 ||
      Math.abs(outerBox.bottom - table.height / 2) > 1e-7
    )
      throw Error("Staggered ER outer rectangle differs from its plan");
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
        throw Error("Staggered ER records no longer tile their table");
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
        throw Error("Staggered ER header rule changed");
    }
  }
  for (const [element, fields] of mutable) {
    const attributes = new Map<string, string | null>();
    for (const name of fields)
      if (!name.startsWith("style."))
        attributes.set(name, element.getAttribute(name));
    expected.set(element, attributes);
  }
  const plan = planErStaggeredBranch({
    tables,
    hub: branch.hub,
    leaves: branch.leaves,
    edges: measured.map(({ route, caption, forward, backward }) => ({
      leaf: route.ids[1],
      startGap: Math.max(0, route.offsets[0].gap),
      startY: route.offsets[0].y,
      endGap: Math.max(0, route.offsets[1].gap),
      endY: route.offsets[1].y,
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
      throw Error("Staggered ER identity changed during an infeasible trial");
    return false;
  }
  for (const [index, table] of tables.entries()) {
    const matrix = nativeRelativeMatrix(
      table.node.parentElement as unknown as SVGGraphicsElement,
      svg,
    );
    if (!matrix) throw Error("Staggered ER parent coordinates changed");
    write(
      table.node,
      "transform",
      `translate(${plan.positions[index].x - matrix.e},${plan.positions[index].y - matrix.f})`,
    );
    write(table.node, MARK, "true");
  }
  const markers: Array<{ owner: number; edge: number; bounds: ErBox }> = [];
  // Rectangle intersection relative to the source-owned endpoint preserves
  // which portion of an existing marker is hidden behind its opaque table.
  const clipped = (
    part: ErBox,
    owner: ErBox,
    point: { x: number; y: number },
  ) => {
    const bounds = {
      left: Math.max(part.left + point.x, owner.left),
      right: Math.min(part.right + point.x, owner.right),
      top: Math.max(part.top + point.y, owner.top),
      bottom: Math.min(part.bottom + point.y, owner.bottom),
    };
    if (bounds.left >= bounds.right || bounds.top >= bounds.bottom) return null;
    return [
      bounds.left - point.x,
      bounds.top - point.y,
      bounds.right - point.x,
      bounds.bottom - point.y,
    ];
  };
  const currentBoxes = tables.map((table) => box(table.outer));
  for (const [index, item] of measured.entries()) {
    const { route, caption } = item;
    const geometry = plan.routes[index];
    const points = geometry.points;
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
    write(
      caption.group,
      "transform",
      `translate(${geometry.caption.x - caption.box.x - caption.box.width / 2},${geometry.caption.y - caption.box.y - caption.box.height / 2}) ${caption.group.getAttribute("transform") ?? ""}`,
    );
    for (const [side, parts] of [item.start, item.end].entries()) {
      const owner = route.ids[side],
        point = points[side === 0 ? 0 : points.length - 1];
      if (
        !(
          route.path.compareDocumentPosition(tables[owner].outer) &
          Node.DOCUMENT_POSITION_FOLLOWING
        )
      )
        throw Error("Staggered ER table no longer paints after its marker");
      for (const part of parts) {
        const before = clipped(part, oldBoxes[owner], route.original[side]);
        const after = clipped(part, currentBoxes[owner], point);
        if (
          (before === null) !== (after === null) ||
          (before &&
            after &&
            before.some((value, i) => Math.abs(value - after[i]) > 0.02))
        )
          throw Error("Staggered ER own-table marker clipping changed");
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
      throw Error("Staggered ER table bands overlap");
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
      throw Error("Staggered ER caption touches ink");
  }
  for (const [edge, segments] of routeSegments.entries()) {
    const route = routes[edge];
    for (const segment of segments) {
      for (const [index, table] of tableInk.entries()) {
        const ownStart = segment.segment === 0 && index === route.ids[0];
        const ownEnd = segment.segment === 4 && index === route.ids[1];
        // These horizontal legs retain exactly the source's side-port offset;
        // a zero-gap port intentionally meets the owner's border.
        if (
          !ownStart &&
          !ownEnd &&
          erSegmentHitsBox(segment.start, segment.end, table, route.stroke / 2)
        )
          throw Error("Staggered ER route crosses a table");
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
          throw Error("Staggered ER relationships cross");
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
      throw Error("Staggered ER marker touches unrelated ink");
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
      throw Error("Staggered ER title lost its physical gutter");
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
          throw Error("Staggered ER record lost its physical gutter");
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
    throw Error("Staggered ER result escaped its measured paper");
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
    throw Error("Staggered ER ink escaped its view box");
  const viewBox = `${viewport.left} ${viewport.top} ${bounds.width + outer * 2} ${bounds.height + outer * 2}`;
  write(svg, "viewBox", viewBox);
  if (
    !identityUnchanged() ||
    !geometryUnchanged() ||
    svg.innerHTML !== finished ||
    svg.getAttribute("viewBox") !== viewBox
  )
    throw Error("Staggered ER source, ownership or paint changed");
  return true;
}

/** Called only by an explicit automatic-layout policy. Every refusal restores
 * all original content and namespaced root attributes, including late faults. */
export function reflowErStaggeredBranch(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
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
  for (const [outer, leg] of [
    [10, 8],
    [4, 6],
  ]) {
    try {
      if (applyStaggeredBranch(svg, paper, source, outer, leg)) return true;
    } catch {
      restore();
      return false;
    }
    restore();
  }
  return false;
}
