import { sequenceHeightSelfCurve } from "./native-sequence-height";

/** Moving a frame with its first/last member must not acquire a passive
 * neighbouring participant. Trim only the translated horizontal gutter, with
 * at most 2.25 native pixels reserved beside the outside participant. The SVG caller
 * still proves all final text/ink clearance and exact frame membership. */
export function sequenceSelfFrameBounds(
  frame: { left: number; right: number },
  centers: number[],
  planned: number[],
  members: number[],
): { left: number; right: number } | undefined {
  if (
    centers.length < 2 ||
    centers.length > 12 ||
    planned.length !== centers.length ||
    !members.length ||
    ![frame.left, frame.right, ...centers, ...planned].every(Number.isFinite) ||
    frame.left >= frame.right ||
    centers.some((x, i) => i > 0 && x <= centers[i - 1]) ||
    planned.some((x, i) => i > 0 && x <= planned[i - 1]) ||
    members.some(
      (i, n) =>
        !Number.isInteger(i) ||
        i < 0 ||
        i >= centers.length ||
        (n > 0 && i !== members[n - 1] + 1),
    )
  )
    return;
  const before = centers.flatMap((x, i) =>
    x > frame.left && x < frame.right ? [i] : [],
  );
  if (
    before.length !== members.length ||
    before.some((i, n) => i !== members[n])
  )
    return;
  const first = members[0],
    last = members[members.length - 1];
  let left = frame.left + planned[first] - centers[first];
  let right = frame.right + planned[last] - centers[last];
  if (first > 0 && left <= planned[first - 1])
    left =
      planned[first - 1] +
      Math.min(
        frame.left - centers[first - 1],
        (planned[first] - planned[first - 1]) / 2,
        2.25,
      );
  if (last < centers.length - 1 && right >= planned[last + 1])
    right =
      planned[last + 1] -
      Math.min(
        centers[last + 1] - frame.right,
        (planned[last + 1] - planned[last]) / 2,
        2.25,
      );
  if (left >= planned[first] || right <= planned[last] || left >= right) return;
  return { left, right };
}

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
