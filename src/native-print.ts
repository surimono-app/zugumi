import { applyC4PrintPalette } from "./c4-print-palette";
import { abortable } from "./cancel";
import type { DiagramRequest, DiagramResult } from "./contract";
import type { Engine } from "./engines/types";
import { resolveDiagramFonts } from "./fonts";
import { parseBlockGrid } from "./native-block-grid";
import { canPreserveReflowedClassSpaces } from "./native-class-field-space";
import { hasExplicitClassPadding } from "./native-class-padding";
import { canTryWholeClassWords } from "./native-class-whole-words";
import { applyStockGitAppearance } from "./native-git-appearance";
import type { NativeLabelReadabilityAudit } from "./native-label-readability";
import type {
  NativeDirection,
  NativeOrientation,
  NativeOrientationStatus,
} from "./native-orientation";
import { applyStockRadarAppearance } from "./native-radar-appearance";
import { stockRequirementFields } from "./native-requirement-fields";
import { applyStockSankeyPaintOrder } from "./native-sankey-paint-order";
import {
  readStockSectionlessTimeline,
  trimPlacedTimelineTitle,
} from "./native-sectionless-timeline-title";
import { canUseStockPrintPaper, stockTheme } from "./native-stock-a5-paint";
import { nativeThemeDifferences } from "./native-theme";
import type { NativeCandidateTrial } from "./native-trials";
import { checkOutput, prepareOutput } from "./output";
import { below, cssPxToPt, type PaperInput } from "./paper";
import { settings } from "./request";
import {
  drawStandardDiagram,
  type StandardDiagramType,
} from "./standard-diagram";
import type { Diagnostic, Mode, ResolvedTheme } from "./theme";
import { planSvgFonts } from "./theme/glyphs";

type SuccessfulNative = Extract<
  Awaited<ReturnType<typeof drawStandardDiagram>>,
  { ok: true }
>;

export interface NativeLayout {
  diagramType: StandardDiagramType;
  profile: "standard" | "compact";
  considered: number;
  /** Bounded alternatives actually attempted, including a failed optional draw. */
  trials: NativeCandidateTrial[];
  /** Smallest text after placement, in physical pt. */
  smallestTextPt?: number;
  overlappingLabels: number | null;
  outsideLabels: number;
  overfullLabels: number;
  /** Measured continuation rows in ER attribute descriptions. */
  extraCommentLines?: number;
  /** Source-aware label audit. Incomplete results must not be treated as zero. */
  readability?: NativeLabelReadabilityAudit;
  c4Geometry?: import("./c4-geometry").C4GeometryAudit;
  /** Public native layout selected by the bounded state comparison. */
  stateLayout?: "dagre";
  stateGeometry?: Omit<
    import("./native-state-geometry").StateGeometryAudit,
    "signature"
  >;
  /** Scale applied inside the standalone SVG to fit the measured content area. */
  layoutScale: number;
  orientationPolicy?: NativeOrientation;
  orientationStatus?: NativeOrientationStatus;
  sourceDirection?: NativeDirection;
  selectedDirection?: NativeDirection;
  /** Present only for an explicitly requested staggered ER policy. */
  erRankPolicy?:
    | "staggered"
    | "staggered-continuation"
    | "staggered-lower-continuation";
  erStaggeredApplied?: boolean;
}

function fitDrawing(
  native: Pick<SuccessfulNative, "svg" | "viewBox">,
  paper: PaperInput,
  theme: ResolvedTheme,
  minBodyPt: number,
  preserveHeight: boolean,
) {
  const output = prepareOutput(native.svg, native.viewBox, paper, true);
  const { widthPt, heightPt } = output.after;
  const target = Math.min(
    1,
    paper.widthPt / widthPt,
    preserveHeight ? 1 : paper.heightPt / heightPt,
  );
  if (target >= 1) return 1;
  // A host that paginates a tall drawing still needs its full vertical extent.
  // Fit its width only. Keep every measured line and text run above its floor.
  let floor = 0;
  for (const mark of output.samples) {
    const min =
      mark.kind === "rule" ? theme.minimums.rulePt : theme.minimums.edgePt;
    floor = Math.max(floor, min / (mark.pt * paper.plannedScale));
  }
  for (const mark of output.appearance.text) {
    const min = mark.role === "edge" ? theme.minimums.edgePt : minBodyPt;
    floor = Math.max(floor, min / (mark.sizePt * paper.plannedScale));
  }
  // Physical sizes promised as mandatory must survive the geometry adjustment.
  if (
    theme.requiredProperties.some((key) =>
      /^sizes\.(?:nodePt|groupPt|edgePt|rulePt)$/.test(key),
    )
  )
    return 1;
  return Math.min(1, Math.max(target, floor));
}

/** How far the drawing leaves the paper at the scale that it may be given. */
function fittedOverflowPt(...drawing: Parameters<typeof fitDrawing>) {
  const [native, paper, , , preserveHeight] = drawing;
  const scale = fitDrawing(...drawing) * paper.plannedScale;
  const [, , width, height] = native.viewBox.map(cssPxToPt);
  const beyond = (size: number, limit: number) =>
    below(limit, size) ? size - limit : 0;
  return Math.max(
    beyond(width * scale, paper.widthPt),
    preserveHeight ? 0 : beyond(height * scale, paper.heightPt),
  );
}

/** Typeset the scale inside the SVG. The established host contract defines the
 * intrinsic box and samples on this final SVG, before its own plannedScale. */
function resizeNative(native: SuccessfulNative, scale: number) {
  if (scale === 1) return { svg: native.svg, viewBox: native.viewBox };
  const doc = new DOMParser().parseFromString(native.svg, "image/svg+xml");
  const svg = doc.documentElement;
  const group = doc.createElementNS("http://www.w3.org/2000/svg", "g");
  group.setAttribute("transform", `scale(${scale})`);
  for (const child of [...svg.children])
    if (!["defs", "title", "desc"].includes(child.localName))
      group.append(child);
  svg.append(group);
  for (const mark of svg.querySelectorAll("[data-zg-native-scale]"))
    mark.setAttribute(
      "data-zg-native-scale",
      String(Number(mark.getAttribute("data-zg-native-scale")) * scale),
    );
  const viewBox: [number, number, number, number] = [
    native.viewBox[0] * scale,
    native.viewBox[1] * scale,
    native.viewBox[2] * scale,
    native.viewBox[3] * scale,
  ];
  svg.setAttribute("viewBox", viewBox.join(" "));
  return { svg: new XMLSerializer().serializeToString(svg), viewBox };
}

/** An original-path midpoint may rescue overflow, not replace an existing printable layout. */
export async function retainEstablishedErMidpointLayout<
  T extends {
    ok: boolean;
    fits?: boolean;
    diagnostics: readonly { code: string }[];
  },
>(
  candidate: T,
  appliedMidpoint: boolean,
  preceding: () => Promise<T>,
): Promise<T> {
  if (!appliedMidpoint || !candidate.ok || candidate.fits !== true)
    return candidate;
  const legacy = await preceding();
  if (legacy.diagnostics.some(({ code }) => code === "aborted")) return legacy;
  return legacy.ok &&
    legacy.fits === true &&
    !legacy.diagnostics.some(
      ({ code }) =>
        code === "paper.below-minimum" ||
        code === "native-label-geometry" ||
        code === "native-label-overflow" ||
        code === "native-label-readability",
    )
    ? legacy
    : candidate;
}

async function renderNativePrint(
  options: DiagramRequest,
  originalSource: string,
  engine: Exclude<Engine, "beautiful">,
  mode: Mode,
  theme: ResolvedTheme,
  paper: PaperInput,
  allowErSourceMidpoint = true,
): Promise<DiagramResult> {
  const diagnostics: Diagnostic[] = [];
  function fail(issues: Diagnostic[]): DiagramResult {
    return {
      ok: false,
      source: originalSource,
      diagnostics: [...diagnostics, ...issues].map((d) => ({ ...d, engine })),
    };
  }
  // Source-authored faces need script-specific glyph measurement and relayout.
  // Do not silently replace an authored face while applying a print theme.
  if (
    /(?:^|;)\s*(?:classDef|style)\s+[^\n]*\bfont-family\s*:/imu.test(
      options.source,
    )
  )
    return fail([
      {
        code: "source-unsupported",
        path: "source.font-family",
        message:
          "この図種の原稿内書体は校正できません。図全体のテーマで書体を指定してください。",
      },
    ]);
  const resolved = await abortable(
    () => resolveDiagramFonts(options, theme, mode, []),
    options.signal,
  );
  if (!resolved.ok) return fail(resolved.diagnostics);
  let fonts = resolved.value.fonts;
  diagnostics.push(...resolved.value.diagnostics);
  const auto = engine === "print" && options.paperFit !== "fixed";
  const requirementFields = stockRequirementFields(
    options,
    originalSource,
    paper,
    theme,
    auto && mode === "proof",
    engine,
  );
  const classFieldSpaces = canPreserveReflowedClassSpaces(
    options,
    originalSource,
    paper,
    theme,
    auto,
  );
  const stockBlockGrid =
    originalSource === options.source &&
    options.nativeOrientation === undefined &&
    options.erRankPolicy === undefined &&
    options.paperFold === undefined &&
    options.paperFoldWhen === undefined &&
    options.paperFoldStyle === undefined &&
    options.paperFoldLanes === undefined &&
    !options.fillPaperHeight &&
    !options.allowVerticalPagination &&
    canUseStockPrintPaper(
      {
        source: originalSource,
        type: "block-beta",
        engine,
        paper,
        theme,
        automatic: auto,
        explicitAppearance:
          options.appearance !== undefined ||
          options.minFontSizePt !== undefined,
      },
      /^block-beta$/u,
      ["A4", "A5"],
    )
      ? parseBlockGrid(originalSource)
      : null;
  const allowErStartBend =
    auto &&
    originalSource === options.source &&
    options.nativeOrientation === undefined &&
    options.erRankPolicy === undefined &&
    options.minFontSizePt === undefined &&
    options.appearance === undefined &&
    options.fillPaperHeight === undefined &&
    options.allowVerticalPagination === undefined &&
    options.paperFold === undefined &&
    options.paperFoldWhen === undefined &&
    options.paperFoldStyle === undefined &&
    options.paperFoldLanes === undefined &&
    stockTheme(theme);
  const portableGanttMilestones =
    options.nativeOrientation === undefined &&
    options.erRankPolicy === undefined &&
    options.allowVerticalPagination === undefined &&
    options.fillPaperHeight === undefined &&
    options.paperFold === undefined &&
    options.paperFoldWhen === undefined &&
    options.paperFoldStyle === undefined &&
    options.paperFoldLanes === undefined &&
    originalSource === options.source &&
    !/^\s*(?:topAxis|inclusiveEndDates|tickInterval|todayMarker|weekend|weekday|includes|excludes)\b/imu.test(
      originalSource,
    ) &&
    canUseStockPrintPaper(
      {
        source: originalSource,
        type: "gantt",
        engine,
        paper,
        theme,
        automatic: auto,
        explicitAppearance:
          options.appearance !== undefined ||
          options.minFontSizePt !== undefined,
      },
      /^gantt$/u,
      ["A4", "A5"],
    );
  const stockJourney =
    !options.allowVerticalPagination &&
    canUseStockPrintPaper(
      {
        source: originalSource,
        type: "journey",
        engine,
        paper,
        theme,
        automatic: auto,
        explicitAppearance:
          options.appearance !== undefined ||
          options.minFontSizePt !== undefined,
      },
      /^journey$/u,
      ["A4", "A5"],
    );
  const sectionlessHead =
    !options.allowVerticalPagination &&
    canUseStockPrintPaper(
      {
        source: originalSource,
        type: "timeline",
        engine,
        paper,
        theme,
        automatic: auto,
        explicitAppearance:
          options.appearance !== undefined ||
          options.minFontSizePt !== undefined,
      },
      /^timeline$/u,
      ["A4", "A5"],
    )
      ? readStockSectionlessTimeline(originalSource)
      : undefined;
  for (const retry of [false, true]) {
    let selectedStockShaft = false;
    let selectedErMidpoint = false;
    const config = settings(
      theme,
      fonts,
      paper,
      auto ? options.minFontSizePt : undefined,
    );
    const native = await drawStandardDiagram(
      {
        source: options.source,
        mermaid: options.mermaid,
        fontFamily: fonts.node,
        paper,
        paperFit: auto ? "auto" : "fixed",
        minFontSizePt: options.minFontSizePt,
        nativeOrientation: options.nativeOrientation,
        erRankPolicy: options.erRankPolicy,
        signal: options.signal,
      },
      config.engine,
      options.appearance?.paddingPt !== undefined ||
        theme.requiredProperties.includes("sizes.paddingPt")
        ? config.layout.paddingX
        : undefined,
      auto &&
        options.appearance === undefined &&
        options.minFontSizePt === undefined &&
        theme.requiredProperties.length === 0,
      auto && options.erRankPolicy === "staggered-continuation"
        ? {
            allow: allowErSourceMidpoint,
            onSelected: () => {
              selectedErMidpoint = true;
            },
          }
        : undefined,
      sectionlessHead
        ? () => {
            selectedStockShaft = true;
          }
        : undefined,
      stockJourney,
      auto &&
        !options.allowVerticalPagination &&
        options.appearance === undefined &&
        options.minFontSizePt === 10 &&
        originalSource === options.source &&
        canTryWholeClassWords(originalSource, paper, theme),
      classFieldSpaces,
      stockBlockGrid,
      portableGanttMilestones,
      allowErStartBend,
      requirementFields,
      (drawing) =>
        fittedOverflowPt(
          drawing,
          paper,
          theme,
          options.minFontSizePt ?? 8,
          options.allowVerticalPagination === true,
        ),
    );
    if (!native.ok) return fail(native.diagnostics);
    const coverage = await abortable(
      () =>
        planSvgFonts({
          svg: native.svg,
          theme,
          fonts,
          sourceStyles: [],
          availableFonts: resolved.value.inventory,
          mode,
          allowFallback: !retry && options.allowFontFallback === true,
          checkGlyphs: options.checkGlyphs,
        }),
      options.signal,
    );
    if (!coverage.ok) return fail(coverage.diagnostics);
    diagnostics.push(...coverage.value.diagnostics);
    if (coverage.value.changed) {
      fonts = coverage.value.fonts;
      continue;
    }
    // An explicit class-padding candidate already budgets both axes against
    // the requested paper. Shrinking it afterwards would silently weaken the
    // host's padding request; retain its geometry and report any overflow.
    const explicitClassPadding =
      native.diagramType === "classDiagram" &&
      hasExplicitClassPadding(native.svg);
    const scale =
      auto && !explicitClassPadding
        ? fitDrawing(
            native,
            paper,
            theme,
            options.minFontSizePt ?? 8,
            options.allowVerticalPagination === true,
          )
        : 1;
    const resized = resizeNative(native, scale);
    const paint = {
      type: native.diagramType,
      source: originalSource,
      theme,
      engine,
      mode,
      automatic: auto,
      explicitAppearance:
        options.appearance !== undefined || options.minFontSizePt !== undefined,
    };
    const stock = { ...paint, paper };
    const svg = applyStockGitAppearance(
      applyStockRadarAppearance(applyC4PrintPalette(resized.svg, paint), stock),
      stock,
    );
    const checked = checkOutput(
      { ok: true, engine, ...resized, svg, diagnostics: [] },
      paper,
      theme,
      options,
      mode,
      true,
    );
    if (!checked.ok) return fail(checked.diagnostics);
    const { placement, appearance } = checked.value;
    const differences = nativeThemeDifferences({
      type: native.diagramType,
      theme,
      appearance,
      scale: placement.totalScale,
      svg: checked.value.svg,
    });
    if (
      differences.some(
        (issue) =>
          mode === "proof" ||
          !options.allowThemeDifferences?.includes(issue.path),
      )
    )
      return fail(differences);
    diagnostics.push(...differences);
    const summary = native.paperLayout;
    if (!summary) throw new Error("図の配置寸法を取得できません。");
    const nativeLayout: NativeLayout = {
      diagramType: native.diagramType,
      profile: summary.profile,
      considered: summary.considered,
      trials: summary.trials,
      smallestTextPt:
        native.smallestTextPt === undefined
          ? undefined
          : native.smallestTextPt * scale * paper.plannedScale,
      overlappingLabels: summary.overlappingLabels,
      outsideLabels: summary.outsideLabels,
      overfullLabels: summary.overfullLabels,
      ...(summary.extraCommentLines !== undefined && {
        extraCommentLines: summary.extraCommentLines,
      }),
      ...(summary.readability && { readability: summary.readability }),
      ...(summary.c4Geometry && { c4Geometry: summary.c4Geometry }),
      ...(summary.stateLayout && { stateLayout: summary.stateLayout }),
      ...(summary.stateGeometry && { stateGeometry: summary.stateGeometry }),
      layoutScale: scale,
      ...(summary.erRankPolicy && {
        erRankPolicy: summary.erRankPolicy,
        erStaggeredApplied: summary.erStaggeredApplied,
      }),
      ...(summary.orientationPolicy && {
        orientationPolicy: summary.orientationPolicy,
        orientationStatus: summary.orientationStatus,
        sourceDirection: summary.sourceDirection,
        selectedDirection: summary.selectedDirection,
      }),
    };
    if (
      options.paperFoldLanes ||
      options.paperFold === "linear" ||
      options.paperFold === "branches"
    )
      diagnostics.push({
        code: "native-fold-unsupported",
        path: "paperFold",
        message:
          "この図種はMermaidの読み順で配置します。段数指定による折り返しは工程図で使用できます。",
      });
    if (options.fillPaperHeight)
      diagnostics.push({
        code: "native-height-unsupported",
        path: "fillPaperHeight",
        message:
          "この図種では各要素の間隔をMermaidが決めます。高さは紙面の上限として使用します。",
      });
    const captionContacts = summary.c4Geometry?.captionNodeContacts ?? 0;
    if (
      summary.outsideLabels ||
      (summary.overlappingLabels ?? 0) > 0 ||
      captionContacts
    )
      diagnostics.push({
        code: "native-label-geometry",
        path: "nativeLayout",
        message: `文字の外接枠に重なりが ${summary.overlappingLabels ?? "未計測の"} 件、図外の文字が ${summary.outsideLabels} 件あります。${captionContacts ? `接続名と図形の接触が ${captionContacts} 件あります。` : ""}図を拡大してご確認ください。`,
      });
    if (summary.overfullLabels) {
      const overflow = {
        code: "native-label-overflow",
        path: "nativeLayout.overfullLabels",
        actual: summary.overfullLabels,
        message: `図形の範囲内に全文を表示できないラベルが ${summary.overfullLabels} 件あります。用紙を広げるか、原稿を分けてください。`,
      };
      if (
        mode === "proof" &&
        [
          "xychart-beta",
          "sankey-beta",
          "packet-beta",
          "kanban",
          "radar-beta",
          "treemap-beta",
        ].includes(native.diagramType)
      )
        return fail([overflow]);
      diagnostics.push(overflow);
    }
    if (
      summary.readability?.complete &&
      (summary.readability.wordSplits || summary.readability.stackedLabels)
    )
      diagnostics.push({
        code: "native-label-readability",
        path: "nativeLayout.readability",
        message: `自動改行による単語の分断が ${summary.readability.wordSplits} 箇所、1文字ずつ3行以上続くラベルが ${summary.readability.stackedLabels} 件あります。図を拡大して確認し、必要に応じて用紙を広げるか原稿で改行位置を指定してください。`,
      });
    const bodyPt = Math.min(
      ...appearance.text
        .filter((item) => item.role !== "edge")
        .map((item) => item.sizePt * placement.totalScale),
    );
    if (bodyPt + 1e-5 < (options.minFontSizePt ?? 8)) {
      const issue = {
        code: "paper.below-minimum",
        path: "svg.body",
        expected: options.minFontSizePt ?? 8,
        actual: bodyPt,
        message: `本文の最小文字は ${bodyPt.toFixed(2)} pt です。指定下限は ${options.minFontSizePt ?? 8} pt です。`,
      };
      if (mode === "proof") return fail([issue]);
      diagnostics.push(issue);
    }
    const outputSvg =
      sectionlessHead && selectedStockShaft && checked.value.fits
        ? trimPlacedTimelineTitle(checked.value.svg, sectionlessHead)
        : checked.value.svg;
    const result: DiagramResult = {
      ok: true,
      source: originalSource,
      engine,
      requestedEngine: engine,
      // Preserve canonical measured geometry and report identifiers.
      svg: applyStockSankeyPaintOrder(outputSvg, { ...paint, paper }),
      diagnostics: [...diagnostics, ...checked.value.diagnostics].map((d) => ({
        ...d,
        engine,
      })),
      theme: { id: theme.id, version: theme.version },
      fonts,
      viewBox: resized.viewBox,
      paper,
      placement,
      minimums: theme.minimums,
      fits: checked.value.fits,
      appearance,
      sourceStyles: [],
      nativeLayout,
    };
    if (allowErSourceMidpoint && selectedErMidpoint)
      return retainEstablishedErMidpointLayout(result, selectedErMidpoint, () =>
        renderNativePrint(
          options,
          originalSource,
          engine,
          mode,
          theme,
          paper,
          false,
        ),
      );
    return result;
  }
  return fail([
    {
      code: "font.coverage-unavailable",
      path: "fonts",
      message: "出力用の書体を解決できません。",
    },
  ]);
}

/** All host adapters honour the same ordered fallback contract. A missing native
 * renderer is an engine failure; invalid manuscripts never trigger substitution. */
export async function renderNativeWithFallbacks(
  options: DiagramRequest,
  source: string,
  engine: Engine,
  mode: Mode,
  theme: ResolvedTheme,
  paper: PaperInput,
): Promise<DiagramResult> {
  const diagnostics: Diagnostic[] = [];
  for (const candidate of new Set([
    engine,
    ...(mode === "view" ? (options.fallbacks ?? []) : []),
  ])) {
    if (candidate === "beautiful") {
      diagnostics.push({
        code: "engine-diagram-unsupported",
        path: "engine",
        engine: candidate,
        message:
          "Beautiful方式で扱えるのは工程図です。この図種は印刷向けまたはMermaid標準で描画できます。",
      });
      continue;
    }
    const result = await renderNativePrint(
      options,
      source,
      candidate,
      mode,
      theme,
      paper,
    );
    diagnostics.push(...result.diagnostics);
    if (result.ok) {
      if (candidate !== engine)
        diagnostics.push({
          code: "engine-substituted",
          path: "engine",
          expected: engine,
          actual: candidate,
          engine: candidate,
          message: `${engine} の代替として図全体を ${candidate} で描画しました。`,
        });
      return { ...result, requestedEngine: engine, diagnostics };
    }
    if (
      result.diagnostics.some((d) =>
        [
          "aborted",
          "syntax-error",
          "source-unsupported",
          "source-edge-limit",
          "source-length",
          "unsupported-directive",
        ].includes(d.code),
      )
    )
      break;
  }
  return { ok: false, source, diagnostics };
}
