import type { C4GeometryAudit } from "./c4-geometry";
import type { NativeLabelReadabilityAudit } from "./native-label-readability";
import { lessNarrowSequenceCaptions } from "./native-sequence-reading";
import {
  type StateGeometryAudit,
  safeStateAlternative,
} from "./native-state-geometry";
import { lessNarrowStateLabels } from "./native-state-reading";
import { cssPxToPt, type PaperInput } from "./paper";

type ViewBox = [number, number, number, number];

export interface NativePlacement {
  widthPt: number;
  heightPt: number;
  /** Total scale from the natural SVG to the chosen body area. */
  scale: number;
  smallestTextPt?: number;
}

export function nativePlacement(
  viewBox: ViewBox,
  smallestTextPt: number | undefined,
  paper: PaperInput,
): NativePlacement {
  const width = cssPxToPt(viewBox[2]);
  const height = cssPxToPt(viewBox[3]);
  const scale = Math.min(
    paper.plannedScale,
    paper.widthPt / width,
    paper.heightPt / height,
  );
  return {
    widthPt: width * scale,
    heightPt: height * scale,
    scale,
    smallestTextPt:
      smallestTextPt === undefined ? undefined : smallestTextPt * scale,
  };
}

interface TextBox {
  left: number;
  right: number;
  top: number;
  bottom: number;
  owner: SVGTextElement;
}
interface InkGeometry {
  outsideLabels: number;
  overfullLabels?: number;
  /** Null when the label-pair audit was skipped for a dense drawing. */
  overlappingLabels: number | null;
  textCount: number;
  textKey: string;
  /** Explicit continuation rows in ER attribute descriptions. */
  extraCommentLines?: number;
  /** ER descriptions present, including ones that remain on a single line. */
  commentCount?: number;
  c4Audit?: C4GeometryAudit;
  stateAudit?: StateGeometryAudit;
  readability?: NativeLabelReadabilityAudit;
  /** A Japanese condition repaired against ink still uses at least four rows. */
  sequenceCaptionsCrowded?: boolean;
}

/** Whether two SVG text owners are runs of the same logical native label. */
export function sameNativeLabel(
  a: SVGTextElement,
  b: SVGTextElement,
  nativeType?: string,
) {
  if (a === b) return true;
  if (
    nativeType !== "sequenceDiagram" ||
    !a.matches("text.actor") ||
    !b.matches("text.actor")
  )
    return false;
  const participant = a.closest("g[data-et='participant'][data-id]");
  if (
    !participant ||
    participant !== b.closest("g[data-et='participant'][data-id]")
  )
    return false;
  // Mermaid emits one <text> per authored line at a shared label anchor.
  // Keep a mirrored bottom label, other participants and messages distinct.
  const x = a.getAttribute("x"),
    y = a.getAttribute("y");
  return (
    x !== null &&
    y !== null &&
    x === b.getAttribute("x") &&
    y === b.getAttribute("y") &&
    a.getAttribute("transform") === b.getAttribute("transform")
  );
}

/** Measure each painted run in the same CSS pixel space as the SVG viewport.
 * Count substantial overlaps between *different* labels; adjacent runs of a
 * single multiline label are part of one owner. Coordinates are only used to
 * compare two layouts of the same picture. */
export function nativeLabelGeometry(
  svg: SVGSVGElement,
  nativeType?: string,
): InkGeometry {
  const view = svg.viewBox.baseVal;
  const matrix = svg.getScreenCTM();
  const frame = matrix && new DOMRect(view.x, view.y, view.width, view.height);
  const origin =
    frame && new DOMPoint(frame.left, frame.top).matrixTransform(matrix);
  const end =
    frame && new DOMPoint(frame.right, frame.bottom).matrixTransform(matrix);
  const text = new Set<SVGTextElement>();
  const outside = new Set<SVGTextElement>();
  const boxes: TextBox[] = [];
  for (const el of svg.querySelectorAll<SVGTextElement | SVGTSpanElement>(
    "text,tspan",
  )) {
    if (
      !Array.from(el.childNodes).some(
        (n) => n.nodeType === Node.TEXT_NODE && n.textContent?.trim(),
      )
    )
      continue;
    const owner = el.closest("text");
    if (!owner || owner.closest("defs")) continue;
    const rect = el.getBoundingClientRect();
    if (
      rect.width <= 0 ||
      rect.height <= 0 ||
      getComputedStyle(el).visibility === "hidden"
    )
      continue;
    text.add(owner);
    if (
      origin &&
      end &&
      (rect.left < origin.x - 1 ||
        rect.top < origin.y - 1 ||
        rect.right > end.x + 1 ||
        rect.bottom > end.y + 1)
    )
      outside.add(owner);
    boxes.push({
      left: rect.left,
      right: rect.right,
      top: rect.top,
      bottom: rect.bottom,
      owner,
    });
  }
  boxes.sort((a, b) => a.left - b.left);
  let overlapping = 0;
  // Very large manuscripts use the native profile without exploring a second
  // profile. Avoid quadratic geometry work even for 1,000 coincident labels.
  if (boxes.length <= 200)
    for (let i = 0; i < boxes.length; i++) {
      const a = boxes[i];
      for (let j = i + 1; j < boxes.length && boxes[j].left < a.right; j++) {
        const b = boxes[j];
        if (sameNativeLabel(a.owner, b.owner, nativeType)) continue;
        const dx = Math.min(a.right, b.right) - b.left;
        const dy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
        // Allow antialiasing, glyph bearings and adjacent lines' leading.
        if (
          dx > 1 &&
          dy > 2 &&
          dx * dy >
            0.1 *
              Math.min(
                (a.right - a.left) * (a.bottom - a.top),
                (b.right - b.left) * (b.bottom - b.top),
              )
        )
          overlapping++;
      }
    }
  // Treemap can generate a complete value but suppress its paint on a small
  // tile. Keep that value in the meaning check so a taller candidate may make
  // it readable. It does not contribute a visible box, overlap or text count.
  if (nativeType === "treemap-beta")
    for (const hidden of svg.querySelectorAll<SVGTextElement>(
      'text[data-zg-overfull="chart-hidden"]',
    ))
      if (!hidden.closest("defs") && hidden.textContent?.trim())
        text.add(hidden);
  return {
    outsideLabels: outside.size,
    overfullLabels: svg.querySelectorAll("[data-zg-overfull]").length,
    overlappingLabels: boxes.length > 200 ? null : overlapping,
    textCount: boxes.length,
    // Sequence renderers emit one <text> per visual line. Their DOM order is
    // the semantic actor/message order, so inserted line breaks must retain
    // the same concatenated text. Calendar ticks are generated presentation;
    // Gantt task names and section labels still participate in this proof.
    textKey: JSON.stringify(
      nativeType === "sequenceDiagram"
        ? [...text].map((el) => el.textContent?.replace(/\s+/gu, "")).join("")
        : [...text]
            .filter(
              (el) => nativeType !== "gantt" || !el.closest(".grid .tick"),
            )
            .map((el) => el.textContent?.replace(/\s+/gu, ""))
            .sort(),
    ),
  };
}

export function preferNativeCandidate(
  base: InkGeometry & Pick<NativePlacement, "smallestTextPt">,
  compact: InkGeometry & Pick<NativePlacement, "smallestTextPt">,
  sameSizeFit?: { baseFits: boolean; candidateFits: boolean },
): boolean {
  const c4Fields = [
    "captionFrameContacts",
    "captionHeadingContacts",
    "captionNodeContacts",
    "headingNodeContacts",
    "relationNodeCrossings",
  ] as const;
  const baseC4 = base.c4Audit,
    candidateC4 = compact.c4Audit;
  const c4Safe =
    !baseC4 ||
    (baseC4.complete &&
      candidateC4?.complete &&
      c4Fields.every((field) => candidateC4[field] <= baseC4[field]));
  const lessC4Interference =
    baseC4?.complete === true &&
    candidateC4?.complete === true &&
    c4Fields.some((field) => candidateC4[field] < baseC4[field]);
  const lessInterference =
    compact.outsideLabels < base.outsideLabels ||
    (compact.overfullLabels ?? 0) < (base.overfullLabels ?? 0) ||
    (compact.overlappingLabels ?? Infinity) < (base.overlappingLabels ?? 0);
  const lessCommentWrapping =
    base.extraCommentLines !== undefined &&
    compact.extraCommentLines !== undefined &&
    compact.extraCommentLines < base.extraCommentLines;
  const baseReading = base.readability,
    candidateReading = compact.readability;
  const comparableReading =
    baseReading?.complete === true &&
    candidateReading?.complete === true &&
    baseReading.signature === candidateReading.signature;
  // A larger font cannot compensate for a new broken word or a one-letter
  // column. An unknown audit remains unknown and earns no quality benefit.
  const readingSafe =
    baseReading?.complete !== true ||
    (comparableReading &&
      candidateReading.wordSplits <= baseReading.wordSplits &&
      candidateReading.stackedLabels <= baseReading.stackedLabels);
  const lessReadingDamage =
    comparableReading &&
    (candidateReading.wordSplits < baseReading.wordSplits ||
      candidateReading.stackedLabels < baseReading.stackedLabels);
  const lessJapaneseWrapping =
    comparableReading &&
    safeStateAlternative(base.stateAudit, compact.stateAudit) &&
    lessNarrowStateLabels(baseReading, candidateReading);
  const lessJapaneseConditionWrapping =
    base.sequenceCaptionsCrowded === true &&
    comparableReading &&
    lessNarrowSequenceCaptions(baseReading, candidateReading);
  // Explicit padding can forbid uniform fitting. Its caller may prefer an
  // actually fitting layout at the same text size, after every quality gate.
  // Ordinary candidates retain the existing comparison when this is absent.
  const betterFit =
    sameSizeFit?.baseFits === false &&
    sameSizeFit.candidateFits === true &&
    Number.isFinite(base.smallestTextPt) &&
    Number.isFinite(compact.smallestTextPt);
  return (
    !!c4Safe &&
    readingSafe &&
    base.textCount <= 200 &&
    compact.textCount <= 200 &&
    base.textKey === compact.textKey &&
    compact.outsideLabels <= base.outsideLabels &&
    (compact.overfullLabels ?? 0) <= (base.overfullLabels ?? 0) &&
    base.overlappingLabels !== null &&
    compact.overlappingLabels !== null &&
    compact.overlappingLabels <= base.overlappingLabels &&
    compact.smallestTextPt !== undefined &&
    base.smallestTextPt !== undefined &&
    (compact.smallestTextPt > base.smallestTextPt + 0.15 ||
      (lessInterference &&
        compact.smallestTextPt >= base.smallestTextPt - 0.1) ||
      (lessCommentWrapping &&
        compact.smallestTextPt >= base.smallestTextPt - 0.0001) ||
      (lessC4Interference &&
        compact.smallestTextPt >= base.smallestTextPt - 0.0001) ||
      (lessReadingDamage &&
        compact.smallestTextPt >= base.smallestTextPt - 0.1) ||
      (lessJapaneseWrapping &&
        compact.smallestTextPt >= base.smallestTextPt - 0.0001) ||
      (lessJapaneseConditionWrapping &&
        compact.smallestTextPt >= base.smallestTextPt - 0.0001) ||
      (betterFit && compact.smallestTextPt >= base.smallestTextPt - 0.0001))
  );
}

/** Whether a candidate drawn for another reason keeps every label, adds no
 * interference and does not take the type below its floor. */
export function keepsNativeQuality(
  base: {
    geometry?: InkGeometry;
    placement?: Pick<NativePlacement, "smallestTextPt">;
  },
  candidate: typeof base,
  minimumPt: number,
): boolean {
  const before = base.geometry,
    after = candidate.geometry;
  if (!before || !after || before.textKey !== after.textKey) return false;
  const size = candidate.placement?.smallestTextPt ?? 0;
  return (
    after.outsideLabels <= before.outsideLabels &&
    (after.overfullLabels ?? 0) <= (before.overfullLabels ?? 0) &&
    before.overlappingLabels !== null &&
    after.overlappingLabels !== null &&
    after.overlappingLabels <= before.overlappingLabels &&
    size + 1e-5 >=
      Math.min(minimumPt, base.placement?.smallestTextPt ?? Infinity)
  );
}

/** Skip a caption-only render only when the existing comparison has no
 * remaining improvement axis. Ink clearance remains an acceptance gate; it
 * is not itself a reason for preferNativeCandidate to replace a drawing.
 * Unknown measurements retain the normal search. This bound does not apply
 * to trials already needed for paper fitting, word splitting or activations. */
export function sequenceCaptionRefinementCanImprove(
  base: InkGeometry & Pick<NativePlacement, "smallestTextPt">,
  maximumSmallestTextPt: number | undefined,
): boolean {
  if (
    base.smallestTextPt === undefined ||
    !Number.isFinite(base.smallestTextPt) ||
    maximumSmallestTextPt === undefined ||
    !Number.isFinite(maximumSmallestTextPt) ||
    maximumSmallestTextPt <= 0 ||
    base.readability?.complete !== true ||
    base.stateAudit !== undefined ||
    base.c4Audit !== undefined ||
    base.extraCommentLines !== undefined
  )
    return true;
  return (
    maximumSmallestTextPt > base.smallestTextPt + 0.15 ||
    base.outsideLabels !== 0 ||
    (base.overfullLabels ?? 0) !== 0 ||
    base.overlappingLabels !== 0 ||
    base.readability.wordSplits !== 0 ||
    base.readability.stackedLabels !== 0 ||
    base.sequenceCaptionsCrowded === true
  );
}
