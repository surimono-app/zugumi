import type { C4OccurrencePlan } from "./c4-occurrences";
import { SVG_NS } from "./engines/svg";
import { EngineError } from "./engines/types";

interface Point {
  x: number;
  y: number;
}
interface Box {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

/** Separate parallel calls along the straight part of their original rectangle
 * faces. Native midpoint ports remain available to unrelated relations. Curved,
 * diagonal, rounded-corner or cramped endpoint allocations keep the refusal. */
export function planC4OccurrencePorts(
  a: Point,
  b: Point,
  from: Box,
  to: Box,
  count: number,
): [Point, Point][] | undefined {
  if (
    ![2, 3].includes(count) ||
    ![
      ...Object.values(a),
      ...Object.values(b),
      ...Object.values(from),
      ...Object.values(to),
    ].every(Number.isFinite) ||
    from.left >= from.right ||
    from.top >= from.bottom ||
    to.left >= to.right ||
    to.top >= to.bottom
  )
    return;
  const near = (value: number, expected: number) =>
    Math.abs(value - expected) <= 0.6;
  const vertical = near(a.x, b.x) && Math.abs(a.y - b.y) >= 24;
  const horizontal = near(a.y, b.y) && Math.abs(a.x - b.x) >= 24;
  if (!vertical && !horizontal) return;
  if (vertical) {
    if (
      !near(a.y, b.y > a.y ? from.bottom : from.top) ||
      !near(b.y, b.y > a.y ? to.top : to.bottom)
    )
      return;
  } else if (
    !near(a.x, b.x > a.x ? from.right : from.left) ||
    !near(b.x, b.x > a.x ? to.left : to.right)
  )
    return;
  const offsets = count === 2 ? [-12, 12] : [-24, -8, 24];
  const planned = offsets.map((offset): [Point, Point] =>
    vertical
      ? [
          { x: a.x + offset, y: a.y },
          { x: b.x + offset, y: b.y },
        ]
      : [
          { x: a.x, y: a.y + offset },
          { x: b.x, y: b.y + offset },
        ],
  );
  if (
    planned.some(([start, end]) =>
      vertical
        ? start.x < from.left + 16 ||
          start.x > from.right - 16 ||
          end.x < to.left + 16 ||
          end.x > to.right - 16
        : start.y < from.top + 16 ||
          start.y > from.bottom - 16 ||
          end.y < to.top + 16 ||
          end.y > to.bottom - 16,
    )
  )
    return;
  return planned;
}

function relations(svg: SVGSVGElement) {
  return [
    ...svg.querySelectorAll<SVGGeometryElement>(
      "line[marker-end],line[marker-start],path[marker-end],path[marker-start]",
    ),
  ].filter((element) => !element.closest("defs,marker"));
}

function captions(link: Element) {
  const labels: SVGTextElement[] = [];
  for (
    let sibling = link.nextElementSibling;
    sibling;
    sibling = sibling.nextElementSibling
  ) {
    if (
      sibling.hasAttribute("marker-start") ||
      sibling.hasAttribute("marker-end")
    )
      break;
    if (sibling.localName === "text") labels.push(sibling as SVGTextElement);
    else if (!sibling.hasAttribute("data-zg-c4-caption-leader")) return;
  }
  return labels;
}

function textKey(text: string) {
  return text.replace(/\s/gu, "");
}

function endpoints(link: SVGGeometryElement): [Point, Point] | undefined {
  const length = link.getTotalLength();
  if (!Number.isFinite(length) || length < 1) return;
  const first = link.getPointAtLength(0),
    last = link.getPointAtLength(length);
  return [
    { x: first.x, y: first.y },
    { x: last.x, y: last.y },
  ];
}

function nativeParallelPath(link: SVGGeometryElement, points: [Point, Point]) {
  if (link.localName === "line") return true;
  const d = link.getAttribute("d") ?? "";
  if (!/^[\s,MQ\d.eE+-]+$/u.test(d)) return false;
  const tokens =
    d.match(/[MQ]|[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][-+]?\d+)?/gu) ?? [];
  if (tokens.length !== 8 || tokens[0] !== "M" || tokens[3] !== "Q")
    return false;
  const control = { x: Number(tokens[4]), y: Number(tokens[5]) };
  const [a, b] = points;
  const distance = Math.hypot(b.x - a.x, b.y - a.y);
  return (
    distance > 0 &&
    Math.abs(
      (control.x - a.x) * (b.y - a.y) - (control.y - a.y) * (b.x - a.x),
    ) /
      distance <=
      0.1 &&
    Math.hypot(control.x - a.x, control.y - a.y) < distance &&
    Math.hypot(control.x - b.x, control.y - b.y) < distance
  );
}

function bounds(shape: SVGGraphicsElement, inverse: DOMMatrix): Box {
  const box = shape.getBoundingClientRect();
  const a = new DOMPoint(box.left, box.top).matrixTransform(inverse);
  const b = new DOMPoint(box.right, box.bottom).matrixTransform(inverse);
  return { left: a.x, top: a.y, right: b.x, bottom: b.y };
}

function axisMatrix(matrix: DOMMatrix | null): matrix is DOMMatrix {
  return !!matrix && matrix.a > 0 && matrix.d > 0 && !matrix.b && !matrix.c;
}

function onFace(point: Point, box: Box) {
  const between = (value: number, low: number, high: number) =>
    value >= low - 0.7 && value <= high + 0.7;
  return (
    (between(point.x, box.left, box.right) &&
      (Math.abs(point.y - box.top) <= 0.7 ||
        Math.abs(point.y - box.bottom) <= 0.7)) ||
    (between(point.y, box.top, box.bottom) &&
      (Math.abs(point.x - box.left) <= 0.7 ||
        Math.abs(point.x - box.right) <= 0.7))
  );
}

function mismatch(): never {
  throw new EngineError(
    "c4-repeated-relation",
    "svg.relations",
    "C4 relation occurrence labels, order, or endpoint ownership could not be verified.",
  );
}

/** Check the final connected SVG, including all automatic caption and route
 * changes. Occurrence metadata survives ID namespacing but never substitutes
 * for visible label, marker, shape and endpoint checks. */
export function assertC4OccurrenceSvg(
  svg: SVGSVGElement,
  plan: C4OccurrencePlan,
) {
  const links = relations(svg),
    shapes = [...svg.querySelectorAll<SVGGraphicsElement>(".c4-shape")];
  if (
    links.length !== plan.relations.length ||
    shapes.length !== plan.shapes.length
  )
    mismatch();
  const lookup = new Map<string, SVGGraphicsElement>();
  for (const shape of shapes) {
    const alias = shape.getAttribute("data-zg-c4-alias");
    if (!alias || !plan.shapes.includes(alias) || lookup.has(alias)) mismatch();
    const expected = plan.nodes.find((node) => node.alias === alias);
    if (
      !expected ||
      textKey(shape.querySelector(".c4-name")?.textContent ?? "") !==
        textKey(expected.name) ||
      textKey(shape.querySelector(".c4-type")?.textContent ?? "") !==
        textKey(expected.stereotype) ||
      textKey(shape.querySelector(".c4-descr")?.textContent ?? "") !==
        textKey(expected.description)
    )
      mismatch();
    const outline = shape.querySelector<SVGGraphicsElement>(
      ":scope > rect.label-container",
    );
    if (!outline || !axisMatrix(outline.getScreenCTM())) mismatch();
    lookup.set(alias, outline);
  }
  for (const [index, link] of links.entries()) {
    const expected = plan.relations[index],
      labels = captions(link),
      points = endpoints(link);
    const matrix = link.getScreenCTM(),
      from = lookup.get(expected.from),
      to = lookup.get(expected.to);
    if (
      !axisMatrix(matrix) ||
      !from ||
      !to ||
      !points ||
      !labels ||
      labels.length !== (expected.technology ? 2 : 1) ||
      link.getAttribute("data-zg-c4-occurrence") !== String(index + 1) ||
      link.getAttribute("data-zg-c4-from") !== expected.from ||
      link.getAttribute("data-zg-c4-to") !== expected.to ||
      link.hasAttribute("marker-start") ||
      textKey(labels[0].textContent ?? "") !==
        textKey(`${index + 1}: ${expected.label}`) ||
      (expected.technology &&
        textKey(labels[1].textContent ?? "") !==
          textKey(`[${expected.technology}]`))
    )
      mismatch();
    const marker = /^url\(["']?#([^"')]+)["']?\)$/u.exec(
      link.getAttribute("marker-end") ?? "",
    );
    if (
      !marker ||
      ![...svg.querySelectorAll("marker")].some(
        (element) => element.id === marker[1],
      )
    )
      mismatch();
    const inverse = matrix.inverse();
    if (
      !onFace(points[0], bounds(from, inverse)) ||
      !onFace(points[1], bounds(to, inverse))
    )
      mismatch();
    const earlier = links
      .slice(0, index)
      .filter(
        (_, i) =>
          plan.relations[i].from === expected.from &&
          plan.relations[i].to === expected.to,
      );
    for (const other of earlier) {
      const previous = endpoints(other),
        priorMatrix = other.getScreenCTM();
      if (!previous || !axisMatrix(priorMatrix)) mismatch();
      const start = new DOMPoint(previous[0].x, previous[0].y).matrixTransform(
        inverse.multiply(priorMatrix),
      );
      const end = new DOMPoint(previous[1].x, previous[1].y).matrixTransform(
        inverse.multiply(priorMatrix),
      );
      if (
        Math.hypot(start.x - points[0].x, start.y - points[0].y) < 12 ||
        Math.hypot(end.x - points[1].x, end.y - points[1].y) < 12
      )
        mismatch();
    }
  }
}

/** Bind the provider's ordered captions to source calls and separate repeated
 * ports atomically. The original SVG is restored if any measured postcondition
 * fails; a caller must retain the source-preserving refusal in that case. */
export function prepareC4OccurrenceRoutes(
  svg: SVGSVGElement,
  plan: C4OccurrencePlan,
) {
  const original = svg.innerHTML;
  try {
    const links = relations(svg),
      shapes = [...svg.querySelectorAll<SVGGraphicsElement>(".c4-shape")];
    if (
      links.length !== plan.relations.length ||
      shapes.length !== plan.shapes.length
    )
      mismatch();
    const lookup = new Map<string, SVGGraphicsElement>();
    for (const name of plan.shapes) {
      const matches = shapes.filter(
        (shape) => shape.id === `${svg.id}-${name}`,
      );
      if (matches.length !== 1) mismatch();
      const shape = matches[0],
        outline = shape.querySelector<SVGGraphicsElement>(
          ":scope > rect.label-container",
        );
      if (
        !outline ||
        !axisMatrix(outline.getScreenCTM()) ||
        shape.querySelectorAll(":scope > rect.label-container").length !== 1 ||
        !["c4-container", "c4-component", "c4-system"].some((kind) =>
          shape.classList.contains(kind),
        )
      )
        mismatch();
      lookup.set(name, outline);
      shape.setAttribute("data-zg-c4-alias", name);
    }
    const seen = new Set<string>();
    for (const [index, relation] of plan.relations.entries()) {
      const key = JSON.stringify([relation.from, relation.to]);
      const indices = plan.relations.flatMap((value, i) =>
        value.from === relation.from && value.to === relation.to ? [i] : [],
      );
      const link = links[index];
      link.setAttribute("data-zg-c4-occurrence", String(index + 1));
      link.setAttribute("data-zg-c4-from", relation.from);
      link.setAttribute("data-zg-c4-to", relation.to);
      if (indices.length === 1 || seen.has(key)) continue;
      seen.add(key);
      const matrix = link.getScreenCTM(),
        points = endpoints(link),
        from = lookup.get(relation.from),
        to = lookup.get(relation.to);
      if (!axisMatrix(matrix) || !points || !from || !to) mismatch();
      const ports = planC4OccurrencePorts(
        points[0],
        points[1],
        bounds(from, matrix.inverse()),
        bounds(to, matrix.inverse()),
        indices.length,
      );
      if (!ports) mismatch();
      for (const [occurrence, relatedIndex] of indices.entries()) {
        const old = links[relatedIndex],
          oldMatrix = old.getScreenCTM();
        if (
          !axisMatrix(oldMatrix) ||
          ["a", "d", "e", "f"].some(
            (key) => Reflect.get(oldMatrix, key) !== Reflect.get(matrix, key),
          )
        )
          mismatch();
        const oldPoints = endpoints(old);
        if (
          !oldPoints ||
          oldPoints.some(
            (point, i) =>
              Math.hypot(point.x - points[i].x, point.y - points[i].y) > 0.7,
          )
        )
          mismatch();
        // Only native straight and single-quadratic relations have a proven
        // source-to-caption association in this bounded provider profile.
        if (!nativeParallelPath(old, oldPoints)) mismatch();
        const next = svg.ownerDocument.createElementNS(SVG_NS, "path");
        for (const attribute of old.attributes)
          if (!["x1", "x2", "y1", "y2", "d"].includes(attribute.name))
            next.setAttribute(attribute.name, attribute.value);
        const [start, end] = ports[occurrence];
        next.setAttribute("d", `M${start.x},${start.y} L${end.x},${end.y}`);
        next.setAttribute("data-zg-c4-occurrence", String(relatedIndex + 1));
        next.setAttribute("data-zg-c4-from", relation.from);
        next.setAttribute("data-zg-c4-to", relation.to);
        old.replaceWith(next);
        links[relatedIndex] = next;
      }
    }
    assertC4OccurrenceSvg(svg, plan);
    return true;
  } catch {
    svg.innerHTML = original;
    return false;
  }
}
