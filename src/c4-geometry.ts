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

export interface C4GeometryAudit {
  /** Caption text elements closer than 3 SVG px to a boundary stroke. */
  captionFrameContacts: number;
  /** Caption text elements closer than 4 SVG px to a boundary heading. */
  captionHeadingContacts: number;
  /** Caption text elements closer than 2 SVG px to a component/person box. */
  captionNodeContacts: number;
  /** Boundary heading / shape pairs closer than 2 SVG px. */
  headingNodeContacts: number;
  /** Relation / unrelated shape pairs whose interiors are crossed. */
  relationNodeCrossings: number;
  /** False means this bounded audit cannot establish the counts. */
  complete: boolean;
}

interface GeometryInput {
  frames: Box[];
  headings: Box[];
  captions: Box[];
  shapes: Box[];
  relations: Point[][];
}

function gap(a: Box, b: Box) {
  return Math.hypot(
    Math.max(a.left - b.right, b.left - a.right, 0),
    Math.max(a.top - b.bottom, b.top - a.bottom, 0),
  );
}

function edges(box: Box): Box[] {
  return [
    { ...box, bottom: box.top },
    { ...box, top: box.bottom },
    { ...box, right: box.left },
    { ...box, left: box.right },
  ];
}

function insideSegment(a: Point, b: Point, box: Box) {
  let enter = 0,
    exit = 1;
  // Ignore a tangent along the outside stroke; count passage through the box.
  for (const [position, delta, min, max] of [
    [a.x, b.x - a.x, box.left + 0.5, box.right - 0.5],
    [a.y, b.y - a.y, box.top + 0.5, box.bottom - 0.5],
  ]) {
    if (min >= max) return false;
    if (Math.abs(delta) < 1e-6) {
      if (position < min || position > max) return false;
      continue;
    }
    const t = (min - position) / delta,
      u = (max - position) / delta;
    enter = Math.max(enter, Math.min(t, u));
    exit = Math.min(exit, Math.max(t, u));
    if (enter > exit) return false;
  }
  return true;
}

/** Geometry-only counting is also exercised with deliberate collision controls.
 * A frame encloses content; only its four strokes obstruct a caption. */
export function c4GeometryCounts(input: GeometryInput): C4GeometryAudit {
  const result: C4GeometryAudit = {
    captionFrameContacts: 0,
    captionHeadingContacts: 0,
    captionNodeContacts: 0,
    headingNodeContacts: 0,
    relationNodeCrossings: 0,
    complete: true,
  };
  const boxes = [
    ...input.frames,
    ...input.headings,
    ...input.captions,
    ...input.shapes,
  ];
  if (
    input.frames.length > 128 ||
    input.shapes.length > 128 ||
    input.headings.length + input.captions.length > 512 ||
    input.relations.length > 160 ||
    boxes.some(
      (box) =>
        !Object.values(box).every(Number.isFinite) ||
        box.left > box.right ||
        box.top > box.bottom,
    ) ||
    input.relations.some(
      (points) =>
        points.length < 2 ||
        points.length > 65 ||
        points.some((p) => !Number.isFinite(p.x) || !Number.isFinite(p.y)),
    )
  )
    return { ...result, complete: false };
  const borders = input.frames.flatMap(edges);
  for (const heading of input.headings)
    for (const shape of input.shapes)
      if (gap(heading, shape) < 2 - 0.001) result.headingNodeContacts++;
  for (const caption of input.captions) {
    if (borders.some((border) => gap(caption, border) < 3 - 0.001))
      result.captionFrameContacts++;
    if (input.headings.some((heading) => gap(caption, heading) < 4 - 0.001))
      result.captionHeadingContacts++;
    if (input.shapes.some((shape) => gap(caption, shape) < 2 - 0.001))
      result.captionNodeContacts++;
  }
  const owner = (point: Point) => {
    let closest = -1,
      distance = Number.POSITIVE_INFINITY;
    for (const [i, box] of input.shapes.entries()) {
      const current = gap(
        { left: point.x, top: point.y, right: point.x, bottom: point.y },
        box,
      );
      if (current < distance) {
        closest = i;
        distance = current;
      }
    }
    return closest;
  };
  for (const points of input.relations) {
    const start = owner(points[0]),
      end = owner(points[points.length - 1]);
    for (const [i, box] of input.shapes.entries())
      if (
        i !== start &&
        i !== end &&
        points.slice(1).some((point, j) => insideSegment(points[j], point, box))
      )
        result.relationNodeCrossings++;
  }
  return result;
}

/** Audit C4 candidates without asking Mermaid for another rendering. All
 * coordinates are converted to the root SVG units, independent of preview
 * scaling. Dense inputs are capped before sampling their relation paths. */
export function auditC4Geometry(svg: SVGSVGElement): C4GeometryAudit {
  const empty = {
    captionFrameContacts: 0,
    captionHeadingContacts: 0,
    captionNodeContacts: 0,
    headingNodeContacts: 0,
    relationNodeCrossings: 0,
    complete: false,
  };
  const root = svg.getScreenCTM();
  if (!root || root.a <= 0 || root.d <= 0 || root.b || root.c) return empty;
  const inverse = root.inverse();
  const rect = (element: SVGGraphicsElement): Box => {
    const b = element.getBoundingClientRect();
    const a = new DOMPoint(b.left, b.top).matrixTransform(inverse),
      z = new DOMPoint(b.right, b.bottom).matrixTransform(inverse);
    return { left: a.x, top: a.y, right: z.x, bottom: z.y };
  };
  const frames = [
    ...svg.querySelectorAll<SVGRectElement>("g > rect[width]"),
  ].filter(
    (frame) =>
      !frame.closest(".c4-shape,defs") &&
      frame.getAttribute("data-zg-role") !== "paper" &&
      getComputedStyle(frame).stroke !== "none",
  );
  const shapes = [...svg.querySelectorAll<SVGGElement>(".c4-shape")];
  const links = [
    ...svg.querySelectorAll<SVGGeometryElement>(
      "line[marker-end],path[marker-end],line[marker-start],path[marker-start]",
    ),
  ].filter((link) => !link.closest("defs"));
  if (
    frames.length > 128 ||
    shapes.length > 128 ||
    links.length > 160 ||
    svg.querySelectorAll("text").length > 512
  )
    return empty;
  const headings = frames.flatMap((frame) => [
    ...(frame.parentElement?.querySelectorAll<SVGTextElement>(
      ":scope > text[x][y]",
    ) ?? []),
  ]);
  const captions = links.flatMap((link) => {
    const labels: SVGTextElement[] = [];
    for (
      let label = link.nextElementSibling;
      label;
      label = label.nextElementSibling
    ) {
      if (links.includes(label as SVGGeometryElement)) break;
      if (label.localName === "text" && label.textContent?.trim())
        labels.push(label as SVGTextElement);
    }
    return labels;
  });
  const relations: Point[][] = [];
  for (const link of links) {
    const matrix = link.getScreenCTM();
    if (!matrix) return empty;
    const transform = inverse.multiply(matrix),
      length = link.getTotalLength();
    if (!Number.isFinite(length) || length <= 0) return empty;
    const steps =
      link.localName === "line"
        ? 1
        : Math.min(64, Math.max(4, Math.ceil(length / 8)));
    relations.push(
      Array.from({ length: steps + 1 }, (_, i) =>
        link.getPointAtLength((length * i) / steps).matrixTransform(transform),
      ),
    );
  }
  return c4GeometryCounts({
    frames: frames.map(rect),
    headings: headings.map(rect),
    captions: captions.map(rect),
    shapes: shapes.map(rect),
    relations,
  });
}
