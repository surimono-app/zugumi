import type { AppliedAppearance } from "./contract";
import { improveNativePaint } from "./engines/native-paint";
import type { EngineTheme } from "./engines/types";
import type { Diagnostic, FontRole, ResolvedTheme } from "./theme";

const edgeLabels =
  ".edgeLabel,.edgeTerminals,.messageText,.noteText,.sequenceNumber,.relationshipLabel,.c4-message";
const headings =
  ".cluster-label,.label-group,.label.name,.architecture-groups,.branchLabel,.c4-name,.sectionTitle,.labelText,.loopText,.titleText,.diagramTitleText,.pieTitleText,.chart-title,.left-axis .title,.right-axis .title,.bottom-axis .title,.top-axis .title,.packetTitle,.radarTitle,.treemapTitle,.treemapSectionLabel,.treemapSectionValue";
function textRole(element: SVGTextElement): FontRole {
  if (element.closest(edgeLabels)) return "edge";
  if (element.closest(headings)) return "group";
  return "node";
}

/** Set values on Mermaid before it measures its own boxes, messages and compartments.
 * Marker geometry, relationship endpoints, semantic fills and dash patterns belong
 * to the selected Mermaid family. */
export function nativeThemeConfig(t: EngineTheme) {
  const face = JSON.stringify(t.nodeFont);
  const heading = JSON.stringify(t.headingFont);
  const edge = JSON.stringify(t.edgeFont);
  const variableText = {
    fontFamily: face,
    fontSize: `${t.nodeSizePx}px`,
    tagLabelFontSize: `${t.nodeSizePx}px`,
    commitLabelFontSize: `${t.nodeSizePx}px`,
    pieLegendTextSize: `${Math.max(13, t.nodeSizePx)}px`,
    pieSectionTextSize: `${Math.max(15, t.nodeSizePx)}px`,
    background: t.paper,
    primaryColor: t.nodeFill,
    primaryTextColor: t.ink,
    primaryBorderColor: t.stroke,
    textColor: t.ink,
    lineColor: t.stroke,
    edgeLabelBackground: t.paper,
    clusterBkg: t.headerFill,
    clusterBorder: t.stroke,
    secondaryColor: t.headerFill,
    tertiaryColor: t.paper,
    actorBkg: t.nodeFill,
    actorTextColor: t.ink,
    actorBorder: t.stroke,
    actorLineColor: t.stroke,
    // Otherwise Mermaid derives activation borders from the light secondary
    // fill, which violates an explicitly required rule colour.
    activationBorderColor: t.stroke,
    noteBkgColor: t.headerFill,
    noteTextColor: t.ink,
    noteBorderColor: t.stroke,
    signalTextColor: t.ink,
    signalColor: t.stroke,
    labelBoxBkgColor: t.nodeFill,
    labelBoxBorderColor: t.stroke,
    labelTextColor: t.ink,
    loopTextColor: t.ink,
    attributeBackgroundColorOdd: t.paper,
    attributeBackgroundColorEven: t.nodeFill,
  };
  return {
    fontFamily: face,
    themeVariables: variableText,
    themeCSS: [
      `text,tspan{font-family:${face}}`,
      `text.legend{font-size:${Math.max(14, t.nodeSizePx)}px}\n.c4-type text,.c4-type tspan,.tick text{font-size:${t.nodeSizePx}px !important}`,
      ...edgeLabels
        .split(",")
        .map((s) => `${s},${s} text,${s} tspan{font-family:${edge}}`),
      ...headings
        .split(",")
        .map((s) => `${s},${s} text,${s} tspan{font-family:${heading}}`),
    ].join("\n"),
  };
}

/** Classify the painted SVG rather than parsing UML into a second graph model.
 * These marks feed the same physical-size and glyph tests as the flowchart engine. */
export function markNativePrint(svg: SVGSVGElement, t: EngineTheme) {
  improveNativePaint(svg, t);
  for (const owner of svg.querySelectorAll<SVGTextElement>("text")) {
    if (owner.closest("defs,marker,clipPath")) continue;
    const role = textRole(owner);
    owner.setAttribute("data-zg-role", role);
    const family =
      role === "edge"
        ? t.edgeFont
        : role === "group"
          ? t.headingFont
          : t.nodeFont;
    for (const run of [owner, ...owner.querySelectorAll("tspan")])
      run.style.setProperty("font-family", JSON.stringify(family), "important");
  }
  for (const line of svg.querySelectorAll<SVGElement>(
    "rect,path,line,polyline,polygon,circle,ellipse",
  )) {
    if (line.closest("defs,marker,symbol,clipPath,mask,svg svg")) continue;
    const cs = getComputedStyle(line);
    if (
      cs.display === "none" ||
      cs.visibility === "hidden" ||
      cs.stroke === "none" ||
      Number(cs.opacity) === 0 ||
      Number(cs.strokeOpacity) === 0 ||
      !(Number.parseFloat(cs.strokeWidth) > 0)
    )
      continue;
    const role = line.matches("path,line,polyline") ? "line" : "shape";
    line.setAttribute("data-zg-rule", role);
    // Keep the native emphasis of thicker strokes, as well as dash and endpoint shapes.
    if (Number.parseFloat(cs.strokeWidth) < t.strokeWidthPx)
      line.style.setProperty(
        "stroke-width",
        `${t.strokeWidthPx}px`,
        "important",
      );
    if (t.edgeFinish === "round" || t.edgeFinish === "bevel") {
      line.style.setProperty("stroke-linejoin", t.edgeFinish, "important");
      line.style.setProperty(
        "stroke-linecap",
        t.edgeFinish === "round" ? "round" : "butt",
        "important",
      );
    }
  }
}

/** Mermaid exposes native node padding for these families. Other families
 * (lifelines, git lanes, plotted series, etc.) have no equivalent box model. */
export const nativePaddingKey = {
  classDiagram: ["class", "padding"],
  "stateDiagram-v2": ["state", "padding"],
  erDiagram: ["er", "entityPadding"],
  requirementDiagram: ["requirement", "rect_padding"],
} as const;

interface NativeThemeAudit {
  type: string;
  theme: ResolvedTheme;
  appearance: AppliedAppearance;
  scale: number;
  svg: string;
}

/** Verify only explicitly mandatory properties. Preserve meaningful distinctions
 * (C4 text contrast, ER stripes, Git colours, cardinalities) when a native
 * family cannot implement the requested appearance exactly. */
export function nativeThemeDifferences({
  type,
  theme,
  appearance,
  scale,
  svg,
}: NativeThemeAudit): Diagnostic[] {
  const diagnostics: Diagnostic[] = [];
  const sameSize = (value: number, wanted: number) =>
    Math.abs(value * scale - wanted) <= 0.002;
  function color(css: string) {
    const rgb = /^rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$/u.exec(css);
    return rgb
      ? "#" +
          rgb
            .slice(1)
            .map((v) => Number(v).toString(16).padStart(2, "0"))
            .join("")
      : css.toLowerCase();
  }
  const roles = {
    "sizes.nodePt": "node",
    "sizes.groupPt": "group",
    "sizes.edgePt": "edge",
  } as const;
  for (const path of theme.requiredProperties) {
    let message: string | undefined;
    if (path in roles) {
      const role = roles[path as keyof typeof roles];
      const wanted =
        role === "node"
          ? theme.sizes.nodePt
          : role === "edge"
            ? theme.sizes.edgePt
            : theme.sizes.groupPt;
      if (
        appearance.text.some(
          (mark) => mark.role === role && !sameSize(mark.sizePt, wanted),
        )
      )
        message = `この図種の${role === "group" ? "見出し" : role === "edge" ? "辺ラベル" : "本文"}に必須の ${wanted} pt と異なる文字があります。`;
    } else if (path === "sizes.rulePt") {
      if (
        appearance.rules.some(
          (rule) => !sameSize(rule.widthPt, theme.sizes.rulePt),
        )
      )
        message = `この図種は線の意味に応じて太さを使い分け、必須の ${theme.sizes.rulePt} pt と異なる線があります。`;
    } else if (path === "colors.ink") {
      if (
        appearance.text.some((mark) => color(mark.color) !== theme.colors.ink)
      )
        message = `この図種の文字色には必須の ${theme.colors.ink} と異なる色が含まれます。`;
    } else if (path === "colors.rule") {
      if (
        appearance.rules.some((mark) => color(mark.color) !== theme.colors.rule)
      )
        message = `この図種の罫には必須の ${theme.colors.rule} と異なる色が含まれます。`;
    } else if (path === "colors.nodeFill") {
      const xml = new DOMParser().parseFromString(svg, "image/svg+xml");
      const surfaces = [
        ...xml.querySelectorAll(
          ".node > rect,.node .label-container,rect.actor",
        ),
      ].filter((el) => !el.closest("defs"));
      const wanted = theme.colors.nodeFill ?? theme.colors.paper;
      if (
        !surfaces.length ||
        surfaces.some(
          (el) =>
            color(el.closest("[fill]")?.getAttribute("fill") ?? "") !== wanted,
        )
      )
        message = `この図種の箱の面色をすべて必須の ${wanted} で描けません。`;
    } else if (path === "sizes.paddingPt" && !(type in nativePaddingKey)) {
      message =
        "この図種は図形ごとに余白を決めるため、指定された箱の内余白を再現できません。";
    } else if (
      path === "groupHeader" ||
      path === "colors.band" ||
      path === "colors.accent" ||
      path === "sizes.edgePaddingPt"
    ) {
      message =
        "この項目には、この図種の標準配置で指定できる対応要素がありません。";
    }
    if (message)
      diagnostics.push({
        code: "theme-unapplied",
        path,
        message: `${type}　${message}`,
      });
  }
  return diagnostics;
}
