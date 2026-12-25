import { abortable } from "./cancel";
import { renderCandidate } from "./candidate";
import type { DiagramRequest, DiagramResult } from "./contract";
import { extractSourceStyles } from "./engines/source";
import { EngineError } from "./engines/types";
import { resolveDiagramFonts } from "./fonts";
import {
  applyDefaultFold,
  applyManuscriptOptions,
  parseManuscriptOptions,
} from "./manuscript-options";
import { supportsNativeOrientation } from "./native-orientation";
import { renderNativeWithFallbacks } from "./native-print";
import { checkOutput } from "./output";
import { type PaperInput, paperPreset, resolvePaper } from "./paper";
import { invalidInput, snapshotRequest } from "./request";
import { standardDiagramType } from "./standard-diagram";
import { type Diagnostic, resolveStyles } from "./theme";
import { resolveRenderTheme } from "./theme/validation";

export type {
  AppliedAppearance,
  DiagramRequest,
  DiagramResult,
} from "./contract";
export type { Engine, MermaidInstance } from "./engines/types";
export { registerDiagramFont } from "./font-registration";
export { localFontNames } from "./fonts";
export { inspectLayoutRoutes } from "./layout/fold-policy";
export type { PaperFold, PaperFoldStyle, PaperFoldWhen } from "./layout/types";
export type {
  ManuscriptInput,
  ManuscriptOptions,
  ManuscriptRule,
} from "./manuscript-options";
export { readManuscriptOptions } from "./manuscript-options";
export type {
  ErWidthBudget,
  ErWidthBudgetCorridor,
  ErWidthBudgetTable,
} from "./native-er-width-budget";
export type {
  NativeLabelReadabilityAudit,
  NativeLabelReadabilityDetail,
  NativeLabelReadabilityRole,
} from "./native-label-readability";
export type {
  NativeDirection,
  NativeOrientation,
  NativeOrientationStatus,
} from "./native-orientation";
export type { NativeLayout } from "./native-print";
export type {
  NativeCandidateTrial,
  NativeTrialStrategy,
} from "./native-trials";
export type { PaperInput, Placement } from "./paper";
export {
  inspectPlacement,
  mmToPt,
  paperPreset,
  ptToMm,
  resolvePaper,
} from "./paper";
export type {
  StandardDiagramRequest,
  StandardDiagramResult,
  StandardDiagramType,
} from "./standard-diagram";
export {
  renderStandardDiagram,
  standardDiagramConfig,
  standardDiagramType,
} from "./standard-diagram";
export type {
  AppearanceOptions,
  Diagnostic,
  EdgeFinish,
  ResolvedTheme,
} from "./theme";
export { builtinThemes, resolveTheme } from "./theme";
export { browserGlyphCoverage } from "./theme/glyph-probe";
export type { GlyphCoverage } from "./theme/glyphs";
export { standardDiagramType as printDiagramType };
export const version = "1.0.0";

export function surimonoPaper(
  bodyWidthPx: number,
  bodyHeightPx: number,
  plannedScale = 1,
): PaperInput {
  const result = resolvePaper({
    widthPt: bodyWidthPx / 1.25,
    heightPt: bodyHeightPx / 1.25,
    plannedScale,
  });
  if (!result.ok)
    throw new RangeError(result.diagnostics.map((d) => d.path).join(", "));
  return result.value;
}
/** Renders one complete diagram. All substitutions and paper measurements
 * belong to this call, including when multiple host requests overlap. */
export async function renderDiagram(
  options: DiagramRequest,
): Promise<DiagramResult> {
  let source = "";
  const failure = (diagnostics: Diagnostic[]): DiagramResult => ({
    ok: false,
    source,
    diagnostics,
  });
  try {
    let inputSource: unknown;
    try {
      inputSource = options?.source;
    } catch {
      throw new EngineError(
        "request.invalid",
        "source",
        "描画する原稿を読み取れませんでした。",
      );
    }
    source = typeof inputSource === "string" ? inputSource : "";
    if (options) options = snapshotRequest(options, source);
    const engine = options?.engine ?? "print",
      mode = options?.mode ?? "proof";
    const invalid = options ? invalidInput(options, engine, mode) : "request";
    if (invalid)
      return failure([
        {
          code: "request.invalid",
          path: invalid,
          message: "呼び出し条件を確認してください。",
        },
      ]);
    if (options.signal?.aborted)
      return failure([
        { code: "aborted", path: "signal", message: "描画を中断しました。" },
      ]);
    const resolved = resolvePaper(
      options.paper === undefined ? paperPreset("A4") : options.paper,
    );
    if (!resolved.ok) return failure(resolved.diagnostics);
    const paper = resolved.value;
    const manuscript = parseManuscriptOptions(
      source,
      options.useManuscriptOptions !== false,
      paper,
    );
    if (!manuscript.ok) return failure(manuscript.diagnostics);
    options = applyManuscriptOptions(options, manuscript.value);
    const choice = resolveRenderTheme(options.theme, options.appearance);
    if (!choice.ok) return failure(choice.diagnostics);
    const theme = choice.value;
    options = {
      ...options,
      paper,
      theme,
      appearance:
        options.appearance === undefined
          ? undefined
          : { ...options.appearance },
    };
    const type = standardDiagramType(options.source);
    if (
      options.erRankPolicy === "staggered" ||
      options.erRankPolicy === "staggered-continuation" ||
      options.erRankPolicy === "staggered-lower-continuation"
    ) {
      if (type !== "erDiagram" || engine !== "print")
        return failure([
          {
            code: "er-rank-policy-unsupported",
            path: "erRankPolicy",
            message: "段差を付ける表配置は印刷エンジンのER図で使用できます。",
          },
        ]);
      if (options.nativeOrientation === "auto")
        return failure([
          {
            code: "request.invalid",
            path: "erRankPolicy",
            message: "段差を付ける表配置では原稿のLR方向を維持してください。",
          },
        ]);
    }
    if (
      options.nativeOrientation === "auto" &&
      !supportsNativeOrientation(type)
    )
      return failure([
        {
          code: "native-orientation-unsupported",
          path: "nativeOrientation",
          message:
            "向きの自動比較はクラス図・状態図・ER図で使用できます。この図種は元の配置を使用してください。",
        },
      ]);
    if (type && type !== "flowchart")
      return await renderNativeWithFallbacks(
        options,
        source,
        engine,
        mode,
        theme,
        paper,
      );
    options = applyDefaultFold(options);
    const author = resolveStyles(
      theme,
      mode,
      extractSourceStyles(options.source),
      paper.plannedScale,
    );
    if (!author.ok) return failure(author.diagnostics);
    const resolvedFonts = await abortable(
      () => resolveDiagramFonts(options, theme, mode, author.value.styles),
      options.signal,
    );
    if (!resolvedFonts.ok) return failure(resolvedFonts.diagnostics);
    const diagnostics = [
      ...author.value.diagnostics,
      ...resolvedFonts.value.diagnostics,
    ];
    const candidates = new Set([
      engine,
      ...(mode === "view" ? (options.fallbacks ?? []) : []),
    ]);
    for (const candidate of candidates) {
      const attempt = await renderCandidate({
        candidate,
        options,
        mode,
        theme,
        paper,
        sourceStyles: author.value.styles,
        input: resolvedFonts.value,
      });
      diagnostics.push(
        ...attempt.diagnostics.map((d) => ({ ...d, engine: candidate })),
      );
      if (!attempt.ok) {
        if (
          attempt.diagnostics.some((d) =>
            [
              "aborted",
              "syntax-error",
              "source-unsupported",
              "source-edge-limit",
            ].includes(d.code),
          )
        )
          break;
        continue;
      }
      const { drawn, fonts } = attempt;
      const checked = checkOutput(drawn, paper, theme, options, mode);
      if (!checked.ok) {
        diagnostics.push(
          ...checked.diagnostics.map((d) => ({ ...d, engine: candidate })),
        );
        continue;
      }
      diagnostics.push(...checked.value.diagnostics);
      if (candidate !== engine)
        diagnostics.push({
          code: "engine-substituted",
          path: "engine",
          expected: engine,
          actual: candidate,
          message: `${engine} の代替として図全体を ${candidate} で描画しました。`,
        });
      return {
        ok: true,
        source,
        svg: checked.value.svg,
        requestedEngine: engine,
        engine: candidate,
        theme: { id: theme.id, version: theme.version },
        fonts,
        viewBox: drawn.viewBox,
        paper,
        minimums: theme.minimums,
        diagnostics,
        layout: drawn.layout,
        placement: checked.value.placement,
        fits: checked.value.fits,
        appearance: checked.value.appearance,
        sourceStyles: author.value.styles,
      };
    }
    return failure(diagnostics);
  } catch (error) {
    if (error instanceof EngineError) return failure([error.diagnostic]);
    return failure([
      {
        code: "render.failed",
        path: "render",
        message: error instanceof Error ? error.message : String(error),
      },
    ]);
  }
}
