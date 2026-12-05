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

interface Segment {
  a: Point;
  b: Point;
}

function crosses(a: Point, b: Point, box: Box, margin = 0) {
  let entry = 0,
    exit = 1;
  for (const [value, delta, lo, hi] of [
    [a.x, b.x - a.x, box.left - margin, box.right + margin],
    [a.y, b.y - a.y, box.top - margin, box.bottom + margin],
  ]) {
    if (Math.abs(delta) < 0.001) {
      if (value < lo || value > hi) return false;
      continue;
    }
    const t = (lo - value) / delta,
      u = (hi - value) / delta;
    entry = Math.max(entry, Math.min(t, u));
    exit = Math.min(exit, Math.max(t, u));
    if (entry > exit) return false;
  }
  return true;
}

function intersects(a: Point, b: Point, c: Point, d: Point) {
  const determinant = (b.x - a.x) * (d.y - c.y) - (b.y - a.y) * (d.x - c.x);
  if (Math.abs(determinant) < 0.001) {
    // Overlapping collinear lines must not look like one relation.
    const dx = b.x - a.x,
      dy = b.y - a.y;
    if (Math.abs((c.x - a.x) * dy - (c.y - a.y) * dx) > 0.5) return false;
    return (
      Math.max(Math.min(a.x, b.x), Math.min(c.x, d.x)) <=
        Math.min(Math.max(a.x, b.x), Math.max(c.x, d.x)) + 0.5 &&
      Math.max(Math.min(a.y, b.y), Math.min(c.y, d.y)) <=
        Math.min(Math.max(a.y, b.y), Math.max(c.y, d.y)) + 0.5
    );
  }
  const t =
    ((c.x - a.x) * (d.y - c.y) - (c.y - a.y) * (d.x - c.x)) / determinant;
  const u =
    ((c.x - a.x) * (b.y - a.y) - (c.y - a.y) * (b.x - a.x)) / determinant;
  return t >= 0 && t <= 1 && u >= 0 && u <= 1;
}

/** A caption that cannot fit beside its relation needs an explicit association.
 * Search a bounded orthogonal visibility grid, without moving any C4 endpoint.
 * Four caption ports, three relation anchors and at most 20 rails per axis keep
 * this fallback independent of the number of possible graph paths. */
export function routeC4CaptionLeader(
  caption: Box,
  anchors: Point[],
  boxes: Box[],
  segments: Segment[] = [],
  maxRails = 20,
): Point[] | undefined {
  if (boxes.length > 160 || segments.length > 512 || anchors.length > 3) return;
  const cx = (caption.left + caption.right) / 2,
    cy = (caption.top + caption.bottom) / 2;
  const starts = [
    { x: cx, y: caption.top - 3 },
    { x: cx, y: caption.bottom + 3 },
    { x: caption.left - 3, y: cy },
    { x: caption.right + 3, y: cy },
  ];
  const obstacles = [caption, ...boxes];
  let best: { score: number; points: Point[] } | undefined;
  for (const end of anchors) {
    const rails = (axis: "x" | "y") => {
      const centre = axis === "x" ? cx : cy,
        target = end[axis];
      const boundaries = [
        ...new Set(
          obstacles.flatMap((box) =>
            axis === "x" ? [box.left, box.right] : [box.top, box.bottom],
          ),
        ),
      ].sort((a, b) => a - b);
      const channels = boundaries.slice(1).flatMap((edge, i) => {
        const gap = edge - boundaries[i];
        return gap >= 2.5 && gap <= 12 ? [(edge + boundaries[i]) / 2] : [];
      });
      return [
        ...new Set([
          centre,
          target,
          ...channels,
          ...obstacles.flatMap((box) =>
            axis === "x"
              ? [box.left - 3, box.right + 3]
              : [box.top - 3, box.bottom + 3],
          ),
        ]),
      ]
        .sort(
          (a, b) =>
            Math.abs(a - centre) +
            Math.abs(a - target) -
            Math.abs(b - centre) -
            Math.abs(b - target),
        )
        .slice(0, Math.max(4, Math.min(20, maxRails)));
    };
    const xs = rails("x"),
      ys = rails("y");
    const consider = (points: Point[]) => {
      const compact = points.filter(
        (p, i) =>
          !i || Math.hypot(p.x - points[i - 1].x, p.y - points[i - 1].y) > 0.1,
      );
      const length = compact
        .slice(1)
        .reduce(
          (sum, p, i) =>
            sum + Math.hypot(p.x - compact[i].x, p.y - compact[i].y),
          0,
        );
      const score = length + (compact.length - 2) * 12;
      if (length > 460 || (best && score >= best.score)) return;
      if (
        compact
          .slice(1)
          .some(
            (p, i) =>
              obstacles.some((box) => crosses(compact[i], p, box, 0.75)) ||
              segments.some(({ a, b }) => intersects(compact[i], p, a, b)),
          )
      )
        return;
      best = { score, points: compact };
    };
    for (const start of starts) {
      consider([start, end]);
      consider([start, { x: start.x, y: end.y }, end]);
      consider([start, { x: end.x, y: start.y }, end]);
      for (const x of xs)
        consider([start, { x, y: start.y }, { x, y: end.y }, end]);
      for (const y of ys)
        consider([start, { x: start.x, y }, { x: end.x, y }, end]);
      for (const x of xs)
        for (const y of ys) {
          consider([start, { x, y: start.y }, { x, y }, { x: end.x, y }, end]);
          consider([start, { x: start.x, y }, { x, y }, { x, y: end.y }, end]);
        }
    }
  }
  return best?.points;
}

/** A finite four-bend detour keeps exact ends and their incident directions.
 * Nearly horizontal/vertical C4 quadratics can cross an intervening box too;
 * oblique and already unobstructed relations retain native geometry. */
export function routeC4Segment(
  a: Point,
  b: Point,
  boxes: Box[],
  directions?: { start: Point; end: Point },
): Point[] | undefined {
  const vertical =
      Math.abs(a.x - b.x) < Math.max(0.01, Math.abs(a.y - b.y) / 4),
    horizontal = Math.abs(a.y - b.y) < Math.max(0.01, Math.abs(a.x - b.x) / 4);
  if (
    (!vertical && !horizontal) ||
    Math.hypot(a.x - b.x, a.y - b.y) < 32 ||
    boxes.length > 64
  )
    return;
  const obstacles = boxes.filter((box) => crosses(a, b, box, 2));
  if (!obstacles.length) return;
  const sign = Math.sign(vertical ? b.y - a.y : b.x - a.x);
  const startDirection = directions?.start ?? {
    x: horizontal ? sign : 0,
    y: vertical ? sign : 0,
  };
  const endDirection = directions?.end ?? startDirection;
  const start = {
    x: a.x + startDirection.x * 12,
    y: a.y + startDirection.y * 12,
  };
  const offsets = [
    ...new Set(
      boxes.flatMap((box) =>
        vertical
          ? [box.left - 12, box.right + 12]
          : [box.top - 12, box.bottom + 12],
      ),
    ),
  ];
  offsets.sort(
    (x, y) =>
      Math.abs(x - (vertical ? a.x : a.y)) -
      Math.abs(y - (vertical ? a.x : a.y)),
  );
  for (const endGap of [12, 24, 36, 48]) {
    if (endGap > Math.hypot(a.x - b.x, a.y - b.y) / 3) continue;
    const end = {
      x: b.x - endDirection.x * endGap,
      y: b.y - endDirection.y * endGap,
    };
    for (const offset of offsets) {
      const points = [
        a,
        start,
        vertical ? { x: offset, y: start.y } : { x: start.x, y: offset },
        vertical ? { x: offset, y: end.y } : { x: end.x, y: offset },
        end,
        b,
      ];
      if (
        points
          .slice(1)
          .every((p, i) => boxes.every((box) => !crosses(points[i], p, box, 4)))
      )
        return points;
    }
  }
}

/** C4 boundary frames are permeable; intervening component/person boxes and boundary text
 * obstruct a relation. Preserve all line attributes, endpoint markers and its
 * sibling label association when replacing a straight line with an SVG path. */
export function routeC4Relations(svg: SVGSVGElement) {
  const shapes = [...svg.querySelectorAll<SVGGraphicsElement>(".c4-shape")];
  // Boundary borders may be crossed, but their names still need clear ink.
  const boundaryText = [
    ...svg.querySelectorAll<SVGRectElement>("g > rect[width]"),
  ]
    .filter((rect) => !rect.closest(".c4-shape,defs"))
    .flatMap((rect) => [
      ...(rect.parentElement?.querySelectorAll<SVGTextElement>(
        ":scope > text[x][y]",
      ) ?? []),
    ]);
  const obstacles = [...shapes, ...boundaryText];
  const links = [
    ...svg.querySelectorAll<SVGGeometryElement>(
      "line[marker-end],line[marker-start],path[marker-end],path[marker-start]",
    ),
  ].filter((line) => !line.closest("defs,marker"));
  if (obstacles.length > 64 || links.length > 80) return;
  for (const line of links) {
    const matrix = line.getScreenCTM();
    if (!matrix || matrix.a <= 0 || matrix.d <= 0 || matrix.b || matrix.c)
      continue;
    const inverse = matrix.inverse();
    let a: Point,
      b: Point,
      directions: { start: Point; end: Point } | undefined;
    if (line.localName === "line") {
      const segment = line as SVGLineElement;
      a = { x: segment.x1.baseVal.value, y: segment.y1.baseVal.value };
      b = { x: segment.x2.baseVal.value, y: segment.y2.baseVal.value };
      const length = Math.hypot(b.x - a.x, b.y - a.y);
      if (!length) continue;
      const direction = { x: (b.x - a.x) / length, y: (b.y - a.y) / length };
      directions = { start: direction, end: direction };
    } else {
      const d = line.getAttribute("d") ?? "";
      if (!/^[\s,MQ\d.eE+-]+$/.test(d)) continue;
      const values =
        d.match(/[MQ]|[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][-+]?\d+)?/g) ?? [];
      if (values.length !== 8 || values[0] !== "M" || values[3] !== "Q")
        continue;
      a = { x: Number(values[1]), y: Number(values[2]) };
      const control = { x: Number(values[4]), y: Number(values[5]) };
      b = { x: Number(values[6]), y: Number(values[7]) };
      const unit = (from: Point, to: Point) => {
        const distance = Math.hypot(to.x - from.x, to.y - from.y);
        return { x: (to.x - from.x) / distance, y: (to.y - from.y) / distance };
      };
      directions = { start: unit(a, control), end: unit(control, b) };
      if (
        ![
          directions.start.x,
          directions.start.y,
          directions.end.x,
          directions.end.y,
        ].every(Number.isFinite)
      )
        continue;
    }
    const boxes = obstacles
      .map((shape) => {
        const rect = shape.getBoundingClientRect();
        const lt = new DOMPoint(rect.left, rect.top).matrixTransform(inverse),
          rb = new DOMPoint(rect.right, rect.bottom).matrixTransform(inverse);
        return { left: lt.x, top: lt.y, right: rb.x, bottom: rb.y };
      })
      .filter(
        (box) =>
          ![a, b].some(
            (p) =>
              p.x >= box.left - 2 &&
              p.x <= box.right + 2 &&
              p.y >= box.top - 2 &&
              p.y <= box.bottom + 2,
          ),
      );
    const points = routeC4Segment(a, b, boxes, directions);
    if (!points) continue;
    const path = svg.ownerDocument.createElementNS(
      "http://www.w3.org/2000/svg",
      "path",
    );
    for (const attr of line.attributes)
      if (!["x1", "x2", "y1", "y2"].includes(attr.name))
        path.setAttribute(attr.name, attr.value);
    path.setAttribute(
      "d",
      points.map((p, i) => `${i ? "L" : "M"}${p.x},${p.y}`).join(" "),
    );
    path.setAttribute("fill", "none");
    path.setAttribute("data-zg-c4-detour", "true");
    line.replaceWith(path);
  }
}
