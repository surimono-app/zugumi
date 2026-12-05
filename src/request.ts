import type { DiagramRequest } from "./contract";
import type { Engine, EngineTheme } from "./engines/types";
import type { PaperLayoutOptions } from "./layout/types";
import { type PaperInput, ptToCssPx } from "./paper";
import type { FontMap, Mode, ResolvedTheme } from "./theme";
import { validFontName } from "./theme/validation";

/** Capture validated values before font loading yields to the host. Keep the
 * provider, coverage callback and original signal live; they are services, not
 * request data. Theme and paper are already independent validated objects. */
export function snapshotRequest(
  options: DiagramRequest,
  paper: PaperInput,
  theme: ResolvedTheme,
): DiagramRequest {
  return {
    source: options.source,
    useManuscriptOptions: options.useManuscriptOptions,
    engine: options.engine,
    mermaid: options.mermaid,
    theme,
    appearance:
      options.appearance === undefined ? undefined : { ...options.appearance },
    paper,
    fillPaperHeight: options.fillPaperHeight,
    paperFit: options.paperFit,
    nativeOrientation: options.nativeOrientation,
    minFontSizePt: options.minFontSizePt,
    paperFold: options.paperFold,
    paperFoldWhen: options.paperFoldWhen,
    paperFoldStyle: options.paperFoldStyle,
    paperFoldLanes: options.paperFoldLanes,
    mode: options.mode,
    signal: options.signal,
    fallbacks: options.fallbacks?.slice(),
    // Invalid inventories retain their existing font.inventory diagnostic.
    availableFonts: Array.isArray(options.availableFonts)
      ? options.availableFonts.slice()
      : options.availableFonts,
    additionalFonts: options.additionalFonts?.slice(),
    checkGlyphs: options.checkGlyphs,
    allowFontFallback: options.allowFontFallback,
    allowThemeDifferences: options.allowThemeDifferences?.slice(),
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
export function invalidInput(
  options: DiagramRequest,
  engine: Engine,
  mode: Mode,
): string | undefined {
  if (typeof options.source !== "string" || !options.source.trim())
    return "source";
  if (!engines.has(engine)) return "engine";
  if (
    options.signal !== undefined &&
    (!options.signal ||
      typeof options.signal !== "object" ||
      typeof options.signal.aborted !== "boolean" ||
      typeof options.signal.addEventListener !== "function" ||
      typeof options.signal.removeEventListener !== "function")
  )
    return "signal";
  if (
    options.additionalFonts !== undefined &&
    (!Array.isArray(options.additionalFonts) ||
      !options.additionalFonts.every(
        (item) => typeof item === "string" && validFontName(item),
      ))
  )
    return "additionalFonts";
  if (
    options.checkGlyphs !== undefined &&
    typeof options.checkGlyphs !== "function"
  )
    return "checkGlyphs";
  if (
    options.paperFold !== undefined &&
    !["off", "auto", "linear", "branches"].includes(options.paperFold)
  )
    return "paperFold";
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
    options.paperFit !== undefined &&
    !["auto", "fixed"].includes(options.paperFit)
  )
    return "paperFit";
  if (
    options.minFontSizePt !== undefined &&
    (!Number.isFinite(options.minFontSizePt) ||
      options.minFontSizePt < 7 ||
      options.minFontSizePt > 12)
  )
    return "minFontSizePt";
  if (mode !== "view" && mode !== "proof") return "mode";
  if (
    options.fallbacks !== undefined &&
    (!Array.isArray(options.fallbacks) ||
      !options.fallbacks.every((e) => engines.has(e)))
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
    (!Array.isArray(options.allowThemeDifferences) ||
      !options.allowThemeDifferences.every((v) => typeof v === "string"))
  )
    return "allowThemeDifferences";
}
