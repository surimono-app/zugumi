import { type PaperInput, paperPreset } from "./paper";
import { defaults } from "./theme/presets";
import { fontRoles, type ResolvedTheme } from "./theme/types";

const svgNamespace = "http://www.w3.org/2000/svg";
const a5 = paperPreset("A5");

interface SankeyPaintOrderContext {
  type: string;
  source: string;
  engine: string;
  automatic: boolean;
  explicitAppearance: boolean;
  paper: PaperInput;
  theme: ResolvedTheme;
}

function sameProperties(actual: object, expected: object) {
  return (
    Object.keys(actual).length === Object.keys(expected).length &&
    Object.entries(expected).every(
      ([key, value]) => Reflect.get(actual, key) === value,
    )
  );
}

function stockTheme(theme: ResolvedTheme) {
  return (
    theme.schemaVersion === defaults.schemaVersion &&
    theme.id === defaults.id &&
    theme.version === defaults.version &&
    theme.edgeFinish === defaults.edgeFinish &&
    theme.groupHeader === defaults.groupHeader &&
    theme.requiredProperties.length === 0 &&
    sameProperties(theme.sizes, defaults.sizes) &&
    sameProperties(theme.colors, defaults.colors) &&
    sameProperties(theme.minimums, defaults.minimums) &&
    fontRoles.every((role) => {
      const faces = theme.fonts[role];
      return (
        faces.length === defaults.fonts[role].length &&
        faces.every((face, i) => face === defaults.fonts[role][i])
      );
    })
  );
}

export function canRaiseSankeyLabels(options: SankeyPaintOrderContext) {
  const header = options.source
    .split(/\r?\n/u)
    .map((line) => line.trim())
    .find((line) => line && !line.startsWith("%%"));
  return (
    options.type === "sankey-beta" &&
    options.engine === "print" &&
    options.automatic &&
    !options.explicitAppearance &&
    sameProperties(options.paper, a5) &&
    stockTheme(options.theme) &&
    /^sankey(?:-beta)?$/u.test(header ?? "") &&
    !/^\s*---\s*$|%%\{|<\/?[a-z]|^\s*(?:classDef|class|cssClass|style|linkStyle)\s/imu.test(
      options.source,
    )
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
  options: SankeyPaintOrderContext,
) {
  if (!canRaiseSankeyLabels(options)) return svg;
  const doc = new DOMParser().parseFromString(svg, "image/svg+xml");
  return raiseStockSankeyLabelLayer(doc.documentElement)
    ? new XMLSerializer().serializeToString(doc.documentElement)
    : svg;
}
