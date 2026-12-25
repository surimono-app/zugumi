import type { EdgeFinish } from "../theme/types";

/** Fonts and geometry in this module always use pre-placement CSS pixels. */
export interface PrintFont {
  family: string;
  size: number;
}
export type PaperFoldWhen = "overflow" | "elongated";
export type PaperFold = "off" | "auto" | "linear" | "branches";
export type PaperFoldStyle = "auto" | "snake" | "return";
export type FoldStyle = Exclude<PaperFoldStyle, "auto">;
export interface PaperLayoutOptions {
  /** Only the public render pipeline enables physical font adaptation. */
  fitPolicy?: {
    mode: "auto" | "fixed";
    ptPerPx: number;
    minBodyPt: number;
    minEdgePt: number;
    lockPadding: boolean;
    lockedFontSizes?: Record<"node" | "edge" | "heading", boolean>;
    paginateHeight: boolean;
  };
  /** Measured maximum line length for automatic wrapping; user line breaks remain intact. */
  lineEm?: number;
  /** Candidate for short, branching diagrams with adequate paper space. */
  balanceBranches?: boolean;
  /** Use spare paper for a long unbroken word while retaining each explicit width limit. */
  keepWords?: boolean;
  /** Hold every Latin word in one piece where the page has room. Set only for
   * the candidates tried after the usual layout has broken a word. */
  wholeWords?: boolean;
  /** Stack fitting connected frames if one of their words is broken. */
  foldForWords?: boolean;
  paperFold?: PaperFold;
  paperFoldWhen?: PaperFoldWhen;
  paperFoldStyle?: PaperFoldStyle;
  paperFoldLanes?: number;
  paperWidth: number;
  paperHeight: number;
  /** Spend available vertical space on rank gaps when the caller requests it. */
  fillPaperHeight?: boolean;
  node: PrintFont;
  edge: PrintFont;
  heading: PrintFont;
  paddingX: number;
  paddingY: number;
  edgePadding?: number;
  strokeWidth: number;
  ink: string;
  stroke: string;
  paper: string;
  headerFill: string;
  accent: string;
  headerStyle: "band" | "tab" | "outline";
  nodeFill?: string;
  edgeFinish?: EdgeFinish;
}
export type TextMeasure = (text: string, font: PrintFont) => number;
export type Direction = "TB" | "BT" | "LR" | "RL";
export type Shape =
  | "rect"
  | "rounded"
  | "diamond"
  | "stadium"
  | "circle"
  | "cylinder"
  | "subroutine"
  | "hexagon";
export type Marker = "none" | "arrow_point" | "arrow_circle" | "arrow_cross";

export interface OfficialNode {
  id: string;
  label?: string;
  labelType?: string;
  shape?: string;
  parentId?: string | null;
  isGroup?: boolean;
  dir?: string | null;
  cssStyles?: string[];
  cssCompiledStyles?: string[];
  link?: string | null;
  haveCallback?: boolean;
  tooltip?: string | null;
  img?: string | null;
  icon?: string | null;
  /** Room for one edge between the boxes of a divided row; never drawn. */
  passage?: true;
}
export interface OfficialEdge {
  id: string;
  start?: string;
  end?: string;
  label?: string;
  labelType?: string;
  arrowTypeStart?: string;
  arrowTypeEnd?: string;
  thickness?: string;
  pattern?: string;
  stroke?: string;
  cssCompiledStyles?: string[];
  style?: string[];
  animate?: boolean;
  minlen?: number;
}
export interface RankBound {
  id: string;
  start: string;
  end: string;
  minLength: number;
  /** Leaves the order within the ranks to the edges. */
  ranksOnly?: true;
}
export interface OfficialGraph {
  nodes: OfficialNode[];
  edges: OfficialEdge[];
  direction?: string;
  diagramId?: string;
  /** Ranks without an edge between them, for the rows of a divided one. */
  rankBounds?: RankBound[];
}
export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}
export interface Point {
  x: number;
  y: number;
}
export interface Label {
  lines: string[];
  width: number;
  height: number;
  lineHeight: number;
  font: PrintFont;
}
export interface NodePaint {
  fill: string;
  stroke: string;
  color: string;
  strokeWidth: number;
}
export interface MeasuredNode {
  id: string;
  parent?: string;
  shape: Shape;
  label: Label;
  paint: NodePaint;
  width: number;
  height: number;
  /** The narrowest box around the label's longest Latin word. */
  wholeWordWidth?: number;
}
export interface MeasuredGroup {
  id: string;
  parent?: string;
  direction: Direction;
  label: Label;
  paint: NodePaint;
}
export interface MeasuredEdge {
  id: string;
  start: string;
  end: string;
  stroke: "normal" | "dotted" | "thick";
  arrowStart: Marker;
  arrowEnd: Marker;
  label?: Label;
  minLength: number;
}
export interface MeasuredGraph {
  /** For a folded row of frames, order its destinations by their real upstream ports. */
  framePortOrder?: ReadonlyMap<string, number>;
  /** Keep other shafts away from printed markers on a crowded frame-fold retry. */
  protectMarkers?: boolean;
  /** Optional ordering constraints for a compact revision-loop trial or for
   * the rows of a divided one; never draw these as edges. */
  foldRankBounds?: RankBound[];
  direction: Direction;
  nodes: MeasuredNode[];
  groups: MeasuredGroup[];
  edges: MeasuredEdge[];
}
export interface PlacedNode extends MeasuredNode, Point {}
export interface PlacedGroup extends MeasuredGroup, Box {
  headingBox: Box;
}
export interface PlacedEdge extends MeasuredEdge {
  points: Point[];
  /** Distance along the first or last shaft from the shape contact to the marker tip. */
  startMarkerInset?: number;
  endMarkerInset?: number;
  labelBox?: Box;
}
export function printMarkerSize(strokeWidth: number) {
  return Math.max(5, strokeWidth * 5.5);
}
export type FitStrategy =
  | "original"
  | "rewrap"
  | "compact"
  | "balanced-type"
  | "minimum-type"
  | "compact-width"
  | "compact-height"
  | "roomier"
  | "refined-type"
  | "whole-words"
  | "whole-word-rows"
  | "whole-word-frames"
  | "peer-rows"
  | "balanced-branches";
export interface FitTrial {
  strategy: FitStrategy;
  fits: boolean;
  bodyPt: number;
  score: number;
  crossings: number;
  contacts: number;
  bends: number;
  /** Forward edges making a substantial detour beyond their endpoints. */
  detours: number;
  lanes: number;
  wordSplits: number;
}
export interface FitAssessment extends FitTrial {
  /** Automatic breaks inside Latin words or numbers alone. */
  latinSplits: number;
  smallestTextPt: number;
  crampedNodes: number;
  singleGlyphLines: number;
  overviewScale: number;
  shortApproaches: number;
  scoreParts: Record<
    | "overflow"
    | "typography"
    | "wrapping"
    | "routing"
    | "proportions"
    | "turns",
    number
  >;
}
export interface PrintLayout {
  printFit?: FitAssessment & {
    candidates: number;
    /** Successfully composed pages in evaluation order. Failed optional trials have no score. */
    trials: (FitTrial & { selected: boolean })[];
  };
  /** Weakly connected components composed independently, then packed on one sheet. */
  componentArrangement?: {
    components: number;
    style: FoldStyle;
    lanes: number;
    axis: "rows" | "columns";
  };
  /** Independent outer frames moved as rigid panels. Internal paths and directions are unchanged. */
  frameArrangement?: {
    frames: number;
    lanes: number;
    axis: "rows" | "columns";
  };
  /** Present only when the opt-in fold fits the complete manuscript. */
  fold?: {
    /** Each lane contains a complete rank of connected outer frames. */
    frameRanks?: true;
    lanes: number;
    axis: "rows" | "columns";
    branchBlocks: number;
    cycleBlocks: number;
    style: FoldStyle;
  };
  markerSize: number;
  width: number;
  height: number;
  direction: Direction;
  nodes: PlacedNode[];
  groups: PlacedGroup[];
  edges: PlacedEdge[];
}
export class PaperLayoutError extends Error {
  constructor(
    public readonly code: string,
    public readonly path: string,
    message: string,
  ) {
    super(message);
    this.name = "PaperLayoutError";
  }
}
export function directionOf(value: string | undefined | null): Direction {
  if (value === "TD" || !value) return "TB";
  if (value === "TB" || value === "BT" || value === "LR" || value === "RL")
    return value;
  throw new PaperLayoutError(
    "unsupported-direction",
    "direction",
    `配置方向 ${value} を印刷向け方式で扱えません。`,
  );
}
export function horizontal(direction: Direction) {
  return direction === "LR" || direction === "RL";
}
