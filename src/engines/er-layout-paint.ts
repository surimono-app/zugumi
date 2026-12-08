/** Geometric SVG boxes cannot certify ink affected by these paint effects.
 * An inline CSS transform can also override layout-owned SVG translations. */
function hasUnmeasuredPaint(element: SVGElement): boolean {
  const style = getComputedStyle(element);
  return Boolean(
    element.style.getPropertyValue("transform") ||
      style.filter !== "none" ||
      style.clipPath !== "none" ||
      (style.mask && style.mask !== "none") ||
      style.mixBlendMode !== "normal" ||
      style.vectorEffect !== "none" ||
      (style.textShadow && style.textShadow !== "none"),
  );
}

/** Non-inherited effects on a table or caption container also affect its ink.
 * Visit each affected ancestor once, stopping at this SVG. Unrelated marker
 * definitions and other unused descendants do not enter this layout audit. */
export function hasUnmeasuredErLayoutPaint(
  svg: SVGSVGElement,
  elements: Iterable<SVGElement>,
): boolean {
  const visited = new Set<SVGElement>();
  for (const element of elements) {
    let current: SVGElement | null = element;
    for (
      ;
      current && !visited.has(current);
      current = current.parentElement as SVGElement | null
    ) {
      if (
        current.namespaceURI !== svg.namespaceURI ||
        hasUnmeasuredPaint(current)
      )
        return true;
      visited.add(current);
      if (current === svg) break;
    }
    if (!current) return true;
  }
  return false;
}
