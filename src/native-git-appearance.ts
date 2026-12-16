import {
  canPaintStockA5,
  type StockA5PaintContext,
} from "./native-stock-a5-paint";
import { defaults } from "./theme/presets";

const namespace = "http://www.w3.org/2000/svg";
const grey = "rgb(191, 191, 191)";
const white = "rgb(255, 255, 255)";
const lanes = [grey, "rgb(159, 165, 169)", grey];
const plainCommand =
  /^(?:commit(?:\s+id:\s*"[^"]+")?|(?:checkout|branch)\s+[\w.-]+|merge\s+[\w.-]+(?:\s+id:\s*"[^"]+")?)$/u;

export function canOutlineGitCommits(options: StockA5PaintContext) {
  if (options.type !== "gitGraph" || !canPaintStockA5(options, /^gitGraph$/u))
    return false;
  const commands = options.source
    .split(/\r?\n/u)
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith("%%"));
  // Single release tags can already overlap their merge symbol. Leave all tags
  // and nonstandard marker kinds to the existing native layout.
  return (
    commands.length > 1 &&
    commands.length <= 128 &&
    commands.slice(1).every((line) => plainCommand.test(line))
  );
}

const railAttrs = new Set([
  "x1",
  "x2",
  "y1",
  "y2",
  "class",
  "data-zg-rule",
  "data-zg-native-scale",
  "stroke",
  "stroke-width",
  "stroke-dasharray",
  "baseline-shift",
]);
const paperAttrs = new Set([
  "x",
  "y",
  "width",
  "height",
  "data-zg-role",
  "fill",
  "font-size",
  "baseline-shift",
]);
function stockBackground(node: Element) {
  // Do not infer a stock graph from one swatch. A host may have changed only
  // a branch rail, its chip or the caption plate.
  const color = node.getAttribute("fill");
  const name = node.getAttribute("class");
  if (node.localName === "line")
    return (
      node.getAttributeNames().every((key) => railAttrs.has(key)) &&
      node.getAttribute("data-zg-rule") === "line" &&
      node.getAttribute("data-zg-native-scale") === "1" &&
      /^branch branch[012]$/u.test(name ?? "") &&
      node.getAttribute("stroke") === "rgb(48, 52, 55)" &&
      node.getAttribute("stroke-width") === "1px" &&
      node.getAttribute("stroke-dasharray") === "2px" &&
      color === null
    );
  if (node.hasAttribute("stroke") || node.hasAttribute("stroke-width"))
    return false;
  if (node.localName === "rect") {
    if (node.getAttribute("data-zg-role") === "paper") return color === white;
    if (name === "commit-label-bkg")
      return (
        color === "rgb(226, 228, 229)" && node.getAttribute("opacity") === "0.5"
      );
    const lane = /^branchLabelBkg label([012])$/u.exec(name ?? "");
    return !!lane && color === lanes[Number(lane[1])];
  }
  return (
    color === null ||
    (node.localName === "text" &&
      name === "commit-label" &&
      color === "rgb(29, 27, 26)")
  );
}

function stockDrawing(root: Element) {
  if (
    root.localName !== "svg" ||
    root.getAttribute("aria-roledescription") !== "gitGraph" ||
    root.getAttribute("fill") !== "rgb(32, 35, 38)" ||
    root.getAttribute("stroke") !== "none" ||
    root.getAttribute("stroke-width") !== "1px" ||
    root.getAttribute("stroke-dasharray") !== "none" ||
    root.getAttribute("stroke-dashoffset") !== "0px" ||
    root.getAttribute("stroke-linecap") !== "butt" ||
    root.getAttribute("stroke-linejoin") !== "miter" ||
    root.getAttribute("paint-order") !== "normal" ||
    root.hasAttribute("transform") ||
    ["marker-start", "marker-mid", "marker-end"].some(
      (name) => (root.getAttribute(name) ?? "none") !== "none",
    ) ||
    root.children.length !== 9
  )
    return false;
  const all = root.querySelectorAll("*");
  if (all.length >= 1024) return false;
  const parts = [...root.children];
  const [paper, spacer, defs, emptyBullets, emptyLabels] = parts;
  const [arrows, markers, labels] = parts.slice(6);
  if (
    paper.localName !== "rect" ||
    paper.getAttribute("data-zg-role") !== "paper" ||
    paper.children.length !== 0 ||
    paper.getAttributeNames().some((name) => !paperAttrs.has(name)) ||
    ["x", "y", "width", "height"]
      .map((k) => paper.getAttribute(k))
      .join(" ") !== root.getAttribute("viewBox") ||
    defs.localName !== "defs" ||
    [spacer, emptyBullets, emptyLabels].some(
      (node) => node.children.length !== 0,
    ) ||
    parts.some(
      (node) =>
        node !== paper &&
        node !== defs &&
        (node.localName !== "g" ||
          node
            .getAttributeNames()
            .some((name) => name !== "class" && name !== "baseline-shift")),
    ) ||
    emptyBullets.getAttribute("class") !== "commit-bullets" ||
    emptyLabels.getAttribute("class") !== "commit-labels" ||
    arrows.getAttribute("class") !== "commit-arrows" ||
    markers.getAttribute("class") !== "commit-bullets" ||
    labels.getAttribute("class") !== "commit-labels"
  )
    return false;
  const marks = new Set([...arrows.children, ...markers.children]);
  const rails = new Set(
    [...parts[5].children].filter((node) => node.localName === "line"),
  );
  if (!rails.size) return false;
  for (const node of [root, ...all]) {
    if (
      node.namespaceURI !== namespace ||
      (node !== paper && node.getAttribute("data-zg-role") === "paper") ||
      (node.localName === "line" && !rails.has(node)) ||
      node
        .getAttributeNames()
        .some((name) =>
          /^(?:style|filter|mask|clip-path|vector-effect|pathLength)$/u.test(
            name,
          ),
        ) ||
      (node.hasAttribute("opacity") &&
        !(
          node.localName === "rect" &&
          node.getAttribute("class") === "commit-label-bkg"
        )) ||
      (node.getAttribute("stroke-opacity") ?? "1") !== "1" ||
      (node.getAttribute("fill-opacity") ?? "1") !== "1" ||
      (node.getAttribute("visibility") ?? "visible") !== "visible" ||
      (node.getAttribute("display") ?? "block") !== "block"
    )
      return false;
    if (
      node !== root &&
      !marks.has(node) &&
      (!/^(?:rect|g|defs|linearGradient|stop|line|text|tspan)$/u.test(
        node.localName,
      ) ||
        !stockBackground(node))
    )
      return false;
  }
  return true;
}

const baseAttrs = [
  "baseline-shift",
  "class",
  "stroke",
  "fill",
  "stroke-width",
  "data-zg-rule",
  "data-zg-native-scale",
];
const circleAttrs = new Set([...baseAttrs, "cx", "cy", "r"]);
const pathAttrs = new Set([...baseAttrs, "d", "stroke-linecap"]);
function plainShape(node: Element, kind: "circle" | "path", paint: string) {
  const circle = kind === "circle";
  const known = circle ? circleAttrs : pathAttrs;
  return (
    node.localName === kind &&
    node.children.length === 0 &&
    node.getAttribute("data-zg-native-scale") === "1" &&
    node.getAttribute("data-zg-rule") === (circle ? "shape" : "line") &&
    node.getAttribute("stroke") === paint &&
    node.getAttribute("fill") === (circle ? paint : "none") &&
    node.getAttribute("stroke-width") === (circle ? "1px" : "8px") &&
    node.getAttributeNames().every((name) => known.has(name))
  );
}

// The stock paths run left to right, either straight or with one quarter
// turn. Prove both ends extend beyond the radius, not just a nearby crossing.
function endpoints(d: string) {
  const parts = d.split(" ");
  const x = Number(parts[1]),
    y = Number(parts[2]),
    u = Number(parts.at(-2)),
    v = Number(parts.at(-1));
  if (![x, y, u, v].every(Number.isSafeInteger) || u - x < 50) return;
  if (y !== v && Math.abs(y - v) < 50) return;
  const start = `${x} ${y}`,
    end = `${u} ${v}`;
  let turn = "";
  if (y < v) turn = `L ${x} ${v - 20} A 20 20, 0, 0, 0, ${x + 20} ${v} `;
  if (y > v) turn = `L ${u - 20} ${y} A 20 20, 0, 0, 0, ${u} ${y - 20} `;
  if (d === `M ${start} ${turn}L ${end}`) return [start, end];
}

/** Only existing outer strokes lost against a same-colour connector. Keep
 * branch colours, white merge centres, paths and all ink extents intact. */
export function outlineGitCommits(root: Element) {
  if (!stockDrawing(root)) return false;
  const arrows = root.children[6],
    markers = root.children[7];
  const positions = new Map<string, Element>();
  let previous: Element | undefined;
  for (const node of markers.children) {
    const name = node.getAttribute("class") ?? "";
    const point = `${node.getAttribute("cx")} ${node.getAttribute("cy")}`;
    if (node.getAttribute("r") === "6") {
      if (
        !previous ||
        positions.get(point) !== previous ||
        name !==
          previous
            .getAttribute("class")
            ?.replace(/^commit /u, "commit commit-merge ") ||
        !plainShape(node, "circle", white)
      )
        return false;
      previous = undefined;
      continue;
    }
    const lane = /^commit [^\s]+ commit([012])$/u.exec(name);
    if (
      !lane ||
      node.getAttribute("r") !== "10" ||
      positions.has(point) ||
      !plainShape(node, "circle", lanes[Number(lane[1])])
    )
      return false;
    positions.set(point, node);
    previous = node;
  }
  const matches = new Set<Element>();
  for (const arrow of arrows.children) {
    const lane = /^arrow arrow([012])$/u.exec(
      arrow.getAttribute("class") ?? "",
    );
    const ends = endpoints(arrow.getAttribute("d") ?? "");
    if (
      !lane ||
      !ends ||
      arrow.getAttribute("stroke-linecap") !== "round" ||
      !plainShape(arrow, "path", lanes[Number(lane[1])])
    )
      return false;
    for (const end of ends) {
      const marker = positions.get(end);
      if (!marker) return false;
      if (marker.getAttribute("fill") === arrow.getAttribute("stroke"))
        matches.add(marker);
    }
  }
  for (const node of matches) node.setAttribute("stroke", defaults.colors.rule);
  return matches.size > 0;
}

export function applyStockGitAppearance(
  svg: string,
  options: StockA5PaintContext,
) {
  if (!canOutlineGitCommits(options)) return svg;
  const root = new DOMParser().parseFromString(
    svg,
    "image/svg+xml",
  ).documentElement;
  return outlineGitCommits(root)
    ? new XMLSerializer().serializeToString(root)
    : svg;
}
