import {
  type C4AuthoredCaptionPlan,
  type C4AuthoredSnapshot,
  c4AuthoredCandidateFits,
  c4AuthoredCaptionCandidates,
  captureC4AuthoredCaptions,
  compactC4AuthoredBoundary,
  sameC4AuthoredDrawing,
} from "./c4-authored-captions";
import {
  fitC4Viewport,
  positionC4BoundaryLabels,
  positionC4RelationLabels,
} from "./c4-boundaries";
import { auditC4Geometry, type C4GeometryAudit } from "./c4-geometry";
import {
  canClearC4Header,
  clearC4BoundaryHeadingShaft,
} from "./c4-header-clearance";
import {
  assertC4OccurrenceSvg,
  prepareC4OccurrenceRoutes,
} from "./c4-occurrence-routes";
import { c4OccurrencePlan, renderC4Occurrences } from "./c4-occurrences";
import { routeC4Relations } from "./c4-routes";
import { assertC4RelationsPreserved, c4CompactSource } from "./c4-source";
import { abortable, isAbortSignal } from "./cancel";
import { centerClassLabels } from "./engines/class-labels";
import { reflowClassChain } from "./engines/class-reflow";
import { reflowErBranch } from "./engines/er-branch-reflow";
import { padErTableCells, padErTableRows } from "./engines/er-cell-padding";
import { reflowErCycle } from "./engines/er-cycle-reflow";
import { reflowErFourTable } from "./engines/er-four-table-reflow";
import { reflowErChain } from "./engines/er-reflow";
import { reflowErStaggeredBranch } from "./engines/er-staggered-branch-reflow";
import { reflowErStaggeredContinuation } from "./engines/er-staggered-continuation-reflow";
import { clearErStartBend } from "./engines/er-start-bend";
import {
  canRequestActiveOutline,
  effectiveActiveOutline,
} from "./engines/gantt-active-outline";
import {
  fitGanttLabels,
  type GanttLabelPlan,
  planGanttLabels,
} from "./engines/gantt-labels";
import { fitGitLabels } from "./engines/git-labels";
import { separateJourneyActorPairs } from "./engines/journey-actor-spacing";
import { separateJourneyActorTriples } from "./engines/journey-actor-triple";
import { fitJourneyLabels } from "./engines/journey-labels";
import { officialParseError, withMermaidInstance } from "./engines/official";
import { diagramId, type NormalizeOptions, normalizeSvg } from "./engines/svg";
import {
  plainTimelineForPortableBaseline,
  spaceTimelineSections,
} from "./engines/timeline-labels";
import {
  aborted,
  type EngineDiagnostic,
  EngineError,
  type EngineTheme,
  type MermaidInstance,
} from "./engines/types";
import { canvasMeasure } from "./layout/measure";
import { readManuscriptOptions } from "./manuscript-options";
import { clearArchitectureDownLabel } from "./native-architecture-label-clearance";
import { repairNativeBlockGrid } from "./native-block-dom";
import { type BlockGrid, sameBlockTextSize } from "./native-block-grid";
import {
  auditChartLabels,
  prepareChartSource,
  restoreChartLabels,
} from "./native-chart-profiles";
import { hasExplicitClassPadding } from "./native-class-padding";
import { betterClassWords, readClassProof } from "./native-class-whole-words";
import {
  erCommentCandidate,
  erCommentReadability,
  erRelationCandidate,
} from "./native-er";
import {
  type ErLowerRescueTrial,
  erLowerRescueEligible,
} from "./native-er-staggered-continuation";
import { protectErRelationshipLabels } from "./native-er-visibility";
import type { ErWidthBudget } from "./native-er-width-budget";
import {
  inspectNativeLabelReadability,
  type NativeLabelReadabilityAudit,
} from "./native-label-readability";
import {
  type NativeDirection,
  type NativeOrientation,
  type NativeOrientationStatus,
  nativeOrientationCandidate,
  supportsNativeOrientation,
} from "./native-orientation";
import {
  keepsNativeQuality,
  type NativePlacement,
  nativeLabelGeometry,
  nativePlacement,
  preferNativeCandidate,
  sequenceCaptionRefinementCanImprove,
} from "./native-paper";
import {
  familyPaperConfig,
  spaceGanttTicks,
  timelineCandidate,
} from "./native-profiles";
import type { RequirementFields } from "./native-requirement-fields";
import { independentTimelineHeadPaint } from "./native-sectionless-timeline-title";
import {
  preserveSequenceFragmentText,
  sequenceCandidate,
  sequencePaperColumns,
} from "./native-sequence";
import {
  restoreSequenceBlankLines,
  sequenceBlankLineCandidate,
} from "./native-sequence-blank-lines";
import { retainSequenceCandidate } from "./native-sequence-candidate";
import { reflowSequenceFragmentCaptions } from "./native-sequence-caption";
import {
  redistributeSequenceCaptionColumns,
  redistributeSequenceMessageColumns,
  redistributeSequenceSelfMessageColumns,
} from "./native-sequence-caption-columns";
import {
  sequenceCaptionsAvoidActivations,
  sequenceCaptionsAvoidSequenceInk,
} from "./native-sequence-caption-ink";
import {
  auditSequenceMessageInk,
  auditSequenceMessageLifelines,
  type SequenceMessageLifelineAudit,
  sequenceFragmentLayoutNeeded,
  sequenceMessageLifelinesNotWorse,
} from "./native-sequence-caption-messages";
import { repairSequenceFragmentCaptions } from "./native-sequence-caption-repair";
import { clearSequenceCriticalActivation } from "./native-sequence-critical-activation";
import { compactSequenceHeight } from "./native-sequence-height";
import { clearSequenceMessageInk } from "./native-sequence-message-clearance";
import {
  fitSequenceRetainedTextBoxes,
  sequenceParticipantTextSize,
} from "./native-sequence-participants";
import { clearSequenceSelfMessageInk } from "./native-sequence-self-clearance";
import {
  clearSequenceKeywordTab,
  clearSequenceUnscaledKeywordTab,
  clearSequenceWrappedHeadingTab,
} from "./native-sequence-tab-clearance";
import {
  measureSequenceTabInsets,
  preferSequenceTabCandidate,
  type SequenceTabInsets,
} from "./native-sequence-tabs";
import {
  stateIdentifierWidth,
  stateLabelCandidate,
  stateLayoutAlternativeEligible,
} from "./native-state";
import {
  auditStateGeometry,
  type StateGeometryAudit,
  safeStateAlternative,
} from "./native-state-geometry";
import { protectStateLabelInk } from "./native-state-label-background";
import { stateLabelsNeedRoom } from "./native-state-reading";
import { compactStateTerminals } from "./native-state-terminals";
import {
  markNativePrint,
  nativePaddingKey,
  nativeThemeConfig,
} from "./native-theme";
import { protectTimelineTitle } from "./native-timeline-title";
import {
  describeNativeTrial,
  type NativeCandidateTrial,
  type NativeTrialStrategy,
} from "./native-trials";
import {
  brokenLabelWords,
  drawnLines,
  keepNativeWords,
  type NativeWordLabels,
  nativeWordLabels,
} from "./native-word-width";
import { prepareOutput, smallestSvgTextPt } from "./output";
import { type PaperInput, paperPreset, ptToCssPx, resolvePaper } from "./paper";
import { validFontSizeMinimum } from "./request";
import { validFontName } from "./theme/validation";

const diagramTypes = [
  "flowchart",
  "sequenceDiagram",
  "classDiagram",
  "stateDiagram-v2",
  "erDiagram",
  "architecture-beta",
  "C4Context",
  "C4Container",
  "C4Component",
  "C4Dynamic",
  "C4Deployment",
  "gitGraph",
  "gantt",
  "timeline",
  "pie",
  "journey",
  "mindmap",
  "requirementDiagram",
  "quadrantChart",
  "block-beta",
  "xychart-beta",
  "sankey-beta",
  "packet-beta",
  "kanban",
  "radar-beta",
  "treemap-beta",
] as const;
export type StandardDiagramType = (typeof diagramTypes)[number];
export interface StandardDiagramRequest {
  source: string;
  mermaid?: MermaidInstance;
  /** A registered face in the rendering document. No font bytes are redistributed here. */
  fontFamily?: string;
  /** With a paper area, also measure the final printed type. Auto may compare a
   * bounded alternatives with tighter spacing or wrapped display labels.
   * The returned SVG retains natural units. */
  paper?: PaperInput;
  paperFit?: "fixed" | "auto";
  /** Physical body floor for optional print candidates (7–12 pt); absent keeps 8 pt. */
  minFontSizePt?: number;
  nativeOrientation?: NativeOrientation;
  /** A print-only explicit alternative; the reference renderer retains separate ranks. */
  erRankPolicy?: import("./contract").DiagramRequest["erRankPolicy"];
  signal?: AbortSignal;
}
export type StandardDiagramResult =
  | {
      ok: true;
      diagramType: StandardDiagramType;
      smallestTextPt?: number;
      paperLayout?: NativePlacement & {
        profile: "standard" | "compact";
        considered: number;
        trials: NativeCandidateTrial[];
        overlappingLabels: number | null;
        outsideLabels: number;
        overfullLabels: number;
        extraCommentLines?: number;
        readability?: NativeLabelReadabilityAudit;
        c4Geometry?: C4GeometryAudit;
        stateLayout?: "dagre";
        stateGeometry?: Omit<StateGeometryAudit, "signature">;
        orientationPolicy?: NativeOrientation;
        orientationStatus?: NativeOrientationStatus;
        sourceDirection?: NativeDirection;
        selectedDirection?: NativeDirection;
        erRankPolicy?: import("./native-print").NativeLayout["erRankPolicy"];
        erStaggeredApplied?: boolean;
      };
      svg: string;
      viewBox: [number, number, number, number];
    }
  | { ok: false; diagnostics: EngineDiagnostic[] };

/** The declaration selects a renderer. Parsing the rest belongs to the host's Mermaid. */
export function standardDiagramType(source: string) {
  // Only read the preamble, never scan the body for another diagram keyword.
  const header =
    /^(?:\s|%%[^\r\n]*(?:\r\n?|\n|$))*([A-Za-z][\w-]*)(?=[\s;]|$)/u.exec(
      source,
    );
  return canonicalType(header?.[1]);
}
function canonicalType(token: string | undefined) {
  if (token === "graph") return "flowchart";
  if (token === "classDiagram-v2") return "classDiagram";
  if (
    token === "xychart" ||
    token === "sankey" ||
    token === "packet" ||
    token === "treemap"
  )
    return `${token}-beta` as const;
  return diagramTypes.find((type) => type === token);
}

/** A shared native Mermaid print profile for the live editor and its specimen sheets. */
export function standardDiagramConfig(family?: string, compact = false) {
  if (family !== undefined && !validFontName(family))
    throw new EngineError(
      "invalid-font",
      "fontFamily",
      "登録済みの書体名を一つ指定してください。",
    );
  const face = family ? { fontFamily: family } : {};
  return {
    startOnLoad: false,
    securityLevel: "strict",
    htmlLabels: false,
    suppressErrorRendering: true,
    theme: "base",
    look: "classic",
    ...face,
    themeVariables: {
      ...face,
      fontSize: "16px",
      primaryColor: "#f0f4ee",
      primaryTextColor: "#1e322b",
      primaryBorderColor: "#557260",
      lineColor: "#3b5749",
      secondaryColor: "#fff3dd",
      tertiaryColor: "#e7edef",
      actorBkg: "#e9f0e9",
      actorBorder: "#567662",
      noteBkgColor: "#fff4db",
    },
    ...(family && {
      themeCSS: `text,tspan{font-family:${JSON.stringify(family)} !important;}`,
    }),
    flowchart: {
      htmlLabels: false,
      useMaxWidth: false,
      look: "classic",
      nodeSpacing: compact ? 19 : 26,
      rankSpacing: compact ? 18 : 26,
      padding: 6,
      minNodeWidth: 36,
      wrappingWidth: 80,
    },
    class: {
      useMaxWidth: false,
      htmlLabels: false,
      ...(compact && {
        rankSpacing: 28,
        nodeSpacing: 25,
        diagramPadding: 6,
        padding: 4,
        dividerMargin: 4,
      }),
    },
    ...(compact && {
      state: {
        useMaxWidth: false,
        rankSpacing: 26,
        nodeSpacing: 26,
        minNodeWidth: 78,
        wrappingWidth: 110,
        padding: 7,
      },
      er: {
        useMaxWidth: false,
        rankSpacing: 26,
        nodeSpacing: 26,
        entityPadding: 10,
        diagramPadding: 8,
      },
    }),
    sequence: {
      useMaxWidth: false,
      actorMargin: compact ? 14 : 26,
      diagramMarginX: 14,
      diagramMarginY: 12,
      width: compact ? 84 : 112,
      height: compact ? 38 : 45,
      messageMargin: compact ? 20 : 27,
      noteMargin: 11,
      mirrorActors: false,
      ...(family && {
        actorFontFamily: family,
        messageFontFamily: family,
        noteFontFamily: family,
      }),
    },
    architecture: {
      useMaxWidth: false,
      padding: 20,
      iconSize: compact ? 44 : 52,
      fontSize: 18,
      nodeSeparation: compact ? 38 : 54,
      randomize: false,
      seed: 1,
    },
    c4: {
      useMaxWidth: false,
      diagramMarginX: 20,
      diagramMarginY: 12,
      c4ShapeMargin: compact ? 22 : 34,
      c4ShapePadding: compact ? 10 : 13,
      width: 155,
      messageFontSize: 14,
      ...(family &&
        Object.fromEntries(
          [
            "person",
            "external_person",
            "system",
            "external_system",
            "system_db",
            "external_system_db",
            "system_queue",
            "external_system_queue",
            "boundary",
            "message",
          ].map((key) => [`${key}FontFamily`, family]),
        )),
    },
    gitGraph: { useMaxWidth: false, rotateCommitLabel: false },
  };
}

/** Produce a static SVG using standard Mermaid notation. It does not paginate or fold UML. */
export async function renderStandardDiagram(
  request: StandardDiagramRequest,
): Promise<StandardDiagramResult> {
  return drawStandardDiagram(request);
}

export async function drawStandardDiagram(
  request: StandardDiagramRequest,
  print?: EngineTheme,
  paddingPx?: number,
  allowSequenceFrameClearance = false,
  continuationMidpoint?: { allow: boolean; onSelected: () => void },
  onSelectedStockSectionlessShaft?: () => void,
  allowStockJourneyTriples = false,
  allowWholeWords = false,
  allowClassFieldSpaces = false,
  stockBlockGrid: BlockGrid | null = null,
  portableGanttMilestones = false,
  allowErStartBend = false,
  requirementFields: RequirementFields | null = null,
  overflowPt: (
    drawing: Pick<
      Extract<StandardDiagramResult, { ok: true }>,
      "svg" | "viewBox"
    >,
  ) => number = () => 0,
): Promise<StandardDiagramResult> {
  try {
    const signal = request?.signal;
    if (signal !== undefined && !isAbortSignal(signal))
      throw new EngineError(
        "request.invalid",
        "signal",
        "描画の中断条件にはAbortSignalを指定してください。",
      );
    if (signal?.aborted) throw aborted();
    const source = request?.source;
    if (typeof source !== "string" || source.length > 16384)
      throw new EngineError(
        "source-length",
        "source",
        "原稿は16,384文字以内で指定してください。",
      );
    const type = standardDiagramType(source);
    if (!type)
      throw new EngineError(
        "unsupported-diagram-type",
        "source",
        "この図種は印刷用の静的SVGに対応していません。原稿先頭の図種を確認してください。",
      );
    if (
      /^\s*%%\{|^\s*---\s*$|^\s*(?:click|links?|href|callback)\s/im.test(source)
    )
      throw new EngineError(
        "unsupported-directive",
        "source",
        "原稿内のMermaid初期化や外部リンクは静的な開発図では使用できません。",
      );
    const fontFamily = request.fontFamily;
    if (fontFamily !== undefined && !validFontName(fontFamily))
      throw new EngineError(
        "invalid-font",
        "fontFamily",
        "登録済みの書体名を一つ指定してください。",
      );
    const requestedPaper = request.paper;
    const checkedPaper =
      requestedPaper === undefined ? undefined : resolvePaper(requestedPaper);
    if (checkedPaper && !checkedPaper.ok)
      return { ok: false, diagnostics: checkedPaper.diagnostics };
    const paper = checkedPaper?.value;
    // Cap the newly admitted stock self-label clearance to the supported
    // portrait paper bodies we've validated. The event/ink proof below,
    // not a named paper or one exact size, decides each placement.
    const stockSelfBody = type === "sequenceDiagram" && paperPreset("A4");
    const requestedFit = request.paperFit;
    if (
      requestedFit !== undefined &&
      requestedFit !== "fixed" &&
      requestedFit !== "auto"
    )
      throw new EngineError(
        "request.invalid",
        "paperFit",
        "紙面の組版は auto または fixed を指定してください。",
      );
    const minFontSizePt = request.minFontSizePt;
    const requestedErRankPolicy = request.erRankPolicy;
    const erRankPolicy =
      requestedErRankPolicy === undefined ? "separate" : requestedErRankPolicy;
    if (
      ![
        "separate",
        "staggered",
        "staggered-continuation",
        "staggered-lower-continuation",
      ].includes(erRankPolicy)
    )
      throw new EngineError(
        "request.invalid",
        "erRankPolicy",
        "ER図の表配置には separate、staggered、staggered-continuation、staggered-lower-continuation のいずれかを指定してください。",
      );
    if (erRankPolicy !== "separate" && (!print || type !== "erDiagram"))
      throw new EngineError(
        "er-rank-policy-unsupported",
        "erRankPolicy",
        "段差を付ける表配置は印刷エンジンのER図で使用できます。",
      );
    if (minFontSizePt !== undefined && !validFontSizeMinimum(minFontSizePt))
      throw new EngineError(
        "request.invalid",
        "minFontSizePt",
        "本文の文字サイズ下限には7〜12 ptの有限値を指定してください。",
      );
    // Only the paper-fit property applies to native families. Leave their
    // Mermaid body and notation intact, including comments intended for print.
    const hints = paper && readManuscriptOptions(source, paper);
    const fit =
      requestedFit ??
      (hints?.ok ? hints.value.options.paperFit : undefined) ??
      "auto";
    const c4Occurrences =
      print && paper && fit !== "fixed" && type === "C4Dynamic"
        ? c4OccurrencePlan(source)
        : undefined;
    if (type.startsWith("C4") && !c4Occurrences)
      assertC4RelationsPreserved(source);
    const orientation =
      request.nativeOrientation ??
      (hints?.ok ? hints.value.options.nativeOrientation : undefined) ??
      "preserve";
    if (!["auto", "preserve"].includes(orientation))
      throw new EngineError(
        "request.invalid",
        "nativeOrientation",
        "向きの比較は auto または preserve を指定してください。",
      );
    if (orientation === "auto" && !supportsNativeOrientation(type))
      throw new EngineError(
        "native-orientation-unsupported",
        "nativeOrientation",
        "向きの自動比較はクラス図・状態図・ER図で使用できます。この図種は元の配置を使用してください。",
      );
    if (erRankPolicy !== "separate" && orientation !== "preserve")
      throw new EngineError(
        "request.invalid",
        "erRankPolicy",
        "段差を付ける表配置では原稿のLR方向を維持してください。",
      );
    const directionCandidate = nativeOrientationCandidate(source, type);
    const actor =
      type === "sequenceDiagram" &&
      /^\s*(?:(?:create\s+)?actor\s|(?:create\s+)?participant\s+[^\n]*@\{[^\n}]*?type\s*:\s*["']?actor\b)/im.test(
        source,
      );
    const api = request.mermaid;
    if (!api?.initialize || !api.parse || !api.render)
      throw new EngineError(
        "engine-unavailable",
        "mermaid",
        "描画に使うMermaidインスタンスを渡してください。",
      );
    request = {
      source,
      mermaid: api,
      fontFamily,
      paper,
      paperFit: fit,
      minFontSizePt,
      nativeOrientation: orientation,
      erRankPolicy,
      signal,
    };
    const queued = () =>
      withMermaidInstance(api, async () => {
        if (request.signal?.aborted) throw aborted();
        const prior = api.mermaidAPI?.getSiteConfig?.();
        const holder = document.createElement("div");
        holder.style.cssText =
          "position:fixed;left:-100000px;top:0;pointer-events:none";
        document.body.append(holder);
        // Several Mermaid families measure text in a temporary unlabelled SVG below
        // body, outside its renderer container. Provide only that adjacent
        // probe its registered face, including in fontless WebKit hosts.
        let measureFace: HTMLStyleElement | undefined;
        if (request.fontFamily) {
          measureFace = document.createElement("style");
          measureFace.id = diagramId();
          measureFace.textContent = `#${measureFace.id} + svg:not([id]) > text {font-family:${JSON.stringify(request.fontFamily)} !important}`;
          document.body.append(measureFace);
        }
        try {
          let ganttPlan: GanttLabelPlan | undefined;
          const trials: NativeCandidateTrial[] = [];
          const ordinary: ErLowerRescueTrial[] = [];
          const stateAlternative =
            !!print &&
            type === "stateDiagram-v2" &&
            fit !== "fixed" &&
            stateLayoutAlternativeEligible(source);
          let wideLabels: NativeWordLabels | undefined;
          let wideScale: number | undefined;
          const draw = async (
            compact: boolean,
            refine = false,
            displaySource = source,
            erProfile: "compact" | "readable" | "single-table" = "compact",
            sequenceProfile: "standard" | "fragments" = "standard",
            stateLayout?: "dagre",
            retainedSequenceTextSize?: number,
            prepareSequenceTabs = false,
            authoredC4?: C4AuthoredCaptionPlan,
            repairSequenceCaptions = true,
            retainedSequenceRender?: {
              svg: string;
              key: string;
              trialIndex: number;
            },
          ) => {
            const strategy: NativeTrialStrategy = wideLabels
              ? "whole-words"
              : authoredC4
                ? "c4-authored-captions"
                : !compact
                  ? "standard"
                  : prepareSequenceTabs
                    ? "sequence-tab-padding"
                    : stateLayout
                      ? "state-layout"
                      : sequenceProfile === "fragments"
                        ? "sequence-fragments"
                        : erProfile === "single-table"
                          ? "er-single-table-width"
                          : erProfile === "readable"
                            ? "er-readable"
                            : displaySource !== source
                              ? "direction"
                              : refine
                                ? "wrapped"
                                : "compact";
            const trialIndex =
              retainedSequenceRender?.trialIndex ?? trials.length;
            if (retainedSequenceRender) {
              if (
                type !== "sequenceDiagram" ||
                repairSequenceCaptions ||
                trials[trialIndex]?.strategy !== strategy
              )
                throw Error(
                  "The retained sequence render belongs to another profile.",
                );
              trials[trialIndex].sequenceCaptionRepairRejected = true;
            } else trials.push({ strategy, selected: false, rendered: false });
            const config = standardDiagramConfig(request.fontFamily, compact);
            if (authoredC4) {
              config.c4.c4ShapeMargin = authoredC4.marginPx;
              if (authoredC4.widthPx) config.c4.width = authoredC4.widthPx;
            }
            if (print) {
              const nativeTheme = nativeThemeConfig(print);
              const profile = paper
                ? familyPaperConfig(type, paper, print, compact, displaySource)
                : {};
              Object.assign(config, nativeTheme, profile);
              // Family-specific plot variables and CSS supplement the print
              // palette and registered fonts instead of replacing them.
              config.themeVariables = {
                ...nativeTheme.themeVariables,
                ...Reflect.get(profile, "themeVariables"),
              };
              config.themeCSS = `${nativeTheme.themeCSS}\n${Reflect.get(profile, "themeCSS") ?? ""}`;
              if (refine && type.startsWith("C4"))
                Object.assign(config.c4, {
                  width: 120,
                  c4ShapeMargin: 20,
                  diagramMarginX: 12,
                  diagramMarginY: 8,
                });
              if (refine && type === "erDiagram")
                Object.assign(config, {
                  er: {
                    ...config.er,
                    entityPadding: 4,
                    nodeSpacing: 12,
                    rankSpacing: 20,
                    diagramPadding: 2,
                  },
                });
              if (refine && type === "stateDiagram-v2")
                Object.assign(config, {
                  state: {
                    ...Reflect.get(config, "state"),
                    ...(stateLayout && { layout: stateLayout }),
                    minNodeWidth: 36,
                    rankSpacing: 20,
                    nodeSpacing: 20,
                    padding: 4,
                  },
                });
              if (paper && wideLabels)
                keepNativeWords(
                  config,
                  wideLabels,
                  paper.widthPt / (0.75 * (wideScale ?? paper.plannedScale)),
                  { family: print.nodeFont, size: print.nodeSizePx },
                  canvasMeasure(document),
                );
              if (type === "gantt" && compact && ganttPlan)
                Object.assign(config, {
                  gantt: {
                    ...Reflect.get(config, "gantt"),
                    ...ganttPlan.config,
                  },
                });
              if (paddingPx !== undefined && type in nativePaddingKey) {
                const [family, key] =
                  nativePaddingKey[type as keyof typeof nativePaddingKey];
                const existing = Reflect.get(config, family);
                Object.assign(config, {
                  [family]: { ...existing, [key]: paddingPx },
                });
              }
              if (type === "timeline" && compact)
                config.themeVariables.fontSize = `${Math.max(18.5, print.nodeSizePx * 1.55)}px`;
              if (refine && type === "sequenceDiagram") {
                const size = Math.max(
                  print.edgeSizePx,
                  print.nodeSizePx,
                  retainedSequenceTextSize ?? 0,
                );
                const actorSize = Math.max(
                  print.nodeSizePx,
                  retainedSequenceTextSize ?? 0,
                );
                // The sequence renderer also consumes the root fontSize when
                // measuring messages. Match it to the face actually painted.
                Object.assign(config, { fontSize: size });
                config.themeCSS = `${config.themeCSS ?? ""}\ntext.actor,text.actor tspan{font-size:${actorSize}px !important}\n.messageText,.messageText tspan,.noteText,.noteText tspan,.labelText,.loopText,.sequenceNumber{font-size:${size}px !important}`;
              }
              Object.assign(config.sequence, {
                actorFontFamily: print.nodeFont,
                actorFontSize: Math.max(
                  print.nodeSizePx,
                  retainedSequenceTextSize ?? 0,
                ),
                messageFontFamily: print.edgeFont,
                messageFontSize: Math.max(
                  print.edgeSizePx,
                  print.nodeSizePx,
                  retainedSequenceTextSize ?? 0,
                ),
                noteFontFamily: print.edgeFont,
                noteFontSize: Math.max(
                  print.edgeSizePx,
                  print.nodeSizePx,
                  retainedSequenceTextSize ?? 0,
                ),
              });
            }
            // Mermaid draws a stick figure and its name at fixed offsets. Leave
            // room before the first message independently of horizontal density.
            if (actor) config.sequence.height = 68;
            if (request.signal?.aborted) throw aborted();
            let renderSource = displaySource;
            if (print && refine && type.startsWith("C4"))
              renderSource = c4CompactSource(source, 2);
            if (print && compact && type === "timeline")
              renderSource = timelineCandidate(source);
            if (print && refine && paper && type === "sequenceDiagram") {
              const measure = canvasMeasure(document);
              const measureText = (text: string) =>
                measure(text, {
                  family: print.nodeFont,
                  size: Math.max(
                    print.nodeSizePx,
                    print.edgeSizePx,
                    retainedSequenceTextSize ?? 0,
                  ),
                });
              const columns = sequencePaperColumns(
                renderSource,
                paper.widthPt / (0.75 * paper.plannedScale),
                measureText,
                sequenceProfile,
              );
              if (columns)
                Object.assign(config.sequence, {
                  // Keep the measured two-glyph width while giving the larger
                  // retained type four pixels of horizontal box padding.
                  width: columns.width + (retainedSequenceTextSize ? 4 : 0),
                  actorMargin: columns.actorMargin,
                  diagramMarginX: columns.diagramMarginX,
                  messageMargin: 12,
                  boxMargin: Math.max(4, print.nodeSizePx / 3),
                  wrapPadding:
                    columns.wrapPadding + (retainedSequenceTextSize ? 2 : 0),
                });
              renderSource = sequenceCandidate(
                renderSource,
                paper.widthPt / (0.75 * paper.plannedScale),
                measureText,
                sequenceProfile,
              );
            }
            if (print && refine && paper && type === "erDiagram") {
              const measure = canvasMeasure(document);
              renderSource = erCommentCandidate(
                renderSource,
                paper.widthPt / (0.75 * paper.plannedScale),
                (text) =>
                  measure(text, {
                    family: print.nodeFont,
                    size: print.nodeSizePx,
                  }),
                erProfile,
              );
              renderSource = erRelationCandidate(
                renderSource,
                paper.widthPt / (0.75 * paper.plannedScale),
                (text) =>
                  measure(text, {
                    family: print.nodeFont,
                    size: print.nodeSizePx,
                  }),
              );
            }
            if (print && refine && paper && type === "stateDiagram-v2") {
              const measure = canvasMeasure(document);
              if (config.state)
                Object.assign(config.state, {
                  wrappingWidth: Math.max(
                    wideLabels ? Reflect.get(config.state, "wrappingWidth") : 0,
                    stateIdentifierWidth(renderSource, (text) =>
                      measure(text, {
                        family: print.nodeFont,
                        size: Math.max(print.nodeSizePx, print.edgeSizePx),
                      }),
                    ),
                  ),
                });
              renderSource = stateLabelCandidate(
                renderSource,
                paper.widthPt / (0.75 * paper.plannedScale),
                (text) =>
                  measure(text, {
                    family: print.nodeFont,
                    size: Math.max(print.nodeSizePx, print.edgeSizePx),
                  }),
                stateLayout,
              );
            }
            if (refine && type === "sequenceDiagram") {
              const actors =
                renderSource.match(
                  /^\s*(?:create\s+)?(?:participant|actor)\s+[^\n]+$/gmu,
                ) ?? [];
              const lines = Math.max(
                1,
                ...actors.map(
                  (line) => 1 + (line.match(/<br\s*\/?\s*>/giu)?.length ?? 0),
                ),
              );
              config.sequence.height = Math.max(
                config.sequence.height,
                lines * 20 + 12,
                retainedSequenceTextSize
                  ? retainedSequenceTextSize * (lines + 0.5) + 12
                  : 0,
              );
            }
            const chartPlan = prepareChartSource(type, renderSource);
            renderSource = chartPlan.source;
            if (type === "sequenceDiagram")
              renderSource = sequenceBlankLineCandidate(renderSource, source);
            const sequenceRenderKey =
              type === "sequenceDiagram"
                ? JSON.stringify({ source, renderSource, config })
                : undefined;
            if (
              retainedSequenceRender &&
              retainedSequenceRender.key !== sequenceRenderKey
            )
              throw Error(
                "The retained sequence render has different source or configuration.",
              );
            const checkActive =
              portableGanttMilestones &&
              type === "gantt" &&
              print?.paper === "#ffffff" &&
              canRequestActiveOutline(prior, config);
            const inputCss = config.themeCSS;
            if (!retainedSequenceRender) api.initialize(config);
            const activeMilestoneAccent =
              checkActive &&
              typeof inputCss === "string" &&
              effectiveActiveOutline(
                () => api.mermaidAPI?.getSiteConfig?.() ?? {},
                inputCss,
              )
                ? print.accent
                : undefined;
            if (!compact && !retainedSequenceRender) {
              try {
                if (
                  (await api.parse(
                    chartPlan.labels.size ? renderSource : source,
                  )) === false
                )
                  throw new Error("Mermaid原稿の構文を確認してください。");
              } catch (error) {
                if (request.signal?.aborted) throw aborted();
                throw officialParseError(error);
              }
            }
            if (request.signal?.aborted) throw aborted();
            const drawing = retainedSequenceRender
              ? { svg: retainedSequenceRender.svg }
              : c4Occurrences
                ? await renderC4Occurrences(
                    api,
                    diagramId(),
                    renderSource,
                    holder,
                    c4Occurrences,
                  )
                : await api.render(diagramId(), renderSource, holder);
            if (request.signal?.aborted) throw aborted();
            let geometry: ReturnType<typeof nativeLabelGeometry> | undefined;
            let stockSectionlessShaft = false;
            let wholeWords = false;
            let tryBlockGrid = false;
            let blockApplied = false;
            let classProof: ReturnType<typeof readClassProof>;
            let sequenceCaptionsClear: boolean | undefined;
            let sequenceCaptionsInkClear: boolean | undefined;
            let sequenceMessageLifelines:
              | SequenceMessageLifelineAudit
              | undefined;
            let sequenceMessageInk: SequenceMessageLifelineAudit | undefined;
            let sequenceCaptionRepairApplied = false;
            let sequenceIdentifiersReflowed = false;
            let sequenceColumnsReflowed = false;
            let sequenceCaptionsCrowded = false;
            let sequenceTabInsets: SequenceTabInsets | undefined;
            let c4AuthoredNative: C4AuthoredSnapshot | undefined;
            let c4AuthoredFinal: C4AuthoredSnapshot | undefined;
            let erWidthBudget: ErWidthBudget | undefined;
            let erStaggeredApplied = false;
            let erSourceMidpointApplied = false;
            let rescueLower = false;
            const tryErStaggeredLayout = (svg: SVGSVGElement) => {
              if (
                !paper ||
                erRankPolicy === "separate" ||
                (erRankPolicy === "staggered-lower-continuation" &&
                  !rescueLower) ||
                orientation !== "preserve" ||
                strategy !== "wrapped"
              )
                return false;
              erStaggeredApplied =
                erRankPolicy === "staggered-continuation"
                  ? reflowErStaggeredContinuation(svg, paper, source, {
                      allowSourceMidpoint: continuationMidpoint?.allow,
                      onAppliedMidpoint: () => {
                        erSourceMidpointApplied = true;
                      },
                    })
                  : erRankPolicy === "staggered-lower-continuation"
                    ? reflowErStaggeredContinuation(svg, paper, source, {
                        continuation: "lower",
                      })
                    : reflowErStaggeredBranch(svg, paper, source);
              return erStaggeredApplied;
            };
            const observeErWidthBudget =
              type === "erDiagram" && orientation === "preserve"
                ? {
                    requestedMinFontSizePt: request.minFontSizePt ?? 8,
                    record: (budget: ErWidthBudget) => {
                      erWidthBudget = budget;
                    },
                  }
                : undefined;
            const options: NormalizeOptions = {
              observeFrozen:
                allowWholeWords &&
                type === "classDiagram" &&
                strategy === "wrapped" &&
                orientation === "preserve" &&
                fit !== "fixed" &&
                paddingPx === undefined
                  ? (svg, presentation) => {
                      classProof = readClassProof(svg, presentation);
                    }
                  : undefined,
              nativeType: type,
              measureNative: !!print,
              portableGanttMilestones,
              activeMilestoneAccent,
              requirementFields:
                type === "requirementDiagram" &&
                print &&
                orientation === "preserve" &&
                fit !== "fixed" &&
                paddingPx === undefined
                  ? requirementFields
                  : null,
              portableTimelineBaseline:
                !!print &&
                type === "timeline" &&
                plainTimelineForPortableBaseline(source),
              background: print?.paper ?? "#ffffff",
              onPaper:
                print &&
                type === "journey" &&
                allowStockJourneyTriples &&
                paper &&
                fit !== "fixed" &&
                paddingPx === undefined
                  ? (svg, background) =>
                      separateJourneyActorTriples(svg, source, background)
                  : undefined,
              collectClassFieldSpaces:
                allowClassFieldSpaces &&
                strategy === "wrapped" &&
                orientation === "preserve" &&
                fit !== "fixed" &&
                paddingPx === undefined,
              configure: (svg, classFields) => {
                restoreChartLabels(svg, chartPlan);
                if (type === "sequenceDiagram")
                  restoreSequenceBlankLines(svg, source);
                if (print) {
                  if (type === "gantt" && paper && fit !== "fixed") {
                    if (!compact)
                      ganttPlan = planGanttLabels(svg, paper, print);
                    else if (ganttPlan) fitGanttLabels(svg, ganttPlan, print);
                  }
                  markNativePrint(svg, print);
                  if (tryBlockGrid && stockBlockGrid && paper) {
                    blockApplied = repairNativeBlockGrid(svg, stockBlockGrid, {
                      width: ptToCssPx(paper.widthPt),
                      height: ptToCssPx(paper.heightPt),
                    });
                  }
                  if (
                    type === "architecture-beta" &&
                    fit !== "fixed" &&
                    paddingPx === undefined &&
                    paper &&
                    orientation === "preserve"
                  )
                    clearArchitectureDownLabel(svg, source, paper);
                  if (
                    type === "stateDiagram-v2" &&
                    stateLayout === "dagre" &&
                    paper &&
                    fit !== "fixed" &&
                    paddingPx === undefined
                  )
                    compactStateTerminals(svg, source, paper);
                  if (type === "stateDiagram-v2" && fit !== "fixed")
                    protectStateLabelInk(svg, source, print.paper);
                  auditChartLabels(svg, type, displaySource);
                  if (type === "classDiagram") {
                    if (refine && paper && fit !== "fixed")
                      reflowClassChain(
                        svg,
                        paper,
                        paddingPx === undefined ? source : undefined,
                        paddingPx,
                        wholeWords,
                        classFields,
                      );
                    centerClassLabels(svg);
                  }
                  if (
                    type === "erDiagram" &&
                    refine &&
                    paper &&
                    fit !== "fixed" &&
                    paddingPx === undefined
                  )
                    if (
                      !reflowErChain(svg, paper, source) &&
                      !reflowErBranch(
                        svg,
                        paper,
                        source,
                        orientation === "preserve" && strategy === "wrapped",
                        observeErWidthBudget,
                      ) &&
                      !tryErStaggeredLayout(svg) &&
                      !reflowErFourTable(
                        svg,
                        paper,
                        source,
                        observeErWidthBudget,
                      ) &&
                      !reflowErCycle(svg, paper, source)
                    ) {
                      const padded = padErTableCells(svg, source, paper);
                      if (erProfile === "single-table" && !padded)
                        throw Error(
                          "The single ER table has no proven cell clearance.",
                        );
                      if (!padded && erProfile !== "single-table")
                        padErTableRows(svg, source, paper);
                    }
                  if (type === "erDiagram" && paper && fit !== "fixed") {
                    protectErRelationshipLabels(svg, paper);
                    if (allowErStartBend && paddingPx === undefined)
                      clearErStartBend(svg, source, paper);
                  }
                  if (type === "gitGraph") fitGitLabels(svg, print);
                  if (type === "sequenceDiagram")
                    preserveSequenceFragmentText(svg, source);
                  if (
                    type === "sequenceDiagram" &&
                    compact &&
                    paper &&
                    fit !== "fixed"
                  ) {
                    if (
                      (retainedSequenceTextSize || prepareSequenceTabs) &&
                      !fitSequenceRetainedTextBoxes(
                        svg,
                        source,
                        prepareSequenceTabs ? "tabs" : "all",
                      )
                    )
                      throw Error(
                        "Retained sequence text does not fit its native boxes.",
                      );
                    if (paddingPx === undefined)
                      sequenceColumnsReflowed =
                        redistributeSequenceCaptionColumns(
                          svg,
                          source,
                          paper.widthPt / (0.75 * paper.plannedScale),
                          sequenceProfile === "fragments",
                        );
                    reflowSequenceFragmentCaptions(
                      svg,
                      source,
                      print.paper,
                      retainedSequenceTextSize || prepareSequenceTabs ? 4 : 2,
                      paddingPx === undefined && repairSequenceCaptions,
                    );
                    if (paddingPx === undefined) {
                      redistributeSequenceMessageColumns(
                        svg,
                        source,
                        paper.widthPt / (0.75 * paper.plannedScale),
                      );
                      compactSequenceHeight(svg, source, paper, {
                        trimExcessiveCaptionSpace: true,
                      });
                    }
                  }
                  if (
                    type === "sequenceDiagram" &&
                    paper &&
                    fit !== "fixed" &&
                    paddingPx === undefined
                  ) {
                    if (!compact) {
                      // A standard-size drawing may still split a condition
                      // word or touch its frame. Reflow the source-bound
                      // caption before comparing any smaller-type candidate.
                      if (repairSequenceCaptions)
                        repairSequenceFragmentCaptions(
                          svg,
                          source,
                          print.paper,
                        );
                      redistributeSequenceMessageColumns(
                        svg,
                        source,
                        paper.widthPt / (0.75 * paper.plannedScale),
                      );
                    }
                    clearSequenceMessageInk(svg, source);
                    clearSequenceSelfMessageInk(
                      svg,
                      source,
                      !!print &&
                        paper.plannedScale === 1 &&
                        stockSelfBody !== false &&
                        paper.widthPt <= stockSelfBody.widthPt + 0.001 &&
                        paper.heightPt <= stockSelfBody.heightPt + 0.001 &&
                        paper.widthPt < paper.heightPt &&
                        !/<br\s*\/?\s*>|^\s*%%\s*zugumi\b/imu.test(source),
                    );
                    if (paddingPx === undefined && repairSequenceCaptions)
                      redistributeSequenceSelfMessageColumns(
                        svg,
                        source,
                        paper.widthPt / (0.75 * paper.plannedScale),
                        paper.plannedScale === 0.75
                          ? paper.heightPt / (0.75 * paper.plannedScale)
                          : undefined,
                      );
                    if (!compact && repairSequenceCaptions)
                      compactSequenceHeight(svg, source, paper);
                    // The successful aligned-heading trial keeps its selected
                    // layout while clearing a remaining ordinary-size keyword.
                    // A naturally fitting wrapped self-call candidate can keep
                    // its participant rows under the same tab-only audit. Earlier
                    // native profiles retain their established padding trial.
                    if (
                      !clearSequenceWrappedHeadingTab(
                        svg,
                        source,
                        paper,
                        minFontSizePt ?? 8,
                      ) &&
                      !(
                        strategy === "wrapped" &&
                        clearSequenceUnscaledKeywordTab(
                          svg,
                          source,
                          paper,
                          minFontSizePt ?? 8,
                        )
                      ) &&
                      !refine
                    )
                      clearSequenceKeywordTab(
                        svg,
                        source,
                        Math.max(
                          print.nodeSizePx,
                          print.edgeSizePx,
                          print.headingSizePx,
                        ),
                        paper,
                      );
                    if (
                      allowSequenceFrameClearance &&
                      strategy === "compact" &&
                      !refine
                    )
                      clearSequenceCriticalActivation(svg, source, paper);
                    else if (
                      allowSequenceFrameClearance &&
                      strategy === "sequence-tab-padding"
                    )
                      clearSequenceCriticalActivation(
                        svg,
                        source,
                        paper,
                        "compact-bevel",
                      );
                  }
                  if (type.startsWith("C4")) {
                    if (authoredC4) {
                      c4AuthoredNative = captureC4AuthoredCaptions(
                        svg,
                        authoredC4,
                        true,
                      );
                      if (!c4AuthoredNative)
                        throw Error(
                          "The authored C4 candidate could not be bound to its source.",
                        );
                      if (
                        authoredC4.boundaryInsetPx &&
                        !compactC4AuthoredBoundary(svg, authoredC4)
                      )
                        throw Error(
                          "The authored C4 boundary has no provably unused horizontal inset.",
                        );
                    }
                    if (
                      c4Occurrences &&
                      !prepareC4OccurrenceRoutes(svg, c4Occurrences)
                    )
                      throw new EngineError(
                        "c4-repeated-relation",
                        "svg.relations",
                        "C4 relation occurrence geometry could not be preserved.",
                      );
                    positionC4BoundaryLabels(svg, refine);
                    if (fit !== "fixed") routeC4Relations(svg);
                    if (fit !== "fixed")
                      positionC4RelationLabels(
                        svg,
                        150,
                        paper ? paper.widthPt / paper.heightPt : undefined,
                        source,
                      );
                    if (
                      type === "C4Container" &&
                      fit !== "fixed" &&
                      paddingPx === undefined &&
                      paper &&
                      !authoredC4 &&
                      !c4Occurrences &&
                      canClearC4Header(source, paper)
                    )
                      clearC4BoundaryHeadingShaft(svg);
                    if (fit !== "fixed" && paddingPx === undefined)
                      fitC4Viewport(svg);
                  }
                  if (type === "journey") {
                    fitJourneyLabels(
                      svg,
                      print,
                      wideScale === undefined ? undefined : 10,
                    );
                    if (
                      paper &&
                      fit !== "fixed" &&
                      paddingPx === undefined &&
                      !/^\s*(?:classDef|style|linkStyle)\b/imu.test(source)
                    )
                      separateJourneyActorPairs(svg);
                  }
                  if (type === "timeline") {
                    spaceTimelineSections(svg);
                    if (paper && fit !== "fixed" && paddingPx === undefined)
                      protectTimelineTitle(svg, source, paper);
                    // WebKit and Chromium otherwise rasterize the timeline text in PDF.
                    for (const event of svg.querySelectorAll<SVGElement>(
                      ".eventWrapper",
                    )) {
                      if (
                        /^brightness\(1\.2\)$/u.test(
                          getComputedStyle(event).filter,
                        )
                      )
                        event.style.setProperty("filter", "none", "important");
                    }
                  }
                } else if (request.fontFamily)
                  for (const node of svg.querySelectorAll<SVGElement>(
                    "text,tspan",
                  ))
                    node.style.setProperty(
                      "font-family",
                      JSON.stringify(request.fontFamily),
                      "important",
                    );
                if (
                  type === "gantt" &&
                  print &&
                  !/^\s*tickInterval\s+/imu.test(source)
                )
                  spaceGanttTicks(svg);
              },
              observe: (svg) => {
                if (
                  onSelectedStockSectionlessShaft &&
                  print &&
                  compact &&
                  type === "timeline" &&
                  fit !== "fixed" &&
                  paddingPx === undefined
                )
                  stockSectionlessShaft = independentTimelineHeadPaint(svg);
                if (authoredC4) {
                  c4AuthoredFinal = captureC4AuthoredCaptions(svg, authoredC4);
                  if (!sameC4AuthoredDrawing(c4AuthoredNative, c4AuthoredFinal))
                    throw Error(
                      "The authored C4 caption or relationship geometry changed.",
                    );
                }
                if (c4Occurrences) assertC4OccurrenceSvg(svg, c4Occurrences);
                if (paper) {
                  geometry = nativeLabelGeometry(svg, type);
                  if (type === "sequenceDiagram") {
                    sequenceTabInsets = measureSequenceTabInsets(svg, source);
                    sequenceCaptionsInkClear =
                      sequenceCaptionsAvoidSequenceInk(svg);
                    sequenceCaptionsClear = sequenceColumnsReflowed
                      ? sequenceCaptionsInkClear
                      : sequenceCaptionsAvoidActivations(svg);
                    sequenceMessageLifelines =
                      auditSequenceMessageLifelines(svg);
                    sequenceMessageInk = auditSequenceMessageInk(svg, source);
                    sequenceCaptionRepairApplied =
                      svg.hasAttribute("data-zg-sequence-caption-repair") ||
                      Boolean(
                        svg.querySelector(
                          '[data-zg-sequence-caption-border="cleared"]',
                        ),
                      );
                    sequenceIdentifiersReflowed = Boolean(
                      svg.querySelector(
                        '[data-zg-sequence-caption="identifier"]',
                      ),
                    );
                    sequenceCaptionsCrowded =
                      svg.getAttribute("data-zg-sequence-caption-density") ===
                      "crowded";
                    geometry.sequenceCaptionsCrowded = sequenceCaptionsCrowded;
                  }
                  if (type === "stateDiagram-v2" || type === "sequenceDiagram")
                    geometry.readability = inspectNativeLabelReadability(
                      svg,
                      type,
                      source,
                    );
                  if (stateAlternative)
                    geometry.stateAudit = auditStateGeometry(svg);
                  if (type.startsWith("C4"))
                    geometry.c4Audit = auditC4Geometry(svg);
                  if (type === "erDiagram") {
                    const comments = erCommentReadability(svg);
                    geometry.extraCommentLines = comments.extraLines;
                    geometry.commentCount = comments.commentCount;
                  }
                }
              },
            };
            const measure = () => {
              const normalized = normalizeSvg(drawing.svg, options);
              const smallestTextPt = smallestSvgTextPt(normalized.svg, !!print);
              const placement =
                paper &&
                nativePlacement(normalized.viewBox, smallestTextPt, paper);
              return {
                normalized,
                smallestTextPt,
                placement,
                geometry,
                classProof,
                erStaggeredApplied,
                erWidthBudget,
              };
            };
            let chosen = measure();
            // Try the same provider bytes in an independent DOM. Keep the
            // first normalized drawing available if any check fails.
            if (
              stockBlockGrid &&
              type === "block-beta" &&
              !compact &&
              print &&
              paper?.plannedScale === 1 &&
              fit === "auto" &&
              paddingPx === undefined &&
              orientation === "preserve" &&
              chosen.placement?.scale === 1 &&
              chosen.smallestTextPt !== undefined &&
              chosen.geometry
            ) {
              try {
                tryBlockGrid = true;
                const trial = measure();
                if (
                  blockApplied &&
                  trial.placement?.scale === 1 &&
                  sameBlockTextSize(
                    chosen.smallestTextPt,
                    trial.smallestTextPt,
                  ) &&
                  trial.geometry &&
                  trial.geometry.textCount === stockBlockGrid.nodes.length &&
                  trial.geometry.textKey === chosen.geometry.textKey &&
                  trial.geometry.overlappingLabels === 0 &&
                  trial.geometry.outsideLabels === 0 &&
                  trial.geometry.overfullLabels === 0
                )
                  chosen = trial;
              } catch {
                if (request.signal?.aborted) throw aborted();
              } finally {
                tryBlockGrid = false;
              }
            }
            // A single same-render trial. Only trade stock horizontal inset
            // for intact words if the original and its replacement both fit.
            if (
              chosen.classProof?.splits &&
              chosen.placement?.scale === 1 &&
              chosen.geometry &&
              chosen.geometry.overlappingLabels === 0 &&
              !chosen.geometry.outsideLabels &&
              !chosen.geometry.overfullLabels
            ) {
              try {
                wholeWords = true;
                const trial = measure();
                if (
                  trial.placement?.scale === 1 &&
                  trial.placement.heightPt <= chosen.placement.heightPt &&
                  chosen.smallestTextPt !== undefined &&
                  trial.smallestTextPt !== undefined &&
                  Math.abs(trial.smallestTextPt - chosen.smallestTextPt) <
                    1e-8 &&
                  trial.geometry &&
                  trial.geometry.textKey === chosen.geometry.textKey &&
                  trial.geometry.overlappingLabels === 0 &&
                  !trial.geometry.outsideLabels &&
                  !trial.geometry.overfullLabels &&
                  betterClassWords(chosen.classProof, trial.classProof)
                )
                  chosen = trial;
              } catch {
                if (request.signal?.aborted) throw aborted();
              }
            }
            // Reuse the exact Mermaid bytes (never rerender), and keep the
            // ordinary result untouched if the optional normalization fails.
            if (
              erRankPolicy === "staggered-lower-continuation" &&
              print &&
              paper &&
              paper.plannedScale === 1 &&
              fit !== "fixed" &&
              paddingPx === undefined &&
              orientation === "preserve" &&
              chosen.geometry &&
              chosen.placement
            ) {
              try {
                const output = prepareOutput(
                  chosen.normalized.svg,
                  chosen.normalized.viewBox,
                  paper,
                  true,
                );
                const g = chosen.geometry;
                ordinary.push({
                  strategy,
                  textKey: g.textKey,
                  widthPt: output.after.widthPt,
                  bodyPt: Math.min(
                    ...output.appearance.text
                      .filter((t) => t.role !== "edge")
                      .map((t) => t.sizePt),
                  ),
                  clean:
                    output.diagnostics.length === 0 &&
                    g.textCount > 0 &&
                    g.overlappingLabels === 0 &&
                    g.outsideLabels === 0 &&
                    !g.overfullLabels,
                });
                const budget = chosen.erWidthBudget;
                if (
                  strategy === "wrapped" &&
                  budget?.topology === "four-table-continuation" &&
                  budget.source === source &&
                  budget.shortfallPt > 0 &&
                  erLowerRescueEligible(
                    ordinary,
                    paper.widthPt,
                    minFontSizePt ?? 8,
                  )
                ) {
                  rescueLower = true;
                  erWidthBudget = undefined;
                  const rescue = measure();
                  if (
                    rescue.erStaggeredApplied &&
                    rescue.geometry &&
                    rescue.placement &&
                    rescue.placement.scale === 1 &&
                    (rescue.placement.smallestTextPt ?? 0) >=
                      (minFontSizePt ?? 8) &&
                    preferNativeCandidate(
                      { ...g, ...chosen.placement },
                      { ...rescue.geometry, ...rescue.placement },
                    )
                  )
                    chosen = rescue;
                }
              } catch (error) {
                if (request.signal?.aborted) throw error;
              }
            }
            const { normalized, smallestTextPt, placement } = chosen;
            geometry = chosen.geometry;
            erStaggeredApplied = chosen.erStaggeredApplied;
            erWidthBudget = chosen.erWidthBudget;
            if (paper && geometry && placement)
              trials[trialIndex] = {
                ...describeNativeTrial(
                  strategy,
                  normalized.viewBox,
                  { ...geometry, ...placement },
                  paper,
                ),
                ...(retainedSequenceRender && {
                  sequenceCaptionRepairRejected: true,
                }),
                ...(erWidthBudget && { erWidthBudget }),
              };
            return {
              ...normalized,
              smallestTextPt,
              geometry,
              placement,
              sequenceCaptionsClear,
              sequenceCaptionsInkClear,
              sequenceMessageLifelines,
              sequenceMessageInk,
              sequenceCaptionRepairApplied,
              sequenceIdentifiersReflowed,
              sequenceColumnsReflowed,
              sequenceCaptionsCrowded,
              sequenceTabInsets,
              c4AuthoredFinal,
              stockSectionlessShaft,
              erStaggeredApplied,
              erSourceMidpointApplied,
              trialIndex,
              profileArguments: [
                compact,
                refine,
                displaySource,
                erProfile,
              ] as const,
              sequenceRender:
                sequenceRenderKey === undefined
                  ? undefined
                  : { svg: drawing.svg, key: sequenceRenderKey, trialIndex },
            };
          };
          const safeSequenceColumns = (
            before: Awaited<ReturnType<typeof draw>>,
            next: Awaited<ReturnType<typeof draw>>,
          ) =>
            !next.sequenceColumnsReflowed ||
            (next.sequenceCaptionsClear === true &&
              next.placement?.smallestTextPt !== undefined &&
              before.placement?.smallestTextPt !== undefined &&
              next.placement.smallestTextPt >=
                before.placement.smallestTextPt - 0.0001);
          const safeSequenceCaptionRefinement = (
            before: Awaited<ReturnType<typeof draw>>,
            next: Awaited<ReturnType<typeof draw>>,
          ) =>
            next.sequenceCaptionsInkClear === true &&
            sequenceMessageLifelinesNotWorse(
              before.sequenceMessageLifelines,
              next.sequenceMessageLifelines,
            );
          // A newly cleared caption may make a previously rejected native
          // layout eligible. Its self-message and activation contacts must
          // not increase when that layout replaces the preceding candidate.
          const safeRepairedSequenceCandidate = (
            before: Awaited<ReturnType<typeof draw>>,
            next: Awaited<ReturnType<typeof draw>>,
          ) =>
            !next.sequenceCaptionRepairApplied ||
            sequenceMessageLifelinesNotWorse(
              before.sequenceMessageInk,
              next.sequenceMessageInk,
            );
          const drawSequenceCandidate = async (
            before: Awaited<ReturnType<typeof draw>>,
            ...arguments_: Parameters<typeof draw>
          ) => {
            const candidate = await draw(...arguments_);
            return retainSequenceCandidate(before, candidate, () => {
              if (!candidate.sequenceRender)
                throw Error("The original sequence render is unavailable.");
              const established: Parameters<typeof draw> = [...arguments_];
              established[9] = false;
              established[10] = candidate.sequenceRender;
              return draw(...established);
            });
          };
          // Explicit class padding forbids the later uniform fit. Compare its
          // actual output type size while retaining the same text/ink guards;
          // trial receipts still record the hypothetical fit size separately.
          const comparisonTextPt = (
            candidate: Awaited<ReturnType<typeof draw>>,
          ) =>
            type === "classDiagram" &&
            paddingPx !== undefined &&
            paper &&
            hasExplicitClassPadding(candidate.svg)
              ? candidate.smallestTextPt === undefined
                ? undefined
                : candidate.smallestTextPt * paper.plannedScale
              : candidate.placement?.smallestTextPt;
          const captionRefinementCanImprove = (
            candidate: Awaited<ReturnType<typeof draw>>,
            refined = false,
          ) =>
            // Mermaid also accepts inline init directives. Their effective
            // font sizes are not bounded by this print profile.
            source.includes("%%{") ||
            !print ||
            !paper ||
            !candidate.geometry ||
            !candidate.placement ||
            sequenceCaptionRefinementCanImprove(
              { ...candidate.geometry, ...candidate.placement },
              // Native sequence text defaults to 16 px. Refined profiles set
              // every sequence text role to the theme size before measuring.
              Math.max(
                refined ? 0 : 16,
                print.nodeSizePx,
                print.edgeSizePx,
                print.headingSizePx,
              ) *
                0.75 *
                paper.plannedScale,
            );
          let drawing = await draw(false);
          const initialTextCount = drawing.geometry?.textCount ?? Infinity;
          let considered = 1;
          let profile: "standard" | "compact" = "standard";
          let stateLayout: "dagre" | undefined;
          let selectedDirection = directionCandidate?.original;
          let orientationStatus: NativeOrientationStatus =
            orientation === "preserve"
              ? "preserved"
              : !print
                ? "print-only"
                : fit === "fixed"
                  ? "fixed"
                  : source.length > 8192
                    ? "source-limit"
                    : !directionCandidate
                      ? "ambiguous-source"
                      : (drawing.geometry?.textCount ?? 0) > 96
                        ? "label-limit"
                        : "not-needed";
          // A fitting page can still break a word or stack a caption vertically.
          // Bound the second pass for dense inputs and keep the original when
          // the optional upstream layout cannot produce a faithful alternative.
          const compactLayoutNeeded = Boolean(
            paper &&
              drawing.placement &&
              drawing.geometry &&
              ((drawing.placement.scale < paper.plannedScale * 0.98 &&
                (drawing.placement.smallestTextPt ?? Infinity) < 10.5) ||
                (drawing.geometry.overlappingLabels ?? 0) > 0 ||
                (drawing.geometry.overfullLabels ?? 0) > 0 ||
                (drawing.geometry.readability?.complete &&
                  (drawing.geometry.readability.wordSplits > 0 ||
                    drawing.geometry.readability.stackedLabels > 0))),
          );
          // Additional caption-only trials must not introduce message/line
          // contacts. Keep this reason for the following wrapped trial too.
          let captionRefinementSearch = false;
          if (
            paper &&
            drawing.placement &&
            drawing.geometry &&
            fit !== "fixed" &&
            !["gitGraph", "quadrantChart", "block-beta"].includes(type) &&
            drawing.geometry.textCount <= 96 &&
            source.length <= 8192 &&
            (compactLayoutNeeded ||
              ((drawing.sequenceCaptionsInkClear === false ||
                // Clearing a standard caption must not hide the spacing-only
                // trial that previously retained larger physical type.
                drawing.sequenceCaptionRepairApplied) &&
                captionRefinementCanImprove(drawing)))
          ) {
            captionRefinementSearch = !compactLayoutNeeded;
            considered++;
            try {
              const candidate = await drawSequenceCandidate(drawing, true);
              if (
                candidate.geometry &&
                candidate.placement &&
                safeSequenceColumns(drawing, candidate) &&
                safeRepairedSequenceCandidate(drawing, candidate) &&
                (!captionRefinementSearch ||
                  safeSequenceCaptionRefinement(drawing, candidate)) &&
                preferNativeCandidate(
                  { ...drawing.geometry, ...drawing.placement },
                  { ...candidate.geometry, ...candidate.placement },
                )
              ) {
                drawing = candidate;
                profile = "compact";
              }
            } catch (error) {
              if (request.signal?.aborted) throw error;
            }
          }
          // Retain the established spacing-only candidate. A third class, state, sequence, ER or
          // C4 candidate can reflow long labels or the row arrangement, under
          // the same bounded geometry and text-preservation proof.
          if (
            print &&
            paper &&
            (type === "classDiagram" ||
              type === "stateDiagram-v2" ||
              type === "sequenceDiagram" ||
              type === "erDiagram" ||
              type.startsWith("C4")) &&
            considered === 2 &&
            drawing.geometry &&
            drawing.placement &&
            ((drawing.placement.smallestTextPt ?? Infinity) < 10.5 ||
              (drawing.geometry.overlappingLabels ?? 0) > 0 ||
              (drawing.geometry.readability?.complete &&
                (drawing.geometry.readability.wordSplits > 0 ||
                  drawing.geometry.readability.stackedLabels > 0)))
          ) {
            considered++;
            try {
              const wrapped = await drawSequenceCandidate(drawing, true, true);
              if (
                wrapped.geometry &&
                wrapped.placement &&
                safeSequenceColumns(drawing, wrapped) &&
                safeRepairedSequenceCandidate(drawing, wrapped) &&
                (!captionRefinementSearch ||
                  safeSequenceCaptionRefinement(drawing, wrapped)) &&
                preferNativeCandidate(
                  {
                    ...drawing.geometry,
                    ...drawing.placement,
                    smallestTextPt: comparisonTextPt(drawing),
                  },
                  {
                    ...wrapped.geometry,
                    ...wrapped.placement,
                    smallestTextPt: comparisonTextPt(wrapped),
                  },
                )
              ) {
                drawing = wrapped;
                profile = "compact";
              }
            } catch (error) {
              if (request.signal?.aborted) throw error;
            }
          }
          // Narrow columns can make nearby fragment captions wrap one glyph
          // per row. A fourth bounded candidate gives short messages more
          // horizontal space while keeping two measured glyphs in actor boxes.
          // Preserve the established candidate unless the same ink audit wins.
          const fragmentLayoutNeeded = Boolean(
            paper &&
              drawing.placement &&
              sequenceFragmentLayoutNeeded({
                scale: drawing.placement.scale,
                plannedScale: paper.plannedScale,
                captionsClear: drawing.sequenceCaptionsClear,
                readability: drawing.geometry?.readability,
              }),
          );
          if (
            print &&
            paper &&
            type === "sequenceDiagram" &&
            fit !== "fixed" &&
            source.length <= 8192 &&
            initialTextCount <= 96 &&
            drawing.geometry &&
            drawing.placement &&
            (fragmentLayoutNeeded ||
              ((drawing.sequenceCaptionsInkClear === false ||
                drawing.sequenceCaptionsCrowded) &&
                captionRefinementCanImprove(drawing, true)))
          ) {
            const measure = canvasMeasure(document);
            const plan = sequencePaperColumns(
              source,
              paper.widthPt / (0.75 * paper.plannedScale),
              (text) =>
                measure(text, {
                  family: print.nodeFont,
                  size: Math.max(print.nodeSizePx, print.edgeSizePx),
                }),
              "fragments",
            );
            if (plan) {
              considered++;
              try {
                const retainedTextSize =
                  paddingPx === undefined
                    ? sequenceParticipantTextSize(
                        source,
                        drawing.placement.smallestTextPt,
                        paper.plannedScale,
                        print,
                      )
                    : undefined;
                const fragments = await drawSequenceCandidate(
                  drawing,
                  true,
                  true,
                  source,
                  "compact",
                  "fragments",
                  undefined,
                  retainedTextSize,
                );
                if (
                  fragments.geometry &&
                  fragments.placement &&
                  safeSequenceColumns(drawing, fragments) &&
                  safeRepairedSequenceCandidate(drawing, fragments) &&
                  (!retainedTextSize ||
                    safeSequenceCaptionRefinement(drawing, fragments)) &&
                  // Preserve paper-fitting alternatives. A new trial solely
                  // for caption borders/density must also preserve message ink.
                  (fragmentLayoutNeeded ||
                    safeSequenceCaptionRefinement(drawing, fragments)) &&
                  // Preserve the activation clearance established by an
                  // identifier reflow when comparing the next candidate.
                  (!drawing.sequenceIdentifiersReflowed ||
                    drawing.sequenceCaptionsClear !== true ||
                    fragments.sequenceCaptionsClear === true) &&
                  preferNativeCandidate(
                    { ...drawing.geometry, ...drawing.placement },
                    { ...fragments.geometry, ...fragments.placement },
                  )
                ) {
                  drawing = fragments;
                  profile = "compact";
                }
              } catch (error) {
                if (request.signal?.aborted) throw error;
              }
            }
          }
          // Keep every established fragment candidate. A separate ordinary-type
          // trial prepares only the keyword tabs; changing participant widths
          // here can remove a safe A5 layout before its captions are measured.
          if (
            print &&
            paper &&
            type === "sequenceDiagram" &&
            fit !== "fixed" &&
            paddingPx === undefined &&
            source.length <= 8192 &&
            initialTextCount <= 96 &&
            drawing.geometry &&
            drawing.placement &&
            drawing.sequenceTabInsets &&
            drawing.placement.smallestTextPt !== undefined &&
            drawing.placement.smallestTextPt <=
              Math.max(
                print.nodeSizePx,
                print.edgeSizePx,
                print.headingSizePx,
              ) *
                0.75 *
                paper.plannedScale +
                0.1 &&
            drawing.sequenceTabInsets.minimumInsetPx *
              drawing.placement.scale *
              0.75 <
              drawing.placement.smallestTextPt * 0.2
          ) {
            considered++;
            try {
              const padded = await drawSequenceCandidate(
                drawing,
                true,
                true,
                source,
                "compact",
                "fragments",
                undefined,
                undefined,
                true,
              );
              if (
                padded.geometry &&
                padded.placement &&
                safeSequenceColumns(drawing, padded) &&
                safeRepairedSequenceCandidate(drawing, padded) &&
                safeSequenceCaptionRefinement(drawing, padded) &&
                preferSequenceTabCandidate(
                  {
                    ...drawing.geometry,
                    ...drawing.placement,
                    tabs: drawing.sequenceTabInsets,
                  },
                  {
                    ...padded.geometry,
                    ...padded.placement,
                    tabs: padded.sequenceTabInsets,
                  },
                )
              ) {
                drawing = padded;
                profile = "compact";
              }
            } catch (error) {
              if (request.signal?.aborted) throw error;
            }
          }
          // An authored caption keeps its native offset. Compare spare node
          // spacing, and an unconfigured pair's row arrangement, as a separate
          // trial. A failed or non-fitting alternative retains every prior one.
          if (
            print &&
            paper &&
            type === "C4Container" &&
            fit !== "fixed" &&
            paddingPx === undefined &&
            drawing.geometry?.c4Audit?.complete &&
            drawing.geometry.c4Audit.captionNodeContacts > 0 &&
            drawing.placement
          ) {
            for (const plan of c4AuthoredCaptionCandidates(source)) {
              const previousGeometry = drawing.geometry,
                previousPlacement = drawing.placement;
              if (!previousGeometry || !previousPlacement) break;
              considered++;
              try {
                const candidate = await draw(
                  false,
                  false,
                  plan.displaySource,
                  "compact",
                  "standard",
                  undefined,
                  undefined,
                  false,
                  plan,
                );
                if (
                  candidate.geometry &&
                  candidate.placement &&
                  candidate.c4AuthoredFinal &&
                  c4AuthoredCandidateFits(
                    previousPlacement.smallestTextPt,
                    candidate.smallestTextPt,
                    candidate.viewBox,
                    paper,
                    request.minFontSizePt,
                  ) &&
                  preferNativeCandidate(
                    { ...previousGeometry, ...previousPlacement },
                    { ...candidate.geometry, ...candidate.placement },
                  )
                ) {
                  drawing = candidate;
                  profile = "compact";
                  if (!candidate.geometry.c4Audit?.captionNodeContacts) break;
                }
              } catch (error) {
                if (request.signal?.aborted) throw error;
              }
            }
          }
          // Direction is an explicit permission, separate from fitting. Render
          // one perpendicular root direction at most; all nested directions and
          // relation statements remain byte-identical in the display copy.
          if (
            print &&
            paper &&
            fit !== "fixed" &&
            orientation === "auto" &&
            directionCandidate &&
            drawing.geometry &&
            drawing.placement &&
            drawing.geometry.textCount <= 96 &&
            (drawing.placement.scale < paper.plannedScale * 0.98 ||
              (drawing.geometry.overlappingLabels ?? 0) > 0 ||
              (drawing.geometry.overfullLabels ?? 0) > 0)
          ) {
            considered++;
            orientationStatus = "compared";
            try {
              const rotated = await draw(true, true, directionCandidate.source);
              if (
                rotated.geometry &&
                rotated.placement &&
                preferNativeCandidate(
                  {
                    ...drawing.geometry,
                    ...drawing.placement,
                    smallestTextPt: comparisonTextPt(drawing),
                  },
                  {
                    ...rotated.geometry,
                    ...rotated.placement,
                    smallestTextPt: comparisonTextPt(rotated),
                  },
                  type === "classDiagram" &&
                    paddingPx !== undefined &&
                    hasExplicitClassPadding(drawing.svg) &&
                    hasExplicitClassPadding(rotated.svg)
                    ? {
                        baseFits: drawing.placement.scale >= paper.plannedScale,
                        candidateFits:
                          rotated.placement.scale >= paper.plannedScale,
                      }
                    : undefined,
                )
              ) {
                drawing = rotated;
                profile = "compact";
                selectedDirection = directionCandidate.selected;
              }
            } catch (error) {
              if (request.signal?.aborted) throw error;
              orientationStatus = "candidate-unavailable";
            }
          }
          // Preserve the established compact/direction alternatives as a fallback.
          // A final ER candidate spends spare width on attribute descriptions,
          // using the direction already selected. Its tie-break never shrinks text.
          if (
            print &&
            paper &&
            type === "erDiagram" &&
            fit !== "fixed" &&
            source.length <= 8192 &&
            initialTextCount <= 96 &&
            drawing.geometry &&
            drawing.placement &&
            (drawing.geometry.commentCount ?? 0) > 0 &&
            ((drawing.geometry.extraCommentLines ?? 0) > 0 ||
              drawing.placement.scale < paper.plannedScale * 0.98)
          ) {
            try {
              const displaySource =
                directionCandidate &&
                selectedDirection === directionCandidate.selected
                  ? directionCandidate.source
                  : source;
              const measure = canvasMeasure(document);
              const measureComment = (text: string) =>
                measure(text, {
                  family: print.nodeFont,
                  size: print.nodeSizePx,
                });
              const width = paper.widthPt / (0.75 * paper.plannedScale);
              const hasAlternative =
                erCommentCandidate(
                  displaySource,
                  width,
                  measureComment,
                  "readable",
                ) !==
                erCommentCandidate(
                  displaySource,
                  width,
                  measureComment,
                  "compact",
                );
              if (hasAlternative) {
                considered++;
                const readable = await draw(
                  true,
                  true,
                  displaySource,
                  "readable",
                );
                if (
                  readable.geometry &&
                  readable.placement &&
                  preferNativeCandidate(
                    { ...drawing.geometry, ...drawing.placement },
                    { ...readable.geometry, ...readable.placement },
                  )
                ) {
                  drawing = readable;
                  profile = "compact";
                }
              }
            } catch (error) {
              if (request.signal?.aborted) throw error;
            }
          }
          // One unconnected plain table may spend unused body width on its
          // comments. Keep every preceding candidate as a fallback, and adopt
          // this additional render only for measured shorter, safer output.
          if (
            print &&
            paper &&
            type === "erDiagram" &&
            fit !== "fixed" &&
            paddingPx === undefined &&
            trials.length < 5 &&
            drawing.geometry &&
            drawing.placement &&
            (drawing.geometry.extraCommentLines ?? 0) > 0
          ) {
            try {
              const displaySource =
                directionCandidate &&
                selectedDirection === directionCandidate.selected
                  ? directionCandidate.source
                  : source;
              const measure = canvasMeasure(document);
              const measureComment = (text: string) =>
                measure(text, {
                  family: print.nodeFont,
                  size: print.nodeSizePx,
                });
              const width = paper.widthPt / (0.75 * paper.plannedScale);
              const proposed = erCommentCandidate(
                displaySource,
                width,
                measureComment,
                "single-table",
              );
              if (
                proposed !== displaySource &&
                proposed !==
                  erCommentCandidate(
                    displaySource,
                    width,
                    measureComment,
                    "readable",
                  )
              ) {
                considered++;
                const spacious = await draw(
                  true,
                  true,
                  displaySource,
                  "single-table",
                );
                if (
                  spacious.geometry &&
                  spacious.placement &&
                  spacious.placement.scale >= paper.plannedScale - 0.0001 &&
                  spacious.placement.heightPt <
                    drawing.placement.heightPt - 0.5 &&
                  (spacious.geometry.extraCommentLines ?? Infinity) <
                    (drawing.geometry.extraCommentLines ?? 0) &&
                  (spacious.placement.smallestTextPt ?? 0) >=
                    (drawing.placement.smallestTextPt ?? Infinity) - 0.0001 &&
                  preferNativeCandidate(
                    { ...drawing.geometry, ...drawing.placement },
                    { ...spacious.geometry, ...spacious.placement },
                  )
                ) {
                  drawing = spacious;
                  profile = "compact";
                }
              }
            } catch (error) {
              if (request.signal?.aborted) throw error;
            }
          }
          // The current native state renderer may use ELK. Its spacing options
          // differ from Dagre's. Compare one public Dagre layout for a bounded
          // flat diagram when existing alternatives remain cramped or their
          // matched labels still have broken words / narrow Japanese columns.
          if (
            print &&
            paper &&
            stateAlternative &&
            initialTextCount <= 96 &&
            drawing.geometry?.stateAudit?.complete &&
            drawing.placement &&
            (drawing.placement.scale < paper.plannedScale * 0.98 ||
              stateLabelsNeedRoom(drawing.geometry.readability))
          ) {
            considered++;
            try {
              const displaySource =
                directionCandidate &&
                selectedDirection === directionCandidate.selected
                  ? directionCandidate.source
                  : source;
              const candidate = await draw(
                true,
                true,
                displaySource,
                "compact",
                "standard",
                "dagre",
              );
              if (
                candidate.geometry &&
                candidate.placement &&
                safeStateAlternative(
                  drawing.geometry.stateAudit,
                  candidate.geometry.stateAudit,
                ) &&
                preferNativeCandidate(
                  { ...drawing.geometry, ...drawing.placement },
                  { ...candidate.geometry, ...candidate.placement },
                )
              ) {
                drawing = candidate;
                profile = "compact";
                stateLayout = "dagre";
              }
            } catch (error) {
              if (request.signal?.aborted) throw error;
            }
          }
          // Mermaid sizes journey cells, states and bare entities without
          // looking at their words. Only a chosen drawing that broke one is
          // compared with the same drawing in wider boxes; type may not fall
          // below its floor.
          if (
            print &&
            paper &&
            fit !== "fixed" &&
            (type === "journey" ||
              type === "erDiagram" ||
              type === "stateDiagram-v2")
          ) {
            try {
              const labels = await nativeWordLabels(api, type, source);
              const broken = (candidate: typeof drawing) =>
                brokenLabelWords(
                  drawnLines(
                    new DOMParser().parseFromString(
                      candidate.svg,
                      "image/svg+xml",
                    ).documentElement,
                  ),
                  labels?.labels ?? [],
                );
              const [compact, ...rest] = drawing.profileArguments;
              // Mermaid's own sizes come first. Then the boxes may be as wide as
              // the least permitted type size leaves room for.
              const { scale, smallestTextPt } = drawing.placement ?? {};
              const floor =
                scale && smallestTextPt
                  ? (scale * (minFontSizePt ?? 8)) / smallestTextPt
                  : Infinity;
              const densities = compact ? [true] : [false, true];
              const roomy = floor < paper.plannedScale;
              for (const [dense, fitted] of [
                ...densities.map((dense) => [dense, false]),
                ...(roomy ? densities.map((dense) => [dense, true]) : []),
              ]) {
                const before = broken(drawing);
                if (!before) break;
                wideLabels = labels;
                wideScale = fitted ? floor : undefined;
                considered++;
                const candidate = await draw(dense, ...rest);
                const after = broken(candidate) ?? before;
                if (
                  after < before &&
                  // A drawing that would be refused returns only with every
                  // word whole.
                  (!after || !overflowPt(drawing)) &&
                  overflowPt(candidate) <= overflowPt(drawing) &&
                  (type !== "stateDiagram-v2" ||
                    safeStateAlternative(
                      drawing.geometry?.stateAudit,
                      candidate.geometry?.stateAudit,
                    )) &&
                  keepsNativeQuality(drawing, candidate, minFontSizePt ?? 8)
                ) {
                  drawing = candidate;
                  if (dense) profile = "compact";
                }
              }
            } catch (error) {
              if (request.signal?.aborted) throw error;
            } finally {
              wideLabels = undefined;
              wideScale = undefined;
            }
          }
          const { svg, viewBox, smallestTextPt, placement, geometry } = drawing;
          if (drawing.erSourceMidpointApplied)
            continuationMidpoint?.onSelected();
          if (drawing.stockSectionlessShaft)
            onSelectedStockSectionlessShaft?.();
          return {
            svg,
            viewBox,
            smallestTextPt,
            ...(placement &&
              geometry && {
                paperLayout: {
                  ...placement,
                  // Recovery re-normalizes the same native render. Its trial
                  // records the declined repair without another provider call.
                  considered: trials.length,
                  trials: trials.map((trial, index) => ({
                    ...trial,
                    selected: index === drawing.trialIndex,
                  })),
                  profile,
                  ...(erRankPolicy !== "separate" && {
                    erRankPolicy,
                    erStaggeredApplied: drawing.erStaggeredApplied,
                  }),
                  ...(stateLayout && { stateLayout }),
                  ...(geometry.stateAudit && {
                    stateGeometry: {
                      complete: geometry.stateAudit.complete,
                      nodeOverlaps: geometry.stateAudit.nodeOverlaps,
                      edgeCrossings: geometry.stateAudit.edgeCrossings,
                      edgeNodeCrossings: geometry.stateAudit.edgeNodeCrossings,
                    },
                  }),
                  overlappingLabels: geometry.overlappingLabels,
                  outsideLabels: geometry.outsideLabels,
                  overfullLabels: geometry.overfullLabels ?? 0,
                  ...(geometry.readability && {
                    readability: geometry.readability,
                  }),
                  ...(geometry.extraCommentLines !== undefined && {
                    extraCommentLines: geometry.extraCommentLines,
                  }),
                  ...(geometry.c4Audit && { c4Geometry: geometry.c4Audit }),
                  ...(supportsNativeOrientation(type) && {
                    orientationPolicy: orientation,
                    orientationStatus,
                    sourceDirection: directionCandidate?.original,
                    selectedDirection,
                  }),
                },
              }),
          };
        } finally {
          measureFace?.remove();
          holder.remove();
          if (prior) api.initialize(prior);
        }
      });
    const result = await abortable(queued, request.signal);
    return {
      ok: true,
      diagramType: type,
      ...result,
    };
  } catch (error) {
    return {
      ok: false,
      diagnostics: [
        error instanceof EngineError
          ? error.diagnostic
          : {
              code: "engine-error",
              path: "engine",
              message: error instanceof Error ? error.message : String(error),
            },
      ],
    };
  }
}
