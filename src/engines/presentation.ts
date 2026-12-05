import type { MermaidGraph } from "beautiful-mermaid";
import { SpatialIndex } from "../layout/spatial";
import { dottedPattern } from "../theme/styles";
import type { ExtractedStyle } from "./source";
import {
  type Engine,
  type EngineDiagnostic,
  EngineError,
  type EngineTheme,
} from "./types";

type Role = "node" | "edge" | "group";
function set(element: SVGElement, property: string, value: string) {
  element.style.setProperty(property, value, "important");
}

function nodeId(node: SVGElement) {
  return (
    node.getAttribute("data-id") ?? /-flowchart-(.+)-\d+$/.exec(node.id)?.[1]
  );
}

function texts(text: SVGElement) {
  return [text, ...text.querySelectorAll<SVGElement>("tspan")];
}
function applyText(
  text: SVGElement,
  role: Role,
  theme: EngineTheme,
  source?: Map<string, string>,
) {
  text.setAttribute("data-zg-role", role);
  const font =
    role === "edge"
      ? theme.edgeFont
      : role === "group"
        ? theme.headingFont
        : theme.nodeFont;
  const size =
    role === "edge"
      ? theme.edgeSizePx
      : role === "group"
        ? theme.headingSizePx
        : theme.nodeSizePx;
  const explicitSize = source?.get("font-size");
  for (const element of texts(text)) {
    set(element, "fill", source?.get("color") ?? theme.ink);
    set(
      element,
      "font-family",
      JSON.stringify(source?.get("font-family") ?? font),
    );
    set(
      element,
      "font-size",
      explicitSize ? cssSize(explicitSize) : `${size}px`,
    );
  }
}
function cssSize(value: string) {
  return /^[.\d]+$/.test(value) ? `${value}px` : value;
}
export function styleSourceMap(styles: ExtractedStyle[]) {
  const map = new Map<string, Map<string, string>>();
  for (const { target, property, value } of styles) {
    let row = map.get(target);
    if (!row) {
      row = new Map();
      map.set(target, row);
    }
    row.set(property, value);
  }
  return map;
}

export function verifyStyleTargets(
  svg: SVGSVGElement,
  styles: ExtractedStyle[],
) {
  if (!styles.length) return;
  const nodeIds = new Set(
    Array.from(svg.querySelectorAll("[data-node]"), (el) =>
      el.getAttribute("data-node"),
    ),
  );
  const groupIds = new Set(
    Array.from(svg.querySelectorAll("[data-group]"), (el) =>
      el.getAttribute("data-group"),
    ),
  );
  for (const { target, targetRole } of styles) {
    const isGroup = targetRole === "group";
    if (!(isGroup ? groupIds : nodeIds).has(target))
      throw new EngineError(
        "source-style-target",
        `source.style.${target}`,
        `作者指定の対象となる${isGroup ? "グループ" : "ノード"}「${target}」が生成した図にありません。`,
      );
  }
}

export function styleReference(
  svg: SVGSVGElement,
  engine: Engine,
  theme: EngineTheme,
  styles: ExtractedStyle[],
) {
  const byNode = styleSourceMap(styles);
  for (const node of svg.querySelectorAll<SVGElement>("g.node")) {
    const id = nodeId(node);
    const source = id ? byNode.get(id) : undefined;
    if (id) {
      node.setAttribute("data-node", id);
    }
    for (const element of node.querySelectorAll<SVGElement>("text"))
      applyText(element, "node", theme, source);
    for (const shape of node.querySelectorAll<SVGElement>(
      ":scope > rect, :scope > polygon, :scope > path, :scope > circle, :scope > ellipse, .label-container",
    )) {
      shape.setAttribute("data-zg-rule", "node");
      // Preserve hollow parts of compound shapes. Only the designated outline
      // receives a node fill, while unfilled paths retain their semantics.
      if (shape.getAttribute("fill") !== "none")
        set(shape, "fill", source?.get("fill") ?? theme.nodeFill);
      set(shape, "stroke", source?.get("stroke") ?? theme.stroke);
      set(
        shape,
        "stroke-width",
        cssSize(source?.get("stroke-width") ?? String(theme.strokeWidthPx)),
      );
    }
  }
  for (const edge of svg.querySelectorAll<SVGElement>(
    ".flowchart-link,polyline.edge",
  )) {
    edge.setAttribute("data-zg-rule", "edge");
    const thick =
      edge.classList.contains("edge-thickness-thick") ||
      edge.getAttribute("data-style") === "thick";
    const invisible = edge.classList.contains("edge-thickness-invisible");
    if (!invisible)
      set(edge, "stroke-width", `${theme.strokeWidthPx * (thick ? 2 : 1)}px`);
    set(edge, "stroke", theme.stroke);
    if (theme.edgeFinish && theme.edgeFinish !== "native") {
      if (
        theme.edgeFinish === "round" &&
        (edge.classList.contains("edge-pattern-dotted") ||
          edge.getAttribute("data-style") === "dotted")
      ) {
        set(edge, "stroke-dasharray", dottedPattern(theme.strokeWidthPx));
      }
      set(edge, "stroke-linejoin", theme.edgeFinish);
      set(
        edge,
        "stroke-linecap",
        theme.edgeFinish === "round" ? "round" : "butt",
      );
    }
    if (invisible) edge.removeAttribute("data-zg-rule");
  }
  for (const label of svg.querySelectorAll<SVGElement>(
    ".edgeLabel text,.edge-label text",
  ))
    if (label.textContent?.trim()) applyText(label, "edge", theme);
  for (const label of svg.querySelectorAll<SVGElement>(
    ".edgeLabel .background,.edge-label rect",
  ))
    set(label, "fill", theme.paper);
  for (const g of svg.querySelectorAll<SVGElement>("g.cluster,g.subgraph")) {
    if (engine === "beautiful") g.classList.add("cluster");
    const id =
      g.getAttribute("data-id") ??
      (svg.id && g.id.startsWith(`${svg.id}-`)
        ? g.id.slice(svg.id.length + 1)
        : undefined);
    const source = id ? byNode.get(id) : undefined;
    if (id) {
      g.setAttribute("data-group", id);
    }
    for (const text of g.querySelectorAll<SVGElement>(
      ".cluster-label text,:scope > text",
    ))
      applyText(text, "group", theme, source);
    const rects = g.querySelectorAll<SVGElement>(":scope > rect");
    for (const [i, shape] of Array.from(rects).entries()) {
      if (i === 0) shape.setAttribute("data-zg-rule", "group");
      set(shape, "stroke", source?.get("stroke") ?? theme.stroke);
      set(
        shape,
        "stroke-width",
        cssSize(source?.get("stroke-width") ?? String(theme.strokeWidthPx)),
      );
      set(
        shape,
        "fill",
        i === 0 ? (source?.get("fill") ?? theme.paper) : theme.headerFill,
      );
    }
  }
  if (engine === "beautiful") checkBeautifulLabels(svg);
  for (const marker of svg.querySelectorAll<SVGElement>(
    "marker path,marker polygon,marker circle",
  )) {
    set(marker, "fill", theme.accent);
    set(marker, "stroke", theme.accent);
  }
}

// The upstream renderer estimates fixed-size text and lays it out before the
// requested local font is applied. Measure actual browser bounds in SVG user
// units so an enlarged label cannot escape its box unnoticed.
function checkBeautifulLabels(svg: SVGSVGElement) {
  for (const g of svg.querySelectorAll<SVGGElement>(
    "g.node,g.subgraph,g.edge-label",
  )) {
    const label = g.querySelector<SVGTextElement>(":scope > text");
    const boxes = g.querySelectorAll<SVGGeometryElement>(
      ":scope > rect,:scope > polygon,:scope > path,:scope > ellipse,:scope > circle",
    );
    const frame = g.classList.contains("subgraph")
      ? (boxes[1] ?? boxes[0])
      : boxes[0];
    if (!frame || !label) continue;
    const border = frame.getBBox(),
      text = label.getBBox();
    // 1.1.3's frame and text share the parent's coordinate system. Keep the
    // tolerance below a display pixel to allow font bounding-box rounding.
    const epsilon = 0.5;
    const outside =
      text.x < border.x - epsilon ||
      text.y < border.y - epsilon ||
      text.x + text.width > border.x + border.width + epsilon ||
      text.y + text.height > border.y + border.height + epsilon;
    const spans = [
      ...label.querySelectorAll<SVGTSpanElement>(":scope > tspan"),
    ];
    const diamond = g.dataset.shape === "diamond";
    const violatesSlope =
      diamond &&
      (spans.length ? spans : [label]).some((line) => {
        const b = line.getBBox(),
          hw = border.width / 2,
          hh = border.height / 2;
        return [b.x, b.x + b.width].some((x) =>
          [b.y, b.y + b.height].some(
            (y) =>
              Math.abs(x - border.x - hw) / hw +
                Math.abs(y - border.y - hh) / hh >
              1 + epsilon / Math.min(hw, hh),
          ),
        );
      });
    if (outside || violatesSlope) {
      const id =
        g.getAttribute("data-id") ??
        [g.getAttribute("data-from"), g.getAttribute("data-to")].join("→");
      const kind = g.classList.contains("node")
        ? "nodes"
        : g.classList.contains("subgraph")
          ? "groups"
          : "edges";
      throw new EngineError(
        "label-overflow",
        `${kind}.${id}.label`,
        `「${id}」のラベルは指定書体で ${text.width.toFixed(1)} × ${text.height.toFixed(1)} px となり、割り当てた枠（${border.width.toFixed(1)} × ${border.height.toFixed(1)} px）に収まりません。`,
      );
    }
  }
}

function labelOf(el: Element | null): string {
  if (!el) return "";
  const spans = [...el.querySelectorAll(":scope > tspan")];
  return spans.length
    ? spans.map((span) => span.textContent).join("\n")
    : (el.textContent ?? "");
}
export function verifyBeautifulSvg(svg: SVGSVGElement, graph: MermaidGraph) {
  function mismatch(part: string): never {
    throw new EngineError(
      "beautiful-incompatible",
      "svg",
      `Beautiful Mermaidの出力で${part}を照合できません。`,
    );
  }
  const nodes = [...svg.querySelectorAll(".node")],
    edges = [...svg.querySelectorAll("polyline.edge")],
    groups = [...svg.querySelectorAll(".subgraph")];
  if (
    nodes.length !== graph.nodes.size ||
    edges.length !== graph.edges.length ||
    groups.length !== graph.subgraphs.length
  )
    mismatch("ノード・辺・グループの数");
  const byGroup = new Map(
    groups.map((group) => [group.getAttribute("data-id"), group]),
  );
  const groupFrames = new SpatialIndex<{ id: string; box: DOMRect }>();
  const expectedParents = new Map<string, string>();
  for (const group of graph.subgraphs) {
    const element = byGroup.get(group.id),
      frame = element?.querySelector(":scope > rect");
    if (
      !frame ||
      labelOf(element?.querySelector(":scope > text") ?? null) !== group.label
    )
      mismatch(`グループ「${group.id}」`);
    const box = frame.getBoundingClientRect();
    groupFrames.add(box, { id: group.id, box });
    for (const id of group.nodeIds) {
      if (expectedParents.has(id)) mismatch(`ノード「${id}」の所属`);
      expectedParents.set(id, group.id);
    }
  }
  const foundIds = new Set<string>();
  for (const el of nodes) {
    const id = el.getAttribute("data-id") ?? "",
      expected = graph.nodes.get(id);
    if (
      !expected ||
      foundIds.has(id) ||
      labelOf(el.querySelector("text")) !== expected.label ||
      el.getAttribute("data-shape") !== expected.shape
    )
      mismatch(`ノード「${id}」`);
    foundIds.add(id);
    const shape = el.querySelector<SVGRectElement | SVGPolygonElement>(
      ":scope > rect,:scope > polygon",
    );
    if (!shape) mismatch(`ノード「${id}」の実体図形`);
    const isDiamond =
      shape instanceof SVGPolygonElement && shape.points.length === 4;
    const isRect = shape instanceof SVGRectElement;
    if (
      (expected.shape === "diamond" && !isDiamond) ||
      (expected.shape === "rectangle" &&
        !(
          isRect &&
          shape.rx.baseVal.value === 0 &&
          shape.ry.baseVal.value === 0
        )) ||
      (expected.shape === "rounded" &&
        !(isRect && (shape.rx.baseVal.value > 0 || shape.ry.baseVal.value > 0)))
    )
      mismatch(`ノード「${id}」の形状`);
    if (graph.subgraphs.length) {
      // Beautiful paints group boxes separately from nodes. The parser's
      // membership alone cannot detect a visible node in the wrong box.
      const bounds = shape.getBoundingClientRect(),
        epsilon = 0.5;
      const containers = groupFrames
        .near(bounds)
        .filter(
          ({ box }) =>
            bounds.left >= box.left - epsilon &&
            bounds.right <= box.right + epsilon &&
            bounds.top >= box.top - epsilon &&
            bounds.bottom <= box.bottom + epsilon,
        );
      const parent = expectedParents.get(id);
      if (
        (parent && !(containers.length === 1 && containers[0].id === parent)) ||
        (!parent && containers.length)
      )
        mismatch(`ノード「${id}」の図上の所属`);
      if (parent) el.setAttribute("data-parent", parent);
    }
  }
  // ELK draws cross-group connections before internal connections. Compare
  // multisets (including duplicate parallel edges) independently of paint order.
  const keys = (rows: readonly (readonly unknown[])[]) => {
    const tally = new Map<string, number>();
    for (const row of rows) {
      const key = JSON.stringify(row);
      tally.set(key, (tally.get(key) ?? 0) + 1);
    }
    return tally;
  };
  function consume(
    tally: Map<string, number>,
    row: readonly unknown[],
    hint: string,
  ) {
    const key = JSON.stringify(row),
      count = tally.get(key);
    if (!count) mismatch(hint);
    if (count === 1) tally.delete(key);
    else tally.set(key, count - 1);
  }
  const paths = keys(
    graph.edges.map((e) => [
      e.source,
      e.target,
      e.style,
      e.hasArrowStart,
      e.hasArrowEnd,
      e.label ?? "",
    ]),
  );
  for (const el of edges) {
    const from = el.getAttribute("data-from"),
      to = el.getAttribute("data-to"),
      style = el.getAttribute("data-style");
    if (style === "dotted" && !el.hasAttribute("stroke-dasharray"))
      mismatch(`辺「${from}→${to}」の破線`);
    consume(
      paths,
      [
        from,
        to,
        style,
        el.hasAttribute("marker-start"),
        el.hasAttribute("marker-end"),
        el.getAttribute("data-label") ?? "",
      ],
      `辺「${from}→${to}」`,
    );
  }
  const expectedLabels = graph.edges.filter((edge) => edge.label);
  const labels = keys(expectedLabels.map((e) => [e.source, e.target, e.label]));
  const actualLabels = [...svg.querySelectorAll("g.edge-label")];
  if (actualLabels.length !== expectedLabels.length) mismatch("辺ラベルの個数");
  for (const group of actualLabels) {
    const from = group.getAttribute("data-from"),
      to = group.getAttribute("data-to");
    consume(
      labels,
      [from, to, labelOf(group.querySelector("text"))],
      `辺「${from}→${to}」の表示ラベル`,
    );
  }
}
export function referenceLimitations(
  engine: Engine,
  svg: SVGSVGElement,
): EngineDiagnostic[] {
  const fields = [];
  if (svg.querySelector(".cluster,.subgraph")) {
    fields.push([
      "groupHeader",
      "グループ見出しの位置と形は比較用エンジン固有の配置です。",
    ]);
    if (engine === "mermaid")
      fields.push([
        "colors.band",
        "公式エンジンのグループに独立した見出し帯はありません。",
      ]);
  }
  if (svg.querySelector(".node"))
    fields.push([
      "sizes.paddingPt",
      "比較用エンジンがノード形状ごとに余白を決定します。",
    ]);
  if (svg.querySelector('text[data-zg-role="edge"]'))
    fields.push([
      "sizes.edgePaddingPt",
      "比較用エンジンが辺ラベルの背景寸法を決定します。",
    ]);
  return fields.map(([path, message]) => ({
    code: "theme-unapplied",
    path,
    message,
  }));
}
