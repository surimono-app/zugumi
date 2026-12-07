import { sequenceHeightSelfCurve } from "./native-sequence-height";

/** Keep a source-bound self call's event endpoints and all time coordinates.
 * A wider cubic gives its unchanged, whole-word label a visible loop beneath
 * its centre. Marker definitions are retained; the return tangent follows the
 * new horizontal excursion. The caller must verify the final painted marker,
 * neighbouring participant, frame membership and complete label clearance. */
export function sequenceSelfCurveForLabel(
  path: string,
  labelWidth: number,
): string | undefined {
  if (
    !Number.isFinite(labelWidth) ||
    labelWidth <= 0 ||
    labelWidth > 2048 ||
    !sequenceHeightSelfCurve(path)
  )
    return;
  const values = path
    .match(/[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?/giu)
    ?.map(Number);
  if (values?.length !== 8) return;
  // Equal control X coordinates put the maximum excursion at t=1/2,
  // three quarters of that control distance. Leave room for label/line ink.
  const control = values[0] + (labelWidth / 2 + 6) / 0.75;
  if (control <= values[2]) return path;
  return `M ${values[0]},${values[1]} C ${control},${values[3]} ${control},${values[5]} ${values[6]},${values[7]}`;
}
