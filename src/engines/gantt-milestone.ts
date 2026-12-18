import {
  type ActiveOutline,
  restoreMarkerAttribute,
  serializeActiveOutline,
} from "./gantt-active-outline";
import { cssGeometry } from "./svg-geometry";

// Check the declaration while its selector and transform functions still
// exist. An author matrix could have the same six rounded coefficients.
export function hasStockMilestoneTransform(svg: SVGSVGElement) {
  try {
    const markers = [...svg.querySelectorAll(".milestone")];
    if (
      !markers.length ||
      markers.some(
        (marker) =>
          marker.localName !== "rect" ||
          marker.hasAttribute("style") ||
          marker.hasAttribute("transform"),
      )
    )
      return false;
    const matched = new Set<Element>();
    for (const sheet of svg.querySelectorAll<SVGStyleElement>("style")) {
      if (!sheet.sheet) return false;
      for (const rule of Array.from(sheet.sheet.cssRules)) {
        if (!(rule instanceof CSSStyleRule)) continue;
        const keys = Array.from(rule.style).filter((key) =>
          cssGeometry.has(key),
        );
        if (!keys.length) continue;
        for (const marker of markers) {
          if (!marker.matches(rule.selectorText)) continue;
          if (
            keys.length !== 1 ||
            keys[0] !== "transform" ||
            rule.selectorText !== `#${CSS.escape(svg.id)} .milestone` ||
            rule.style.getPropertyPriority("transform") ||
            !/^rotate\(45deg\) scale\(0\.8(?:,\s*0\.8)?\)$/u.test(
              rule.style.transform,
            ) ||
            matched.has(marker)
          )
            return false;
          matched.add(marker);
        }
      }
    }
    return matched.size === markers.length;
  } catch {
    return false;
  }
}

// Mermaid 12.2 rotates a rounded square 45 degrees and scales it by 0.8.
// Both pinned browsers serialize that transform with this precision.
const k = 0.565685;
const frozenStyle = `transform: matrix(${k}, ${k}, ${-k}, ${k}, 0, 0);`;
const decimal = /^-?\d+(?:\.\d+)?$/u;
const origin = /^(-?\d+(?:\.\d+)?)px (-?\d+(?:\.\d+)?)px$/u;

export function portableMilestone(rect: Pick<Element, "getAttribute">) {
  if (
    !/^task\s+milestone\s+(?:task|crit|done|active|doneCrit|activeCrit)\d+$/u.test(
      rect.getAttribute("class")?.trim() ?? "",
    ) ||
    rect.getAttribute("style") !== frozenStyle ||
    ["transform", "transform-box", "translate", "rotate", "scale"].some(
      (key) => rect.getAttribute(key) !== null,
    ) ||
    rect.getAttribute("rx") !== "3" ||
    rect.getAttribute("ry") !== "3"
  )
    return;
  const pivot = origin.exec(rect.getAttribute("transform-origin") ?? "");
  if (!pivot) return;
  const [x, y, width, height] = ["x", "y", "width", "height"].map((key) => {
    const value = rect.getAttribute(key) ?? "";
    return decimal.test(value) ? Number(value) : NaN;
  });
  const cx = x + width / 2,
    cy = y + height / 2;
  if (
    !Number.isFinite(cx) ||
    !Number.isFinite(cy) ||
    width <= 0 ||
    width !== height ||
    cx !== Number(pivot[1]) ||
    cy !== Number(pivot[2])
  )
    return;
  // T(center) * M * T(-center) keeps the date and task row fixed.
  const e = cx - k * cx + k * cy,
    f = cy - k * cx - k * cy;
  if (!Number.isFinite(e) || !Number.isFinite(f)) return;
  return {
    transformOrigin: pivot[0],
    transform: `matrix(${k} ${k} ${-k} ${k} ${e} ${f})`,
    x,
    y,
    width,
    height,
  };
}

function corners(
  rect: SVGRectElement,
  box: NonNullable<ReturnType<typeof portableMilestone>>,
  inverse: DOMMatrix,
) {
  const ctm = rect.getCTM();
  if (!ctm) return;
  // Work in root units without the offscreen host's large screen translation.
  const matrix = inverse.multiply(ctm);
  const { x, y, width, height } = box;
  return [
    [x, y],
    [x + width, y],
    [x, y + height],
    [x + width, y + height],
  ].flatMap(([px, py]) => [
    matrix.a * px + matrix.c * py + matrix.e,
    matrix.b * px + matrix.d * py + matrix.f,
  ]);
}

/** Commit the converted set only after verifying and serializing every marker. */
export function serializeGanttMilestones(
  svg: SVGSVGElement,
  serializer = new XMLSerializer(),
  outline?: ActiveOutline,
) {
  const original = serializer.serializeToString(svg);
  const rollback: { rect: SVGRectElement; transformOrigin: string }[] = [];
  try {
    const markers = svg.querySelectorAll<SVGRectElement>(".milestone");
    if (!markers.length) return original;
    const inverse = svg.getCTM()?.inverse();
    if (!inverse) return original;
    const plans = [];
    for (const rect of markers) {
      if (rect.localName !== "rect" || rect.ownerSVGElement !== svg)
        return original;
      const plan = portableMilestone(rect);
      if (!plan) return original;
      const before = corners(rect, plan, inverse);
      if (!before) return original;
      plans.push({ rect, plan, before });
    }
    for (const { rect, plan } of plans) {
      rollback.push({ rect, transformOrigin: plan.transformOrigin });
      rect.removeAttribute("style");
      rect.removeAttribute("transform-origin");
      rect.setAttribute("transform", plan.transform);
    }
    for (const { rect, plan, before } of plans) {
      const after = corners(rect, plan, inverse);
      if (!after?.every((coord, i) => Math.abs(coord - before[i]) <= 1e-4))
        return original;
    }
    const converted = serializer.serializeToString(svg);
    rollback.length = 0;
    return outline
      ? serializeActiveOutline(
          svg,
          converted,
          outline.markers,
          outline.accent,
          serializer,
        )
      : converted;
  } catch {
    return original;
  } finally {
    for (const { rect, transformOrigin } of rollback) {
      restoreMarkerAttribute(rect, "transform", null);
      restoreMarkerAttribute(rect, "transform-origin", transformOrigin);
      restoreMarkerAttribute(rect, "style", frozenStyle);
    }
  }
}
