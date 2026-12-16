import {
  canPaintStockA5,
  type StockA5PaintContext,
} from "./native-stock-a5-paint";

const svgNamespace = "http://www.w3.org/2000/svg";
const unexpectedPaint =
  "parsererror,style,[style],mask,clipPath,filter,svg svg," +
  "[filter],[mask],[clip-path],[opacity],[display]:not([display='block'])," +
  "[visibility]:not([visibility='visible'])";
const outlinePairs = [
  { original: "rgb(191,191,191)", stroke: "#303437", dash: "none" },
  { original: "rgb(159,165,169)", stroke: "#515a61", dash: "5 3" },
] as const;

export function canClarifyRadarSeries(options: StockA5PaintContext) {
  return (
    options.type === "radar-beta" &&
    canPaintStockA5(options, /^radar-beta$/u) &&
    options.source.split(/\r?\n/u).filter((line) => /^\s*curve\s/u.test(line))
      .length === 2
  );
}

function isTag(node: Element | undefined, name: string, cls?: string) {
  return (
    node !== undefined &&
    node.namespaceURI === svgNamespace &&
    node.localName === name &&
    (cls === undefined || node.getAttribute("class") === cls)
  );
}

function matchesStockSeriesPaint(
  node: Element,
  paint: (typeof outlinePairs)[number],
  role: string,
  width: string,
) {
  return (
    node.getAttribute("data-zg-rule") === role &&
    node.getAttribute("stroke")?.replace(/\s/gu, "") === paint.original &&
    node.getAttribute("fill")?.replace(/\s/gu, "") === paint.original &&
    node.getAttribute("fill-opacity") === "0.5" &&
    node.getAttribute("stroke-width") === width &&
    (node.getAttribute("stroke-dasharray") ?? "none") === "none" &&
    (node.getAttribute("stroke-opacity") ?? "1") === "1" &&
    ["transform", "pathLength", "vector-effect", "stroke-dashoffset"].every(
      (name) => !node.hasAttribute(name),
    )
  );
}

/** Keep native series data and translucent fills. Add two legible outline
 * codes in both the plot and its legend, without changing widths or geometry. */
export function clarifyStockRadarSeries(root: Element) {
  if (
    !isTag(root, "svg") ||
    root.getAttribute("aria-roledescription") !== "radar" ||
    root.getAttribute("fill")?.replace(/\s/gu, "") !== "rgb(32,35,38)" ||
    root.children.length !== 3 ||
    root.matches(unexpectedPaint) ||
    root.querySelector(unexpectedPaint)
  )
    return false;
  const [paper, spacer, plot] = [...root.children];
  if (
    !isTag(paper, "rect") ||
    paper.getAttribute("data-zg-role") !== "paper" ||
    paper.getAttribute("fill")?.replace(/\s/gu, "") !== "rgb(255,255,255)" ||
    !isTag(spacer, "g") ||
    spacer.children.length !== 0 ||
    !isTag(plot, "g") ||
    !/^translate\(-?[\d.]+, -?[\d.]+\)$/u.test(
      plot.getAttribute("transform") ?? "",
    ) ||
    plot.children.length < 9 ||
    plot.children.length > 48 ||
    plot.querySelectorAll('[class*="radarCurve-"]').length !== 2 ||
    plot.querySelectorAll('[class*="radarLegendBox-"]').length !== 2
  )
    return false;
  const [curve0, curve1, legend0, legend1, title] = [...plot.children].slice(
    -5,
  );
  if (!isTag(title, "text", "radarTitle")) return false;
  const curves = [curve0, curve1];
  const legends = [legend0, legend1];
  const matches: { curve: Element; box: Element; legend: string }[] = [];
  for (const [i, paint] of outlinePairs.entries()) {
    const curve = curves[i];
    const legend = legends[i];
    if (
      !isTag(curve, "path", `radarCurve-${i}`) ||
      !curve.getAttribute("d")?.trim() ||
      !matchesStockSeriesPaint(curve, paint, "line", "2px") ||
      !isTag(legend, "g") ||
      !/^translate\(-?[\d.]+, -?[\d.]+\)$/u.test(
        legend.getAttribute("transform") ?? "",
      ) ||
      legend.children.length !== 2
    )
      return false;
    const [box, text] = [...legend.children];
    const caption = text.textContent?.trim();
    if (
      !isTag(box, "rect", `radarLegendBox-${i}`) ||
      box.getAttribute("width") !== "12" ||
      box.getAttribute("height") !== "12" ||
      !matchesStockSeriesPaint(box, paint, "shape", "1px") ||
      !isTag(text, "text", "radarLegendText") ||
      text.children.length !== 0 ||
      !caption
    )
      return false;
    matches.push({ curve, box, legend: caption });
  }
  if (
    matches[0].legend === matches[1].legend ||
    curve0.getAttribute("d") === curve1.getAttribute("d")
  )
    return false;
  for (const [i, { curve, box }] of matches.entries()) {
    const { stroke, dash } = outlinePairs[i];
    for (const shape of [curve, box]) {
      shape.setAttribute("stroke", stroke);
      if (dash !== "none") shape.setAttribute("stroke-dasharray", dash);
    }
  }
  return true;
}

/** Run before placement readback so appearance reports the actual stroke. */
export function applyStockRadarAppearance(
  svg: string,
  options: StockA5PaintContext,
) {
  if (!canClarifyRadarSeries(options)) return svg;
  const root = new DOMParser().parseFromString(
    svg,
    "image/svg+xml",
  ).documentElement;
  return clarifyStockRadarSeries(root)
    ? new XMLSerializer().serializeToString(root)
    : svg;
}
