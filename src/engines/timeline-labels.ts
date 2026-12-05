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
