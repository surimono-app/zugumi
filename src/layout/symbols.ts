/** Distances are measured from the centreline of each printed rule. */
export const cylinderCapRadius = (fontSize: number, strokeWidth: number) =>
  Math.max(fontSize * 0.48, strokeWidth * 0.85);
export const subroutineRailInset = (fontSize: number, strokeWidth: number) =>
  Math.max(fontSize * 0.45, 2 * strokeWidth);

/** Distance from the centre to the printed silhouette along a horizontal or
 * vertical port ray. The top/bottom are half ellipses, joined by straight sides. */
export function cylinderPortDepth(
  width: number,
  height: number,
  cap: number,
  across: boolean,
  offset: number,
  strokeRadius: number,
) {
  if (across && offset <= height / 2 - cap) return width / 2 + strokeRadius;
  const major = across ? width / 2 : cap,
    minor = across ? cap : width / 2;
  const cross = across ? offset - (height / 2 - cap) : offset;
  const along = across ? 0 : height / 2 - cap;
  const root = Math.sqrt(Math.max(0, 1 - (cross / minor) ** 2));
  // The tangent bounds the protrusion of a local thick stroke at an oblique
  // port. The apex of the painted contour bounds the possible extension.
  const slope = (major * cross) / (minor * minor * Math.max(root, 1e-6));
  return (
    along +
    Math.min(
      major + strokeRadius,
      major * root + strokeRadius * Math.hypot(1, slope),
    )
  );
}
