import { plainErCellRecords } from "../native-er-comments";
import {
  type ErRouteEnds,
  erClassicRecordShape,
  erRecordRelations,
} from "../native-er-record-graph";
import { knownErRelationshipPaint } from "../native-er-visibility";
import type { PaperInput } from "../paper";
import { nativeRelativeMatrix, nativeRootBox } from "./class-reflow";
import { type ErTable, erTableRuleWidth, inspectErTable } from "./er-reflow";

const center = (box: { y: number; height: number }) => box.y + box.height / 2;

/** Inspect source-bound record tables and fully identified relationships.
 * Each topology supplies its own strict route recognizer before any mutation. */
export function inspectErRecordGraph(
  svg: SVGSVGElement,
  paper: PaperInput,
  source: string,
  tableCount: 3 | 4,
  mark: string,
  parseEnds: (path: string) => ErRouteEnds | undefined,
  relationshipCount: 2 | 3 = 3,
) {
  if (
    ![paper.widthPt, paper.heightPt, paper.plannedScale].every(
      (value) => Number.isFinite(value) && value > 0,
    )
  )
    return false;
  const directions = [...source.matchAll(/^\s*direction\s+(LR|RL)\s*$/gmu)];
  if (directions.length !== 1) return false;
  if (
    svg.hasAttribute("transform") ||
    getComputedStyle(svg).transform !== "none"
  )
    return false;
  const available = paper.widthPt / (0.75 * paper.plannedScale);
  if (!(available > 0) || svg.viewBox.baseVal.width <= available + 0.05)
    return false;
  if (
    svg.querySelector(
      `.cluster,.clusters > g,foreignObject,use,image,svg,[data-zg-er-reflow],[data-zg-er-cell-padding],[data-zg-er-cycle-reflow],[${mark}]`,
    )
  )
    return false;
  const records = plainErCellRecords(source);
  const nodes = [...svg.querySelectorAll<SVGGElement>("g.node")];
  if (records?.size !== tableCount || nodes.length !== tableCount) return false;
  const nodeIds = nodes.map((node) => node.id);
  if (nodeIds.some((id) => !id) || new Set(nodeIds).size !== tableCount)
    return false;
  if (
    nodes.some((node) =>
      [...node.querySelectorAll<SVGGraphicsElement>("*")].some((element) => {
        const emptyBackground =
          element.localName === "rect" &&
          element.matches("g.label > g > rect.background") &&
          element.getBBox().width === 0 &&
          element.getBBox().height === 0 &&
          Number(element.getAttribute("width") ?? 0) === 0 &&
          Number(element.getAttribute("height") ?? 0) === 0 &&
          !element.hasAttribute("transform") &&
          !element.style.getPropertyValue("transform") &&
          getComputedStyle(element).filter === "none" &&
          getComputedStyle(element).clipPath === "none" &&
          getComputedStyle(element).stroke === "none";
        return (
          (!emptyBackground &&
            !["g", "path", "text", "tspan"].includes(element.localName)) ||
          !nativeRelativeMatrix(element, svg)
        );
      }),
    )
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
  // Reposition only ordinary SVG paint. Effects and authored CSS transforms
  // can paint outside geometric boxes or override the translations below.
  if (
    [
      ...svg.querySelectorAll<SVGElement>(
        "g.node, g.node *, g.edgeLabel, g.edgeLabel *",
      ),
    ].some((element) => {
      const style = getComputedStyle(element);
      return (
        element.style.getPropertyValue("transform") ||
        style.filter !== "none" ||
        style.clipPath !== "none" ||
        (style.mask && style.mask !== "none") ||
        style.mixBlendMode !== "normal" ||
        style.vectorEffect !== "none" ||
        (style.textShadow && style.textShadow !== "none")
      );
    })
  )
    return false;
  for (const node of nodes) {
    const groups = [
      ...node.querySelectorAll<SVGGElement>(
        ":scope > g.outer-path,:scope > g.row-rect-even,:scope > g.row-rect-odd,:scope > g.divider",
      ),
    ];
    if (
      groups.some((group) => {
        const children = [...group.children];
        if (
          children.length !== 2 ||
          children.some((child) => child.localName !== "path")
        )
          return true;
        const fill = getComputedStyle(children[0]);
        const outline = getComputedStyle(children[1]);
        const opaque = (paint: string) =>
          paint === "none" ||
          /^rgb\(\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*\)$/u.test(paint);
        // A native boundary consists of separate collinear subpaths and has
        // no fill area. A full record rectangle may only reuse a none fill,
        // or the same opaque paint already covering the entire record.
        if (
          (fill.stroke !== "none" &&
            Number.parseFloat(fill.strokeWidth) !== 0) ||
          (outline.fill !== "none" && outline.fill !== fill.fill) ||
          [fill, outline].some(
            (style) =>
              !opaque(style.fill) ||
              !opaque(style.stroke) ||
              [style.opacity, style.fillOpacity, style.strokeOpacity].some(
                (value) => Number(value) !== 1,
              ),
          ) ||
          Number(getComputedStyle(group).opacity) !== 1
        )
          return true;
        return !erClassicRecordShape(
          children[0].getAttribute("d") ?? "",
          children[1].getAttribute("d") ?? "",
        );
      }) ||
      [...node.querySelectorAll("path")].some(
        (path) =>
          !groups.includes(path.parentElement as unknown as SVGGElement),
      )
    )
      return false;
  }
  const inspected = nodes.map((node) => inspectErTable(node, svg, records));
  if (inspected.some((table) => !table)) return false;
  const tables = inspected as ErTable[];
  const names = tables.map((table) => table.title.text.textContent ?? "");
  if (new Set(names).size !== tableCount) return false;
  for (const [i, table] of tables.entries()) {
    const rows = records.get(names[i]);
    if (
      rows?.length !== table.rows.length ||
      table.rows.some(
        (row, index) =>
          row[0].text.textContent !== rows[index].type ||
          row[1].text.textContent !== rows[index].name ||
          row[2].text.textContent?.replace(/\s+/gu, "") !== rows[index].keys ||
          row[3].text.textContent !== rows[index].comment,
      ) ||
      erTableRuleWidth(table) > 3
    )
      return false;
  }
  const paths = [
    ...svg.querySelectorAll<SVGPathElement>('path[data-edge="true"]'),
  ];
  if (
    paths.length !== relationshipCount ||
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
    const ends = parseEnds(path.getAttribute("d") ?? "");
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
      original: points,
      detour: "detour" in ends ? ends.detour : undefined,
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
    new Set(routes.map((route) => route.id)).size !== relationshipCount
  )
    return false;
  const side = directions[0][1] === "LR" ? 1 : -1;
  const relations = erRecordRelations(source, relationshipCount);
  if (!relations) return false;
  for (const route of routes) {
    const relation = relations.find(
      (relation) =>
        relation.from === names[route.ids[0]] &&
        relation.to === names[route.ids[1]],
    );
    if (!relation) return false;
    for (const end of ["start", "end"] as const) {
      const reference = route.path.getAttribute(`marker-${end}`);
      const id = /^url\(#([^)]*)\)$/u.exec(reference ?? "")?.[1];
      const marker = id
        ? [...svg.querySelectorAll("marker")].find((marker) => marker.id === id)
        : undefined;
      if (!marker?.classList.contains(relation[end])) return false;
    }
    if (
      route.path.classList.contains("edge-pattern-dashed") !== relation.dashed
    )
      return false;
  }
  const labels = [...svg.querySelectorAll<SVGGElement>("g.edgeLabel")]
    .filter((label) => label.textContent?.trim())
    .map((group) => {
      const owners = group.querySelectorAll("g.label[data-id]");
      const box = nativeRootBox(group, svg);
      if (
        owners.length !== 1 ||
        !box ||
        group.querySelectorAll("text").length !== 1
      )
        return undefined;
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
  if (
    captions.length !== relationshipCount ||
    captions.some((label) => {
      const relation = relations.find(
        (relation) =>
          relation.from === names[label.edge.ids[0]] &&
          relation.to === names[label.edge.ids[1]],
      );
      return !relation || label.group.textContent?.trim() !== relation.label;
    })
  )
    return false;
  const stroke = Math.max(
    ...tables.map(erTableRuleWidth),
    ...routes.map((route) => route.stroke),
  );
  return { tables, routes, captions, side: side as 1 | -1, available, stroke };
}
