/** Distances are measured from the centreline of each printed rule. */
export const cylinderCapRadius = (fontSize: number, strokeWidth: number) =>
  Math.max(fontSize * 0.48, strokeWidth * 0.85);
export const subroutineRailInset = (fontSize: number, strokeWidth: number) =>
  Math.max(fontSize * 0.45, 2 * strokeWidth);

/** How far the pointed sides of a hexagon reach beyond its flat top and bottom.
 * Mermaid takes a quarter of the height. The limit for a tall, narrow box
 * keeps the usual spread of ports on the flat part. */
export const hexagonSlant = (width: number, height: number) =>
  Math.min(height / 4, width / 6);

/** The narrowest hexagon that holds every row of the padded text. */
export function hexagonWidth(
  paddedWidth: number,
  labelHeight: number,
  height: number,
) {
  return Math.min(
    paddedWidth + labelHeight / 2,
    paddedWidth / (1 - labelHeight / (3 * height)),
  );
}

/** The slanted side that a horizontal or vertical port ray meets: how steeply
 * it falls back, and its distance from the centre. Flat sides have no slope. */
export function hexagonSide(
  width: number,
  height: number,
  across: boolean,
  offset: number,
) {
  const slant = hexagonSlant(width, height);
  if (across) {
    const slope = (2 * slant) / height;
    return { slope, depth: width / 2 - slope * offset };
  }
  const beyond = offset - (width / 2 - slant);
  if (beyond <= 0) return { slope: 0, depth: height / 2 };
  const slope = height / (2 * slant);
  return { slope, depth: height / 2 - slope * beyond };
}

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
