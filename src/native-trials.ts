import type { C4GeometryAudit } from "./c4-geometry";
import type { ErWidthBudget } from "./native-er-width-budget";
import type { NativeLabelReadabilityAudit } from "./native-label-readability";
import type { StateGeometryAudit } from "./native-state-geometry";
import type { PaperInput } from "./paper";

export type NativeTrialStrategy =
  | "standard"
  | "compact"
  | "wrapped"
  | "direction"
  | "er-readable"
  | "er-single-table-width"
  | "state-layout"
  | "sequence-fragments"
  | "sequence-tab-padding"
  | "c4-authored-captions"
  | "whole-words";

/** Measured alternatives for one manuscript and one paper. The hypothetical
 * fit text is a comparison value; the final output also enforces font and rule
 * minima, so a selected alternative can still carry a paper diagnostic. */
export interface NativeCandidateTrial {
  strategy: NativeTrialStrategy;
  selected: boolean;
  rendered: boolean;
  /** Natural physical size at the host's planned scale, before fitting. */
  widthPt?: number;
  heightPt?: number;
  fitsAtPlannedScale?: boolean;
  /** Smallest text if uniformly scaled to both body dimensions. */
  fitSmallestTextPt?: number;
  outsideLabels?: number;
  overlappingLabels?: number | null;
  overfullLabels?: number;
  /** Available only when the relevant bounded geometry audit completed. */
  contacts?: number;
  /** State edge pairs that intersect or share an interior segment. */
  crossings?: number;
  /** Automatic breaks inside words; absent when source matching is incomplete. */
  wordSplits?: number;
  /** Labels with at least three unintended consecutive single-character rows. */
  stackedLabels?: number;
  /** Optional caption repair was declined; this profile retains the original
   * native SVG under its established normalization rules, without rerendering. */
  sequenceCaptionRepairRejected?: boolean;
  /** A source-matched refused ER allocator trial at its measured type and host
   * scale. This is not a lower bound for every possible presentation or the
   * selected SVG. Absence means that no complete explanation was collected. */
  erWidthBudget?: ErWidthBudget;
}

export function describeNativeTrial(
  strategy: NativeTrialStrategy,
  viewBox: [number, number, number, number],
  measured: {
    smallestTextPt?: number;
    outsideLabels: number;
    overlappingLabels: number | null;
    overfullLabels?: number;
    c4Audit?: C4GeometryAudit;
    stateAudit?: StateGeometryAudit;
    readability?: NativeLabelReadabilityAudit;
  },
  paper: PaperInput,
): NativeCandidateTrial {
  const widthPt = viewBox[2] * 0.75 * paper.plannedScale,
    heightPt = viewBox[3] * 0.75 * paper.plannedScale;
  return {
    strategy,
    selected: false,
    rendered: true,
    widthPt,
    heightPt,
    fitsAtPlannedScale: widthPt <= paper.widthPt && heightPt <= paper.heightPt,
    fitSmallestTextPt: measured.smallestTextPt,
    outsideLabels: measured.outsideLabels,
    overlappingLabels: measured.overlappingLabels,
    overfullLabels: measured.overfullLabels ?? 0,
    ...(measured.readability?.complete && {
      wordSplits: measured.readability.wordSplits,
      stackedLabels: measured.readability.stackedLabels,
    }),
    ...(measured.stateAudit?.complete && {
      crossings: measured.stateAudit.edgeCrossings,
      contacts:
        measured.stateAudit.nodeOverlaps +
        measured.stateAudit.edgeNodeCrossings,
    }),
    ...(measured.c4Audit?.complete && {
      contacts:
        measured.c4Audit.captionFrameContacts +
        measured.c4Audit.captionHeadingContacts +
        measured.c4Audit.captionNodeContacts +
        measured.c4Audit.headingNodeContacts +
        measured.c4Audit.relationNodeCrossings,
    }),
  };
}
