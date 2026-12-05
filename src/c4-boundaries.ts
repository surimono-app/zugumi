import { routeC4CaptionLeader } from "./c4-routes";
import { c4CaptionLocks } from "./c4-source";
import { breakLabel } from "./layout/measure";

interface Extent {
  left: number;
  top: number;
  right: number;
  bottom: number;
}
interface Segment {
  a: DOMPoint;
  b: DOMPoint;
}

/** C4 leaves a large unpainted title band even when no title is authored.
 * A print candidate may remove that surrounding blank area; neither children
 * nor the relation geometry moves. Reserve enough space for strokes/markers,
 * whose ink is not included by the interoperable no-argument getBBox(). */
export function fitC4Viewport(svg: SVGSVGElement) {
  const ink = svg.getBBox();
  if (
    ![ink.x, ink.y, ink.width, ink.height].every(Number.isFinite) ||
    ink.width <= 0 ||
    ink.height <= 0
  )
    return;
  const padding = 10;
  svg.setAttribute(
    "viewBox",
    [
      ink.x - padding,
      ink.y - padding,
      ink.width + padding * 2,
      ink.height + padding * 2,
    ].join(" "),
  );
}

// Clip each piece of a printed relation to the label rectangle, including
// near-diagonal entry lines and the curves between two C4 elements.
function touches({ a, b }: Segment, box: Extent, gap: number) {
  let enter = 0,
    exit = 1;
  for (const [x, d, lo, hi] of [
    [a.x, b.x - a.x, box.left - gap, box.right + gap],
    [a.y, b.y - a.y, box.top - gap, box.bottom + gap],
  ]) {
    if (!d) {
      if (x < lo || x > hi) return false;
      continue;
    }
    const t = (lo - x) / d,
      u = (hi - x) / d;
    enter = Math.max(enter, Math.min(t, u));
    exit = Math.min(exit, Math.max(t, u));
    if (enter > exit) return false;
  }
  return true;
}

function relationSegments(svg: SVGSVGElement, exclude?: SVGGeometryElement) {
  const segments: Segment[] = [];
  for (const link of svg.querySelectorAll<SVGGeometryElement>(
    "line[marker-end],path[marker-end],line[marker-start],path[marker-start],path[data-zg-c4-caption-leader]",
  )) {
    if (link === exclude || link.closest("defs,marker")) continue;
    const matrix = link.getScreenCTM();
    if (!matrix) continue;
    const length = link.getTotalLength();
    const steps =
      link.tagName === "line"
        ? 1
        : Math.min(48, Math.max(2, Math.ceil(length / 8)));
    let a = link.getPointAtLength(0).matrixTransform(matrix);
    for (let i = 1; i <= steps; i++) {
      const b = link
        .getPointAtLength((length * i) / steps)
        .matrixTransform(matrix);
      segments.push({ a, b });
      a = b;
    }
  }
  return segments;
}

/** A boundary is permeable to relations, but its stroke must not run through
 * a caption. Keep the four edges separate rather than treating the entire
 * enclosing rectangle as an obstacle for its own children. */
function boundaryFrames(svg: SVGSVGElement) {
  return [...svg.querySelectorAll<SVGRectElement>("g > rect[width]")].filter(
    (rect) => !rect.closest(".c4-shape,defs"),
  );
}

function boundarySegments(frames: SVGRectElement[]): Segment[] {
  return frames.flatMap((frame) => {
    const b = frame.getBoundingClientRect();
    const p = [
      new DOMPoint(b.left, b.top),
      new DOMPoint(b.right, b.top),
      new DOMPoint(b.right, b.bottom),
      new DOMPoint(b.left, b.bottom),
    ];
    return p.map((a, i) => ({ a, b: p[(i + 1) % 4] }));
  });
}

function boundaryHeadings(frames: SVGRectElement[]) {
  return frames.flatMap((frame) => [
    ...(frame.parentElement?.querySelectorAll<SVGTextElement>(
      ":scope > text[x][y]",
    ) ?? []),
  ]);
}

function extent(boxes: Extent[]): Extent {
  return {
    left: Math.min(...boxes.map((box) => box.left)),
    right: Math.max(...boxes.map((box) => box.right)),
    top: Math.min(...boxes.map((box) => box.top)),
    bottom: Math.max(...boxes.map((box) => box.bottom)),
  };
}

/** Penalize growth of the paper's limiting dimension. A tall narrow diagram
 * should use spare horizontal room before making its captions longer below it. */
export function c4ExtentCost(
  ink: Extent,
  candidate: Extent,
  paperAspect?: number,
) {
  const extraWidth =
    Math.max(0, ink.left - candidate.left) +
    Math.max(0, candidate.right - ink.right);
  const extraHeight =
    Math.max(0, ink.top - candidate.top) +
    Math.max(0, candidate.bottom - ink.bottom);
  if (!paperAspect || !Number.isFinite(paperAspect) || paperAspect <= 0)
    return extraWidth * 1.5 + extraHeight * 0.5;
  const width = ink.right - ink.left;
  const height = ink.bottom - ink.top;
  const growth =
    Math.max(width + extraWidth, (height + extraHeight) * paperAspect) -
    Math.max(width, height * paperAspect);
  return growth * 2.5 + (extraWidth + extraHeight) * 0.08;
}

function relationLabels(link: SVGGeometryElement) {
  const labels: SVGTextElement[] = [];
  for (
    let next = link.nextElementSibling;
    next;
    next = next.nextElementSibling
  ) {
    if (
      next.matches(
        "line[marker-end],path[marker-end],line[marker-start],path[marker-start]",
      )
    )
      break;
    if (next.localName === "text") labels.push(next as SVGTextElement);
  }
  return labels;
}

function captionDistance(box: Extent, points: DOMPoint[]) {
  return Math.min(
    ...points.map((point) =>
      Math.hypot(
        Math.max(box.left - point.x, 0, point.x - box.right),
        Math.max(box.top - point.y, 0, point.y - box.bottom),
      ),
    ),
  );
}

/** A thin, unmarked leader disambiguates a caption that has no free nearby
 * position. It is presentation ink, not another C4 relation; original links,
 * markers, labels and their sibling order remain unchanged. */
function connectC4DistantCaptions(
  svg: SVGSVGElement,
  links: SVGGeometryElement[],
  detailed: boolean,
  paperAspect?: number,
  locked = new Set<number>(),
) {
  const shapes = [...svg.querySelectorAll<SVGGraphicsElement>(".c4-shape")];
  const allText = [...svg.querySelectorAll<SVGTextElement>("text")].filter(
    (text) => !text.closest("defs"),
  );
  const boundaries = boundaryFrames(svg);
  const borders = boundarySegments(boundaries);
  const headings = boundaryHeadings(boundaries);
  let searched = 0;
  for (const [index, link] of links.entries()) {
    if (locked.has(index)) continue;
    const labels = relationLabels(link);
    const matrix = link.getScreenCTM();
    if (
      !labels.length ||
      !matrix ||
      matrix.a <= 0 ||
      matrix.d <= 0 ||
      matrix.b ||
      matrix.c
    )
      continue;
    const inverse = matrix.inverse();
    const local = (box: Extent) => {
      const a = new DOMPoint(box.left, box.top).matrixTransform(inverse);
      const b = new DOMPoint(box.right, box.bottom).matrixTransform(inverse);
      return { left: a.x, top: a.y, right: b.x, bottom: b.y };
    };
    let block = local(
      extent(labels.map((label) => label.getBoundingClientRect())),
    );
    const length = link.getTotalLength();
    const samples = Array.from({ length: 49 }, (_, i) =>
      link.getPointAtLength((length * i) / 48),
    );
    if (captionDistance(block, samples) <= 24) continue;
    if (!detailed && searched++ >= 12) break;
    const anchors = [0.5, 0.35, 0.65].map((fraction) =>
      link.getPointAtLength(length * fraction),
    );
    const obstacles = [
      ...shapes,
      ...allText.filter(
        (text) => !labels.includes(text) && !text.closest(".c4-shape"),
      ),
    ].map((node) => local(node.getBoundingClientRect()));
    const segments = relationSegments(svg, link).map(({ a, b }) => ({
      a: a.matrixTransform(inverse),
      b: b.matrixTransform(inverse),
    }));
    let points = routeC4CaptionLeader(
      block,
      anchors,
      obstacles,
      segments,
      detailed ? 20 : 8,
    );
    const lengthOf = (path: { x: number; y: number }[]) =>
      path
        .slice(1)
        .reduce(
          (sum, point, i) =>
            sum + Math.hypot(point.x - path[i].x, point.y - path[i].y),
          0,
        );
    const pathBounds = (path: { x: number; y: number }[]) =>
      extent(
        path.map((point) => ({
          left: point.x,
          right: point.x,
          top: point.y,
          bottom: point.y,
        })),
      );
    const currentInk = extent([
      ...obstacles,
      block,
      ...boundaries.map((rect) => local(rect.getBoundingClientRect())),
    ]);
    // Avoid wrapping an annotation all the way around a component merely
    // because its first free caption position was on the wrong side of it.
    // Compare six positions for a missing/long leader or one widening the page.
    if (
      detailed &&
      (!points ||
        lengthOf(points) > Math.max(120, captionDistance(block, samples) * 3) ||
        c4ExtentCost(currentInk, pathBounds(points), paperAspect) > 1)
    ) {
      const frames = boundaries.map((rect) =>
        local(rect.getBoundingClientRect()),
      );
      const frameEdges = borders.map(({ a, b }) => ({
        a: a.matrixTransform(inverse),
        b: b.matrixTransform(inverse),
      }));
      const frameHeadings = headings.map((label) =>
        local(label.getBoundingClientRect()),
      );
      const relevant = frames.filter((frame) =>
        [samples[0], samples[samples.length - 1]].some(
          (p) =>
            p.x >= frame.left &&
            p.x <= frame.right &&
            p.y >= frame.top &&
            p.y <= frame.bottom,
        ),
      );
      const frame = extent(
        relevant.length
          ? relevant
          : shapes.map((shape) => local(shape.getBoundingClientRect())),
      );
      const w = block.right - block.left,
        h = block.bottom - block.top;
      const middle = anchors[0];
      const candidates = [
        { left: middle.x - w / 2, top: frame.top - h - 6 },
        { left: block.left, top: frame.top - h - 6 },
        { left: middle.x - w / 2, top: frame.bottom + 6 },
        { left: block.left, top: frame.bottom + 6 },
        { left: frame.left - w - 6, top: middle.y - h / 2 },
        { left: frame.right + 6, top: middle.y - h / 2 },
      ];
      if (frame.right - frame.left >= w + 8) {
        const left = Math.max(
          frame.left + 4,
          Math.min(frame.right - w - 4, middle.x - w / 2),
        );
        candidates.push(
          { left, top: frame.top - h - 6 },
          { left, top: frame.bottom + 6 },
        );
      }
      const allSegments = relationSegments(svg).map(({ a, b }) => ({
        a: a.matrixTransform(inverse),
        b: b.matrixTransform(inverse),
      }));
      const ink = currentInk;
      const score = (path: { x: number; y: number }[], candidate: Extent) =>
        lengthOf(path) +
        (path.length - 2) * 18 +
        Math.hypot(candidate.left - block.left, candidate.top - block.top) *
          0.3 +
        c4ExtentCost(ink, extent([candidate, pathBounds(path)]), paperAspect);
      let best = points
        ? { points, block, score: score(points, block) }
        : undefined;
      for (const position of candidates) {
        const candidate = {
          ...position,
          right: position.left + w,
          bottom: position.top + h,
        };
        if (
          obstacles.some((box) => overlaps(candidate, box, 3)) ||
          frameHeadings.some((box) => overlaps(candidate, box, 4)) ||
          frameEdges.some((edge) => touches(edge, candidate, 3.5)) ||
          allSegments.some((segment) => touches(segment, candidate, 2))
        )
          continue;
        const path = routeC4CaptionLeader(
          candidate,
          anchors,
          obstacles,
          segments,
        );
        if (!path) continue;
        const value = score(path, candidate);
        if (!best || value < best.score)
          best = { points: path, block: candidate, score: value };
      }
      if (best) {
        const dx = best.block.left - block.left,
          dy = best.block.top - block.top;
        if (dx || dy)
          for (const label of labels) {
            const lm = label.getScreenCTM();
            if (!lm) continue;
            label.setAttribute(
              "transform",
              `translate(${(dx * matrix.a) / lm.a} ${(dy * matrix.d) / lm.d}) ${label.getAttribute("transform") ?? ""}`.trim(),
            );
          }
        points = best.points;
        block = best.block;
      }
    }
    if (!points) continue;
    const leader = svg.ownerDocument.createElementNS(
      "http://www.w3.org/2000/svg",
      "path",
    );
    leader.setAttribute(
      "d",
      points
        .map((point, i) => `${i ? "L" : "M"}${point.x},${point.y}`)
        .join(" "),
    );
    leader.setAttribute("data-zg-c4-caption-leader", String(index));
    leader.setAttribute("data-zg-rule", "line");
    leader.setAttribute("aria-hidden", "true");
    leader.setAttribute("fill", "none");
    leader.setAttribute("stroke", getComputedStyle(link).stroke);
    leader.setAttribute("stroke-width", "0.75");
    leader.setAttribute("stroke-dasharray", "2 3");
    const transform = link.getAttribute("transform");
    if (transform) leader.setAttribute("transform", transform);
    link.parentElement?.insertBefore(leader, link);
  }
}

function overlaps(a: Extent, b: Extent, gap = 3) {
  return (
    a.left < b.right + gap &&
    a.right > b.left - gap &&
    a.top < b.bottom + gap &&
    a.bottom > b.top - gap
  );
}

/** Reserve a header above its existing children without moving graph geometry.
 * Return no plan if the new band would escape a parent or enclose other nodes. */
export function planC4HeaderBand(
  frame: Extent,
  labels: Extent[],
  nodes: Extent[],
  others: { box: Extent; headings: Extent[] }[],
  horizontalRules: Extent[] = [],
): { shift: number; top: number } | undefined {
  if (
    !labels.length ||
    !labels.some((label) => nodes.some((node) => overlaps(label, node, 2)))
  )
    return;
  const contains = (a: Extent, b: Extent) =>
    b.left >= a.left - 0.5 &&
    b.right <= a.right + 0.5 &&
    b.top >= a.top - 0.5 &&
    b.bottom <= a.bottom + 0.5;
  const block = extent(labels);
  const children = nodes.filter((node) => contains(frame, node));
  const below = children.filter(
    (node) => node.right > block.left && node.left < block.right,
  );
  if (!below.length) return;
  const first = Math.min(...below.map((node) => node.top));
  let shift = Math.max(0, block.bottom + 4 - first);
  // A relation's last horizontal elbow may run just above its target node.
  // Reserve the same clearance above that ink while leaving its endpoint fixed.
  for (let pass = 0; pass < 3; pass++) {
    const previous = shift;
    for (const label of labels) {
      const candidate = {
        ...label,
        top: label.top - shift,
        bottom: label.bottom - shift,
      };
      for (const rule of horizontalRules)
        if (overlaps(candidate, rule, 2))
          shift = Math.max(shift, label.bottom + 4 - rule.top);
    }
    if (shift === previous) break;
  }
  if (!Number.isFinite(shift) || shift <= 0 || shift > 128) return;
  const moved = labels.map((label) => ({
    ...label,
    top: label.top - shift,
    bottom: label.bottom - shift,
  }));
  const top = Math.min(frame.top, block.top - shift - 6);
  const band = { ...frame, top, bottom: frame.top };
  if (
    nodes.some((node) => !children.includes(node) && overlaps(band, node, 2)) ||
    moved.some(
      (label) =>
        label.left < frame.left + 2 ||
        label.right > frame.right - 2 ||
        nodes.some((node) => overlaps(label, node, 2)),
    ) ||
    others.some(
      ({ box, headings }) =>
        (contains(box, frame)
          ? top < box.top + 4
          : !contains(frame, box) && overlaps(band, box, 2)) ||
        moved.some((label) =>
          headings.some((heading) => overlaps(label, heading, 4)),
        ),
    )
  )
    return;
  return { shift, top };
}

function reserveC4BoundaryHeaders(svg: SVGSVGElement) {
  const frames = boundaryFrames(svg);
  const nodes = [...svg.querySelectorAll<SVGGraphicsElement>(".c4-shape")];
  if (frames.length > 128 || nodes.length > 128) return;
  const entries = frames.map((rect) => ({
    rect,
    labels: boundaryHeadings([rect]),
  }));
  // Inner frames first; an enclosing frame can then see their current extent.
  entries.sort(
    (a, b) =>
      a.rect.getBoundingClientRect().height -
      b.rect.getBoundingClientRect().height,
  );
  for (const entry of entries) {
    const { rect, labels } = entry;
    if (!labels.length || labels.length > 3) continue;
    const matrix = rect.getScreenCTM();
    if (!matrix || matrix.a <= 0 || matrix.d <= 0 || matrix.b || matrix.c)
      continue;
    const labelMatrices = labels.map((label) => label.getScreenCTM());
    if (labelMatrices.some((m) => !m || m.a <= 0 || m.d <= 0 || m.b || m.c))
      continue;
    const inverse = matrix.inverse();
    const box = (element: SVGGraphicsElement): Extent => {
      const b = element.getBoundingClientRect();
      const a = new DOMPoint(b.left, b.top).matrixTransform(inverse),
        z = new DOMPoint(b.right, b.bottom).matrixTransform(inverse);
      return { left: a.x, top: a.y, right: z.x, bottom: z.y };
    };
    const original = box(rect);
    const labelBoxes = labels.map(box),
      nodeBounds = nodes.map(box),
      otherBounds = entries
        .filter((other) => other !== entry)
        .map((other) => ({
          box: box(other.rect),
          headings: other.labels.map(box),
        }));
    let plan = planC4HeaderBand(original, labelBoxes, nodeBounds, otherBounds);
    if (!plan) continue;
    const rules = relationSegments(svg).flatMap(({ a, b }) => {
      const from = a.matrixTransform(inverse),
        to = b.matrixTransform(inverse);
      return Math.abs(from.y - to.y) < 0.5
        ? [
            {
              left: Math.min(from.x, to.x),
              right: Math.max(from.x, to.x),
              top: Math.min(from.y, to.y),
              bottom: Math.max(from.y, to.y),
            },
          ]
        : [];
    });
    plan =
      planC4HeaderBand(original, labelBoxes, nodeBounds, otherBounds, rules) ??
      plan;
    rect.setAttribute("y", String(plan.top));
    rect.setAttribute("height", String(original.bottom - plan.top));
    for (const [i, label] of labels.entries()) {
      const lm = labelMatrices[i];
      if (!lm) continue;
      label.setAttribute(
        "transform",
        `translate(0 ${(-plan.shift * matrix.d) / lm.d}) ${label.getAttribute("transform") ?? ""}`.trim(),
      );
    }
  }
}

function rewrapLabel(
  svg: SVGSVGElement,
  label: SVGTextElement,
  width: number,
  canvas: CanvasRenderingContext2D,
) {
  const cs = getComputedStyle(label);
  canvas.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
  const spans = [...label.querySelectorAll("tspan")];
  const originals = (spans.length ? spans : [label]).map(
    (span) => span.textContent ?? "",
  );
  if (originals.every((line) => canvas.measureText(line).width <= width))
    return;
  const lines = originals.flatMap((text) =>
    breakLabel(
      text
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;"),
      width,
      (text) => canvas.measureText(text).width,
      true,
    ),
  );
  const x = label.getAttribute("x") ?? "0";
  const y = Number.parseFloat(label.getAttribute("y") ?? "0");
  label.replaceChildren();
  for (const [i, line] of lines.entries()) {
    const span = svg.ownerDocument.createElementNS(
      "http://www.w3.org/2000/svg",
      "tspan",
    );
    span.setAttribute("x", x);
    span.setAttribute(
      "y",
      String(y + i * Number.parseFloat(cs.fontSize) * 1.2),
    );
    span.textContent = line;
    label.append(span);
  }
}

/** Keep each relation and its endpoint markers in place. Reflow its label as a
 * block beside the line, trying a bounded set of nearby unoccupied positions. */
export function positionC4RelationLabels(
  svg: SVGSVGElement,
  width = 150,
  paperAspect?: number,
  source?: string,
) {
  const canvas = document.createElement("canvas").getContext("2d");
  if (!canvas) return;
  const links = [
    ...svg.querySelectorAll<SVGGeometryElement>(
      "line[marker-end],path[marker-end],line[marker-start],path[marker-start]",
    ),
  ].filter((link) => !link.closest("defs,marker"));
  if (links.length > 80) return;
  const locked = source
    ? c4CaptionLocks(
        source,
        links.map((link) =>
          relationLabels(link).map((label) => label.textContent ?? ""),
        ),
      )
    : new Set<number>();
  if (!locked || locked.size === links.length) return;
  for (const leader of svg.querySelectorAll("[data-zg-c4-caption-leader]"))
    leader.remove();
  reserveC4BoundaryHeaders(svg);
  const detailed =
    links.length <= 12 && svg.querySelectorAll("text").length <= 96;
  const shapes = [...svg.querySelectorAll(".c4-shape")].map((node) =>
    node.getBoundingClientRect(),
  );
  const segments = relationSegments(svg);
  const frames = boundaryFrames(svg);
  const borders = boundarySegments(frames);
  const headings = new Set(boundaryHeadings(frames));
  const frameBoxes = frames.map((frame) => frame.getBoundingClientRect());
  const headingBoxes = [...headings].map((text) =>
    text.getBoundingClientRect(),
  );
  const staticInk = [...shapes, ...frameBoxes, ...headingBoxes];
  const occupied = staticInk.length ? extent(staticInk) : undefined;
  const originalLabels = new Map(
    links.map((link) => [
      link,
      relationLabels(link).map(
        (label) => label.cloneNode(true) as SVGTextElement,
      ),
    ]),
  );
  // Moving a later caption can free the best place for an earlier one. A
  // second bounded pass reuses the original runs rather than accumulating wraps.
  for (let pass = 0; pass < (detailed ? 2 : 1); pass++)
    for (const [index, link] of links.entries()) {
      if (locked.has(index)) continue;
      const labels = relationLabels(link);
      if (!labels.length) continue;
      const matrix = labels[0].getScreenCTM();
      const linkMatrix = link.getScreenCTM();
      if (
        !matrix ||
        !linkMatrix ||
        matrix.a <= 0 ||
        matrix.d <= 0 ||
        matrix.b ||
        matrix.c
      )
        continue;
      const otherText = [...svg.querySelectorAll<SVGTextElement>("text")]
        .filter((text) => !labels.includes(text) && !text.closest("defs"))
        .map((text) => ({
          box: text.getBoundingClientRect(),
          gap: (headings.has(text) ? 4 : 1) * matrix.a,
        }));
      const original = labels.map((label) => label.getBoundingClientRect());
      const safe = (boxes: Extent[]) =>
        boxes.every(
          (box) =>
            !shapes.some((shape) => overlaps(box, shape)) &&
            !otherText.some((text) => overlaps(box, text.box, text.gap)) &&
            // Leave a half-pixel reserve for the subsequent viewBox change;
            // browser text bounds can move fractionally when its scale changes.
            !borders.some((border) => touches(border, box, 3.5 * matrix.a)) &&
            !segments.some((segment) => touches(segment, box, 2)),
        );
      const length = link.getTotalLength();
      const samples = Array.from({ length: 49 }, (_, i) =>
        link.getPointAtLength((length * i) / 48).matrixTransform(linkMatrix),
      );
      // The relation name and technology are one caption. A collision-free block
      // above an unrelated boundary is still too far away to identify its line.
      if (
        safe(original) &&
        captionDistance(extent(original), samples) <= 24 * matrix.a
      )
        continue;
      const saved = labels.map(
        (label) => label.cloneNode(true) as SVGTextElement,
      );
      const authored = originalLabels.get(link) ?? saved;
      let best: { score: number; labels: SVGTextElement[] } | undefined;
      const start = link.getPointAtLength(0).matrixTransform(linkMatrix);
      const end = link.getPointAtLength(length).matrixTransform(linkMatrix);
      const horizontal = Math.abs(end.x - start.x) >= Math.abs(end.y - start.y);
      // A two-character column can win a proximity score while becoming unreadable.
      // Technology names keep complete Latin tokens such as HTTPS and Transaction.
      let minimumWidth =
        (labels[0].textContent?.trim().length ?? 0) > 10 ? 56 : 30;
      for (const [i, label] of labels.entries()) {
        if (!i) continue;
        const cs = getComputedStyle(label);
        canvas.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
        const spans = [...authored[i].querySelectorAll("tspan")];
        const technology = spans.length
          ? spans.map((span) => span.textContent).join(" ")
          : authored[i].textContent;
        for (const word of (technology ?? "").match(
          /[A-Za-z0-9][A-Za-z0-9._:+-]*/g,
        ) ?? [])
          minimumWidth = Math.max(
            minimumWidth,
            canvas.measureText(`[${word}]`).width + 1,
          );
      }
      // A narrow inter-node lane needs a narrow multiline caption. Compare all
      // nearby candidates before accepting a distant space beyond either node.
      for (const wrapWidth of [
        ...new Set(
          (detailed ? [width, 100, 72, 56, 44, 30] : [width, 72]).map((w) =>
            Math.max(minimumWidth, Math.min(width, w)),
          ),
        ),
      ]) {
        labels.forEach((label, i) => {
          label.replaceChildren(
            ...[...authored[i].childNodes].map((node) => node.cloneNode(true)),
          );
        });
        for (const label of labels) rewrapLabel(svg, label, wrapWidth, canvas);
        const measured = labels.map((label) => label.getBoundingClientRect());
        const w = Math.max(...measured.map((box) => box.width));
        const h =
          measured.reduce((sum, box) => sum + box.height, 0) +
          (labels.length - 1) * 3;
        for (const fraction of detailed
          ? [0.5, 0.35, 0.65, 0.2, 0.8]
          : [0.5, 0.35, 0.65]) {
          const middle = link
            .getPointAtLength(length * fraction)
            .matrixTransform(linkMatrix);
          const candidates = [5, -5, 14, -14, 28, -28, 44, -44].map((gap) => ({
            top: horizontal
              ? middle.y + (gap > 0 ? -h - gap : -gap)
              : middle.y - h / 2,
            left: horizontal
              ? middle.x - w / 2
              : middle.x + (gap > 0 ? gap : gap - w),
          }));
          const before = link
            .getPointAtLength(Math.max(0, length * fraction - 2))
            .matrixTransform(linkMatrix);
          const after = link
            .getPointAtLength(Math.min(length, length * fraction + 2))
            .matrixTransform(linkMatrix);
          const tangent = Math.hypot(after.x - before.x, after.y - before.y);
          if (tangent > 0) {
            const nx = -(after.y - before.y) / tangent,
              ny = (after.x - before.x) / tangent;
            const support = (Math.abs(nx) * w) / 2 + (Math.abs(ny) * h) / 2;
            for (const side of [-1, 1])
              for (const gap of [5, 12])
                candidates.push({
                  left: middle.x + nx * side * (support + gap) - w / 2,
                  top: middle.y + ny * side * (support + gap) - h / 2,
                });
          }
          const nearby = shapes
            .filter((shape) =>
              horizontal
                ? shape.left < middle.x + w / 2 &&
                  shape.right > middle.x - w / 2
                : shape.top < middle.y + h / 2 &&
                  shape.bottom > middle.y - h / 2,
            )
            .sort(
              (a, b) =>
                Math.abs((a.top + a.bottom) / 2 - middle.y) -
                Math.abs((b.top + b.bottom) / 2 - middle.y),
            )
            .slice(0, detailed ? 6 : 4);
          for (const shape of nearby) {
            if (horizontal) {
              for (const left of detailed
                ? [middle.x - w / 2, middle.x + 5, middle.x - w - 5]
                : [middle.x - w / 2])
                candidates.push(
                  { left, top: shape.top - h - 4 },
                  { left, top: shape.bottom + 4 },
                );
            } else {
              for (const top of detailed
                ? [middle.y - h / 2, middle.y + 5, middle.y - h - 5]
                : [middle.y - h / 2])
                candidates.push(
                  { left: shape.left - w - 4, top },
                  { left: shape.right + 4, top },
                );
            }
          }
          // A border can be only a few pixels away from an otherwise useful
          // lane. Try positions immediately beside its ink before sending the
          // whole caption to the far side of a node or outside the diagram.
          const frameGap = 4 * matrix.a;
          const nearbyFrames = [...frameBoxes]
            .sort(
              (a, b) =>
                captionDistance(a, [middle]) - captionDistance(b, [middle]),
            )
            .slice(0, detailed ? 6 : 2);
          for (const frame of nearbyFrames) {
            candidates.push(
              { left: middle.x - w / 2, top: frame.top - h - frameGap },
              { left: middle.x - w / 2, top: frame.bottom + frameGap },
              { left: frame.left - w - frameGap, top: middle.y - h / 2 },
              { left: frame.right + frameGap, top: middle.y - h / 2 },
            );
            if (detailed && frame.right - frame.left >= w + frameGap * 2) {
              const left = Math.max(
                frame.left + frameGap,
                Math.min(frame.right - w - frameGap, middle.x - w / 2),
              );
              candidates.push(
                { left, top: frame.top - h - frameGap },
                { left, top: frame.bottom + frameGap },
              );
            }
          }
          if (detailed)
            for (const heading of [...headingBoxes]
              .sort(
                (a, b) =>
                  captionDistance(a, [middle]) - captionDistance(b, [middle]),
              )
              .slice(0, 4)) {
              for (const left of [
                middle.x - w / 2,
                middle.x + 5,
                middle.x - w - 5,
              ])
                candidates.push(
                  { left, top: heading.top - h - frameGap },
                  { left, top: heading.bottom + frameGap },
                );
            }
          for (const position of candidates) {
            const left = position.left;
            let top = position.top;
            const target = measured.map((box) => {
              const item = {
                left: left + (w - box.width) / 2,
                right: left + (w + box.width) / 2,
                top,
                bottom: top + box.height,
              };
              top = item.bottom + 3;
              return item;
            });
            if (!safe(target)) continue;
            const distance = Math.hypot(
              left + w / 2 - middle.x,
              position.top + h / 2 - middle.y,
            );
            const originalHeight = original.reduce(
              (sum, box) => sum + box.height,
              0,
            );
            const score =
              captionDistance(extent(target), samples) * 0.75 +
              distance * 0.75 +
              h * 0.12 +
              Math.max(0, h - originalHeight) * 0.8 +
              Math.abs(fraction - 0.5) * 8 +
              // Use spare width/height according to the actual paper aspect.
              (occupied
                ? c4ExtentCost(
                    occupied,
                    {
                      left,
                      top: position.top,
                      right: left + w,
                      bottom: position.top + h,
                    },
                    paperAspect,
                  )
                : 0);
            if (best && score >= best.score) continue;
            best = {
              score,
              labels: labels.map((label, i) => {
                const placed = label.cloneNode(true) as SVGTextElement;
                const dx = (target[i].left - measured[i].left) / matrix.a;
                const dy = (target[i].top - measured[i].top) / matrix.d;
                placed.setAttribute(
                  "transform",
                  `translate(${dx} ${dy}) ${label.getAttribute("transform") ?? ""}`.trim(),
                );
                return placed;
              }),
            };
          }
        }
      }
      labels.forEach((label, i) => {
        label.replaceWith(best?.labels[i] ?? saved[i]);
      });
    }
  connectC4DistantCaptions(svg, links, detailed, paperAspect, locked);
}

/** The official C4 renderer puts both boundary labels on its centreline.
 * Keep the boundary, its children and each relation fixed. Use free space
 * above the first child for the two labels together. */
export function positionC4BoundaryLabels(svg: SVGSVGElement, expand = false) {
  const frames = [
    ...svg.querySelectorAll<SVGRectElement>("g > rect[width]"),
  ].flatMap((rect) => {
    if (!rect.parentElement || rect.closest(".c4-shape,defs")) return [];
    const labels = [
      ...rect.parentElement.querySelectorAll<SVGTextElement>(
        ":scope > text[x][y]",
      ),
    ];
    return labels.length >= 1 && labels.length <= 3
      ? [{ rect, labels, box: rect.getBoundingClientRect() }]
      : [];
  });
  if (!frames.length) return;
  if (expand) {
    const canvas = document.createElement("canvas").getContext("2d");
    const shapes = [...svg.querySelectorAll(".c4-shape")].map((shape) =>
      shape.getBoundingClientRect(),
    );
    for (const frame of [...frames].sort(
      (a, b) => a.box.height - b.box.height,
    )) {
      const { rect, labels } = frame;
      const matrix = rect.getScreenCTM();
      if (!matrix || matrix.d <= 0 || matrix.a <= 0 || matrix.b || matrix.c)
        continue;
      const box = rect.getBoundingClientRect();
      if (canvas)
        for (const label of labels)
          rewrapLabel(
            svg,
            label,
            Math.max(30, (box.width - 12) / matrix.a),
            canvas,
          );
      const ink = labels.map((label) => label.getBoundingClientRect());
      const sideBySide =
        labels.length === 2 &&
        ink.reduce((sum, b) => sum + b.width, 0) + 16 <= box.width;
      const needed =
        (sideBySide
          ? Math.max(...ink.map((b) => b.height))
          : ink.reduce((sum, b) => sum + b.height + 2, 0)) + 6;
      const children = [
        ...shapes,
        ...frames
          .filter((f) => f !== frame)
          .map((f) => f.rect.getBoundingClientRect()),
      ].filter(
        (b) =>
          b.left >= box.left - 1 &&
          b.right <= box.right + 1 &&
          b.top > box.top &&
          b.bottom <= box.bottom + 1,
      );
      if (!children.length) continue;
      const first = Math.min(...children.map((b) => b.top));
      const extra = Math.max(0, needed - (first - box.top));
      const band = {
        left: box.left,
        right: box.right,
        top: box.top - extra,
        bottom: box.top,
      };
      if (
        !extra ||
        shapes.some(
          (shape) => !children.includes(shape) && overlaps(band, shape, 2),
        )
      )
        continue;
      rect.setAttribute("y", String(rect.y.baseVal.value - extra / matrix.d));
      rect.setAttribute(
        "height",
        String(rect.height.baseVal.value + extra / matrix.d),
      );
      for (const label of labels)
        label.setAttribute(
          "transform",
          `translate(0 ${-extra / matrix.d}) ${label.getAttribute("transform") ?? ""}`.trim(),
        );
      frame.box = rect.getBoundingClientRect();
    }
    const view = svg.viewBox.baseVal;
    const ink = svg.getBBox();
    const top = Math.min(view.y, ink.y - 1);
    svg.setAttribute(
      "viewBox",
      [
        view.x,
        top,
        view.width,
        Math.max(view.y + view.height, ink.y + ink.height + 1) - top,
      ].join(" "),
    );
  }
  const obstacles = [
    ...frames.map((f) => f.box),
    ...[...svg.querySelectorAll(".c4-shape > .label-container")].map((el) =>
      el.getBoundingClientRect(),
    ),
  ];
  const textInk = [...svg.querySelectorAll("text")].map((el) => ({
    el,
    box: el.getBoundingClientRect(),
  }));
  const segments = relationSegments(svg);
  for (const { box, labels, rect } of frames) {
    const matrix = rect.getScreenCTM();
    if (!matrix || matrix.a <= 0 || matrix.d <= 0 || matrix.b || matrix.c)
      continue;
    const gap = 2 * matrix.d,
      side = 4 * matrix.a;
    const ceiling = box.top + gap;
    const floor = obstacles.reduce((limit, b) => {
      if (
        b === box ||
        b.top <= box.top ||
        b.bottom > box.bottom + 1 ||
        b.left < box.left - 1 ||
        b.right > box.right + 1
      )
        return limit;
      return Math.min(limit, b.top - gap);
    }, box.bottom - gap);
    const original = labels.map((t) => t.getBoundingClientRect());
    const otherText = textInk
      .filter((item) => !labels.includes(item.el))
      .map((item) => item.box);
    function safe(boxes: Extent[]) {
      return boxes.every(
        (b) =>
          b.top >= ceiling - 0.1 &&
          b.bottom <= floor + 0.1 &&
          b.left >= box.left + side - 0.1 &&
          b.right <= box.right - side + 0.1 &&
          !otherText.some(
            (t) =>
              b.left < t.right + 0.25 &&
              b.right > t.left - 0.25 &&
              b.top < t.bottom + 0.25 &&
              b.bottom > t.top - 0.25,
          ) &&
          !segments.some((s) => touches(s, b, gap)),
      );
    }
    if (safe(original)) continue;
    const width = Math.max(...original.map((b) => b.width));
    const left = box.left + side,
      right = box.right - side - width;
    if (right < left) continue;
    const candidates: Extent[][] = [];
    for (const centre of [0.5, 0, 1, 0.25, 0.75]) {
      let top = ceiling;
      const target = original.map((b) => {
        const x = left + (right - left) * centre + (width - b.width) / 2;
        const r = { left: x, right: x + b.width, top, bottom: top + b.height };
        top = r.bottom + gap;
        return r;
      });
      candidates.push(target);
    }
    // The compact profile sometimes gives two text lines less than one
    // combined line height. Use opposite ends of the same heading band.
    if (
      original.length === 2 &&
      original[0].width + original[1].width + side * 3 <= box.width
    ) {
      for (const firstLeft of [true, false]) {
        const midY =
          ceiling +
          Math.min(
            (floor - ceiling) / 2,
            Math.max(...original.map((b) => b.height)) / 2 + side,
          );
        candidates.push(
          original.map((b, i) => {
            const x =
              (i === 0) === firstLeft ? left : box.right - side - b.width;
            return {
              left: x,
              right: x + b.width,
              top: midY - b.height / 2,
              bottom: midY + b.height / 2,
            };
          }),
        );
      }
    }
    for (const target of candidates) {
      if (!safe(target)) continue;
      labels.forEach((el, i) => {
        const dx = (target[i].left - original[i].left) / matrix.a,
          dy = (target[i].top - original[i].top) / matrix.d;
        el.setAttribute(
          "transform",
          `translate(${dx} ${dy}) ${el.getAttribute("transform") ?? ""}`.trim(),
        );
      });
      break;
    }
  }
}
