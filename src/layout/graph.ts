import { sourceColor, sourceFont, sourcePt } from "../theme/styles";
import { fitDecision, wholeWordDiamond } from "./decision-fit";
import { distributeWidth, sections } from "./hierarchy";
import {
  explicitLines,
  measuredTextCache,
  measureLabel,
  wordWidth,
} from "./measure";
import { diagramPorts, portSpans } from "./ports";
import { returnTracks } from "./returns";
import { localStrokeRadius, passageWidth } from "./rhythm";
import {
  cylinderCapRadius,
  hexagonWidth,
  subroutineRailInset,
} from "./symbols";
import {
  directionOf,
  type Label,
  type MeasuredEdge,
  type MeasuredGraph,
  type MeasuredGroup,
  type MeasuredNode,
  type NodePaint,
  type OfficialEdge,
  type OfficialGraph,
  type OfficialNode,
  PaperLayoutError,
  type PaperLayoutOptions,
  type PrintFont,
  type Shape,
  type TextMeasure,
} from "./types";

const shapes: Record<string, Shape> = {
  squareRect: "rect",
  rect: "rect",
  rectangle: "rect",
  roundedRect: "rounded",
  rounded: "rounded",
  diamond: "diamond",
  diam: "diamond",
  question: "diamond",
  stadium: "stadium",
  circle: "circle",
  cylinder: "cylinder",
  subroutine: "subroutine",
  hexagon: "hexagon",
  hex: "hexagon",
  prepare: "hexagon",
};
function shapeOf(node: OfficialNode): Shape {
  const name = node.shape ?? "rect";
  if (!Object.hasOwn(shapes, name))
    throw new PaperLayoutError(
      "unsupported-shape",
      node.id,
      `形状 ${name} を保持できません。`,
    );
  return shapes[name];
}
/** Width needed by the top and bottom text rows inside two semicircular ends. */
function stadiumWidth(
  paddedWidth: number,
  labelHeight: number,
  height: number,
  strokeInset: number,
) {
  const innerHeight = height - 2 * strokeInset;
  const chord = Math.sqrt(
    Math.max(0, (innerHeight - labelHeight) * (innerHeight + labelHeight)),
  );
  return Math.max(height, paddedWidth + innerHeight - chord);
}
function cssLength(value: string, path: string): number {
  const pt = sourcePt(value);
  const px = pt === undefined ? NaN : (pt * 4) / 3;
  if (!(Math.fround(px) > 0) || !Number.isFinite(Math.fround(px)))
    throw new PaperLayoutError(
      "unsupported-style",
      path,
      "文字または罫の寸法をpx・ptで解決できません。",
    );
  return px;
}
function nodeAppearance(
  node: OfficialNode,
  options: PaperLayoutOptions,
): { paint: NodePaint; font: PrintFont } {
  const paint: NodePaint = {
    fill: node.isGroup ? options.paper : (options.nodeFill ?? options.paper),
    stroke: options.stroke,
    color: options.ink,
    strokeWidth: options.strokeWidth,
  };
  const font = { ...(node.isGroup ? options.heading : options.node) };
  for (const part of [
    ...(node.cssCompiledStyles ?? []),
    ...(node.cssStyles ?? []),
  ].flatMap((value) => value.split(";"))) {
    if (!part.trim()) continue;
    const colon = part.indexOf(":");
    const name = part.slice(0, colon).trim().toLowerCase(),
      value = part
        .slice(colon + 1)
        .trim()
        .replace(/\s*!important$/i, "");
    const path = `nodes.${node.id}.${name}`;
    if (name === "fill" || name === "stroke" || name === "color") {
      const color = sourceColor(value);
      if (color) {
        paint[name] = color;
        continue;
      }
    }
    if (name === "stroke-width") {
      paint.strokeWidth = cssLength(value, path);
      continue;
    }
    if (name === "font-size") {
      font.size = cssLength(value, path);
      continue;
    }
    if (name === "font-family") {
      const family = sourceFont(value);
      if (family) {
        font.family = family;
        continue;
      }
    }
    throw new PaperLayoutError(
      "unsupported-style",
      path,
      `原文の指定 ${name} を印刷向け方式で再現できません。`,
    );
  }
  return { paint, font };
}
function marker(value: string | undefined, id: string) {
  if (!value || value === "none" || value === "arrow_open") return "none";
  if (
    value === "arrow_point" ||
    value === "arrow_circle" ||
    value === "arrow_cross"
  )
    return value;
  throw new PaperLayoutError(
    "unsupported-marker",
    id,
    `端点記号 ${value} に対応していません。`,
  );
}
function textOnly(item: OfficialNode | OfficialEdge) {
  if (
    item.labelType &&
    item.labelType !== "text" &&
    item.labelType !== "string"
  )
    throw new PaperLayoutError(
      "unsupported-label",
      item.id,
      "このラベルのマークアップを紙面向けの文字に忠実に移せません。",
    );
}
/** Balanced rows follow the diamond's contour. Constrained keeps the rank's
 * width. Uniform rows reserve the same inscribed width on every line. */
export type DecisionMeasure = "balanced" | "constrained" | "uniform";

export function makeMeasuredGraph(
  raw: OfficialGraph,
  options: PaperLayoutOptions,
  width: TextMeasure,
  widthLimits?: ReadonlyMap<string, number>,
  edgeLabelLimits?: ReadonlyMap<string, number>,
  decisionMode: DecisionMeasure = "balanced",
): MeasuredGraph {
  for (const [path, value] of Object.entries({
    paperWidth: options.paperWidth,
    paperHeight: options.paperHeight,
    strokeWidth: options.strokeWidth,
    "fonts.node.size": options.node.size,
    "fonts.edge.size": options.edge.size,
    "fonts.heading.size": options.heading.size,
  })) {
    if (!(Math.fround(value) > 0) || !Number.isFinite(Math.fround(value)))
      throw new PaperLayoutError(
        "unrepresentable-length",
        path,
        "この寸法はSVGの正の有限座標で表せません。",
      );
  }
  for (const [path, value] of Object.entries({
    paddingX: options.paddingX,
    paddingY: options.paddingY,
    edgePadding: options.edgePadding ?? 2,
  })) {
    if (value < 0 || !Number.isFinite(Math.fround(value)))
      throw new PaperLayoutError(
        "unrepresentable-length",
        path,
        "余白をSVGの有限座標で表せません。",
      );
  }
  // For very large inputs, return a location-bearing diagnostic before allocating a routing grid.
  if (raw.nodes.length > 300 || raw.edges.length > 600)
    throw new PaperLayoutError(
      "layout-budget",
      "graph",
      "印刷向け配置は1図300ノード・グループ、600辺までです。",
    );
  const direction = directionOf(raw.direction);
  const measure = measuredTextCache(width);
  const seenEdges = new Set<string>();
  function labelAt(
    path: string,
    raw: string,
    font: PrintFont,
    maxWidth: number,
    spareWidth = maxWidth,
  ) {
    try {
      if (options.keepWords && spareWidth > maxWidth) {
        const intact = wordWidth(explicitLines(raw), font, measure);
        maxWidth = Math.max(maxWidth, Math.min(spareWidth, intact + 0.001));
      }
      return measureLabel(
        raw,
        font,
        maxWidth,
        measure,
        options.keepWords,
        options.wholeWords,
      );
    } catch (error) {
      if (error instanceof PaperLayoutError)
        throw new PaperLayoutError(error.code, path, error.message);
      throw error;
    }
  }
  const edges: MeasuredEdge[] = raw.edges.map((edge) => {
    if (!edge.id || seenEdges.has(edge.id))
      throw new PaperLayoutError(
        "duplicate-edge-id",
        edge.id || "edges",
        "辺を区別できる一意の識別子が必要です。",
      );
    seenEdges.add(edge.id);
    textOnly(edge);
    if (!edge.start || !edge.end)
      throw new PaperLayoutError(
        "unknown-endpoint",
        edge.id,
        "辺の端点が不足しています。",
      );
    if (
      edge.animate ||
      [...(edge.cssCompiledStyles ?? []), ...(edge.style ?? [])].some(Boolean)
    )
      throw new PaperLayoutError(
        "unsupported-edge-style",
        edge.id,
        "辺の明示スタイルまたは動作を再現できません。",
      );
    const style = edge.pattern ?? edge.stroke ?? "normal",
      thickness = edge.thickness ?? "normal";
    if (
      !["normal", "solid", "dotted", "thick"].includes(style) ||
      !["normal", "dotted", "thick"].includes(thickness)
    )
      throw new PaperLayoutError(
        "unsupported-edge-style",
        edge.id,
        "辺の線種を保持できません。",
      );
    const minLength = edge.minlen ?? 1;
    if (!Number.isInteger(minLength) || minLength < 1 || minLength > 16)
      throw new PaperLayoutError(
        "unsupported-edge-length",
        edge.id,
        "この辺の相対長を割り付けられません。",
      );
    const label = edge.label
      ? labelAt(
          `edges.${edge.id}.label`,
          edge.label,
          options.edge,
          Math.max(
            options.edge.size,
            Math.min(
              options.paperWidth * 0.31,
              options.edge.size * 16,
              edgeLabelLimits?.get(edge.id) ?? Infinity,
            ),
          ),
          Math.min(
            options.paperWidth * 0.75,
            edgeLabelLimits?.get(edge.id) ?? Infinity,
          ),
        )
      : undefined;
    return {
      id: edge.id,
      start: edge.start,
      end: edge.end,
      stroke:
        style === "dotted" || thickness === "dotted"
          ? "dotted"
          : style === "thick" || thickness === "thick"
            ? "thick"
            : "normal",
      arrowStart: marker(edge.arrowTypeStart, edge.id),
      arrowEnd: marker(edge.arrowTypeEnd, edge.id),
      minLength,
      ...(label ? { label } : {}),
    };
  });
  const items = raw.nodes.map((n) => ({
    id: n.id,
    parent: n.parentId ?? undefined,
    isGroup: !!n.isGroup,
    direction: n.dir,
  }));
  const rankBounds = raw.rankBounds;
  const levels = sections(items, edges, direction, rankBounds);
  const directions = new Map<string, typeof direction>();
  for (const section of levels.values())
    for (const link of section.links)
      directions.set(link.id, section.direction);
  const byEdge = new Map(edges.map((edge) => [edge.id, edge]));
  const reserved = new Map<string | undefined, number>();
  const returns = new Set<string>();
  for (const [id, section] of levels) {
    for (const edge of section.returns) returns.add(edge);
    reserved.set(id, returnTracks(section, byEdge, options).width);
  }
  const portSizes = portSpans(
    diagramPorts(edges, directions, returns),
    options.strokeWidth,
  );
  const appearances = new Map(
    raw.nodes.map((node) => [node.id, nodeAppearance(node, options)]),
  );
  const preferred = new Map<string, number>();
  const wholeWords = new Map<string, number>();
  const naturalDecisions = new Map<string, Label>();
  for (const node of raw.nodes) {
    if (node.isGroup) continue;
    if (node.passage) {
      preferred.set(node.id, passageWidth(options.strokeWidth));
      continue;
    }
    const appearance = appearances.get(node.id);
    if (!appearance) throw new Error("ノードの意匠を取得できません。");
    const { font, paint } = appearance;
    const inset = localStrokeRadius(paint, options.strokeWidth);
    const label = labelAt(
      `nodes.${node.id}.label`,
      node.label ?? node.id,
      font,
      Number.MAX_VALUE,
    );
    const shape = shapeOf(node);
    if (shape === "diamond") naturalDecisions.set(node.id, label);
    const rail =
      shape === "subroutine"
        ? subroutineRailInset(font.size, paint.strokeWidth)
        : 0;
    const widthAround = (
      textWidth: number,
      textHeight: number,
      diamond = 2,
    ) => {
      const full = textWidth + 2 * (options.paddingX + inset + rail);
      const height = textHeight + 2 * (options.paddingY + inset);
      const natural =
        shape === "circle"
          ? Math.hypot(full, height)
          : shape === "stadium"
            ? stadiumWidth(full, textHeight, height, inset)
            : shape === "hexagon"
              ? hexagonWidth(full, textHeight, height)
              : full * (shape === "diamond" ? diamond : 1);
      return (
        Math.max(natural, font.size * 2.8, portSizes.get(node.id)?.x ?? 0) +
        0.001
      );
    };
    const natural = widthAround(label.width, label.height);
    preferred.set(node.id, natural);
    if (!options.wholeWords) continue;
    const longest = wordWidth(label.lines, font, measure);
    if (!longest) continue;
    // Without room for the space after the word, the space takes a line alone.
    const space = label.lines.some((line) => / /u.test(line.trim()))
      ? measure(" ", font)
      : 0;
    // The sides of a hexagon slant farther beside several rows.
    const { height } =
      shape === "hexagon"
        ? labelAt(
            `nodes.${node.id}.label`,
            node.label ?? node.id,
            font,
            longest + space + 0.001,
          )
        : { height: label.lineHeight };
    wholeWords.set(
      node.id,
      Math.min(natural, widthAround(longest + space, height, wholeWordDiamond)),
    );
  }
  const available = distributeWidth(
    levels,
    options.paperWidth,
    options.node.size,
    preferred,
    reserved,
    wholeWords,
  );
  const nodes: MeasuredNode[] = [],
    groups: MeasuredGroup[] = [];
  for (const node of raw.nodes) {
    textOnly(node);
    if (node.link || node.haveCallback || node.tooltip || node.img || node.icon)
      throw new PaperLayoutError(
        "unsupported-node",
        node.id,
        "リンク、操作、説明または画像を含むノードを静的な印刷図に変換できません。",
      );
    const appearance = appearances.get(node.id);
    if (!appearance) throw new Error("ノードの意匠を取得できません。");
    const { paint, font } = appearance;
    const width = Math.min(
      available.get(node.id) ?? options.paperWidth,
      widthLimits?.get(node.id) ?? Infinity,
    );
    const rawText = node.label ?? node.id;
    const parent = node.parentId ? { parent: node.parentId } : {};
    if (node.passage) {
      const lineHeight = font.size * 1.24;
      nodes.push({
        id: node.id,
        ...parent,
        shape: "rect",
        label: { lines: [], width: 0, height: 0, lineHeight, font },
        paint,
        width: passageWidth(options.strokeWidth),
        height: lineHeight + 2 * options.paddingY,
      });
      continue;
    }
    if (node.isGroup) {
      groups.push({
        id: node.id,
        ...parent,
        direction: levels.get(node.id)?.direction ?? direction,
        label: labelAt(
          `groups.${node.id}.label`,
          rawText,
          font,
          Math.max(font.size, width * 0.55),
          width - 2 * (options.paddingX + paint.strokeWidth),
        ),
        paint,
      });
      continue;
    }
    const shape = shapeOf(node);
    const inset = localStrokeRadius(paint, options.strokeWidth);
    const rail =
      shape === "subroutine"
        ? subroutineRailInset(font.size, paint.strokeWidth)
        : 0;
    const insetX = options.paddingX + inset + rail,
      insetY = options.paddingY + inset;
    const extra = shape === "diamond" || shape === "circle" ? 2 : 1;
    const labelBudget =
      shape === "circle"
        ? Math.sqrt(
            Math.max(0, width ** 2 - (font.size * 1.24 + insetY * 2) ** 2),
          ) -
          insetX * 2
        : width / extra - insetX * 2;
    const natural = naturalDecisions.get(node.id);
    // Long questions exceed the bounded contour search. Keep a few
    // full-size glyphs per automatic line; hard breaks still take precedence.
    const minimumTextWidth = natural?.lines.some((line) => line.length > 48)
      ? 3 * font.size
      : font.size;
    let label = labelAt(
      `nodes.${node.id}.label`,
      rawText,
      font,
      Math.max(
        minimumTextWidth,
        Math.min(font.size * (options.lineEm ?? 22), labelBudget),
      ),
      labelBudget,
    );
    if (shape === "hexagon") {
      // The slanted sides take their width from the text, by its height.
      const needed = () =>
        hexagonWidth(
          label.width + insetX * 2,
          label.height,
          label.height + insetY * 2,
        );
      let limit = labelBudget;
      for (let i = 0; i < 4 && needed() > width && limit > font.size; i++) {
        limit = Math.max(
          font.size,
          Math.min(limit, label.width) - (needed() - width),
        );
        label = labelAt(`nodes.${node.id}.label`, rawText, font, limit);
      }
    }
    const widthWithPadding = label.width + insetX * 2,
      heightWithPadding = label.height + insetY * 2;
    let nodeWidth =
      shape === "circle"
        ? Math.hypot(widthWithPadding, heightWithPadding)
        : widthWithPadding * extra;
    let nodeHeight = shape === "circle" ? nodeWidth : heightWithPadding * extra;
    if (natural && decisionMode !== "uniform") {
      const decision = fitDecision(
        label,
        natural,
        width,
        insetX,
        insetY,
        (text) => measure(text, font),
        decisionMode === "constrained",
        options.wholeWords,
      );
      label = decision.label;
      nodeWidth = decision.width;
      nodeHeight = decision.height;
    }
    let w = Math.max(
      nodeWidth,
      font.size * 2.8,
      portSizes.get(node.id)?.x ?? 0,
    );
    if (shape === "cylinder")
      nodeHeight += 3 * cylinderCapRadius(font.size, paint.strokeWidth);
    let h = Math.max(
      nodeHeight,
      font.size * 1.45,
      portSizes.get(node.id)?.y ?? 0,
    );
    if (shape === "circle") {
      w = Math.max(w, h);
      h = w;
    }
    if (shape === "stadium")
      w = Math.max(w, stadiumWidth(widthWithPadding, label.height, h, inset));
    if (shape === "hexagon")
      w = Math.max(w, hexagonWidth(widthWithPadding, label.height, h));
    nodes.push({
      id: node.id,
      ...parent,
      shape,
      label,
      paint,
      width: w,
      height: h,
      wholeWordWidth: wholeWords.get(node.id),
    });
  }
  return {
    direction,
    nodes,
    groups,
    edges,
    ...(rankBounds ? { foldRankBounds: rankBounds } : {}),
  };
}
