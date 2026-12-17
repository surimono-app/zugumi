import { nativeRelativeMatrix } from "./engines/class-reflow";
import {
  type ErBox,
  erBoxContains,
  erBoxesTouch,
  erCaptionShift,
  erExpanded,
  erFiniteBox,
  erHorizontalEnds,
  erPathTokens,
  erRouteNeedsClearance,
  erUnion,
} from "./native-er-clearance";
import type { PaperInput } from "./paper";

const MARK = "data-zg-er-label-clearance";
type Primitive = SVGGraphicsElement;
interface Relation {
  path: SVGPathElement;
  id: string;
  start: { x: number; y: number };
  end: { x: number; y: number };
  markers: ErBox[];
  box: ErBox;
}
interface Caption {
  group: SVGGElement;
  id: string;
  box: ErBox;
  textBox: ErBox;
  background?: ErBox;
}
const primitives =
  "text,rect,line,path,polygon,polyline,circle,ellipse,foreignObject,use,image";
const markerSpecs = {
  onlyOne: [
    { x: 0, y: 9, width: 18, height: 18, path: "M9,0 L9,18 M15,0 L15,18" },
    { x: 18, y: 9, width: 18, height: 18, path: "M3,0 L3,18 M9,0 L9,18" },
  ],
  zeroOrOne: [
    {
      x: 0,
      y: 9,
      width: 30,
      height: 18,
      path: "M9,0 L9,18",
      circle: [21, 9, 6],
    },
    {
      x: 30,
      y: 9,
      width: 30,
      height: 18,
      path: "M21,0 L21,18",
      circle: [9, 9, 6],
    },
  ],
  oneOrMore: [
    {
      x: 18,
      y: 18,
      width: 45,
      height: 36,
      path: "M0,18 Q18,0 36,18 Q18,36 0,18 M42,9 L42,27",
    },
    {
      x: 27,
      y: 18,
      width: 45,
      height: 36,
      path: "M3,9 L3,27 M9,18 Q27,0 45,18 Q27,36 9,18",
    },
  ],
  zeroOrMore: [
    {
      x: 18,
      y: 18,
      width: 57,
      height: 36,
      path: "M0,18 Q18,0 36,18 Q18,36 0,18",
      circle: [48, 18, 6],
    },
    {
      x: 39,
      y: 18,
      width: 57,
      height: 36,
      path: "M21,18 Q39,0 57,18 Q39,36 21,18",
      circle: [9, 18, 6],
    },
  ],
};

function plainPaint(element: SVGElement, svg: SVGSVGElement) {
  let current: Element | null = element;
  while (current && current !== svg.parentElement) {
    const style = getComputedStyle(current);
    if (
      style.filter !== "none" ||
      style.clipPath !== "none" ||
      (style.mask && style.mask !== "none") ||
      style.mixBlendMode !== "normal" ||
      style.vectorEffect !== "none" ||
      (style.textShadow && style.textShadow !== "none") ||
      (current as SVGElement).style?.getPropertyValue("transform")
    )
      return false;
    if (current === svg) return true;
    current = current.parentElement;
  }
  return false;
}
function relative(element: SVGGraphicsElement, svg: SVGSVGElement) {
  const matrix = nativeRelativeMatrix(element, svg);
  if (
    !matrix ||
    Math.abs(matrix.a - 1) > 1e-8 ||
    Math.abs(matrix.d - 1) > 1e-8 ||
    Math.abs(matrix.b) > 1e-8 ||
    Math.abs(matrix.c) > 1e-8
  )
    return;
  return matrix;
}

function strokePad(element: SVGElement) {
  const style = getComputedStyle(element);
  if (style.stroke === "none") return 0;
  if (
    !["miter", "bevel", "round"].includes(style.strokeLinejoin) ||
    !["butt", "round", "square"].includes(style.strokeLinecap)
  )
    return;
  const width = Number.parseFloat(style.strokeWidth);
  const miter =
    style.strokeLinejoin === "miter"
      ? Number.parseFloat(style.strokeMiterlimit)
      : 1;
  if (
    !Number.isFinite(width) ||
    width < 0 ||
    width > 16 ||
    !Number.isFinite(miter) ||
    miter < 1 ||
    miter > 16
  )
    return;
  // A miter cannot extend beyond this radius. Circles have no line join.
  return (width / 2) * (element.localName === "circle" ? 1 : miter);
}
function transformed(box: ErBox, matrix: DOMMatrix): ErBox | undefined {
  const points = [
    [box.left, box.top],
    [box.right, box.top],
    [box.left, box.bottom],
    [box.right, box.bottom],
  ].map(([x, y]) => new DOMPoint(x, y).matrixTransform(matrix));
  const result = {
    left: Math.min(...points.map((p) => p.x)),
    top: Math.min(...points.map((p) => p.y)),
    right: Math.max(...points.map((p) => p.x)),
    bottom: Math.max(...points.map((p) => p.y)),
  };
  return erFiniteBox(result) ? result : undefined;
}
function bounds(
  element: Primitive,
  svg: SVGSVGElement,
  stroke = true,
): ErBox | undefined {
  if (!plainPaint(element, svg)) return;
  const matrix = relative(element, svg);
  if (!matrix) return;
  const measured = element.getBBox();
  let box: ErBox = {
    left: measured.x,
    top: measured.y,
    right: measured.x + measured.width,
    bottom: measured.y + measured.height,
  };
  if (element.localName === "text") {
    const text = element as SVGTextElement,
      count = text.getNumberOfChars();
    if (count > 512) return;
    const characters = [];
    for (let i = 0; i < count; i++) {
      const b = text.getExtentOfChar(i);
      characters.push({
        left: b.x,
        top: b.y,
        right: b.x + b.width,
        bottom: b.y + b.height,
      });
    }
    if (characters.length) box = erUnion([box, ...characters]);
  }
  const pad = stroke ? strokePad(element) : 0;
  return pad === undefined
    ? undefined
    : transformed(erExpanded(box, pad), matrix);
}
export function captionBounds(
  group: SVGGElement,
  svg: SVGSVGElement,
): ErBox | undefined {
  const children = [...group.querySelectorAll<Primitive>(primitives)];
  if (
    children.length !== 2 ||
    children.filter((e) => e.localName === "text").length !== 1 ||
    children.filter(
      (e) => e.localName === "rect" && e.classList.contains("background"),
    ).length !== 1
  )
    return;
  const boxes = children.map((e) => bounds(e, svg));
  if (boxes.some((box) => !box)) return;
  return erUnion(boxes as ErBox[]);
}
// Only a solid, square, fully opaque background proves that a route is
// covered. A transparent or unrecognized fill is preserved, never enlarged.
export function opaqueBackground(
  background: SVGRectElement,
  svg: SVGSVGElement,
) {
  const style = getComputedStyle(background);
  if (
    !/^rgb\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\)$/u.test(style.fill) ||
    Number(style.fillOpacity) !== 1 ||
    style.display === "none" ||
    style.visibility !== "visible" ||
    background.rx.baseVal.value !== 0 ||
    background.ry.baseVal.value !== 0 ||
    !["", "auto", "0", "0px"].includes(style.getPropertyValue("rx")) ||
    !["", "auto", "0", "0px"].includes(style.getPropertyValue("ry"))
  )
    return false;
  let current: Element | null = background;
  while (current) {
    if (Number(getComputedStyle(current).opacity) !== 1) return false;
    if (current === svg) return true;
    current = current.parentElement;
  }
  return false;
}

function markerBounds(
  svg: SVGSVGElement,
  path: SVGPathElement,
  side: "start" | "end",
  endpoint: { x: number; y: number },
  sign: number,
  downwardKind?: keyof typeof markerSpecs,
): ErBox[] | undefined {
  const style = getComputedStyle(path),
    reference = side === "start" ? style.markerStart : style.markerEnd;
  const id = /^url\(["']?#([^"')]+)["']?\)$/u.exec(reference)?.[1];
  const matches = [...svg.querySelectorAll<SVGMarkerElement>("marker")].filter(
    (m) => m.id === id,
  );
  if (matches.length !== 1) return;
  const marker = matches[0];
  const kind = (
    Object.keys(markerSpecs) as Array<keyof typeof markerSpecs>
  ).find((name) => marker.classList.contains(name));
  if (
    !kind ||
    (downwardKind && kind !== downwardKind) ||
    marker.classList.length !== 3 ||
    !marker.classList.contains("marker") ||
    !marker.classList.contains("er")
  )
    return;
  const spec = markerSpecs[kind][side === "start" ? 0 : 1];
  if (
    marker.getAttribute("orient") !== "auto" ||
    marker.hasAttribute("viewBox") ||
    marker.hasAttribute("transform") ||
    getComputedStyle(marker).transform !== "none" ||
    !plainPaint(marker, svg) ||
    Number(marker.getAttribute("refX")) !== spec.x ||
    Number(marker.getAttribute("refY")) !== spec.y ||
    Number(marker.getAttribute("markerWidth")) !== spec.width ||
    Number(marker.getAttribute("markerHeight")) !== spec.height
  )
    return;
  const units = marker.getAttribute("markerUnits") ?? "strokeWidth";
  if (
    !["strokeWidth", "userSpaceOnUse"].includes(units) ||
    (downwardKind && units !== "strokeWidth")
  )
    return;
  const unit =
    units === "strokeWidth" ? Number.parseFloat(style.strokeWidth) : 1;
  if (!Number.isFinite(unit) || unit <= 0 || unit > 16) return;
  const paths = [...marker.querySelectorAll<SVGPathElement>(":scope > path")],
    circles = [...marker.querySelectorAll<SVGCircleElement>(":scope > circle")];
  const circle = "circle" in spec ? spec.circle : undefined;
  if (
    paths.length !== 1 ||
    circles.length !== Number(!!circle) ||
    marker.children.length !== 1 + Number(!!circle) ||
    erPathTokens(paths[0].getAttribute("d") ?? "")?.join(" ") !==
      erPathTokens(spec.path)?.join(" ")
  )
    return;
  if (
    circle &&
    ["cx", "cy", "r"].some(
      (attribute, i) =>
        Number(circles[0].getAttribute(attribute)) !== circle[i],
    )
  )
    return;
  const matrix = new DOMMatrix()
    .translate(endpoint.x, endpoint.y)
    .rotate(downwardKind ? 90 : sign > 0 ? 0 : 180)
    .scale(unit)
    .translate(-spec.x, -spec.y);
  const result: ErBox[] = [];
  for (const shape of [...paths, ...circles]) {
    if (
      shape.hasAttribute("transform") ||
      getComputedStyle(shape).transform !== "none" ||
      !plainPaint(shape, svg)
    )
      return;
    if (downwardKind) {
      const paint = getComputedStyle(shape);
      if (
        !/^rgb\(/u.test(paint.stroke) ||
        Number(paint.strokeOpacity) !== 1 ||
        Number.parseFloat(paint.strokeWidth) <= 0 ||
        (shape.localName === "circle" &&
          (!/^rgb\(/u.test(paint.fill) || Number(paint.fillOpacity) !== 1))
      )
        return;
      for (let e: Element | null = shape; e; e = e.parentElement) {
        const cs = getComputedStyle(e);
        if (
          Number(cs.opacity) !== 1 ||
          cs.visibility !== "visible" ||
          cs.display === "none"
        )
          return;
        if (e === svg) break;
      }
    }
    const b = shape.getBBox(),
      pad = strokePad(shape);
    if (pad === undefined || (downwardKind && !(b.width > 0 && b.height > 0)))
      return;
    const box = transformed(
      erExpanded(
        { left: b.x, top: b.y, right: b.x + b.width, bottom: b.y + b.height },
        pad,
      ),
      matrix,
    );
    if (!box) return;
    result.push(box);
  }
  return result;
}

export function downwardErMarker(
  svg: SVGSVGElement,
  path: SVGPathElement,
  side: "start" | "end",
  point: { x: number; y: number },
  kind: keyof typeof markerSpecs,
) {
  const boxes = markerBounds(svg, path, side, point, 1, kind);
  return boxes && erUnion(boxes);
}

/** Table reflow shares this exact marker contract with caption clearance.
 * Moving tables without recognizing their endpoint ink could create a new
 * hidden cardinality that the subsequent clearance step cannot protect. */
export function knownErRelationshipPaint(
  svg: SVGSVGElement,
  path: SVGPathElement,
): boolean {
  const style = getComputedStyle(path);
  return (
    plainPaint(path, svg) &&
    (!style.markerMid || style.markerMid === "none") &&
    !!markerBounds(svg, path, "start", { x: 0, y: 0 }, 1) &&
    !!markerBounds(svg, path, "end", { x: 0, y: 0 }, 1)
  );
}

function inspect(svg: SVGSVGElement) {
  if (svg.querySelector(".cluster,.clusters > g,foreignObject,use,image,svg"))
    return;
  const nodes = [...svg.querySelectorAll<SVGGElement>("g.node")];
  const paths = [
    ...svg.querySelectorAll<SVGPathElement>(
      'path.relationshipLine[data-edge="true"]',
    ),
  ];
  if (
    nodes.length < 2 ||
    nodes.length > 8 ||
    (paths.length !== nodes.length - 1 &&
      !(nodes.length === 2 && paths.length === 2)) ||
    nodes.some((n) => n.getAttribute("data-look") !== "classic")
  )
    return;
  const nodeIds = nodes.map((node) => node.getAttribute("id"));
  if (nodeIds.some((id) => !id) || new Set(nodeIds).size !== nodeIds.length)
    return;
  const nodeBoxes = nodes.map((node) => bounds(node, svg, false));
  if (nodeBoxes.some((box) => !box)) return;
  const ordered = (nodeBoxes as ErBox[]).sort((a, b) => a.left - b.left);
  const middle = (box: ErBox) => (box.top + box.bottom) / 2;
  if (ordered.some((box) => Math.abs(middle(box) - middle(ordered[0])) > 1))
    return;
  const ids = paths.map((path) => path.getAttribute("data-id"));
  if (ids.some((id) => !id) || new Set(ids).size !== ids.length) return;
  const pairs = new Set<number>(),
    relations: Relation[] = [];
  for (const path of paths) {
    const ends = erHorizontalEnds(path.getAttribute("d") ?? ""),
      matrix = relative(path, svg),
      box = bounds(path, svg);
    if (!ends || !matrix || !box || !plainPaint(path, svg)) return;
    const style = getComputedStyle(path);
    if (style.markerMid && style.markerMid !== "none") return;
    const start = { x: ends.start.x + matrix.e, y: ends.start.y + matrix.f },
      end = { x: ends.end.x + matrix.e, y: ends.end.y + matrix.f };
    const nearest = (point: { x: number; y: number }) =>
      ordered
        .map((b, i) => ({
          i,
          d: Math.hypot(
            Math.max(b.left - point.x, 0, point.x - b.right),
            Math.max(b.top - point.y, 0, point.y - b.bottom),
          ),
        }))
        .sort((a, b) => a.d - b.d);
    const first = nearest(start),
      last = nearest(end),
      pair = Math.min(first[0].i, last[0].i);
    if (
      first[0].d > 24 ||
      last[0].d > 24 ||
      first[1].d < first[0].d + 1 ||
      last[1].d < last[0].d + 1 ||
      Math.abs(first[0].i - last[0].i) !== 1 ||
      (pairs.has(pair) && !(nodes.length === 2 && paths.length === 2))
    )
      return;
    pairs.add(pair);
    const sign = Math.sign(end.x - start.x),
      a = markerBounds(svg, path, "start", start, sign),
      b = markerBounds(svg, path, "end", end, sign);
    if (!a || !b) return;
    relations.push({
      path,
      id: path.getAttribute("data-id") ?? "",
      start,
      end,
      markers: [...a, ...b],
      box,
    });
  }
  const captions: Caption[] = [];
  for (const group of svg.querySelectorAll<SVGGElement>("g.edgeLabel")) {
    if (!group.textContent?.trim()) continue;
    const labels = group.querySelectorAll("g.label[data-id]");
    const id = labels.length === 1 ? labels[0].getAttribute("data-id") : null;
    const owner = relations.find((edge) => edge.id === id),
      box = captionBounds(group, svg);
    if (
      !id ||
      !owner ||
      !box ||
      captions.some((label) => label.id === id) ||
      !relative(group, svg) ||
      box.left < Math.min(owner.start.x, owner.end.x) ||
      box.right > Math.max(owner.start.x, owner.end.x)
    )
      return;
    const text = group.querySelector<SVGTextElement>("text");
    const background = group.querySelector<SVGRectElement>("rect.background");
    if (!text || !background) return;
    const textBox = bounds(text, svg);
    const fillBox = bounds(background, svg, false);
    if (!textBox || !fillBox) return;
    captions.push({
      group,
      id,
      box,
      textBox,
      background: opaqueBackground(background, svg) ? fillBox : undefined,
    });
  }
  const obstacles: ErBox[] = [];
  const shapes = [...svg.querySelectorAll<Primitive>(primitives)];
  if (shapes.length > 1024) return;
  for (const shape of shapes) {
    if (
      shape.closest("defs,marker,clipPath,mask,pattern,g.edgeLabel") ||
      shape.getAttribute("data-zg-role") === "paper"
    )
      continue;
    const style = getComputedStyle(shape);
    if (
      style.display === "none" ||
      style.visibility === "hidden" ||
      Number(style.opacity) === 0 ||
      (style.fill === "none" && style.stroke === "none") ||
      (shape.localName === "path" && !shape.getAttribute("d"))
    )
      continue;
    if (
      !paths.includes(shape as SVGPathElement) &&
      [style.markerStart, style.markerMid, style.markerEnd].some(
        (reference) => reference && reference !== "none",
      )
    )
      return;
    const box = bounds(shape, svg);
    if (!box) return;
    obstacles.push(box);
  }
  const parallel = nodes.length === 2 && paths.length === 2;
  if (parallel && Math.abs(relations[0].start.y - relations[1].start.y) < 1e-6)
    return;
  return { relations, captions, obstacles, parallel };
}

/** Move a known ER caption together with its existing background. Every trial
 * uses the same protection, including the original SDK candidate. Horizontal
 * extent, fonts, tables, routes, markers and author paint remain unchanged.
 * Vertical growth is bounded by the paper at planned scale, so it cannot
 * introduce additional shrinking. Unknown input and late failures are no-ops. */
export function protectErRelationshipLabels(
  svg: SVGSVGElement,
  paper?: PaperInput,
): number {
  const original = svg.innerHTML;
  const originalViewport = svg.getAttribute("viewBox");
  try {
    const observed = inspect(svg);
    if (!observed) return 0;
    const values = (originalViewport ?? "")
      .trim()
      .split(/[\s,]+/u)
      .map(Number);
    if (
      values.length !== 4 ||
      !values.every(Number.isFinite) ||
      values[2] <= 0 ||
      values[3] <= 0
    )
      return 0;
    let viewport = {
      left: values[0],
      top: values[1],
      right: values[0] + values[2],
      bottom: values[1] + values[3],
    };
    const originalBounds = svg.getBBox();
    const topPadding = Math.max(2, originalBounds.y - viewport.top);
    const bottomPadding = Math.max(
      2,
      viewport.bottom - originalBounds.y - originalBounds.height,
    );
    const allowedHeight =
      paper &&
      Number.isFinite(paper.heightPt) &&
      paper.heightPt > 0 &&
      Number.isFinite(paper.plannedScale) &&
      paper.plannedScale > 0
        ? paper.heightPt / (0.75 * paper.plannedScale)
        : values[3];
    if (![topPadding, bottomPadding, allowedHeight].every(Number.isFinite))
      return 0;
    const { relations, captions, obstacles, parallel } = observed;
    const allMarkers = relations.flatMap((edge) => edge.markers);
    let count = 0;
    for (const caption of captions) {
      const owner = relations.find((edge) => edge.id === caption.id);
      if (!owner) throw Error("ER caption lost its relation");
      const foreign = captions
        .filter((label) => label !== caption)
        .map((label) => label.box);
      // Parallel captions must remain visually attached to their own route.
      // The upper route owns the upper side; the lower route owns the lower
      // side. Never place two names together above one of the two lines.
      const side = parallel
        ? owner.start.y === Math.min(...relations.map((edge) => edge.start.y))
          ? "above"
          : "below"
        : "either";
      const blocked = [...obstacles, ...allMarkers, ...foreign];
      const protectedInk = erRouteNeedsClearance(
        caption.textBox,
        owner.box,
        caption.background,
      )
        ? [...allMarkers, owner.box]
        : allMarkers;
      let delta = erCaptionShift(
        caption.box,
        protectedInk,
        blocked,
        viewport,
        2.5,
        side,
      );
      let nextViewport = viewport;
      if (
        delta === undefined &&
        allowedHeight > viewport.bottom - viewport.top
      ) {
        for (const space of [
          { ...viewport, top: viewport.bottom - allowedHeight + topPadding },
          { ...viewport, bottom: viewport.top + allowedHeight - bottomPadding },
        ]) {
          const trial = erCaptionShift(
            caption.box,
            protectedInk,
            blocked,
            space,
            2.5,
            side,
          );
          if (trial === undefined) continue;
          const candidate = {
            ...viewport,
            top: Math.min(viewport.top, caption.box.top + trial - topPadding),
            bottom: Math.max(
              viewport.bottom,
              caption.box.bottom + trial + bottomPadding,
            ),
          };
          if (candidate.bottom - candidate.top > allowedHeight + 1e-6) continue;
          delta = trial;
          nextViewport = candidate;
          break;
        }
      }
      if (delta === undefined) continue;
      caption.group.setAttribute(
        "transform",
        `translate(0,${delta}) ${caption.group.getAttribute("transform") ?? ""}`,
      );
      caption.group.setAttribute(MARK, delta < 0 ? "above" : "below");
      if (nextViewport !== viewport) {
        svg.setAttribute(
          "viewBox",
          `${values[0]} ${nextViewport.top} ${values[2]} ${nextViewport.bottom - nextViewport.top}`,
        );
        viewport = nextViewport;
      }
      const measured = captionBounds(caption.group, svg);
      if (
        !measured ||
        !erBoxContains(viewport, measured) ||
        measured.left < Math.min(owner.start.x, owner.end.x) ||
        measured.right > Math.max(owner.start.x, owner.end.x) ||
        blocked.some((box) => erBoxesTouch(measured, box, 2))
      )
        throw Error("ER caption clearance changed after moving");
      caption.box = measured;
      count++;
    }
    if (count) {
      const box = svg.getBBox();
      if (![box.x, box.y, box.width, box.height].every(Number.isFinite))
        throw Error("ER bounds unavailable after moving");
      // A later viewport expansion can change browser text hinting. Re-read
      // every moved caption in the final viewport before retaining the result.
      const final = inspect(svg);
      if (!final) throw Error("ER geometry changed after moving");
      const finalMarkers = final.relations.flatMap((edge) => edge.markers);
      for (const caption of final.captions.filter((label) =>
        label.group.hasAttribute(MARK),
      )) {
        const others = final.captions
          .filter((label) => label !== caption)
          .map((label) => label.box);
        if (
          !erBoxContains(viewport, caption.box) ||
          [...final.obstacles, ...finalMarkers, ...others].some((obstacle) =>
            erBoxesTouch(caption.box, obstacle, 2),
          )
        )
          throw Error("ER final caption clearance changed");
      }
    }
    return count;
  } catch {
    svg.innerHTML = original;
    if (originalViewport === null) svg.removeAttribute("viewBox");
    else svg.setAttribute("viewBox", originalViewport);
    return 0;
  }
}

// Shared by the bounded four-table adapter to reserve actual marker ink.
export { bounds as erPaintBounds, markerBounds as erRelationshipMarkerBounds };
