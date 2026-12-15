import { hasAuthoredC4Paint } from "./c4-print-palette";
import { c4Calls } from "./c4-source";
import { mmToPt, type PaperInput } from "./paper";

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
export interface C4HeaderInput {
  start: Point;
  end: Point;
  leader: Point;
  frame: Box;
  headings: Box[];
  obstacles: Box[];
  strokeWidth: number;
}
const svgNamespace = "http://www.w3.org/2000/svg";
const relationSelector =
  "line[marker-end],line[marker-start],path[marker-end],path[marker-start]";
const leaderSelector = "path[data-zg-c4-caption-leader]";
const markerViewport = Math.hypot(12, 12);

function envelope(a: Point, b: Point, pad = 0): Box {
  return {
    left: Math.min(a.x, b.x) - pad,
    top: Math.min(a.y, b.y) - pad,
    right: Math.max(a.x, b.x) + pad,
    bottom: Math.max(a.y, b.y) + pad,
  };
}

function intersects(a: Box, b: Box) {
  return (
    a.left <= b.right &&
    b.left <= a.right &&
    a.top <= b.bottom &&
    b.top <= a.bottom
  );
}

function validBox(box: Box) {
  return (
    Object.values(box).every(Number.isFinite) &&
    box.left <= box.right &&
    box.top <= box.bottom
  );
}

/** The first and last parts of the original connector remain on its exact
 * axis, and the return must occur before the original caption leader.
 * The moved ink still crosses this same frame's top border exactly once. */
export function planC4HeaderPocket({
  start,
  end,
  leader,
  frame,
  headings,
  obstacles,
  strokeWidth,
}: C4HeaderInput): Point[] | undefined {
  if (
    ![start, end, leader].every(
      (p) => Number.isFinite(p.x) && Number.isFinite(p.y),
    ) ||
    !Number.isFinite(strokeWidth) ||
    strokeWidth <= 0 ||
    strokeWidth > 2 ||
    headings.length !== 2 ||
    obstacles.length > 128 ||
    ![frame, ...headings, ...obstacles].every(validBox) ||
    start.x !== end.x ||
    leader.x !== start.x ||
    end.y >= leader.y ||
    leader.y >= frame.top ||
    start.y <= frame.top ||
    start.y >= frame.bottom ||
    start.y - end.y < 50
  )
    return;
  const pad = strokeWidth / 2 + 2;
  const left = frame.left + pad + 2;
  const right = frame.right - pad - 2;
  if (start.x <= left || start.x >= right) return;
  if (!headings.every((box) => intersects(envelope(start, end), box))) return;
  const top = Math.min(...headings.map((box) => box.top));
  const bottom = Math.max(...headings.map((box) => box.bottom));
  const first = start.y - Math.max(5, strokeWidth * 2);
  if (first <= Math.max(frame.top, bottom) + pad) return;
  const ink = [...headings, ...obstacles];
  const rails = [
    Math.max(...headings.map((box) => box.right)) + 8,
    Math.min(...headings.map((box) => box.left)) - 8,
  ].sort((a, b) => Math.abs(a - start.x) - Math.abs(b - start.x));
  for (const inset of [8, 6, 4]) {
    const last = Math.min(top, frame.top) - inset;
    // Rejoin early enough that the unchanged terminal tangent is not just
    // mathematically correct: its whole marker viewport must remain clear.
    if (
      last <= leader.y + Math.max(3, pad) ||
      last - end.y <= markerViewport + pad
    )
      continue;
    for (const x of rails) {
      if (x <= left || x >= right) continue;
      const detour = [
        { x: start.x, y: first },
        { x, y: first },
        { x, y: last },
        { x: start.x, y: last },
      ];
      if (
        detour
          .slice(1)
          .every((b, index) =>
            ink.every(
              (box) => !intersects(envelope(detour[index], b, pad), box),
            ),
          )
      )
        return [start, ...detour, end];
    }
  }
}

export function canClearC4Header(source: string, paper: PaperInput) {
  return (
    paper.widthPt < paper.heightPt &&
    paper.widthPt <= mmToPt(148) &&
    paper.heightPt <= mmToPt(210) &&
    !/^\s*---(?:\r?\n)|%%\{/u.test(source) &&
    !hasAuthoredC4Paint(source) &&
    !c4Calls(source).some((call) => /^(?:update|add)/iu.test(call.name))
  );
}

const numberPattern = "[-+]?(?:\\d+\\.?\\d*|\\.\\d+)(?:[eE][-+]?\\d+)?";
const pairPattern = "[\\s,]+";
const pointPattern = new RegExp(
  `(M|L)\\s*(${numberPattern})${pairPattern}(${numberPattern})`,
  "gu",
);
const numberOnly = new RegExp(`^(?:${numberPattern})$`, "u");

function lineGeometry(line: Element) {
  const raw = ["x1", "y1", "x2", "y2"].map((key) => line.getAttribute(key));
  if (raw.some((value) => !value || !numberOnly.test(value))) return;
  const [x1, y1, x2, y2] = raw.map(Number);
  if (![x1, y1, x2, y2].every(Number.isFinite)) return;
  return {
    points: [
      { x: x1, y: y1 },
      { x: x2, y: y2 },
    ],
    raw,
  };
}

function lineOrPolyline(element: Element) {
  if (element.localName === "line") return lineGeometry(element)?.points;
  const path = element.getAttribute("d")?.trim();
  if (element.localName !== "path" || !path || path.length > 1024) return;
  const points = [...path.matchAll(pointPattern)];
  if (
    points.length < 2 ||
    points.length > 12 ||
    points[0][1] !== "M" ||
    points.slice(1).some((point) => point[1] !== "L") ||
    path.replace(pointPattern, "").trim()
  )
    return;
  const result = points.map((point) => ({
    x: Number(point[2]),
    y: Number(point[3]),
  }));
  return result.every(
    (point) => Number.isFinite(point.x) && Number.isFinite(point.y),
  )
    ? result
    : undefined;
}

const effects = [
  "transform",
  "translate",
  "rotate",
  "scale",
  "offset-path",
  "clip-path",
  "mask-border-source",
  "mask-image",
  "-webkit-mask-image",
  "filter",
] as const;
const paint = [
  ...effects,
  "display",
  "visibility",
  "content-visibility",
  "stroke",
  "stroke-width",
  "stroke-dasharray",
  "stroke-dashoffset",
  "stroke-linecap",
  "stroke-linejoin",
  "stroke-miterlimit",
  "stroke-opacity",
  "opacity",
  "vector-effect",
  "marker-start",
  "marker-mid",
  "marker-end",
] as const;
const record = (style: CSSStyleDeclaration) =>
  paint.map((name) => style.getPropertyValue(name));

function plainRouteStyle(style: CSSStyleDeclaration) {
  return (
    style.display !== "none" &&
    style.visibility === "visible" &&
    ["", "visible"].includes(style.getPropertyValue("content-visibility")) &&
    effects.every((name) => ["", "none"].includes(style.getPropertyValue(name)))
  );
}

function pixelWidth(style: CSSStyleDeclaration): number {
  const result = /^([0-9]+(?:\.[0-9]+)?)px$/u.exec(style.strokeWidth);
  return result ? Number(result[1]) : Number.NaN;
}

function near(a: number, b: number) {
  return (
    Number.isFinite(a) &&
    Number.isFinite(b) &&
    Math.abs(a - b) <= 0.001 + 0.000001 * Math.max(Math.abs(a), Math.abs(b))
  );
}

/** Raw coordinates are a plan, not proof of what CSS paints. Verify the SVG
 * relative axes and the entire rectilinear segment inventory: if the actual
 * arclength equals the sum of the chords and each chord's endpoints/midpoint
 * match, a CSS d override cannot insert a competing visible bend. */
function livePolyline(
  element: SVGGeometryElement,
  coordinate: DOMMatrix,
  points: readonly Point[],
) {
  try {
    const screen = element.getScreenCTM();
    if (!screen) return false;
    const m = coordinate.multiply(screen);
    if (
      !near(m.a, 1) ||
      !near(m.d, 1) ||
      ![m.b, m.c, m.e, m.f].every((value) => near(value, 0))
    )
      return false;
    return livePathPoints(element, points);
  } catch {
    return false;
  }
}

function livePathPoints(element: SVGGeometryElement, points: readonly Point[]) {
  try {
    const geometryMatches = (distance: number, expected: Point) => {
      const actual = element.getPointAtLength(distance);
      return near(actual.x, expected.x) && near(actual.y, expected.y);
    };
    let run = 0;
    if (!geometryMatches(run, points[0])) return false;
    for (let i = 1; i < points.length; i++) {
      const a = points[i - 1];
      const b = points[i];
      const length = Math.hypot(b.x - a.x, b.y - a.y);
      if (length <= 0) return false;
      if (
        !geometryMatches(run + length / 2, {
          x: (a.x + b.x) / 2,
          y: (a.y + b.y) / 2,
        })
      )
        return false;
      run += length;
      if (!geometryMatches(run, b)) return false;
    }
    return near(element.getTotalLength(), run);
  } catch {
    return false;
  }
}

function fragment(svg: SVGSVGElement, value: string) {
  const target = /^url\((?:"([^"]+)"|'([^']+)'|([^'")]+))\)$/u.exec(value);
  if (!target) return;
  const raw = target[1] ?? target[2] ?? target[3];
  if (raw.startsWith("#")) return raw;
  try {
    const page = new URL(svg.ownerDocument.URL);
    const url = new URL(raw, page);
    const hash = url.hash;
    page.hash = "";
    url.hash = "";
    if (url.href === page.href) return hash;
  } catch {
    return;
  }
}

const triangle = [
  { x: 0, y: 0 },
  { x: 10, y: 5 },
  { x: 0, y: 10 },
  { x: 0, y: 0 },
];

/** Reject style-supplied alternate markers and geometry, not just a marker
 * that still looks stock in the original presentation attribute. */
function pinnedArrow(svg: SVGSVGElement, url: string | null, computed: string) {
  const id = /^url\(#([A-Za-z_][\w.:-]*)\)$/u.exec(url ?? "")?.[1];
  if (!id || fragment(svg, computed) !== `#${id}`) return false;
  const marker = svg.getElementById(id);
  const child = marker?.firstElementChild as SVGPathElement | null;
  if (
    marker?.localName !== "marker" ||
    marker.getAttribute("markerUnits") !== "userSpaceOnUse" ||
    marker.getAttribute("markerWidth") !== "12" ||
    marker.getAttribute("markerHeight") !== "12" ||
    marker.getAttribute("refX") !== "9" ||
    marker.getAttribute("refY") !== "5" ||
    marker.getAttribute("orient") !== "auto" ||
    marker.hasAttribute("viewBox") ||
    marker.hasAttribute("transform") ||
    marker.children.length !== 1 ||
    child?.localName !== "path" ||
    child.hasAttribute("transform") ||
    child.getAttribute("d")?.replace(/\s+/gu, " ").trim() !==
      "M 0 0 L 10 5 L 0 10 z" ||
    !livePathPoints(child, triangle)
  )
    return false;
  const style = getComputedStyle(child);
  return (
    plainRouteStyle(getComputedStyle(marker)) &&
    Number(getComputedStyle(marker).opacity) === 1 &&
    plainRouteStyle(style) &&
    style.vectorEffect === "none" &&
    style.stroke === "none" &&
    /^rgb\(/u.test(style.fill) &&
    Number(style.opacity) === 1 &&
    Number(style.fillOpacity) === 1
  );
}

function addedObstacleInk(
  svg: SVGSVGElement,
  element: SVGGeometryElement,
  coordinate: DOMMatrix,
) {
  const points = lineOrPolyline(element);
  const style = getComputedStyle(element);
  const width = pixelWidth(style);
  if (
    !points ||
    !plainRouteStyle(style) ||
    !livePolyline(element, coordinate, points) ||
    !Number.isFinite(width) ||
    width < 0 ||
    width > 3 ||
    style.vectorEffect !== "none" ||
    style.markerMid !== "none"
  )
    return;
  const ink = points
    .slice(1)
    .map((point, i) => envelope(points[i], point, width / 2));
  for (const [attr, computed, point] of [
    ["marker-start", style.markerStart, points[0]],
    ["marker-end", style.markerEnd, points[points.length - 1]],
  ] as const) {
    if (computed === "none") continue;
    if (!pinnedArrow(svg, element.getAttribute(attr), computed)) return;
    ink.push(envelope(point, point, markerViewport + width / 2));
  }
  return { ink, points, paint: record(style) };
}

/** Use ink, not the font's ascent/descent box, only when both browser text
 * APIs attest to the same plain single SVG run. Keep the original measured
 * full width and an extra pixel on both sides of the inferred vertical ink. */
function headingInk(
  text: SVGTextElement,
  box: Box,
  coordinate: DOMMatrix,
  canvas: CanvasRenderingContext2D,
): Box {
  const value = text.textContent;
  const span = text.firstElementChild as SVGTSpanElement | null;
  // Mermaid represents an otherwise plain stock heading using a single
  // unpositioned tspan before the sanitizer flattens it.
  if (
    span &&
    (text.childNodes.length !== 1 ||
      span.localName !== "tspan" ||
      span.childNodes.length !== 1 ||
      span.firstChild?.nodeType !== Node.TEXT_NODE ||
      span.getAttribute("dy") !== "0" ||
      span.getAttribute("alignment-baseline") !== "mathematical" ||
      [...span.attributes].some(
        ({ name }) => !["dy", "alignment-baseline", "style"].includes(name),
      ) ||
      [...span.style].some((name) => name !== "font-family"))
  )
    return box;
  const style = getComputedStyle(span ?? text);
  const screen = text.getScreenCTM();
  if (
    !value ||
    value !== value.trim() ||
    !/^[\p{L}\p{N}[\] ():.,_/-]{1,80}$/u.test(value) ||
    text.getNumberOfChars() !== value.length ||
    ["dx", "dy", "rotate", "textLength", "lengthAdjust"].some((name) =>
      text.hasAttribute(name),
    ) ||
    text.x.baseVal.numberOfItems > 1 ||
    text.y.baseVal.numberOfItems > 1 ||
    !screen ||
    screen.a <= 0 ||
    screen.d <= 0 ||
    screen.b ||
    screen.c ||
    style.direction !== "ltr" ||
    style.fontStyle !== "normal" ||
    style.fontVariant !== "normal" ||
    !["normal", "100%"].includes(style.fontStretch) ||
    style.fontFeatureSettings !== "normal" ||
    style.fontVariationSettings !== "normal" ||
    style.stroke !== "none" ||
    style.textShadow !== "none" ||
    style.filter !== "none" ||
    !["normal", "0px"].includes(style.letterSpacing) ||
    !["normal", "0px"].includes(style.wordSpacing)
  )
    return box;
  const start = text.getStartPositionOfChar(0);
  const finish = text.getEndPositionOfChar(value.length - 1);
  if (start.y !== finish.y || finish.x <= start.x) return box;
  const font = `normal ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
  canvas.font = "0.1px monospace";
  const sentinel = canvas.font;
  canvas.font = font;
  if (canvas.font === sentinel) return box;
  canvas.textBaseline = "alphabetic";
  canvas.direction = "ltr";
  const {
    width,
    actualBoundingBoxAscent,
    actualBoundingBoxDescent,
    actualBoundingBoxLeft,
    actualBoundingBoxRight,
  } = canvas.measureText(value);
  if (
    ![
      width,
      actualBoundingBoxAscent,
      actualBoundingBoxDescent,
      actualBoundingBoxLeft,
      actualBoundingBoxRight,
    ].every(Number.isFinite) ||
    actualBoundingBoxAscent <= 0 ||
    actualBoundingBoxDescent < 0 ||
    Math.abs(width - text.getComputedTextLength()) > 0.1 ||
    Math.abs(width - (finish.x - start.x)) > 0.1
  )
    return box;
  const matrix = coordinate.multiply(screen);
  const topLeft = new DOMPoint(
    start.x - actualBoundingBoxLeft,
    start.y - actualBoundingBoxAscent,
  ).matrixTransform(matrix);
  const bottomRight = new DOMPoint(
    start.x + actualBoundingBoxRight,
    start.y + actualBoundingBoxDescent,
  ).matrixTransform(matrix);
  const inner = {
    left: Math.min(box.left, topLeft.x - 1),
    right: Math.max(box.right, bottomRight.x + 1),
    top: topLeft.y - 1,
    bottom: bottomRight.y + 1,
  };
  return validBox(inner) ? inner : box;
}

/** A final, local geometry pass: do not run label placement again. A leader
 * already inserted beside the same relation keeps its exact anchoring point. */
export function clearC4BoundaryHeadingShaft(svg: SVGSVGElement) {
  const links = [
    ...svg.querySelectorAll<SVGGeometryElement>(relationSelector),
  ].filter((route) => !route.closest("defs,marker"));
  const leaders = [...svg.querySelectorAll<SVGGeometryElement>(leaderSelector)];
  if (links.length !== 2 || leaders.length !== 1) return;
  const leader = leaders[0];
  const leaderIndex = leader.getAttribute("data-zg-c4-caption-leader");
  if (leaderIndex !== "0" && leaderIndex !== "1") return;
  const link = links[Number(leaderIndex)];
  if (
    link.localName !== "line" ||
    link.previousElementSibling !== leader ||
    [...links, leader].some(
      (route) =>
        route.parentElement !== link.parentElement ||
        route.hasAttribute("transform"),
    )
  )
    return;
  const original = lineGeometry(link);
  const endOfLeader = lineOrPolyline(leader)?.at(-1);
  const matrix = link.getScreenCTM();
  if (
    !original ||
    !endOfLeader ||
    !matrix ||
    matrix.a <= 0 ||
    matrix.d <= 0 ||
    matrix.b ||
    matrix.c
  )
    return;
  const style = getComputedStyle(link);
  if (
    !plainRouteStyle(style) ||
    style.markerStart !== "none" ||
    style.markerMid !== "none" ||
    !pinnedArrow(svg, link.getAttribute("marker-end"), style.markerEnd) ||
    style.strokeDasharray !== "none" ||
    style.vectorEffect !== "none"
  )
    return;
  const strokeWidth = pixelWidth(style);
  const [start, end] = original.points;
  const inverse = matrix.inverse();
  if (!livePolyline(link, inverse, original.points)) return;
  const localBox = (element: Element): Box => {
    const rect = element.getBoundingClientRect();
    const a = new DOMPoint(rect.left, rect.top).matrixTransform(inverse);
    const b = new DOMPoint(rect.right, rect.bottom).matrixTransform(inverse);
    return { left: a.x, top: a.y, right: b.x, bottom: b.y };
  };
  const frames = [
    ...svg.querySelectorAll<SVGRectElement>("g > rect[width]"),
  ].filter((rect) => !rect.closest(".c4-shape,defs"));
  const shapes = [...svg.querySelectorAll(".c4-shape")];
  const texts = [...svg.querySelectorAll<SVGTextElement>("text")].filter(
    (text) => !text.closest("defs"),
  );
  if (
    !frames.length ||
    frames.length > 8 ||
    shapes.length > 12 ||
    texts.length > 48
  )
    return;
  const frameHits = frames.flatMap((frame) => {
    const heads = [
      ...(frame.parentElement?.querySelectorAll<SVGTextElement>(
        ":scope > text[x][y]",
      ) ?? []),
    ];
    if (
      heads.length !== 2 ||
      !heads.every((head) => intersects(envelope(start, end), localBox(head)))
    )
      return [];
    return [{ frame, heads }];
  });
  if (frameHits.length !== 1) return;
  const { frame, heads } = frameHits[0];
  const obstacles = [
    ...shapes,
    ...texts.filter((text) => !heads.includes(text)),
  ].map(localBox);
  const otherRoutes = [];
  for (const other of [...links.filter((path) => path !== link), leader]) {
    const prior = addedObstacleInk(svg, other, inverse);
    if (!prior) return;
    otherRoutes.push({ other, prior });
    obstacles.push(...prior.ink);
  }
  // Preserve the other frames' four border positions. The pocket is allowed
  // to cross only its own frame at the same horizontal top boundary.
  for (const other of frames) {
    if (other === frame) continue;
    const box = localBox(other);
    const width = pixelWidth(getComputedStyle(other));
    if (!Number.isFinite(width) || width < 0 || width > 3) return;
    const d = width / 2;
    obstacles.push(
      {
        left: box.left - d,
        top: box.top - d,
        right: box.right + d,
        bottom: box.top + d,
      },
      {
        left: box.left - d,
        top: box.bottom - d,
        right: box.right + d,
        bottom: box.bottom + d,
      },
      {
        left: box.left - d,
        top: box.top - d,
        right: box.left + d,
        bottom: box.bottom + d,
      },
      {
        left: box.right - d,
        top: box.top - d,
        right: box.right + d,
        bottom: box.bottom + d,
      },
    );
  }
  const canvas = svg.ownerDocument.createElement("canvas").getContext("2d");
  const points = planC4HeaderPocket({
    start,
    end,
    leader: endOfLeader,
    frame: localBox(frame),
    headings: heads.map((head) => {
      const box = localBox(head);
      if (!canvas) return box;
      try {
        return headingInk(head, box, inverse, canvas);
      } catch {
        // A browser that cannot measure the SVG font run still has the
        // conservative full text box; never fail the diagram over a detour.
        return box;
      }
    }),
    obstacles,
    strokeWidth,
  });
  if (!points) return;
  const originalPaint = record(style);
  const untouched = [...frames, ...shapes, ...texts].map((element) => {
    const css = getComputedStyle(element);
    return {
      element,
      box: localBox(element),
      paint: [...record(css), css.fill, css.font, css.textDecoration],
    };
  });
  const path = svg.ownerDocument.createElementNS(svgNamespace, "path");
  for (const attr of link.attributes)
    if (!["x1", "y1", "x2", "y2"].includes(attr.name))
      path.setAttribute(attr.name, attr.value);
  const [x1, y1, x2, y2] = original.raw;
  const mid = points
    .slice(1, -1)
    .map(({ x, y }) => `L${x},${y}`)
    .join(" ");
  path.setAttribute("d", `M${x1},${y1} ${mid} L${x2},${y2}`);
  path.setAttribute("fill", "none");
  path.setAttribute("data-zg-c4-header-clearance", "true");
  link.replaceWith(path);
  let verified = false;
  try {
    const checked = getComputedStyle(path);
    verified =
      path.previousElementSibling === leader &&
      checked.fill === "none" &&
      plainRouteStyle(checked) &&
      pinnedArrow(svg, path.getAttribute("marker-end"), checked.markerEnd) &&
      livePolyline(path, inverse, points) &&
      record(checked).every((value, i) => value === originalPaint[i]) &&
      otherRoutes.every(({ other, prior }) => {
        const current = addedObstacleInk(svg, other, inverse);
        return (
          current &&
          livePolyline(other, inverse, prior.points) &&
          current.paint.every((value, i) => value === prior.paint[i])
        );
      }) &&
      untouched.every(({ element, box, paint }) => {
        const now = localBox(element);
        const css = getComputedStyle(element);
        return (
          near(now.left, box.left) &&
          near(now.top, box.top) &&
          near(now.right, box.right) &&
          near(now.bottom, box.bottom) &&
          [...record(css), css.fill, css.font, css.textDecoration].every(
            (value, i) => value === paint[i],
          )
        );
      });
  } catch {
    // An SVG/browser that cannot report live geometry keeps the original.
  } finally {
    if (!verified) path.replaceWith(link);
  }
}
