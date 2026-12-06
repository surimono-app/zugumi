/** Conservative ER paint bounds. They deliberately include the empty interior
 * of a cardinality glyph: a caption must not mask any part of its meaning. */
export interface ErBox {
  left: number;
  top: number;
  right: number;
  bottom: number;
}
export const erFiniteBox = (box: ErBox) =>
  [box.left, box.top, box.right, box.bottom].every(Number.isFinite) &&
  box.left <= box.right &&
  box.top <= box.bottom;
export const erBoxesTouch = (a: ErBox, b: ErBox, padding = 0) =>
  a.left < b.right + padding &&
  a.right > b.left - padding &&
  a.top < b.bottom + padding &&
  a.bottom > b.top - padding;
export const erBoxContains = (outer: ErBox, inner: ErBox) =>
  inner.left >= outer.left &&
  inner.right <= outer.right &&
  inner.top >= outer.top &&
  inner.bottom <= outer.bottom;
export function erUnion(boxes: ErBox[]): ErBox {
  return {
    left: Math.min(...boxes.map((box) => box.left)),
    top: Math.min(...boxes.map((box) => box.top)),
    right: Math.max(...boxes.map((box) => box.right)),
    bottom: Math.max(...boxes.map((box) => box.bottom)),
  };
}
export function erExpanded(box: ErBox, padding: number): ErBox {
  return {
    left: box.left - padding,
    top: box.top - padding,
    right: box.right + padding,
    bottom: box.bottom + padding,
  };
}
export function erCaptionShift(
  label: ErBox,
  protectedInk: ErBox[],
  obstacles: ErBox[],
  viewport: ErBox,
  clearance = 2,
  side: "above" | "below" | "either" = "either",
): number | undefined {
  if (
    !protectedInk.length ||
    !Number.isFinite(clearance) ||
    clearance <= 0 ||
    ![label, viewport, ...protectedInk, ...obstacles].every(erFiniteBox) ||
    !erBoxContains(viewport, label) ||
    !["above", "below", "either"].includes(side)
  )
    return;
  const band = erUnion(protectedInk);
  if (
    (side === "either" &&
      !protectedInk.some((marker) => erBoxesTouch(label, marker))) ||
    (side === "above" && label.bottom <= band.top) ||
    (side === "below" && label.top >= band.bottom)
  )
    return;
  const above = band.top - clearance - label.bottom;
  const below = band.bottom + clearance - label.top;
  const candidates =
    side === "above" ? [above] : side === "below" ? [below] : [above, below];
  for (const delta of candidates) {
    if (Math.abs(delta) < 1e-6) continue;
    const candidate = {
      ...label,
      top: label.top + delta,
      bottom: label.bottom + delta,
    };
    if (
      erBoxContains(viewport, candidate) &&
      ![...protectedInk, ...obstacles].some((box) =>
        erBoxesTouch(candidate, box, clearance - 1e-6),
      )
    )
      return delta;
  }
}
const number = String.raw`[+-]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][+-]?\d+)?`;
const pathToken = new RegExp(`[A-Za-z]|${number}`, "gu");
export function erPathTokens(path: string): string[] | undefined {
  if (!path || path.length > 8192) return;
  const tokens = path.match(pathToken);
  if (
    !tokens ||
    tokens.length > 512 ||
    path.replace(pathToken, "").replace(/[\s,]/gu, "") !== ""
  )
    return;
  return tokens;
}
export function erAbsoluteControlPoints(path: string) {
  const tokens = erPathTokens(path);
  if (tokens?.[0] !== "M") return;
  const points: { x: number; y: number }[] = [];
  for (let at = 0; at < tokens.length; ) {
    const command = tokens[at++];
    const length =
      command === "M" && points.length === 0
        ? 2
        : command === "L"
          ? 2
          : command === "Q"
            ? 4
            : command === "C"
              ? 6
              : 0;
    if (!length || at + length > tokens.length) return;
    for (let i = 0; i < length; i += 2) {
      const x = Number(tokens[at + i]),
        y = Number(tokens[at + i + 1]);
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      points.push({ x, y });
    }
    at += length;
  }
  if (points.length < 2) return;
  return points;
}

/** Accept only monotone, collinear absolute controls. Curved or relative paths
 * are never approximated to infer a marker tangent. */
export function erHorizontalEnds(
  path: string,
):
  | { start: { x: number; y: number }; end: { x: number; y: number } }
  | undefined {
  const points = erAbsoluteControlPoints(path);
  if (!points) return;
  const start = points[0],
    end = points[points.length - 1],
    sign = Math.sign(end.x - start.x);
  if (
    !sign ||
    Math.abs(end.x - start.x) < 1e-6 ||
    points.some(
      (p, i) =>
        Math.abs(p.y - start.y) > 1e-6 ||
        (i > 0 && (p.x - points[i - 1].x) * sign < -1e-6),
    )
  )
    return;
  return { start, end };
}

/** Two parallel table relationships may have a small rounded change of level
 * because their table heights differ. Accept only absolute controls monotone
 * in both axes, with horizontal tangents at both table sides. The Bezier
 * convex hull then stays inside the rectangle between the two endpoints. */
export function erMonotoneHorizontalEnds(path: string) {
  const points = erAbsoluteControlPoints(path);
  if (!points) return;
  const start = points[0],
    end = points[points.length - 1],
    dx = end.x - start.x,
    dy = end.y - start.y;
  if (!Number.isFinite(dx) || !Number.isFinite(dy) || Math.abs(dx) < 1e-6)
    return;
  const xSign = Math.sign(dx),
    ySign = Math.sign(dy);
  const first = points.find(
      (point) => Math.hypot(point.x - start.x, point.y - start.y) > 1e-6,
    ),
    last = [...points]
      .reverse()
      .find((point) => Math.hypot(point.x - end.x, point.y - end.y) > 1e-6);
  if (
    !first ||
    !last ||
    Math.abs(first.y - start.y) > 1e-6 ||
    Math.abs(last.y - end.y) > 1e-6 ||
    points.some(
      (point, index) =>
        (index > 0 && (point.x - points[index - 1].x) * xSign < -1e-6) ||
        (ySign === 0
          ? Math.abs(point.y - start.y) > 1e-6
          : index > 0 && (point.y - points[index - 1].y) * ySign < -1e-6),
    )
  )
    return;
  return { start, end };
}

/** Whether a horizontal route reaches text beyond its own opaque background. */
export function erRouteNeedsClearance(
  text: ErBox,
  route: ErBox,
  background?: ErBox,
): boolean {
  if (![text, route, ...(background ? [background] : [])].every(erFiniteBox))
    return false;
  const crossing = {
    left: Math.max(text.left, route.left),
    top: Math.max(text.top, route.top),
    right: Math.min(text.right, route.right),
    bottom: Math.min(text.bottom, route.bottom),
  };
  if (crossing.left >= crossing.right || crossing.top >= crossing.bottom)
    return false;
  return !background || !erBoxContains(background, crossing);
}
