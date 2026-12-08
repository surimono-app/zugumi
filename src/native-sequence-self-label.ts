import { sequenceHeightSelfCurve } from "./native-sequence-height";
import type { SequenceMessageBox } from "./native-sequence-message-clearance";

/** An adjacent message label follows the mean of its two participant shifts,
 * while its arrowhead follows one endpoint. Preserve a previously clear
 * horizontal separation when their painted vertical extents overlap. */
export function sequenceSelfMarkerGap(
  gap: number,
  label: SequenceMessageBox,
  marker: SequenceMessageBox,
  side: "left" | "right",
): number | undefined {
  if (
    ![gap, ...Object.values(label), ...Object.values(marker)].every(
      Number.isFinite,
    ) ||
    gap <= 0 ||
    label.left >= label.right ||
    label.top >= label.bottom ||
    marker.left > marker.right ||
    marker.top > marker.bottom ||
    !["left", "right"].includes(side)
  )
    return;
  if (label.top >= marker.bottom - 0.01 || label.bottom <= marker.top + 0.01)
    return 0;
  const clear =
    side === "left" ? label.left - marker.right : marker.left - label.right;
  if (clear < -0.01) return 0;
  return Math.max(0, gap - 2 * (clear - 0.25));
}

/** Height compaction translates complete event rows vertically. Such a
 * translation leaves horizontal layout independent; scaling, rotation and
 * horizontal translations do not have that property. */
export function sequenceSelfTimeShift(transform: string): number | undefined {
  const match =
    /^translate\(\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)\s*[, ]\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)\s*\)$/iu.exec(
      transform,
    );
  if (!match) return;
  const x = Number(match[1]),
    y = Number(match[2]);
  if (x !== 0 || !Number.isFinite(y) || y > 0 || y < -1e7) return;
  return y;
}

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
  if (first > 0)
    left = Math.max(
      left,
      planned[first - 1] +
        Math.min(
          frame.left - centers[first - 1],
          (planned[first] - planned[first - 1]) / 2,
          2.25,
        ),
    );
  if (last < centers.length - 1)
    right = Math.min(
      right,
      planned[last + 1] -
        Math.min(
          centers[last + 1] - frame.right,
          (planned[last + 1] - planned[last]) / 2,
          2.25,
        ),
    );
  if (left >= planned[first] || right <= planned[last] || left >= right) return;
  return { left, right };
}

/** Keep a source-bound self call's event endpoints and label time coordinates.
 * A wider cubic gives its unchanged, whole-word label a visible loop beneath
 * its centre. When needed, its two control excursions can contract within the
 * existing event band. Marker definitions are retained; the return tangent
 * follows the new curve. The caller must verify the final painted marker,
 * neighbouring participant, frame membership and complete label clearance. */
export function sequenceSelfCurveForLabel(
  path: string,
  labelWidth: number,
  minimumTop?: number,
): string | undefined {
  if (
    !Number.isFinite(labelWidth) ||
    labelWidth <= 0 ||
    labelWidth > 2048 ||
    !sequenceHeightSelfCurve(path) ||
    (minimumTop !== undefined && !Number.isFinite(minimumTop))
  )
    return;
  const values = path
    .match(/[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?/giu)
    ?.map(Number);
  if (values?.length !== 8) return;
  // Equal control X coordinates put the maximum excursion at t=1/2,
  // three quarters of that control distance. Leave room for label/line ink.
  const control = Math.max(values[2], values[0] + (labelWidth / 2 + 6) / 0.75);
  // A small-type label may sit closer to the loop's upward control point than
  // the visible-ink clearance permits. Flatten the two excursions together,
  // preserving both event endpoints inside the same measured time band.
  if (minimumTop !== undefined && minimumTop > values[1]) return;
  const top = Math.max(values[3], minimumTop ?? values[3]);
  const bottom = Math.max(values[7], values[5] - (top - values[3]));
  if (control === values[2] && top === values[3]) return path;
  return `M ${values[0]},${values[1]} C ${control},${top} ${control},${bottom} ${values[6]},${values[7]}`;
}
