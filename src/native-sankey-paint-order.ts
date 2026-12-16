import {
  canPaintStockA5,
  type StockA5PaintContext,
} from "./native-stock-a5-paint";

const svgNamespace = "http://www.w3.org/2000/svg";

export function canRaiseSankeyLabels(options: StockA5PaintContext) {
  return (
    options.type === "sankey-beta" &&
    canPaintStockA5(options, /^sankey(?:-beta)?$/u)
  );
}

function stockElement(
  node: Element | undefined,
  tag: string,
  className?: string,
) {
  return (
    node !== undefined &&
    node.namespaceURI === svgNamespace &&
    node.localName === tag &&
    (className === undefined || node.getAttribute("class") === className) &&
    ["style", "filter", "mask", "clip-path", "opacity"].every(
      (name) => !node.hasAttribute(name),
    )
  );
}

/** Only the stock D3 layout: the last sibling is the translucent ribbon
 * group. Move the original text group without recreating any text or path. */
export function raiseStockSankeyLabelLayer(root: Element) {
  if (
    !stockElement(root, "svg") ||
    root.getAttribute("aria-roledescription") !== "sankey" ||
    root.getAttribute("fill")?.replace(/\s/gu, "") !== "rgb(32,35,38)" ||
    root.children.length !== 5 ||
    root.querySelector("parsererror,style,[style],mask,clipPath,filter")
  )
    return false;
  const [paper, spacer, nodes, labels, links] = [...root.children];
  if (
    !stockElement(paper, "rect") ||
    paper.getAttribute("data-zg-role") !== "paper" ||
    !stockElement(spacer, "g") ||
    spacer.hasAttribute("class") ||
    spacer.childNodes.length !== 0 ||
    !stockElement(nodes, "g", "nodes") ||
    !stockElement(labels, "g", "node-labels") ||
    !stockElement(links, "g", "links") ||
    labels.hasAttribute("transform") ||
    labels.hasAttribute("fill") ||
    labels.hasAttribute("stroke") ||
    links.hasAttribute("transform") ||
    links.getAttribute("fill") !== "none" ||
    links.getAttribute("stroke-opacity") !== "0.5" ||
    labels.children.length < 2 ||
    labels.children.length > 32 ||
    nodes.children.length !== labels.children.length ||
    links.children.length < 1 ||
    links.children.length > 64 ||
    [...nodes.children].some((node) => !stockElement(node, "g", "node")) ||
    [...labels.children].some(
      (label) =>
        !stockElement(label, "text") ||
        label.getAttribute("data-zg-role") !== "node" ||
        label.getAttribute("dy") !== "0em" ||
        ["fill", "stroke", "transform"].some((key) =>
          label.hasAttribute(key),
        ) ||
        label.children.length !== 0 ||
        !label.textContent?.trim(),
    )
  )
    return false;
  for (const link of links.children) {
    if (!stockElement(link, "g", "link") || link.children.length !== 2)
      return false;
    const [gradient, path] = [...link.children];
    const id = gradient.getAttribute("id");
    if (
      !stockElement(gradient, "linearGradient") ||
      !id ||
      !stockElement(path, "path") ||
      !path.hasAttribute("d") ||
      path.getAttribute("stroke") !== `url(#${id})`
    )
      return false;
  }
  root.append(labels);
  return true;
}

/** Paint only the checked standalone SVG. Layout and placement metadata
 * describe canonical pre-paint geometry. Anonymous sample paths are report
 * identifiers, so recollecting them from reordered paint would rename them.
 * Ineligible or structurally different results keep their exact input bytes. */
export function applyStockSankeyPaintOrder(
  svg: string,
  options: StockA5PaintContext,
) {
  if (!canRaiseSankeyLabels(options)) return svg;
  const doc = new DOMParser().parseFromString(svg, "image/svg+xml");
  return raiseStockSankeyLabelLayer(doc.documentElement)
    ? new XMLSerializer().serializeToString(doc.documentElement)
    : svg;
}
