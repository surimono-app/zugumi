/** Undo overlap in the native pair without changing its center or its cell. */
export function separatedJourneyActorCenters(
  left: number,
  right: number,
  leftInkRadius: number,
  rightInkRadius: number,
  cellLeft: number,
  cellRight: number,
): [number, number] | undefined {
  if (
    ![left, right, leftInkRadius, rightInkRadius, cellLeft, cellRight].every(
      Number.isFinite,
    ) ||
    left >= right ||
    leftInkRadius <= 0 ||
    rightInkRadius <= 0 ||
    cellLeft >= cellRight
  )
    return;
  const inkGap = right - left - leftInkRadius - rightInkRadius;
  if (inkGap >= 0) return;
  const delta = (1.5 - inkGap) / 2;
  const a = left - delta,
    b = right + delta;
  const sideInset = 2;
  if (
    a - leftInkRadius < cellLeft + sideInset ||
    b + rightInkRadius > cellRight - sideInset
  )
    return;
  return [a, b];
}

/** Distance from the moving center to a separate painted circular glyph.
 * A farther position does not make a sweep across occupied ink safe. */
export function journeyActorSweepClears(
  from: number,
  to: number,
  y: number,
  ink: number,
  obstacle: { x: number; y: number; ink: number },
): boolean {
  if (
    ![from, to, y, ink, obstacle.x, obstacle.y, obstacle.ink].every(
      Number.isFinite,
    ) ||
    ink <= 0 ||
    obstacle.ink <= 0
  )
    return false;
  const minimum = Math.min(from, to),
    maximum = Math.max(from, to);
  const nearest = Math.max(minimum, Math.min(maximum, obstacle.x));
  return (
    Math.hypot(obstacle.x - nearest, obstacle.y - y) > ink + obstacle.ink + 0.25
  );
}

function plainJourneyGeometry(
  element: SVGGraphicsElement,
  x: number,
  y: number,
  width: number,
  height: number,
): boolean {
  const style = getComputedStyle(element);
  if (
    element.hasAttribute("transform") ||
    style.transform !== "none" ||
    ["translate", "rotate", "scale"].some((property) => {
      const value = style.getPropertyValue(property);
      return value !== "" && value !== "none";
    }) ||
    (style.vectorEffect && style.vectorEffect !== "none")
  )
    return false;
  const box = element.getBBox();
  return [box.x - x, box.y - y, box.width - width, box.height - height].every(
    (difference) => Number.isFinite(difference) && Math.abs(difference) <= 0.01,
  );
}

export function separateJourneyActorPairs(svg: SVGSVGElement) {
  for (const box of svg.querySelectorAll<SVGRectElement>("rect.task")) {
    const parent = box.parentElement;
    if (parent?.localName !== "g" || box.hasAttribute("transform")) continue;
    const actors = [
      ...parent.querySelectorAll<SVGCircleElement>(":scope > circle"),
    ].filter((item) => /^actor-\d+$/u.test(item.getAttribute("class") ?? ""));
    if (
      actors.length !== 2 ||
      actors[0].getAttribute("class") === actors[1].getAttribute("class") ||
      actors.some((actor) => actor.hasAttribute("transform")) ||
      parent.querySelectorAll(":scope > rect.task").length !== 1
    )
      continue;
    actors.sort((a, b) => a.cx.baseVal.value - b.cx.baseVal.value);
    const [a, b] = actors;
    const ay = a.cy.baseVal.value,
      by = b.cy.baseVal.value;
    const boxTop = box.y.baseVal.value;
    if (
      ![ay, by, boxTop].every(Number.isFinite) ||
      Math.abs(ay - by) > 0.001 ||
      Math.abs(ay - boxTop) > 0.001
    )
      continue;
    const inkRadius = (actor: SVGCircleElement) => {
      const style = getComputedStyle(actor);
      if (
        style.stroke !== "none" &&
        !/^(?:0|\d+(?:\.\d+)?px)$/u.test(style.strokeWidth)
      )
        return Number.NaN;
      return (
        actor.r.baseVal.value +
        (style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth) / 2)
      );
    };
    const left = box.x.baseVal.value;
    const centers = separatedJourneyActorCenters(
      a.cx.baseVal.value,
      b.cx.baseVal.value,
      inkRadius(a),
      inkRadius(b),
      left,
      left + box.width.baseVal.value,
    );
    if (!centers) continue;
    const otherCircles = [
      ...parent.querySelectorAll<SVGCircleElement>(":scope > circle"),
    ].filter((circle) => circle !== a && circle !== b);
    if (
      ![...actors, ...otherCircles].every((circle) => {
        const radius = circle.r.baseVal.value;
        return plainJourneyGeometry(
          circle,
          circle.cx.baseVal.value - radius,
          circle.cy.baseVal.value - radius,
          2 * radius,
          2 * radius,
        );
      }) ||
      !plainJourneyGeometry(
        box,
        left,
        boxTop,
        box.width.baseVal.value,
        box.height.baseVal.value,
      )
    )
      continue;
    const obstacles = otherCircles.map((circle) => ({
      x: circle.cx.baseVal.value,
      y: circle.cy.baseVal.value,
      ink: inkRadius(circle),
    }));
    if (
      !actors.every((actor, i) =>
        obstacles.every((other) =>
          journeyActorSweepClears(
            actor.cx.baseVal.value,
            centers[i],
            ay,
            inkRadius(actor),
            other,
          ),
        ),
      )
    )
      continue;
    const oldCenters = actors.map((actor) => actor.getAttribute("cx"));
    const radii = actors.map((actor) => actor.r.baseVal.value);
    actors.forEach((actor, i) => {
      actor.setAttribute("cx", String(centers[i]));
    });
    // CSS can pin a position to its old attribute value. It is invisible to
    // the initial comparison but would silently veto just one of these moves.
    const clear = actors.every((actor, i) =>
      plainJourneyGeometry(
        actor,
        centers[i] - radii[i],
        ay - radii[i],
        2 * radii[i],
        2 * radii[i],
      ),
    );
    if (!clear)
      actors.forEach((actor, i) => {
        const old = oldCenters[i];
        if (old === null) actor.removeAttribute("cx");
        else actor.setAttribute("cx", old);
      });
  }
}
