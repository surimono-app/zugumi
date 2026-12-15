export interface CompositeHeadingBox {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

function measured(box: CompositeHeadingBox) {
  return (
    [box.left, box.top, box.right, box.bottom].every(Number.isFinite) &&
    box.left <= box.right &&
    box.top <= box.bottom
  );
}
const overlaps = (a: CompositeHeadingBox, b: CompositeHeadingBox) =>
  a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
const padded = (box: CompositeHeadingBox, px: number): CompositeHeadingBox => ({
  left: box.left - px,
  top: box.top - px,
  right: box.right + px,
  bottom: box.bottom + px,
});

export function planCompositeHeadingShift(
  ink: CompositeHeadingBox,
  band: CompositeHeadingBox,
  others: readonly CompositeHeadingBox[],
): number | undefined {
  if (
    ![ink, band, ...others].every(measured) ||
    ink.left >= ink.right ||
    ink.top >= ink.bottom ||
    ink.top > band.top ||
    ink.bottom <= band.top ||
    ink.bottom >= band.bottom ||
    ink.left < band.left + 3 ||
    ink.right > band.right - 3 ||
    others.length > 192
  )
    return;
  const dy = (band.top + band.bottom - ink.top - ink.bottom) / 2;
  const shifted = { ...ink, top: ink.top + dy, bottom: ink.bottom + dy };
  if (
    dy <= 0 ||
    dy > 8 ||
    shifted.top < band.top + 3 ||
    shifted.bottom > band.bottom - 3 ||
    others.some((box) => overlaps(padded(shifted, 2), box))
  )
    return;
  return dy;
}

function stockComposite(source: string) {
  if (
    source.length > 8192 ||
    /^(?:\s*---(?:\r?\n)|\s*(?:classDef|class|style|cssClass|linkStyle)\b)|%%\{|<<\w+>>/imu.test(
      source,
    )
  )
    return;
  const groups = [
    ...source.matchAll(
      /^\s*state[ \t]+"([^"\\<>\r\n]+)"[ \t]+as[ \t]+([A-Za-z_][\w-]*)[ \t]*\{[ \t]*(?:%%[^\r\n]*)?$/gmu,
    ),
  ];
  const declarations = [
    ...source.matchAll(/^\s*state\s+[^\r\n]*?\{[ \t]*(?:%%[^\r\n]*)?$/gmu),
  ];
  if (groups.length === 1 && declarations.length === 1)
    return { title: groups[0][1], id: groups[0][2] };
}

const px = (value: string) => {
  const n = /^(\d+(?:\.\d+)?)px$/u.exec(value);
  return n ? Number(n[1]) : Number.NaN;
};
const matrixAxis = (value: DOMMatrix | null) =>
  value &&
  [value.a, value.b, value.c, value.d, value.e, value.f].every(
    Number.isFinite,
  ) &&
  value.a > 0 &&
  value.d > 0 &&
  value.b === 0 &&
  value.c === 0;

function boxIn(element: Element, coordinates: DOMMatrix) {
  const box = element.getBoundingClientRect();
  const a = new DOMPoint(box.left, box.top).matrixTransform(coordinates);
  const b = new DOMPoint(box.right, box.bottom).matrixTransform(coordinates);
  return { left: a.x, top: a.y, right: b.x, bottom: b.y };
}

function boundedEffects(style: CSSStyleDeclaration) {
  return ["filter", "clip-path", "mask", "mask-image", "text-shadow"].every(
    (name) => ["", "none"].includes(style.getPropertyValue(name)),
  );
}

function plainPaint(style: CSSStyleDeclaration) {
  return (
    style.display !== "none" &&
    style.visibility === "visible" &&
    boundedEffects(style)
  );
}

interface InkSample {
  width: number;
  left: number;
  right: number;
  ascent: number;
  descent: number;
}

function inkSample(m: TextMetrics, scale = 1): InkSample {
  return {
    width: m.width / scale,
    left: m.actualBoundingBoxLeft / scale,
    right: m.actualBoundingBoxRight / scale,
    ascent: m.actualBoundingBoxAscent / scale,
    descent: m.actualBoundingBoxDescent / scale,
  };
}

export function selectProjectedTitleInk(
  original: InkSample,
  a: InkSample | undefined,
  b: InkSample | undefined,
): InkSample {
  const keys = ["left", "right", "ascent", "descent"] as const;
  if (
    !a ||
    !b ||
    !Number.isFinite(a.width) ||
    !Number.isFinite(b.width) ||
    Math.abs(a.width - original.width) > 0.1 ||
    Math.abs(b.width - original.width) > 0.1 ||
    a.ascent <= 0 ||
    b.ascent <= 0 ||
    !keys.every(
      (k) =>
        Number.isFinite(a[k]) &&
        Number.isFinite(b[k]) &&
        Math.abs(a[k] - b[k]) <= 0.25,
    )
  )
    return original;
  const bound = (k: (typeof keys)[number]) => Math.max(a[k], b[k] + 0.125);
  return {
    width: original.width,
    left: bound("left"),
    right: bound("right"),
    ascent: bound("ascent"),
    descent: bound("descent"),
  };
}

// Canvas can return whole-pixel hinted glyph bounds at normal size. When the
// same measured run converges at two larger em sizes, keep the larger
// projected bound and one additional high-resolution pixel. A changed or
// inconsistent run leaves the original conservative estimate in effect.
function projectedTitleInk(
  canvas: CanvasRenderingContext2D,
  value: string,
  style: CSSStyleDeclaration,
  original: InkSample,
) {
  const fontSize = px(style.fontSize);
  if (!Number.isFinite(fontSize) || fontSize < 8 || fontSize > 36)
    return original;
  const font = canvas.font;
  const sample = (factor: 4 | 8) => {
    canvas.font = font;
    canvas.font = `normal ${style.fontWeight} ${fontSize * factor}px ${style.fontFamily}`;
    return canvas.font === font
      ? undefined
      : inkSample(canvas.measureText(value), factor);
  };
  try {
    return selectProjectedTitleInk(original, sample(4), sample(8));
  } finally {
    canvas.font = font;
  }
}

function drawStateTitleInk(
  text: SVGTextElement,
  canvas: CanvasRenderingContext2D,
  coordinates: DOMMatrix,
  project = false,
) {
  const value = text.textContent;
  const outer = text.firstElementChild;
  const inner = outer?.firstElementChild;
  const screen = text.getScreenCTM();
  const style = getComputedStyle(inner ?? text);
  if (
    !value ||
    value !== value.trim() ||
    !/^[\p{L}\p{N} ():.,_/-]{1,48}$/u.test(value) ||
    text.childNodes.length !== 1 ||
    !outer?.matches("tspan.text-outer-tspan.row") ||
    outer.childNodes.length !== 1 ||
    !inner?.matches("tspan.text-inner-tspan") ||
    inner.childNodes.length !== 1 ||
    inner.firstChild?.nodeType !== Node.TEXT_NODE ||
    [text, outer, inner].some((run) =>
      ["transform", "rotate", "textLength", "lengthAdjust"].some((name) =>
        run.hasAttribute(name),
      ),
    ) ||
    !screen ||
    !matrixAxis(screen) ||
    ![text, outer, inner].every((run) => plainPaint(getComputedStyle(run))) ||
    ![style.letterSpacing, style.wordSpacing].every((v) =>
      ["normal", "0px"].includes(v),
    ) ||
    style.direction !== "ltr" ||
    style.fontStyle !== "normal" ||
    style.fontVariant !== "normal" ||
    !["normal", "100%"].includes(style.fontStretch) ||
    style.fontFeatureSettings !== "normal" ||
    style.fontVariationSettings !== "normal" ||
    style.stroke !== "none" ||
    text.getNumberOfChars() !== value.length
  )
    return;
  const start = text.getStartPositionOfChar(0);
  const last = text.getEndPositionOfChar(value.length - 1);
  if (last.y !== start.y || last.x <= start.x) return;
  canvas.font = "0.1px monospace";
  const sentinel = canvas.font;
  canvas.font = `normal ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
  if (canvas.font === sentinel) return;
  canvas.direction = "ltr";
  canvas.textBaseline = "alphabetic";
  const mark = canvas.measureText(value);
  if (
    ![
      mark.width,
      mark.actualBoundingBoxLeft,
      mark.actualBoundingBoxRight,
      mark.actualBoundingBoxAscent,
      mark.actualBoundingBoxDescent,
    ].every(Number.isFinite) ||
    mark.actualBoundingBoxAscent <= 0 ||
    Math.abs(mark.width - text.getComputedTextLength()) > 0.1 ||
    Math.abs(mark.width - (last.x - start.x)) > 0.1
  )
    return;
  const sample = inkSample(mark);
  const extent = project
    ? projectedTitleInk(canvas, value, style, sample)
    : sample;
  const matrix = coordinates.multiply(screen);
  const a = new DOMPoint(
    start.x - extent.left,
    start.y - extent.ascent,
  ).matrixTransform(matrix);
  const b = new DOMPoint(
    start.x + extent.right,
    start.y + extent.descent,
  ).matrixTransform(matrix);
  return { left: a.x, top: a.y, right: b.x, bottom: b.y };
}

const near = (a: number, b: number) => Math.abs(a - b) <= 0.02;
const sameBox = (a: CompositeHeadingBox, b: CompositeHeadingBox) =>
  near(a.left, b.left) &&
  near(a.top, b.top) &&
  near(a.right, b.right) &&
  near(a.bottom, b.bottom);

const visualProperties = [
  "fill",
  "fill-opacity",
  "stroke",
  "stroke-width",
  "stroke-opacity",
  "opacity",
  "display",
  "visibility",
  "filter",
  "clip-path",
  "mask-image",
  "font-size",
  "font-weight",
  "font-family",
  "text-decoration",
  "marker-start",
  "marker-end",
  "marker-mid",
  "stroke-dasharray",
] as const;
const paint = (element: Element) => {
  const style = getComputedStyle(element);
  return visualProperties.map((name) => style.getPropertyValue(name)).join("|");
};

/** The only subtree we can move is the flattened stock text label. An
 * unknown graphic under cluster-label would move with the heading but would
 * be absent from the separate obstacle inventory. */
function stockTitleText(title: SVGGElement): SVGTextElement | undefined {
  const content = title.firstElementChild;
  if (
    title.children.length !== 1 ||
    content?.localName !== "g" ||
    !plainPaint(getComputedStyle(content))
  )
    return;
  const [first, second] = [...content.children];
  if (content.children.length === 1 && first.localName === "text")
    return first as SVGTextElement;
  if (
    content.children.length !== 2 ||
    !first.matches("rect.background") ||
    first.children.length !== 0 ||
    second.localName !== "text"
  )
    return;
  const box = (first as SVGRectElement).getBBox();
  if (box.width !== 0 || box.height !== 0) return;
  return second as SVGTextElement;
}

function markerId(svg: SVGSVGElement, value: string | null) {
  const token = /^url\(\s*(?:"([^"]+)"|'([^']+)'|([^'"\s)]+))\s*\)$/u.exec(
    value ?? "",
  );
  if (!token) return;
  const raw = token[1] ?? token[2] ?? token[3];
  let target = raw;
  if (!raw.startsWith("#")) {
    const documentUrl = new URL(svg.ownerDocument.URL);
    const reference = new URL(raw, documentUrl);
    target = reference.hash;
    documentUrl.hash = "";
    reference.hash = "";
    if (documentUrl.href !== reference.href) return;
  }
  return /^#([A-Za-z_][\w.:-]*)$/u.exec(target)?.[1];
}

const paintedObstacles =
  "rect,circle,ellipse,line,path,polygon,polyline,text,tspan";
const nonPainting =
  "defs,marker,filter,clipPath,mask,symbol,linearGradient,radialGradient,title,desc,style";

/** The generic normalizer already excludes images and external references.
 * Only draw-order, geometry and primitive paint this check can measure should
 * be admitted here. A local use can hide a full drawing in a definition, and
 * effects on an ancestor can extend a descendant beyond its geometric box. */
function stockObstacleShapes(svg: SVGSVGElement, title: SVGGElement) {
  const all = [...svg.querySelectorAll("*")];
  if (all.length > 512 || !boundedEffects(getComputedStyle(svg))) return;
  const measured: Element[] = [];
  for (const node of all) {
    if (node.closest(nonPainting)) continue;
    if (
      (!node.matches(paintedObstacles) && node.localName !== "g") ||
      !boundedEffects(getComputedStyle(node))
    )
      return;
    if (node.matches(paintedObstacles) && !title.contains(node))
      measured.push(node);
  }
  return measured;
}

function shaftRadius(
  shape: Element,
  style: CSSStyleDeclaration,
  inverse: DOMMatrix,
) {
  if (style.stroke === "none") return 0;
  const width = px(style.strokeWidth);
  const matrix = (shape as SVGGraphicsElement).getScreenCTM?.();
  const relative = matrix && inverse.multiply(matrix);
  const cap = style.strokeLinecap;
  const join = style.strokeLinejoin;
  const miter =
    shape.localName !== "line" && join === "miter"
      ? Number(style.strokeMiterlimit)
      : 1;
  if (
    !Number.isFinite(width) ||
    width > 24 ||
    !Number.isFinite(miter) ||
    miter < 1 ||
    miter > 12 ||
    !relative ||
    !matrixAxis(relative) ||
    !["butt", "round", "square"].includes(cap) ||
    !["miter", "bevel", "round"].includes(join) ||
    style.vectorEffect !== "none"
  )
    return;
  return (
    (width / 2) *
    Math.max(miter, cap === "square" ? Math.SQRT2 : 1) *
    Math.max(relative.a, relative.d)
  );
}

/** The number below is a conservative painted radius for the bundled
 * Mermaid state arrow (including its stroke), not an arbitrary SVG marker.
 * A CSS-only, midpoint, overridden or unknown marker must veto the move. */
function obstaclePaint(
  svg: SVGSVGElement,
  shape: Element,
  inverse: DOMMatrix,
): { padding: number; marker: string } | undefined {
  const style = getComputedStyle(shape);
  const references: string[] = [];
  const shaft = shaftRadius(shape, style, inverse);
  if (shaft === undefined) return;
  let padding = Math.max(1, shaft);
  for (const position of ["start", "mid", "end"]) {
    const name = `marker-${position}`;
    const raw = shape.getAttribute(name);
    const resolved = style.getPropertyValue(name).trim();
    if ((!raw || raw === "none") && (!resolved || resolved === "none"))
      continue;
    const id = markerId(svg, raw);
    if (position === "mid" || !id || id !== markerId(svg, resolved)) return;
    const marker = svg.getElementById(id);
    const path = marker?.firstElementChild as SVGPathElement | null;
    if (
      marker?.localName !== "marker" ||
      !marker.closest("defs") ||
      marker.children.length !== 1 ||
      marker.hasAttribute("viewBox") ||
      marker.getAttribute("markerUnits") !== "userSpaceOnUse" ||
      marker.getAttribute("orient") !== "auto" ||
      marker.getAttribute("markerWidth") !== "20" ||
      marker.getAttribute("markerHeight") !== "14" ||
      marker.getAttribute("refX") !== "19" ||
      marker.getAttribute("refY") !== "7" ||
      path?.localName !== "path" ||
      path.getAttribute("d")?.trim().replace(/\s+/gu, " ") !==
        "M 19,7 L9,13 L14,7 L9,1 Z"
    )
      return;
    for (
      let node: Element | null = path;
      node && node !== svg;
      node = node.parentElement
    ) {
      const effect = getComputedStyle(node);
      if (
        !plainPaint(effect) ||
        node.hasAttribute("transform") ||
        !["transform", "translate", "rotate", "scale", "mask"].every((prop) =>
          ["", "none"].includes(effect.getPropertyValue(prop)),
        )
      )
        return;
    }
    const dimensions = path.getBBox();
    const pathStyle = getComputedStyle(path);
    const width = pathStyle.stroke === "none" ? 0 : px(pathStyle.strokeWidth);
    const miter = Number(pathStyle.strokeMiterlimit);
    const matrix = (shape as SVGGraphicsElement).getScreenCTM?.();
    const relative = matrix && inverse.multiply(matrix);
    if (
      !relative ||
      !matrixAxis(relative) ||
      !near(dimensions.x, 9) ||
      !near(dimensions.y, 1) ||
      !near(dimensions.width, 10) ||
      !near(dimensions.height, 12) ||
      !Number.isFinite(width) ||
      width > 2 ||
      !Number.isFinite(miter) ||
      miter > 4 ||
      pathStyle.vectorEffect !== "none"
    )
      return;
    padding = Math.max(padding, 24 * Math.max(relative.a, relative.d));
    references.push(`${position}:${id}:${paint(marker)}:${paint(path)}`);
  }
  return { padding, marker: references.join(";") };
}

// The header band is measured in SVG user coordinates. Do not treat the raw
// CSS width of an independently scaled or non-scaling frame as its width there.
function stockFrameRadius(rect: SVGRectElement, inverse: DOMMatrix) {
  const screen = rect.getScreenCTM();
  const relative = screen && inverse.multiply(screen);
  const style = getComputedStyle(rect);
  if (
    !relative ||
    !matrixAxis(relative) ||
    Math.abs(relative.a - 1) > 0.00001 ||
    Math.abs(relative.d - 1) > 0.00001 ||
    style.vectorEffect !== "none" ||
    style.stroke === "none"
  )
    return Number.NaN;
  return px(style.strokeWidth) / 2;
}

/** Keep one stock composite title in the empty painted band. The composite
 * outline, body divider, inner states, layout and relationships are immutable. */
export function clearStateCompositeHeading(svg: SVGSVGElement, source: string) {
  try {
    const expected = stockComposite(source);
    const groups = [...svg.querySelectorAll("g.statediagram-cluster")];
    const screen = svg.getScreenCTM();
    if (
      !expected ||
      groups.length !== 1 ||
      groups[0].getAttribute("data-id") !== expected.id ||
      !screen ||
      !matrixAxis(screen)
    )
      return;
    const group = groups[0];
    const title = group.querySelector<SVGGElement>(":scope > g.cluster-label");
    const text = title && stockTitleText(title);
    const outer = group.querySelector<SVGRectElement>(
      ":scope > g > rect.outer",
    );
    const inner = group.querySelector<SVGRectElement>(":scope > rect.inner");
    const raw = title?.getAttribute("transform");
    const position =
      /^translate\(\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*\)$/u.exec(
        raw ?? "",
      );
    if (
      !title ||
      !text ||
      !outer ||
      !inner ||
      !raw ||
      !position ||
      text.textContent !== expected.title ||
      ![title, outer, inner].every((node) => plainPaint(getComputedStyle(node)))
    )
      return;
    const inverse = screen.inverse();
    const a = boxIn(outer, inverse);
    const b = boxIn(inner, inverse);
    const radius = stockFrameRadius(outer, inverse);
    const divider = stockFrameRadius(inner, inverse);
    if (
      ![radius, divider].every((v) => Number.isFinite(v) && v >= 0 && v <= 2) ||
      !near(a.left, b.left) ||
      !near(a.right, b.right) ||
      b.top <= a.top ||
      b.bottom > a.bottom
    )
      return;
    const band = {
      left: a.left + radius,
      top: a.top + radius,
      right: a.right - radius,
      bottom: b.top - divider,
    };
    const canvas = svg.ownerDocument.createElement("canvas").getContext("2d");
    if (!canvas) return;
    let before = drawStateTitleInk(text, canvas, inverse);
    if (!before) return;
    const observed = stockObstacleShapes(svg, title);
    if (!observed || observed.length > 192) return;
    const inventory = [];
    const obstacles = [];
    for (const shape of observed) {
      const box = boxIn(shape, inverse);
      const ink = obstaclePaint(svg, shape, inverse);
      if (!ink) return;
      inventory.push({ shape, box, paint: paint(shape), ink });
      if (shape !== outer && shape !== inner)
        obstacles.push(padded(box, ink.padding));
    }
    let dy = planCompositeHeadingShift(before, band, obstacles);
    let project = false;
    if (
      dy === undefined &&
      before.top <= band.top &&
      before.bottom > band.top &&
      before.bottom < band.bottom &&
      before.left >= band.left + 3 &&
      before.right <= band.right - 3 &&
      before.bottom - before.top > band.bottom - band.top - 6
    ) {
      const finer = drawStateTitleInk(text, canvas, inverse, true);
      if (!finer) return;
      before = finer;
      dy = planCompositeHeadingShift(before, band, obstacles);
      project = true;
    }
    if (dy === undefined) return;
    const titleNodes = [title, ...title.querySelectorAll("*")];
    const titlePaint = titleNodes.map(paint);
    title.setAttribute(
      "transform",
      `translate(${position[1]}, ${Number(position[2]) + dy})`,
    );
    let success = false;
    try {
      const after = drawStateTitleInk(text, canvas, inverse, project);
      success =
        !!after &&
        sameBox(after, {
          ...before,
          top: before.top + dy,
          bottom: before.bottom + dy,
        }) &&
        stockTitleText(title) === text &&
        stockFrameRadius(outer, inverse) === radius &&
        stockFrameRadius(inner, inverse) === divider &&
        stockObstacleShapes(svg, title)?.length === observed.length &&
        titleNodes.every((e, i) => paint(e) === titlePaint[i]) &&
        inventory.every(({ shape, box, paint: prior, ink }) => {
          const final = obstaclePaint(svg, shape, inverse);
          return (
            sameBox(boxIn(shape, inverse), box) &&
            paint(shape) === prior &&
            final?.padding === ink.padding &&
            final.marker === ink.marker
          );
        });
    } finally {
      if (!success) title.setAttribute("transform", raw);
    }
  } catch {
    // Unknown source or geometry leaves the native drawing untouched.
  }
}
