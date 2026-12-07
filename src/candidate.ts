import { abortable } from "./cancel";
import type { DiagramRequest } from "./contract";
import { renderEngine } from "./engines";
import { aborted, type Engine, type EngineResult } from "./engines/types";
import { unavailableFoldReason } from "./layout/fold-blocks";
import type { PaperInput } from "./paper";
import { settings } from "./request";
import type {
  Diagnostic,
  FontMap,
  Mode,
  ResolvedTheme,
  SourceStyle,
} from "./theme";
import { planSvgFonts } from "./theme/glyphs";

interface CandidateRequest {
  candidate: Engine;
  options: DiagramRequest;
  mode: Mode;
  theme: ResolvedTheme;
  paper: PaperInput;
  sourceStyles: SourceStyle[];
  input: {
    source: string;
    fonts: FontMap<string>;
    inventory: readonly string[];
  };
}
type Attempt =
  | {
      ok: true;
      drawn: Extract<EngineResult, { ok: true }>;
      fonts: FontMap<string>;
      diagnostics: Diagnostic[];
    }
  | { ok: false; diagnostics: Diagnostic[] };

/** Coverage is evaluated on resolved labels, including author styles. A
 * substitute changes line metrics, so render the whole graph a second time.
 * The final pass has no permission to choose yet another font. */
export async function renderCandidate({
  candidate,
  options,
  mode,
  theme,
  paper,
  sourceStyles,
  input,
}: CandidateRequest): Promise<Attempt> {
  let { source, fonts } = input;
  const diagnostics: Diagnostic[] = [];
  for (const retry of [false, true]) {
    const config = settings(theme, fonts, paper);
    if (candidate === "print" && options.fillPaperHeight)
      config.layout.fillPaperHeight = true;
    if (candidate === "print" && options.paperFold)
      config.layout.paperFold = options.paperFold;
    if (candidate === "print" && options.paperFoldWhen)
      config.layout.paperFoldWhen = options.paperFoldWhen;
    if (candidate === "print") {
      config.layout.fitPolicy = {
        mode: options.paperFit ?? "auto",
        ptPerPx: 0.75 * paper.plannedScale,
        minBodyPt: options.minFontSizePt ?? 8,
        minEdgePt: theme.minimums.edgePt,
        lockPadding:
          options.appearance?.paddingPt !== undefined ||
          theme.requiredProperties.includes("sizes.paddingPt"),
        lockedFontSizes: {
          node: theme.requiredProperties.includes("sizes.nodePt"),
          edge: theme.requiredProperties.includes("sizes.edgePt"),
          heading: theme.requiredProperties.includes("sizes.groupPt"),
        },
        paginateHeight: options.allowVerticalPagination === true,
      };
      config.layout.paperFoldStyle = options.paperFoldStyle;
      config.layout.paperFoldLanes = options.paperFoldLanes;
    }
    const drawn = await renderEngine({
      engine: candidate,
      mode,
      source,
      mermaid: options.mermaid,
      signal: options.signal,
      theme: config.engine,
      paperLayout: config.layout,
    });
    if (!drawn.ok)
      return { ok: false, diagnostics: [...diagnostics, ...drawn.diagnostics] };
    if (!retry) diagnostics.push(...drawn.diagnostics);
    if (
      drawn.diagnostics.some(
        (d) =>
          d.code === "theme-unapplied" &&
          (mode === "proof"
            ? theme.requiredProperties.includes(d.path)
            : !options.allowThemeDifferences?.includes(d.path)),
      )
    ) {
      return { ok: false, diagnostics };
    }
    const coverage = await abortable(
      () =>
        planSvgFonts({
          svg: drawn.svg,
          theme,
          fonts,
          sourceStyles,
          availableFonts: input.inventory,
          mode,
          allowFallback: !retry && options.allowFontFallback === true,
          checkGlyphs: options.checkGlyphs,
        }),
      options.signal,
    );
    if (options.signal?.aborted) throw aborted();
    if (!coverage.ok)
      return {
        ok: false,
        diagnostics: [...diagnostics, ...coverage.diagnostics],
      };
    if (!coverage.value.changed) {
      if (
        drawn.layout &&
        options.paperFold &&
        options.paperFold !== "off" &&
        options.paperFoldLanes &&
        !drawn.layout.fold
      ) {
        const reason = unavailableFoldReason(
          drawn.layout,
          options.paperFoldLanes,
          options.paperFold,
        );
        diagnostics.push({
          foldCause: reason.cause,
          ...(reason.maximumLanes === undefined
            ? {}
            : { maximumLanes: reason.maximumLanes }),
          code: "paper-fold-unavailable",
          path: "paperFoldLanes",
          expected: options.paperFoldLanes,
          actual: "unfolded",
          message: `指定した${options.paperFoldLanes}段への折り返しを見送りました。${reason.message}元の読み順で配置しました。`,
        });
      }
      return { ok: true, drawn, fonts, diagnostics };
    }
    diagnostics.push(...coverage.value.diagnostics);
    fonts = coverage.value.fonts;
    const overrides = coverage.value.overrides;
    sourceStyles = [...sourceStyles, ...overrides];
    source = [
      source,
      ...overrides.map((s) => `style ${s.target} font-family:${s.value}`),
    ].join("\n");
  }
  return { ok: false, diagnostics };
}
