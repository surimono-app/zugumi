import { EngineError } from "./types";

const svgNS = "http://www.w3.org/2000/svg";

/** Journey emits equivalent HTML and SVG alternatives in a switch. Only move the
 * SVG branch when both contain the same label. Importing the HTML is unnecessary. */
export function useJourneySvgLabels(root: Element) {
  for (const branch of root.querySelectorAll("switch")) {
    const [html, text] = branch.children;
    if (
      branch.namespaceURI !== svgNS ||
      branch.children.length !== 2 ||
      branch.attributes.length !== 0 ||
      html.localName !== "foreignObject" ||
      text.localName !== "text" ||
      html.namespaceURI !== svgNS ||
      text.namespaceURI !== svgNS ||
      html.textContent?.trim() !== text.textContent?.trim()
    )
      throw new EngineError(
        "unsupported-label",
        "svg.switch",
        "SVGとHTMLの文字が一致する旅程ラベルだけを取り込めます。",
      );
    branch.replaceWith(text);
  }
}

/** The vertical timeline renderer writes an unprefixed reference to its
 * own prefixed arrowhead. Resolve that exact reference when the unique marker
 * is present, leaving all other references to the normal standalone audit. */
export function resolveTimelineMarker(root: Element) {
  if (root.querySelector('[id="arrowhead"]')) return;
  const matches = root.querySelectorAll('marker[id$="-arrowhead"]');
  if (
    matches.length !== 1 ||
    ![`${root.id}-arrowhead`, "undefined-arrowhead"].includes(matches[0].id)
  )
    return;
  for (const line of root.querySelectorAll('[marker-end="url(#arrowhead)"]'))
    line.setAttribute("marker-end", `url(#${matches[0].id})`);
}

/** Use the minimum singular value of the actual matrix to measure printed ink.
 * Includes embedded symbol viewBoxes, CSS rotations and scaled milestones. */
export function recordNativeMetrics(svg: SVGSVGElement) {
  const root = svg.getScreenCTM();
  if (!root || !(Math.abs(root.a * root.d - root.b * root.c) > 0))
    throw new EngineError(
      "unsupported-svg-transform",
      "svg.transform",
      "紙面上の座標系を取得できません。",
    );
  const inverse = root.inverse();
  for (const node of svg.querySelectorAll<SVGGraphicsElement>(
    "text[data-zg-role],text[data-zg-role] tspan,[data-zg-rule]",
  )) {
    const child = node.getScreenCTM();
    if (!child) continue;
    const { a, b, c, d } = inverse.multiply(child);
    const scale =
      Math.abs(Math.hypot(a + d, b - c) - Math.hypot(a - d, b + c)) / 2;
    if (Number.isFinite(scale) && scale > 0)
      node.setAttribute("data-zg-native-scale", String(scale));
    else if (getComputedStyle(node).display !== "none")
      throw new EngineError(
        "unsupported-svg-transform",
        "svg.transform",
        "縮尺を測れない文字または罫があります。",
      );
  }
}

/** Include Japanese glyph bearings, titles and fallback SVG labels that extend
 * past Mermaid's nominal viewBox. Evaluate in local coordinates for rotated axes. */
export function includeNativeLabels(svg: SVGSVGElement) {
  const initial = svg.viewBox.baseVal;
  const root = svg.getScreenCTM();
  if (!root || !(Math.abs(root.a * root.d - root.b * root.c) > 0)) return;
  const inverse = root.inverse();
  let x = initial.x,
    y = initial.y,
    right = x + initial.width,
    bottom = y + initial.height;
  for (const label of svg.querySelectorAll<SVGTextElement>("text")) {
    if (!label.textContent?.trim() || label.closest("defs,marker")) continue;
    const matrix = label.getScreenCTM();
    if (!matrix) continue;
    const box = label.getBBox();
    if (!(box.width > 0 && box.height > 0)) continue;
    const toRoot = inverse.multiply(matrix);
    for (const dx of [0, box.width])
      for (const dy of [0, box.height]) {
        const p = new DOMPoint(box.x + dx, box.y + dy).matrixTransform(toRoot);
        if (p.x < x) x = p.x - 1;
        if (p.y < y) y = p.y - 1;
        if (p.x > right) right = p.x + 1;
        if (p.y > bottom) bottom = p.y + 1;
      }
  }
  svg.setAttribute("viewBox", [x, y, right - x, bottom - y].join(" "));
}
