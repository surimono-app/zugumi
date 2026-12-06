import type { PaperInput } from "./paper";

function upright(matrix: DOMMatrix | null): matrix is DOMMatrix {
  return (
    !!matrix &&
    [matrix.a, matrix.b, matrix.c, matrix.d, matrix.e, matrix.f].every(
      Number.isFinite,
    ) &&
    matrix.a > 0 &&
    matrix.d > 0 &&
    Math.abs(matrix.b) < 1e-6 &&
    Math.abs(matrix.c) < 1e-6
  );
}

/** Keep a recognized vertical timeline axis below its source-bound title.
 * Only its upper endpoint changes; sections, events and paint remain intact. */
export function protectTimelineTitle(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
): boolean {
  if (
    source.length > 8192 ||
    !/^\s*timeline(?:[ \t]+TD)?[ \t]*$/mu.test(source) ||
    svg.querySelector("foreignObject,use,image")
  )
    return false;
  const titles = [...source.matchAll(/^[ \t]*title[ \t]+([^\r\n]+)$/gmu)];
  const firstSection = /^[ \t]*section[ \t]+([^\r\n]+)$/mu.exec(source);
  const titleText = titles[0]?.[1].trim();
  if (
    titles.length !== 1 ||
    !titleText ||
    titleText.length > 160 ||
    /[<>&\\]/u.test(titleText) ||
    !firstSection
  )
    return false;
  try {
    const labels = [...svg.querySelectorAll<SVGTextElement>("text")].filter(
      (text) => text.textContent === titleText,
    );
    const axes = [
      ...svg.querySelectorAll<SVGLineElement>(".lineWrapper > line"),
    ].filter(
      (line) =>
        line.x1.baseVal.value === line.x2.baseVal.value &&
        line.y2.baseVal.value > line.y1.baseVal.value,
    );
    if (labels.length !== 1 || axes.length !== 1) return false;
    const title = labels[0],
      axis = axes[0],
      container = axis.parentElement?.parentElement;
    if (
      !container ||
      title.parentElement !== container ||
      title.children.length
    )
      return false;
    const section = [...container.children]
      .filter((child) => !child.matches(".taskWrapper,.eventWrapper"))
      .map((child) =>
        child.querySelector<SVGGElement>(":scope > .timeline-node"),
      )
      .find((child) => child?.textContent === firstSection[1].trim());
    if (!section) return false;
    const values = ["x1", "x2", "y1", "y2"].map((name) =>
      axis.getAttribute(name),
    );
    if (
      values.some(
        (value) =>
          value === null || !value.trim() || !Number.isFinite(Number(value)),
      )
    )
      return false;
    const root = svg.getScreenCTM(),
      matrix = axis.getScreenCTM();
    if (
      !upright(root) ||
      !upright(matrix) ||
      !upright(title.getScreenCTM()) ||
      !upright(section.getScreenCTM())
    )
      return false;
    const view = svg.viewBox.baseVal;
    const unitPt =
      0.75 *
      Math.min(
        paper.plannedScale,
        paper.widthPt / (0.75 * view.width),
        paper.heightPt / (0.75 * view.height),
      );
    if (
      !(
        view.width > 0 &&
        view.height > 0 &&
        unitPt > 0 &&
        Number.isFinite(unitPt)
      )
    )
      return false;
    const titleBox = title.getBoundingClientRect(),
      sectionBox = section.getBoundingClientRect();
    const start = new DOMPoint(
      axis.x1.baseVal.value,
      axis.y1.baseVal.value,
    ).matrixTransform(matrix);
    const end = new DOMPoint(
      axis.x2.baseVal.value,
      axis.y2.baseVal.value,
    ).matrixTransform(matrix);
    const stroke =
      Number.parseFloat(getComputedStyle(axis).strokeWidth) * matrix.a;
    if (
      ![
        titleBox.left,
        titleBox.right,
        titleBox.bottom,
        sectionBox.top,
        start.x,
        start.y,
        end.y,
        stroke,
      ].every(Number.isFinite) ||
      !(titleBox.width > 0 && titleBox.height > 0) ||
      start.x + stroke / 2 < titleBox.left ||
      start.x - stroke / 2 > titleBox.right
    )
      return false;
    // Budget two physical points even if the whole diagram later fits down.
    // The title's logical bounds are conservative relative to painted glyphs.
    const gap = (2 / unitPt) * root.d + stroke / 2;
    const top = titleBox.bottom + gap;
    if (
      top <= start.y + 0.01 ||
      top >= Math.min(sectionBox.top - gap, end.y) ||
      start.y >= sectionBox.top
    )
      return false;
    const y = (top - matrix.f) / matrix.d;
    if (!Number.isFinite(y)) return false;
    axis.setAttribute("y1", String(y));
    return true;
  } catch {
    // All uncertain measurements happen before the single attribute change.
    return false;
  }
}
