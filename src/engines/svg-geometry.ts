import { EngineError } from "./types";

export const cssGeometry = new Set(
  "x y width height cx cy r rx ry d transform transform-origin transform-box translate scale rotate".split(
    " ",
  ),
);

/** Keep CSS geometry only where it was declared. An unconditional CSS width
 * or transform would override native attributes (and the host's root size). */
export function captureGeometry(svg: SVGSVGElement) {
  const declarations = new Map<SVGElement, Set<string>>();
  function mark(element: SVGElement, keys: string[]) {
    const values = declarations.get(element) ?? new Set<string>();
    for (const key of keys) {
      if (element === svg && (key === "width" || key === "height")) continue;
      values.add(key);
    }
    if (values.size) declarations.set(element, values);
  }
  for (const sheet of svg.querySelectorAll<SVGStyleElement>("style")) {
    for (const rule of Array.from(sheet.sheet?.cssRules ?? [])) {
      if (!(rule instanceof CSSStyleRule)) continue;
      const keys = Array.from(rule.style).filter((key) => cssGeometry.has(key));
      if (!keys.length) continue;
      if (svg.matches(rule.selectorText)) mark(svg, keys);
      for (const element of svg.querySelectorAll<SVGElement>(rule.selectorText))
        mark(element, keys);
    }
  }
  for (const element of [svg, ...svg.querySelectorAll<SVGElement>("[style]")]) {
    for (const key of Array.from(element.style))
      if (cssGeometry.has(key)) mark(element, [key]);
  }
  const result = new Map<SVGElement, [string, string][]>();
  for (const [element, keys] of declarations) {
    const cs = getComputedStyle(element),
      values: [string, string][] = [];
    for (const key of keys) {
      const value = cs.getPropertyValue(key);
      if (value) {
        if (key === "transform" && value.startsWith("matrix3d"))
          throw new EngineError(
            "unsupported-svg-transform",
            "svg.transform",
            "3次元変形は紙面上の文字・線の実寸を保証できません。",
          );
        values.push([key, value]);
      }
    }
    result.set(element, values);
  }
  return result;
}

export function verifyMetricSpace(
  svg: SVGSVGElement,
  css: ReturnType<typeof captureGeometry>,
  nativeMetrics = false,
) {
  // The ancestor inverse below cancels a root transform. A root-level
  // transform moves or rescales the picture inside the intended paper box.
  if (svg.hasAttribute("transform") || css.has(svg)) {
    const style = getComputedStyle(svg);
    const transform = svg.getAttribute("transform");
    let attrMovesRoot = false;
    if (transform?.trim()) {
      // Some WebKit versions omit the SVG root's presentation transform in
      // computed style. Use the native SVG transform-list parser as well.
      const probe = document.createElementNS("http://www.w3.org/2000/svg", "g");
      probe.setAttribute("transform", transform);
      const m = probe.transform.baseVal.consolidate()?.matrix;
      attrMovesRoot =
        !m ||
        m.a !== 1 ||
        m.b !== 0 ||
        m.c !== 0 ||
        m.d !== 1 ||
        m.e !== 0 ||
        m.f !== 0;
    }
    const changesRoot =
      attrMovesRoot ||
      (style.transform !== "none" &&
        !new DOMMatrixReadOnly(style.transform).isIdentity) ||
      ["translate", "scale", "rotate"].some((key) => {
        const value = style.getPropertyValue(key);
        return value && value !== "none";
      });
    if (changesRoot)
      throw new EngineError(
        "unsupported-svg-transform",
        "svg.transform",
        "図全体の変形で紙面の配置範囲が変わるため、仕上がり寸法を確認できません。",
      );
  }
  if (nativeMetrics) return; // recordNativeMetrics measured the actual per-run matrix.
  const nonTranslation =
    svg.querySelector(
      'svg,[transform*="scale"],[transform*="matrix"],[transform*="skew"]',
    ) ||
    [...css.values()].some((values) =>
      values.some(([key]) => ["transform", "scale", "rotate"].includes(key)),
    );
  if (!nonTranslation) return;
  const root = svg.getScreenCTM();
  if (!root)
    throw new EngineError(
      "unsupported-svg-transform",
      "svg.transform",
      "図の座標系を取得できません。",
    );
  const inverse = root.inverse();
  for (const node of svg.querySelectorAll<SVGGraphicsElement>(
    "[data-zg-rule],text[data-zg-role=edge],text[data-zg-role=edge] tspan",
  )) {
    const matrix = node.getScreenCTM();
    if (!matrix)
      throw new EngineError(
        "unsupported-svg-transform",
        "svg.transform",
        "文字・罫の座標系を取得できません。",
      );
    const { a, b, c, d } = inverse.multiply(matrix);
    if (
      Math.abs(a * a + b * b - 1) > 0.00001 ||
      Math.abs(c * c + d * d - 1) > 0.00001 ||
      Math.abs(a * c + b * d) > 0.00001
    ) {
      const owner = node.closest(
        "[data-node],[data-group],[data-edge],[data-id]",
      );
      const target =
        owner?.getAttribute("data-node") ??
        owner?.getAttribute("data-group") ??
        owner?.getAttribute("data-edge") ??
        owner?.getAttribute("data-id") ??
        node.localName;
      throw new EngineError(
        "unsupported-svg-transform",
        `svg.${target}.transform`,
        "局所的に拡大縮小された文字・罫は、外枠に適用する配置倍率だけで実寸を判定できません。",
      );
    }
  }
}
