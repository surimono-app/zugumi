import { type PaperInput, paperPreset } from "./paper";

type Boxes = { left: number; right: number; top: number; bottom: number };
type Plain = { id: string; group: string; title: string };
const ident = "([A-Za-z][A-Za-z0-9]{0,31})";
const title = "([^\\[\\]<>\\x00-\\x1f]{1,40})";
const icon = "\\((?:server|database|cloud|disk|internet)\\)";
const groupLine = new RegExp("^group " + ident + icon + "\\[" + title + "\\]$");
const nodeLine = new RegExp(
  "^service " + ident + icon + "\\[" + title + "\\] in " + ident + "$",
);
const routeLine = new RegExp(
  "^" + ident + ":([LRTB]) (-->|--) ([LRTB]):" + ident + "$",
);
const numeric = "-?(?:\\d+(?:\\.\\d*)?|\\.\\d+)(?:e[+-]?\\d+)?";
const point = "(" + numeric + ")(?:\\s*,\\s*|\\s+)(" + numeric + ")";
const straight = new RegExp(
  "^M\\s*" + point + "\\s+L\\s*" + point + "\\s+L\\s*" + point + "\\s*$",
  "i",
);
const svgNs = "http://www.w3.org/2000/svg";

export function architectureDownSources(source: string) {
  if (source.length > 4096) return;
  const [kind, ...lines] = source
    .split(/\r?\n/u)
    .map((line) => line.trim())
    .filter(Boolean);
  if (kind !== "architecture-beta" || lines.length > 32) return;
  const groups = new Set<string>();
  const services = new Map<string, Plain>();
  const keys = new Set<string>();
  const paths: {
    from: string;
    to: string;
    start: string;
    end: string;
    directed: boolean;
  }[] = [];
  for (const line of lines) {
    const group = groupLine.exec(line),
      node = nodeLine.exec(line),
      path = routeLine.exec(line);
    if (group && !keys.has(group[1])) {
      keys.add(group[1]);
      groups.add(group[1]);
    } else if (node && !keys.has(node[1]) && /\S/u.test(node[2])) {
      keys.add(node[1]);
      services.set(node[1], { id: node[1], title: node[2], group: node[3] });
    } else if (
      path &&
      path[1] !== path[5] &&
      !paths.some((p) => p.from === path[1] && p.to === path[5])
    ) {
      paths.push({
        from: path[1],
        start: path[2],
        end: path[4],
        to: path[5],
        directed: path[3] === "-->",
      });
    } else return;
  }
  if (
    services.size < 2 ||
    [...services.values()].some((node) => !groups.has(node.group)) ||
    paths.some((path) => !services.has(path.from) || !services.has(path.to))
  )
    return;
  const undirected = paths.some((path) => !path.directed);
  if (undirected && paths.some((path) => path.directed)) return;
  const vertical = paths.filter(
    (path) =>
      (path.start === "B" && path.end === "T") ||
      (undirected && path.start === "T" && path.end === "B"),
  );
  if (vertical.length !== 1) return;
  const target = vertical[0];
  if (undirected) {
    // The provider ID uses authored order, even on an upward arrowless path.
    // Require one relationship per unordered pair and only stock side links.
    if (
      paths.some(
        (p) =>
          paths.some((q) => q.from === p.to && q.to === p.from) ||
          (p !== target && (p.start !== "R" || p.end !== "L")),
      )
    )
      return;
  } else if (paths.filter((path) => path.from === target.from).length !== 1)
    return;
  const upperFirst = target.start === "B";
  const start = services.get(upperFirst ? target.from : target.to),
    end = services.get(upperFirst ? target.to : target.from);
  if (!start || !end || start.group !== end.group) return;
  return {
    start,
    end,
    ...(undirected ? { undirected: { from: target.from, to: target.to } } : {}),
    serviceCount: services.size,
    groupCount: groups.size,
    edgeCount: paths.length,
  };
}

const tolerance = 0.04;
const gap = 3.1;
const minimumShaftGap = 3;
const cssPathCoordinateTolerance = 0.001;
function finiteBox(element: SVGGraphicsElement) {
  const box = element.getBoundingClientRect();
  const { left, right, top, bottom } = box;
  if (
    ![left, right, top, bottom].every(Number.isFinite) ||
    right < left ||
    bottom < top
  )
    throw Error("unreadable architecture bounds");
  return { left, right, top, bottom };
}
function axis(element: SVGGraphicsElement) {
  const m = element.getScreenCTM();
  if (
    !m ||
    ![m.a, m.b, m.c, m.d, m.e, m.f].every(Number.isFinite) ||
    m.a <= 0 ||
    m.d <= 0 ||
    Math.abs(m.b) > 1e-8 ||
    Math.abs(m.c) > 1e-8
  )
    throw Error("unrecognized architecture transform");
  return m;
}
const allowed = new Set([
  "svg",
  "g",
  "style",
  "title",
  "desc",
  "text",
  "tspan",
  "path",
  "line",
  "rect",
  "polygon",
  "polyline",
  "circle",
  "ellipse",
]);
const paintFields = [
  "display",
  "visibility",
  "opacity",
  "fill",
  "fill-opacity",
  "fill-rule",
  "stroke",
  "stroke-width",
  "stroke-dasharray",
  "stroke-dashoffset",
  "stroke-opacity",
  "stroke-linecap",
  "stroke-linejoin",
  "stroke-miterlimit",
  "paint-order",
  "clip-path",
  "filter",
  "mask",
  "mask-image",
  "vector-effect",
  "marker-start",
  "marker-mid",
  "marker-end",
  "transform",
  "transform-origin",
  "d",
  "rx",
  "ry",
  "font-family",
  "font-size",
  "font-weight",
  "font-style",
  "font-variant",
  "font-kerning",
  "font-feature-settings",
  "font-variation-settings",
  "font-optical-sizing",
  "font-stretch",
  "letter-spacing",
  "word-spacing",
  "text-anchor",
  "text-decoration-line",
  "text-shadow",
  "direction",
  "box-shadow",
  "outline-style",
  "outline-width",
  "-webkit-text-fill-color",
  "-webkit-text-stroke-width",
  "offset-path",
  "mask-border-source",
  "writing-mode",
  "alignment-baseline",
  "dominant-baseline",
];
function paintSignature(node: Element) {
  const style = getComputedStyle(node);
  return paintFields.map((name) => style.getPropertyValue(name));
}
function stockPaint(svg: SVGSVGElement) {
  const nodes = [svg, ...svg.querySelectorAll("*")];
  if (nodes.length > 250 || svg.ownerDocument !== document)
    throw Error("unknown architecture container");
  for (const node of nodes) {
    if (
      node.namespaceURI !== svgNs ||
      !allowed.has(node.localName) ||
      [...node.attributes].some(
        (attr) =>
          /^on/u.test(attr.localName) ||
          ["href", "src"].includes(attr.localName) ||
          /url\s*\(|[\\]/iu.test(attr.value),
      )
    )
      throw Error("unknown architecture primitive or external style");
    if (node.localName === "style") {
      if (
        /@(?:font-face|import|keyframes|property)\b|\\|\/\*/iu.test(
          node.textContent ?? "",
        )
      )
        throw Error("unknown architecture stylesheet");
      continue;
    }
    const style = getComputedStyle(node);
    const forbidden = [
      "clip-path",
      "filter",
      "mask-image",
      "marker-start",
      "marker-mid",
      "marker-end",
      "vector-effect",
      "text-shadow",
      "animation-name",
      "backdrop-filter",
      "box-shadow",
      "outline-style",
      "offset-path",
      "mask-border-source",
    ];
    if (
      forbidden.some((key) => {
        const value = style.getPropertyValue(key).trim();
        return value && value !== "none";
      }) ||
      ["fill", "stroke"].some((key) => {
        const value = style.getPropertyValue(key);
        return value !== "none" && !/^rgba?\(/u.test(value);
      }) ||
      !["", "normal"].includes(style.mixBlendMode) ||
      !["", "0s"].includes(style.transitionDuration) ||
      !["", "0", "0px"].includes(
        style.getPropertyValue("-webkit-text-stroke-width").trim(),
      )
    )
      throw Error("unknown architecture rendered paint");
  }
  return nodes.map((node) =>
    node.localName === "style" ? [] : paintSignature(node),
  );
}
function hardStrokePad(style: CSSStyleDeclaration, m: DOMMatrix) {
  if (style.stroke === "none") return 0;
  if (
    !/^rgb\(/u.test(style.stroke) ||
    !/^(?:\d+|\d*\.\d+)px$/u.test(style.strokeWidth) ||
    !["miter", "round", "bevel"].includes(style.strokeLinejoin)
  )
    throw Error("unknown architecture paint extent");
  const radius = (parseFloat(style.strokeWidth) * Math.max(m.a, m.d)) / 2;
  const join =
    style.strokeLinejoin === "miter" ? parseFloat(style.strokeMiterlimit) : 1;
  const cap = style.strokeLinecap === "square" ? Math.SQRT2 : 1;
  if (
    ![radius, join, cap].every(Number.isFinite) ||
    radius < 0 ||
    radius > 4 ||
    join < 1 ||
    join > 10
  )
    throw Error("unknown architecture stroke envelope");
  return radius * Math.max(cap, join);
}

function solid(element: Element) {
  const style = getComputedStyle(element);
  for (
    let parent: Element | null = element;
    parent && parent.namespaceURI === svgNs;
    parent = parent.parentElement
  ) {
    const computed = getComputedStyle(parent);
    if (
      computed.display === "none" ||
      computed.visibility !== "visible" ||
      computed.opacity !== "1" ||
      (computed.clipPath && computed.clipPath !== "none") ||
      (computed.filter && computed.filter !== "none") ||
      (computed.maskImage && computed.maskImage !== "none") ||
      (computed.vectorEffect && computed.vectorEffect !== "none")
    )
      throw Error("unrecognized architecture effect");
  }
  return style;
}
function halfStroke(element: SVGGraphicsElement, max: number, dashed = false) {
  const style = solid(element);
  if (
    !/^rgb\(/u.test(style.stroke) ||
    style.strokeOpacity !== "1" ||
    (!dashed && style.strokeDasharray !== "none") ||
    !/^(?:\d+|\d*\.\d+)px$/u.test(style.strokeWidth)
  )
    throw Error("unrecognized architecture stroke");
  const m = axis(element),
    px = parseFloat(style.strokeWidth);
  if (px <= 0 || px > max || Math.abs(m.a - m.d) > 0.004)
    throw Error("unexpected architecture ink scale");
  return (px * m.a) / 2;
}
// WebKit's font box can lean above the rendered glyphs. With a single stock
// Latin run, use its SVG-resolved common alphabetic baseline, and require
// the exact live font's Canvas advance to agree before admitting actual ink.
function verticalInk(text: SVGTextElement, run: SVGTSpanElement) {
  const value = run.textContent ?? "",
    count = text.getNumberOfChars();
  if (
    !/^[A-Za-z0-9]+(?: [A-Za-z0-9]+)*$/u.test(value) ||
    count !== value.length
  )
    throw Error("unrecognized architecture text run");
  const css = getComputedStyle(run);
  // This proof is for one system family only, not a provider's substituted or
  // downloadable face. Exact physical font-file identity is not asserted.
  const family = (s: string) => s.trim().replace(/^['"]|['"]$/gu, "");
  if (
    family(css.fontFamily) !== "Noto Sans CJK JP" ||
    Array.from(document.fonts).some(
      (face) => family(face.family).toLowerCase() === "noto sans cjk jp",
    ) ||
    css.fontStyle !== "normal" ||
    css.fontWeight !== "400" ||
    !["normal", "100%"].includes(css.fontStretch) ||
    css.fontFeatureSettings !== "normal" ||
    css.fontVariationSettings !== "normal" ||
    css.textDecorationLine !== "none"
  )
    throw Error("nonstock architecture font");

  if (
    !["normal", "0px"].includes(css.letterSpacing) ||
    !["normal", "0px"].includes(css.wordSpacing) ||
    css.direction !== "ltr" ||
    css.writingMode !== "horizontal-tb" ||
    css.fontVariant !== "normal"
  )
    throw Error("unrecognized architecture typography");
  const canvas = document.createElement("canvas").getContext("2d");
  const font = [
    css.fontStyle,
    css.fontWeight,
    css.fontSize,
    css.fontFamily,
  ].join(" ");
  if (!canvas || !document.fonts.check(font, value))
    throw Error("unavailable architecture font");
  canvas.font = font;
  canvas.textAlign = "left";
  const metrics = canvas.measureText(value),
    m = axis(text);
  const first = text.getStartPositionOfChar(0),
    last = text.getEndPositionOfChar(count - 1);
  if (
    ![
      first.x,
      first.y,
      last.x,
      last.y,
      metrics.width,
      metrics.actualBoundingBoxAscent,
      metrics.actualBoundingBoxDescent,
      metrics.actualBoundingBoxLeft,
      metrics.actualBoundingBoxRight,
    ].every(Number.isFinite) ||
    !close(first.y, last.y) ||
    Math.abs(last.x - first.x - metrics.width) > 0.08 ||
    metrics.actualBoundingBoxAscent <= 0 ||
    metrics.actualBoundingBoxDescent < 0 ||
    Array.from(value).some((_, i) => {
      // A browser may include the unkerned width in the preceding glyph's
      // end point. Compare the following start (the live shaped advance).
      const char = i + 1 < count ? text.getStartPositionOfChar(i + 1) : last;
      // Canvas measures an isolated prefix; kerning with the next glyph
      // is already included in the SVG advance. This subpixel sanity
      // bound is not font identification. The whole advance still has
      // to match within 0.08px, and provider/injected faces are refused.
      return (
        !close(char.y, first.y) ||
        Math.abs(
          char.x - first.x - canvas.measureText(value.slice(0, i + 1)).width,
        ) > 0.35
      );
    })
  )
    throw Error("architecture font ink differs from its SVG run");
  return {
    left: m.a * (first.x - metrics.actualBoundingBoxLeft) + m.e,
    right: m.a * (first.x + metrics.actualBoundingBoxRight) + m.e,
    top: m.d * (first.y - metrics.actualBoundingBoxAscent) + m.f,
    bottom: m.d * (last.y + metrics.actualBoundingBoxDescent) + m.f,
  };
}
// The CSS d property can override the live native route even when its
// M/L attribute and samples at start, mid and end look unchanged. On engines
// exposing d, require the whole computed path to be straight and match every
// raw coordinate (CSSOM serializes floats rounded). An unexposed value is
// only usable when the browser reports no CSS path property support.
function effectiveStraightRoute(edge: SVGPathElement, raw: number[]) {
  const computed = getComputedStyle(edge).getPropertyValue("d").trim();
  if (!computed || computed === "none")
    return !CSS.supports("d", 'path("M 0 0 L 1 1")');
  const text = /^path\(\s*(["'])([^"']+)\1\s*\)$/u.exec(computed)?.[2];
  const effective = text && straight.exec(text)?.slice(1).map(Number);
  return (
    !!effective &&
    effective.every(
      (p, i) =>
        Number.isFinite(p) &&
        Math.abs(p - raw[i]) <= cssPathCoordinateTolerance,
    )
  );
}
/** Admit literal label clearance from the rightmost projected line ink.
 * Each CSSOM coordinate may differ by the same bounded precision allowed
 * when verifying the complete effective path. Charge that possible error
 * in screen space; no additional acceptance slack. */
export function architectureClearsShaft(
  labelLeft: number,
  vertices: readonly number[],
  matrix: Pick<DOMMatrix, "a" | "c" | "e">,
  halfStrokeWidth: number,
): boolean {
  if (
    vertices.length !== 6 ||
    matrix.a <= 0 ||
    halfStrokeWidth < 0 ||
    ![
      labelLeft,
      ...vertices,
      matrix.a,
      matrix.c,
      matrix.e,
      halfStrokeWidth,
    ].every(Number.isFinite)
  )
    return false;
  const rightmost = Math.max(
    matrix.a * vertices[0] + matrix.c * vertices[1] + matrix.e,
    matrix.a * vertices[2] + matrix.c * vertices[3] + matrix.e,
    matrix.a * vertices[4] + matrix.c * vertices[5] + matrix.e,
  );
  const cssPrecision =
    (Math.abs(matrix.a) + Math.abs(matrix.c)) * cssPathCoordinateTolerance;
  return (
    labelLeft - (rightmost + halfStrokeWidth + cssPrecision) >= minimumShaftGap
  );
}
function overlap(a: Boxes, b: Boxes) {
  return (
    a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top
  );
}
function direct<T extends SVGElement>(root: Element, selector: string) {
  const items = Array.from(root.querySelectorAll<T>(selector));
  return items.length === 1 ? items[0] : undefined;
}
function close(a: number, b: number) {
  return Math.abs(a - b) <= tolerance;
}
function captured(element: SVGGraphicsElement) {
  const style = getComputedStyle(element),
    m = axis(element),
    bounds = finiteBox(element);
  return {
    bounds,
    paint: [
      style.display,
      style.visibility,
      style.fill,
      style.stroke,
      style.strokeWidth,
      style.strokeDasharray,
      style.strokeOpacity,
      style.fillOpacity,
      style.opacity,
      style.clipPath,
      style.maskImage,
      style.filter,
      style.fontSize,
      style.fontFamily,
      style.fontWeight,
      style.fontStyle,
      String(m.a),
      String(m.d),
      String(m.e),
      String(m.f),
    ].join("|"),
  };
}

/** Only the existing native single-line service label moves, after its stock
 * provider dock can be bound to both exact source IDs. Unknown diagrams retain
 * their drawing. SVG output and searchable text are otherwise unchanged. */
export function clearArchitectureDownLabel(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
): boolean {
  if (
    paper.plannedScale !== 1 ||
    ![paperPreset("A4"), paperPreset("A5")].some(
      (preset) =>
        close(paper.widthPt, preset.widthPt) &&
        close(paper.heightPt, preset.heightPt),
    )
  )
    return false;
  const parsed = architectureDownSources(source);
  if (!parsed || !/^[A-Za-z0-9-]{2,100}$/u.test(svg.id)) return false;
  let moved: SVGTSpanElement | undefined;
  try {
    const initialPaint = stockPaint(svg);
    const serviceSelector =
      ":scope > g.architecture-services > g.architecture-service";
    const frameSelector = ":scope > g.architecture-groups > rect.node-bkg";
    const routeSelector = ":scope > g.architecture-edges > g > path.edge";
    const byId = <T extends SVGGraphicsElement>(selector: string, id: string) =>
      direct<T>(svg, selector + '[id="' + id + '"]');
    if (
      svg.querySelectorAll(serviceSelector).length !== parsed.serviceCount ||
      svg.querySelectorAll(frameSelector).length !== parsed.groupCount ||
      svg.querySelectorAll(routeSelector).length !== parsed.edgeCount
    )
      return false;
    const start = byId<SVGGElement>(
      serviceSelector,
      svg.id + "-service-" + parsed.start.id,
    );
    const end = byId<SVGGElement>(
      serviceSelector,
      svg.id + "-service-" + parsed.end.id,
    );
    const frame = byId<SVGRectElement>(
      frameSelector,
      svg.id + "-group-" + parsed.start.group,
    );
    const from = parsed.undirected?.from ?? parsed.start.id;
    const to = parsed.undirected?.to ?? parsed.end.id;
    const edge = byId<SVGPathElement>(
      routeSelector,
      svg.id + "-L_" + from + "_" + to + "_0",
    );
    if (
      !start ||
      !end ||
      !frame ||
      !edge?.parentElement ||
      (parsed.undirected
        ? edge.parentElement.children.length !== 1
        : edge.parentElement.children.length !== 2 ||
          edge.nextElementSibling?.localName !== "polygon" ||
          !edge.nextElementSibling?.classList.contains("arrow"))
    )
      return false;
    const iconA = direct<SVGSVGElement>(start, ":scope > g > g > svg"),
      iconB = direct<SVGSVGElement>(end, ":scope > g > g > svg");
    const txt = direct<SVGTextElement>(start, ":scope > g > g > text"),
      other = direct<SVGTextElement>(end, ":scope > g > g > text");
    if (
      !iconA ||
      !iconB ||
      !txt ||
      !other ||
      txt.textContent !== parsed.start.title ||
      other.textContent !== parsed.end.title ||
      txt.children.length !== 1
    )
      return false;
    const row = direct<SVGTSpanElement>(
      txt,
      ":scope > tspan.text-outer-tspan.row",
    );
    const inner =
      row && direct<SVGTSpanElement>(row, ":scope > tspan.text-inner-tspan");
    if (
      !row ||
      !inner ||
      row.getAttribute("x") !== "0" ||
      row.children.length !== 1 ||
      inner.childNodes.length !== 1 ||
      inner.firstChild?.nodeType !== Node.TEXT_NODE ||
      [txt, row, inner].some((n) => n.hasAttribute("transform")) ||
      [txt, row, inner].some((n) => {
        const css = solid(n);
        return (
          css.stroke !== "none" ||
          !/^rgb\(/u.test(css.fill) ||
          css.fillOpacity !== "1"
        );
      })
    )
      return false;
    const frameStyle = solid(frame);
    if (
      [frame.rx.baseVal.value, frame.ry.baseVal.value].some((n) => n !== 0) ||
      ["rx", "ry"].some((name) => {
        const raw = frameStyle.getPropertyValue(name).trim();
        return !["", "auto", "0", "0px"].includes(raw);
      }) ||
      frameStyle.fill !== "none"
    )
      return false;
    const stroke = halfStroke(edge, 4),
      border = halfStroke(frame, 4, true);
    const geometry = straight
      .exec(edge.getAttribute("d") ?? "")
      ?.slice(1)
      .map(Number);
    if (
      !geometry ||
      geometry.some((x) => !Number.isFinite(x)) ||
      !effectiveStraightRoute(edge, geometry)
    )
      return false;
    const [x, y, mx, my, ex, ey] = geometry;
    const sign = from === parsed.start.id ? 1 : -1;
    if (
      !close(x, mx) ||
      !close(x, ex) ||
      (my - y) * sign <= 0 ||
      (ey - my) * sign <= 0
    )
      return false;
    const m = axis(edge),
      x0 = m.a * x + m.e,
      y0 = m.d * Math.min(y, ey) + m.f,
      y1 = m.d * Math.max(y, ey) + m.f;
    const length = edge.getTotalLength();
    if (
      !close(length, (ey - y) * sign) ||
      [0, length / 2, length].some((at) => {
        const p = edge.getPointAtLength(at);
        return !close(p.x, x) || !close(p.y, y + sign * at);
      })
    )
      return false;
    const a = finiteBox(iconA),
      b = finiteBox(iconB),
      f = finiteBox(frame),
      before = finiteBox(txt);
    const prior = captured(txt);
    const glyphs = verticalInk(txt, inner);
    if (
      !close(x0, (a.left + a.right) / 2) ||
      !close(x0, (b.left + b.right) / 2) ||
      !close(y0, a.bottom) ||
      !close(y1, b.top) ||
      a.left <= f.left + border ||
      a.right >= f.right - border ||
      b.left <= f.left + border ||
      b.right >= f.right - border ||
      a.top <= f.top + border ||
      b.bottom >= f.bottom - border ||
      glyphs.top < y0 + 1 ||
      before.bottom > y1 - gap ||
      x0 < before.left + stroke ||
      x0 > before.right - stroke ||
      getComputedStyle(row).textAnchor !== "middle" ||
      !close(axis(row).e, x0)
    )
      return false;
    // Preserve both the SVG advance rectangle and the Canvas ink envelope.
    // WebKit glyph ink may legitimately extend 0.79px beyond its advance.
    const shift = x0 + stroke + gap - Math.min(before.left, glyphs.left);
    const predicted = {
      ...before,
      left: before.left + shift,
      right: before.right + shift,
    };
    const occupied = {
      ...predicted,
      left: Math.min(predicted.left, glyphs.left + shift),
      right: Math.max(predicted.right, glyphs.right + shift),
      top: Math.min(predicted.top, glyphs.top),
      bottom: Math.max(predicted.bottom, glyphs.bottom),
    };
    if (
      shift <= 0 ||
      !architectureClearsShaft(occupied.left, geometry, m, stroke) ||
      occupied.right + gap >= f.right - border ||
      occupied.top < f.top + gap ||
      occupied.bottom > f.bottom - gap
    )
      return false;
    const inventory = Array.from(
      svg.querySelectorAll<SVGGraphicsElement>(
        "text,path,polygon,rect,line,polyline,circle,ellipse,svg",
      ),
    ).filter(
      (node) =>
        node !== txt &&
        node !== frame &&
        !node.closest("defs,marker,clipPath,mask,pattern"),
    );
    if (inventory.length > 160) return false;
    const protectedInk = inventory.map((element) => {
      const snapshot = captured(element),
        css = getComputedStyle(element);
      const pad = hardStrokePad(css, axis(element));
      if (!Number.isFinite(pad) || pad < 0)
        throw Error("unknown neighbouring architecture stroke");
      const bounds = snapshot.bounds;
      // The source icon defines the existing vertical caption gap; the lateral
      // move keeps its y unchanged and may not newly touch the painted icon.
      const reserve = element === iconA || iconA.contains(element) ? 0 : 3;
      const tested =
        reserve === 0
          ? { ...occupied, top: glyphs.top, bottom: glyphs.bottom }
          : occupied;
      if (
        element !== edge &&
        !element.contains(txt) &&
        overlap(tested, {
          left: bounds.left - pad - reserve,
          right: bounds.right + pad + reserve,
          top: bounds.top - pad - reserve,
          bottom: bounds.bottom + pad + reserve,
        })
      )
        throw Error("architecture caption would cover nearby ink");
      return snapshot;
    });
    const frameBefore = captured(frame);
    moved = row;
    row.setAttribute("x", String(shift / axis(row).a));
    const after = captured(txt),
      paintedAfter = verticalInk(txt, inner);
    if (
      JSON.stringify(initialPaint) !== JSON.stringify(stockPaint(svg)) ||
      !effectiveStraightRoute(edge, geometry) ||
      !close(glyphs.top, paintedAfter.top) ||
      !close(glyphs.bottom, paintedAfter.bottom) ||
      !close(glyphs.left + shift, paintedAfter.left) ||
      !close(glyphs.right + shift, paintedAfter.right) ||
      !architectureClearsShaft(
        Math.min(after.bounds.left, paintedAfter.left),
        geometry,
        m,
        stroke,
      ) ||
      paintedAfter.right > f.right - border - 3 ||
      after.paint !== prior.paint ||
      !close(after.bounds.left, predicted.left) ||
      !close(after.bounds.right, predicted.right) ||
      !close(after.bounds.top, predicted.top) ||
      !close(after.bounds.bottom, predicted.bottom) ||
      after.bounds.right > f.right - border - 3 ||
      JSON.stringify(frameBefore) !== JSON.stringify(captured(frame)) ||
      inventory.some(
        (element, i) =>
          JSON.stringify(protectedInk[i]) !== JSON.stringify(captured(element)),
      )
    )
      throw Error("architecture proof did not survive the guarded write");
    return true;
  } catch {
    moved?.setAttribute("x", "0");
    return false;
  }
}
