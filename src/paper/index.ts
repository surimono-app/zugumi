import type { Diagnostic, Result } from "../theme/types.ts";

export interface Dimensions {
  widthPt: number;
  heightPt: number;
}
export interface PaperInput extends Dimensions {
  plannedScale: number;
}
export interface PrintSample {
  path: string;
  kind: "edge" | "rule";
  /** Intrinsic length in pt before applying either scale. */
  pt: number;
}
export interface Placement {
  before: Dimensions;
  after: Dimensions;
  plannedScale: number;
  additionalScale: number;
  totalScale: number;
  samples: (PrintSample & { effectivePt: number })[];
}
export type Minimums = { edgePt: number; rulePt: number };

export const mmToPt = (mm: number) => (mm * 72) / 25.4;
export const ptToMm = (pt: number) => (pt * 25.4) / 72;
export const ptToCssPx = (pt: number) => (pt * 96) / 72;
export const cssPxToPt = (px: number) => (px * 72) / 96;

const positive = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value) && value > 0;

function invalid(diagnostics: Diagnostic[], path: string) {
  diagnostics.push({
    code: "paper.invalid",
    path,
    message: "正の有限値を指定してください。",
  });
}

/** Use the host-provided final text area as-is, including its own rounding. */
export function resolvePaper(input: unknown): Result<PaperInput> {
  if (!input || typeof input !== "object" || Array.isArray(input)) {
    return {
      ok: false,
      diagnostics: [
        {
          code: "paper.invalid",
          path: "paper",
          message: "本文領域をptで指定してください。",
        },
      ],
    };
  }
  const record = input as Record<string, unknown>;
  const diagnostics: Diagnostic[] = [];
  const { widthPt, heightPt } = record;
  const plannedScale = Object.hasOwn(record, "plannedScale")
    ? record.plannedScale
    : 1;
  if (!positive(widthPt)) invalid(diagnostics, "paper.widthPt");
  if (!positive(heightPt)) invalid(diagnostics, "paper.heightPt");
  if (!positive(plannedScale)) invalid(diagnostics, "paper.plannedScale");
  if (!positive(widthPt) || !positive(heightPt) || !positive(plannedScale)) {
    return { ok: false, diagnostics };
  }
  return { ok: true, value: { widthPt, heightPt, plannedScale } };
}

export function paperPreset(
  size: "A4" | "A5",
  marginMm = 15,
  plannedScale = 1,
): PaperInput {
  if (size !== "A4" && size !== "A5")
    throw new RangeError("対応する用紙はA4縦・A5縦です。");
  const [width, height] = size === "A4" ? [210, 297] : [148, 210];
  if (!Number.isFinite(marginMm) || marginMm < 0 || marginMm * 2 >= width) {
    throw new RangeError(
      "余白を引いた本文領域が正になるようmmで指定してください。",
    );
  }
  if (!positive(plannedScale))
    throw new RangeError("予定倍率は正の有限値で指定してください。");
  return {
    widthPt: mmToPt(width - 2 * marginMm),
    heightPt: mmToPt(height - 2 * marginMm),
    plannedScale,
  };
}

// Ignore only floating-point rounding at the magnitude of the actual measurements.
export const below = (actual: number, minimum: number) =>
  actual < minimum &&
  minimum - actual > Number.EPSILON * 8 * Math.max(actual, minimum);

/** Re-use actual SVG measurements when checking an extra imposition or fitting scale. */
export function inspectPlacement(
  input: PaperInput,
  intrinsic: Dimensions,
  samples: readonly PrintSample[],
  minimums: Minimums,
  additionalScale = 1,
): Result<Placement> {
  const paper = resolvePaper(input);
  if (!paper.ok) return paper;
  const { plannedScale } = paper.value;
  const diagnostics: Diagnostic[] = [];
  const totalScale = plannedScale * additionalScale;
  if (!positive(additionalScale)) invalid(diagnostics, "additionalScale");
  else if (!positive(totalScale)) invalid(diagnostics, "totalScale");
  for (const key of ["widthPt", "heightPt"] as const) {
    if (!positive(intrinsic?.[key])) invalid(diagnostics, `intrinsic.${key}`);
  }
  for (const key of ["edgePt", "rulePt"] as const) {
    if (!positive(minimums?.[key])) invalid(diagnostics, `minimums.${key}`);
  }
  if (!Array.isArray(samples)) invalid(diagnostics, "samples");
  if (diagnostics.length) return { ok: false, diagnostics };

  const after = {
    widthPt: intrinsic.widthPt * totalScale,
    heightPt: intrinsic.heightPt * totalScale,
  };
  for (const key of ["widthPt", "heightPt"] as const) {
    if (!positive(after[key])) invalid(diagnostics, `after.${key}`);
    else if (below(paper.value[key], after[key])) {
      diagnostics.push({
        code: "paper.overflow",
        path: `paper.${key}`,
        expected: paper.value[key],
        actual: after[key],
        message: `配置の${key === "widthPt" ? "幅" : "高さ"}は ${ptToMm(after[key]).toFixed(1)} mm、本文は ${ptToMm(paper.value[key]).toFixed(1)} mmです。超過は ${ptToMm(after[key] - paper.value[key]).toFixed(1)} mmです。`,
      });
    }
  }
  const measured: Placement["samples"] = [];
  for (const [i, sample] of samples.entries()) {
    const path =
      typeof sample?.path === "string" && sample.path
        ? sample.path
        : `samples[${i}]`;
    if (
      !sample ||
      (sample.kind !== "edge" && sample.kind !== "rule") ||
      !positive(sample.pt)
    ) {
      invalid(diagnostics, path);
      continue;
    }
    const effectivePt = sample.pt * totalScale;
    const minimum = sample.kind === "edge" ? minimums.edgePt : minimums.rulePt;
    if (!positive(effectivePt)) invalid(diagnostics, path);
    else if (below(effectivePt, minimum)) {
      diagnostics.push({
        code: "paper.below-minimum",
        path,
        expected: minimum,
        actual: effectivePt,
        message: `仕上がり${effectivePt.toFixed(3)} ptが下限${minimum} ptを下回ります。`,
      });
    }
    measured.push({ ...sample, effectivePt });
  }
  if (diagnostics.length) return { ok: false, diagnostics };
  return {
    ok: true,
    value: {
      before: { ...intrinsic },
      after,
      plannedScale,
      additionalScale,
      totalScale,
      samples: measured,
    },
  };
}
