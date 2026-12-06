const SVG_NAMESPACE = "http://www.w3.org/2000/svg";

/** Only a measured class node can opt out of later automatic shrinking.
 * Manuscript text and non-rendered SVG metadata cannot grant that behavior. */
export function hasExplicitClassPadding(source: string): boolean {
  const document = new DOMParser().parseFromString(source, "image/svg+xml");
  const svg = document.documentElement;
  if (
    svg.localName !== "svg" ||
    svg.namespaceURI !== SVG_NAMESPACE ||
    document.querySelector("parsererror")
  )
    return false;
  return [...svg.querySelectorAll("g.node")].some(
    (node) =>
      node.namespaceURI === SVG_NAMESPACE &&
      node.getAttribute("data-zg-class-reflow") === "true" &&
      node.getAttribute("data-zg-class-padding") === "explicit" &&
      !node.closest("defs, symbol, foreignObject, metadata, title, desc"),
  );
}
