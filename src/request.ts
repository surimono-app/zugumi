import { captureDenseArray, denseArrayEvery } from "./array-validation";
import { isAbortSignal } from "./cancel";
import type { DiagramRequest } from "./contract";
import { type Engine, EngineError, type EngineTheme } from "./engines/types";
import type { PaperLayoutOptions } from "./layout/types";
import { type PaperInput, ptToCssPx } from "./paper";
import type { FontMap, Mode, ResolvedTheme } from "./theme";
import { validFontName } from "./theme/validation";

/** Read request fields and array slots before validation or font loading.
 * Provider, coverage callback and signal remain live services. Theme, paper
 * and appearance are independently validated before any asynchronous work. */
export function snapshotRequest(
  options: DiagramRequest,
  source: string,
): DiagramRequest {
  const array = <
    K extends
      | "fallbacks"
      | "availableFonts"
      | "additionalFonts"
      | "allowThemeDifferences",
  >(
    key: K,
  ): DiagramRequest[K] => {
    const value = options[key];
    if (value === undefined) return value;
    const captured = captureDenseArray(value);
    if (!captured)
      throw new EngineError(
        key === "availableFonts" ? "font.inventory" : "request.invalid",
        key,
        "呼び出し条件の配列には読み取れるすべての要素を指定してください。",
      );
    return captured as DiagramRequest[K];
  };
  return {
    source,
    useManuscriptOptions: options.useManuscriptOptions,
    engine: options.engine,
    mermaid: options.mermaid,
    theme: options.theme,
    appearance: options.appearance,
    paper: options.paper,
    fillPaperHeight: options.fillPaperHeight,
    paperFit: options.paperFit,
    nativeOrientation: options.nativeOrientation,
    erRankPolicy: options.erRankPolicy,
    minFontSizePt: options.minFontSizePt,
    paperFold: options.paperFold,
    defaultPaperFold: options.defaultPaperFold,
    paperFoldWhen: options.paperFoldWhen,
    paperFoldStyle: options.paperFoldStyle,
    paperFoldLanes: options.paperFoldLanes,
    mode: options.mode,
    signal: options.signal,
    fallbacks: array("fallbacks"),
    availableFonts: array("availableFonts"),
    additionalFonts: array("additionalFonts"),
    checkGlyphs: options.checkGlyphs,
    allowFontFallback: options.allowFontFallback,
    allowThemeDifferences: array("allowThemeDifferences"),
    allowOverflow: options.allowOverflow,
    allowVerticalPagination: options.allowVerticalPagination,
  };
}

export function settings(
  theme: ResolvedTheme,
  fonts: FontMap<string>,
  paper: PaperInput,
  minBodyPt?: number,
) {
  const px = (pt: number) => ptToCssPx(pt) / paper.plannedScale;
  // Chromium serializes computed CSS lengths to six significant figures.
  // Round the requested physical sizes upward at that precision. Strict
  // minimum checks then use the values actually written to the static SVG.
  const physicalPx = (pt: number) => {
    const value = px(pt);
    const quantum = 10 ** (Math.floor(Math.log10(value)) - 5);
    return Number((Math.ceil(value / quantum) * quantum).toPrecision(6));
  };
  const { sizes, colors } = theme;
  // Apply an optional native-body floor before serializable upward rounding.
  // Replacing the pixel value afterwards would allow computed CSS to round a
  // 10pt request down from 13.333333...px to 13.3333px (9.999975pt).
  const bodySize = (key: "nodePt" | "groupPt") =>
    physicalPx(
      minBodyPt !== undefined &&
        !theme.requiredProperties.includes(`sizes.${key}`)
        ? Math.max(sizes[key], minBodyPt)
        : sizes[key],
    );
  const engine: EngineTheme = {
    nodeFont: fonts.node,
    edgeFont: fonts.edge,
    headingFont: fonts.group,
    nodeSizePx: bodySize("nodePt"),
    edgeSizePx: physicalPx(sizes.edgePt),
    headingSizePx: bodySize("groupPt"),
    strokeWidthPx: physicalPx(sizes.rulePt),
    paper: colors.paper,
    ink: colors.ink,
    stroke: colors.rule,
    nodeFill: colors.nodeFill ?? colors.paper,
    edgeFinish: theme.edgeFinish,
    headerFill: colors.band,
    accent: colors.accent,
  };
  const layout: PaperLayoutOptions = {
    paperWidth: px(paper.widthPt),
    paperHeight: px(paper.heightPt),
    node: { family: fonts.node, size: engine.nodeSizePx },
    edge: { family: fonts.edge, size: engine.edgeSizePx },
    heading: { family: fonts.group, size: engine.headingSizePx },
    strokeWidth: engine.strokeWidthPx,
    paddingX: px(sizes.paddingPt),
    paddingY: px(sizes.paddingPt) * 0.7,
    edgePadding: px(sizes.edgePaddingPt),
    ink: colors.ink,
    stroke: colors.rule,
    paper: colors.paper,
    headerFill: colors.band,
    accent: colors.accent,
    headerStyle: theme.groupHeader,
    edgeFinish: theme.edgeFinish,
    nodeFill: engine.nodeFill,
  };
  return { engine, layout };
}
const engines = new Set(["print", "mermaid", "beautiful"]);

/** The same physical body-size contract applies to both public renderers. */
export function validFontSizeMinimum(value: unknown): value is number {
  return (
    typeof value === "number" &&
    Number.isFinite(value) &&
    value >= 7 &&
    value <= 12
  );
}

export function invalidInput(
  options: DiagramRequest,
  engine: Engine,
  mode: Mode,
): string | undefined {
  if (typeof options.source !== "string" || !options.source.trim())
    return "source";
  if (!engines.has(engine)) return "engine";
  if (options.signal !== undefined && !isAbortSignal(options.signal))
    return "signal";
  if (
    options.additionalFonts !== undefined &&
    !denseArrayEvery(
      options.additionalFonts,
      (item) => typeof item === "string" && validFontName(item),
    )
  )
    return "additionalFonts";
  if (
    options.checkGlyphs !== undefined &&
    typeof options.checkGlyphs !== "function"
  )
    return "checkGlyphs";
  for (const key of ["paperFold", "defaultPaperFold"] as const)
    if (
      options[key] !== undefined &&
      !["off", "auto", "linear", "branches"].includes(options[key])
    )
      return key;
  if (
    options.paperFoldWhen !== undefined &&
    !["overflow", "elongated"].includes(options.paperFoldWhen)
  )
    return "paperFoldWhen";
  if (
    options.paperFoldStyle !== undefined &&
    !["auto", "snake", "return"].includes(options.paperFoldStyle)
  )
    return "paperFoldStyle";
  if (
    options.paperFoldLanes !== undefined &&
    (!Number.isSafeInteger(options.paperFoldLanes) ||
      options.paperFoldLanes < 2)
  )
    return "paperFoldLanes";
  if (
    options.nativeOrientation !== undefined &&
    !["auto", "preserve"].includes(options.nativeOrientation)
  )
    return "nativeOrientation";
  if (
    options.erRankPolicy !== undefined &&
    ![
      "separate",
      "staggered",
      "staggered-continuation",
      "staggered-lower-continuation",
    ].includes(options.erRankPolicy)
  )
    return "erRankPolicy";
  if (
    options.paperFit !== undefined &&
    !["auto", "fixed"].includes(options.paperFit)
  )
    return "paperFit";
  if (
    options.minFontSizePt !== undefined &&
    !validFontSizeMinimum(options.minFontSizePt)
  )
    return "minFontSizePt";
  if (mode !== "view" && mode !== "proof") return "mode";
  if (
    options.fallbacks !== undefined &&
    !denseArrayEvery(
      options.fallbacks,
      (item) => typeof item === "string" && engines.has(item),
    )
  )
    return "fallbacks";
  for (const key of [
    "useManuscriptOptions",
    "fillPaperHeight",
    "allowFontFallback",
    "allowOverflow",
    "allowVerticalPagination",
  ] as const)
    if (options[key] !== undefined && typeof options[key] !== "boolean")
      return key;
  if (
    options.allowThemeDifferences !== undefined &&
    !denseArrayEvery(
      options.allowThemeDifferences,
      (item) => typeof item === "string",
    )
  )
    return "allowThemeDifferences";
}
