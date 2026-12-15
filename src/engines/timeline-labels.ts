/** The vertical timeline renderer advances a section by its task count even
 * when a task has several events. Move each following section and its complete
 * task/event geometry below the previous painted row, extending the same axis. */
export function spaceTimelineSections(svg: SVGSVGElement) {
  const axis = [
    ...svg.querySelectorAll<SVGLineElement>(".lineWrapper > line"),
  ].find(
    (line) =>
      line.x1.baseVal.value === line.x2.baseVal.value &&
      line.y2.baseVal.value > line.y1.baseVal.value,
  );
  const container = svg.querySelector(".taskWrapper")?.parentElement;
  const matrix = svg.getScreenCTM();
  if (
    !axis ||
    !container ||
    !matrix ||
    matrix.a <= 0 ||
    matrix.d <= 0 ||
    matrix.b ||
    matrix.c
  )
    return;
  let previousBottom = -Infinity;
  let shift = 0;
  const rows = [...container.children].flatMap((child) => {
    if (!(child instanceof SVGGraphicsElement) || child.contains(axis))
      return [];
    const section =
      !child.matches(".taskWrapper,.eventWrapper") &&
      child.querySelector(":scope > .timeline-node");
    const item = section || child.matches(".taskWrapper,.eventWrapper");
    if (!item && !child.matches(".lineWrapper")) return [];
    return [{ child, section, item, original: child.getBoundingClientRect() }];
  });
  for (const { child, section, item, original } of rows) {
    if (
      (section || child.matches(".taskWrapper")) &&
      original.top + shift * matrix.d < previousBottom + 12 * matrix.d
    )
      shift = (previousBottom - original.top) / matrix.d + 12;
    if (shift)
      child.setAttribute(
        "transform",
        `translate(0 ${shift}) ${child.getAttribute("transform") ?? ""}`.trim(),
      );
    if (item)
      previousBottom = Math.max(
        previousBottom,
        original.bottom + shift * matrix.d,
      );
  }
  if (shift) {
    axis.setAttribute("y2", String(axis.y2.baseVal.value + shift));
    const view = svg.viewBox.baseVal;
    svg.setAttribute(
      "viewBox",
      [view.x, view.y, view.width, view.height + shift].join(" "),
    );
  }
}

/** Do not reinterpret timeline graphics supplied through authored styling,
 * HTML labels or initialization directives. The source will still render. */
export function plainTimelineForPortableBaseline(source: string) {
  return (
    source.length <= 8192 &&
    !/^\s*---(?:\r?\n|$)/u.test(source) &&
    !/%%\{|<\/?[A-Za-z]|^\s*(?:classDef|class|cssClass|style|linkStyle)\b/imu.test(
      source,
    )
  );
}

function hasPositionOverride(node: Element, names: readonly string[]) {
  return names.some((name) => node.hasAttribute(name));
}

const defaultBaselineShift = new Set(["", "0", "0px", "baseline", "normal"]);

function baselineShiftIsDefault(run: Element) {
  return (
    defaultBaselineShift.has(run.getAttribute("baseline-shift") ?? "") &&
    defaultBaselineShift.has(
      getComputedStyle(run).getPropertyValue("baseline-shift"),
    )
  );
}

export const plainTimelineCardLine = (value: string) =>
  value.length <= 64 &&
  !!value.trim() &&
  !/[\r\n\u0085\u2028\u2029]/u.test(value);

function plainSingleLineCard(text: SVGTextElement) {
  const span = text.firstElementChild;
  if (
    text.getAttribute("data-zg-role") !== "node" ||
    text.getAttribute("text-anchor") !== "middle" ||
    text.getAttribute("alignment-baseline") !== "middle" ||
    text.getAttribute("dominant-baseline") !== "middle" ||
    text.getAttribute("dy") !== "1em" ||
    hasPositionOverride(text, [
      "x",
      "y",
      "dx",
      "transform",
      "textLength",
      "lengthAdjust",
      "rotate",
      "style",
    ]) ||
    text.childNodes.length !== 1 ||
    span?.localName !== "tspan" ||
    span.childNodes.length !== 1 ||
    span.firstChild?.nodeType !== Node.TEXT_NODE ||
    !plainTimelineCardLine(span.textContent ?? "") ||
    span.getAttribute("x") !== "0" ||
    span.getAttribute("dy") !== "1em" ||
    hasPositionOverride(span, [
      "y",
      "dx",
      "transform",
      "textLength",
      "lengthAdjust",
      "rotate",
      "style",
    ]) ||
    getComputedStyle(text).fontSize !== getComputedStyle(span).fontSize ||
    !baselineShiftIsDefault(text) ||
    !baselineShiftIsDefault(span)
  )
    return false;
  return true;
}

function measuredLine(text: SVGTextElement) {
  try {
    const count = text.getNumberOfChars();
    const box = text.getBBox();
    if (!count || count > 64 || box.width <= 0 || box.height <= 0) return;
    const first = text.getStartPositionOfChar(0);
    const last = text.getEndPositionOfChar(count - 1);
    // The same XML run can still have more than one painted line.
    if (Math.abs(first.y - last.y) > 0.00001) return;
    const values = [
      count,
      first.x,
      first.y,
      last.x,
      last.y,
      box.x,
      box.y,
      box.width,
      box.height,
      text.getComputedTextLength(),
    ];
    if (values.every(Number.isFinite)) return values;
  } catch {
    return;
  }
}

/** In a stock one-run timeline card, the first tspan's explicit dy wins in
 * standards SVG layout. Some standalone importers add the earlier parent dy
 * again and place the label on the rule. Keep the child dy and remove only the
 * redundant parent offset, committing only if the live layout is identical. */
export function removeDuplicateTimelineLineOffset(svg: SVGSVGElement) {
  const labels = [
    ...svg.querySelectorAll<SVGTextElement>("g.timeline-node > g > text"),
  ];
  if (!svg.isConnected || labels.length > 48) return;
  const edits: Array<{ text: SVGTextElement; measurement: number[] }> = [];
  for (const text of labels) {
    if (!plainSingleLineCard(text)) continue;
    const measurement = measuredLine(text);
    if (measurement) edits.push({ text, measurement });
  }
  let keep = false;
  try {
    for (const { text } of edits) text.removeAttribute("dy");
    keep = edits.every(({ text, measurement }) => {
      const after = measuredLine(text);
      return after?.every(
        (value, i) => Math.abs(value - measurement[i]) <= 0.00001,
      );
    });
  } finally {
    if (!keep) for (const { text } of edits) text.setAttribute("dy", "1em");
  }
}
