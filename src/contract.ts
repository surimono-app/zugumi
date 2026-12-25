import type { Engine, MermaidInstance } from "./engines/types";
import type {
  PaperFold,
  PaperFoldStyle,
  PaperFoldWhen,
  PrintLayout,
} from "./layout/types";
import type { NativeOrientation } from "./native-orientation";
import type { NativeLayout } from "./native-print";
import type { PaperInput, Placement } from "./paper";
import type {
  AppearanceOptions,
  Diagnostic,
  FontMap,
  Mode,
  ResolvedTheme,
  SourceStyle,
} from "./theme";
import type { GlyphCoverage } from "./theme/glyphs";
/** Lengths here are intrinsic pt. placement.samples reports effective sizes after scaling. */
export interface AppliedAppearance {
  text: { role: string; family: string; color: string; sizePt: number }[];
  rules: { role: string; color: string; widthPt: number; dash: string }[];
}
export interface DiagramRequest {
  source: string;
  /** Read print hints in standalone Mermaid preamble comments. Defaults to true. */
  useManuscriptOptions?: boolean;
  engine?: Engine;
  mermaid?: MermaidInstance;
  theme?: unknown;
  /** Explicit visual choices; omissions inherit the selected theme. */
  appearance?: AppearanceOptions;
  paper?: PaperInput;
  /** Space vertical print ranks toward the available height while preserving ink sizes. */
  fillPaperHeight?: boolean;
  /** Try alternate line lengths, spacing and type sizes when the actual text block overflows. */
  paperFit?: "auto" | "fixed";
  /** Opt in to a perpendicular direction candidate for class, state and ER diagrams.
   * The original source and nested directions stay intact. Default: preserve. */
  nativeOrientation?: NativeOrientation;
  /** Print ER only. Opt in to vertically separated, overlapping horizontal
   * ranges for a bounded plain LR branch. staggered supports three tables;
   * staggered-continuation supports four with the original upper branch
   * continuing to a terminal table. Experimental staggered-lower-continuation
   * requires the original lower child instead. Default: separate ranks. Fixed layout
   * and explicit padding retain their established drawing. */
  erRankPolicy?:
    | "separate"
    | "staggered"
    | "staggered-continuation"
    | "staggered-lower-continuation";
  /** Lower bound for automatic changes to body and heading text at final physical size (7–12 pt). */
  minFontSizePt?: number;
  /** Print engine only. Auto folds overflow and elongated flows, preserving closed fork/join sections. */
  paperFold?: PaperFold;
  /** The host's preference for flowcharts whose manuscript says nothing about
   * folding. paperFold, any authored folding hint and fixed fitting win over it. */
  defaultPaperFold?: PaperFold;
  /** Optionally rebalance a slender chart even when the straight original fits. */
  paperFoldWhen?: PaperFoldWhen;
  /** Alternate the reading direction, return to the beginning of each lane, or compare both. */
  paperFoldStyle?: PaperFoldStyle;
  /** Request exactly this many lanes (an integer of at least two) even if the chart already fits. */
  paperFoldLanes?: number;
  mode?: Mode;
  signal?: AbortSignal;
  fallbacks?: readonly Engine[];
  /** An exact host-provided inventory. Suppresses discovery and additionalFonts. */
  availableFonts?: readonly string[];
  /** Loaded FontFace families to combine with discovered local theme and author faces. */
  additionalFonts?: readonly string[];
  /** Optional native coverage check for the exact local face and label. */
  checkGlyphs?: GlyphCoverage;
  allowFontFallback?: boolean;
  /** Allow an identified styling difference in viewing mode. */
  allowThemeDifferences?: readonly string[];
  /** Show a complete diagram at natural size when the page cannot contain it. */
  allowOverflow?: boolean;
  /** Provide the complete height-overflowing diagram to a host that will
   * paginate it. The host must check its actual strips before accepting proof. */
  allowVerticalPagination?: boolean;
}
export type DiagramResult =
  | { ok: false; source: string; diagnostics: Diagnostic[] }
  | {
      ok: true;
      source: string;
      svg: string;
      engine: Engine;
      requestedEngine: Engine;
      diagnostics: Diagnostic[];
      theme: { id: string; version: string };
      fonts: FontMap<string>;
      viewBox: [number, number, number, number];
      paper: PaperInput;
      placement: Placement;
      minimums: ResolvedTheme["minimums"];
      fits: boolean;
      /** Observed styles in the standalone SVG, after original author overrides. */
      appearance: AppliedAppearance;
      sourceStyles: SourceStyle[];
      layout?: PrintLayout;
      nativeLayout?: NativeLayout;
    };
