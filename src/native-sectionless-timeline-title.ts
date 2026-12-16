import { cssPxToPt, ptToCssPx } from "./paper";

const gapPt = 2;
const shaftStrokeWidth = 4;
const spurStrokeWidth = 2;
const stockArrowPath = "M 0,0 V 4 L6,2 Z";
const stockArrowRefX = 5;
// The frozen path's left edge is x=0. Auto orientation maps x along each
// line, and strokeWidth marker units scale that reach by the line's width.
const stockArrowBackward = stockArrowRefX;
// Final readback has a separate subpixel reserve for viewport rounding;
// never account for a font metric change using this allowance.
const layoutReservePx = 1 / 4;

type Readings = {
  title: string;
  periods: string[];
  events: string[];
};
export function readStockSectionlessTimeline(
  source: string,
): Readings | undefined {
  if (source.length > 4096 || /%%|[<>&\\{};]/u.test(source)) return;
  const [kind, heading, ...lines] = source
    .split(/\r?\n/u)
    .map((s) => s.trim())
    .filter(Boolean);
  const title = /^title[ \t]+([^:\r\n]{1,96})$/u.exec(heading ?? "")?.[1];
  if (kind !== "timeline" || !title || !lines.length || lines.length > 16)
    return;
  const periods: string[] = [];
  const events: string[] = [];
  for (const line of lines) {
    if (
      /^(?:section|title|classDef|class|cssClass|style|linkStyle)(?:[ \t:]|$)/iu.test(
        line,
      )
    )
      return;
    const col = line.indexOf(":");
    if (col < 0 || col !== line.lastIndexOf(":")) return;
    const period = line.slice(0, col).trim();
    const event = line.slice(col + 1).trim();
    if (
      !event ||
      event.length > 96 ||
      period.length > 96 ||
      (!period && !periods.length)
    )
      return;
    if (period) periods.push(period);
    events.push(event);
  }
  // Duplicates make a source-to-shape witness ambiguous even when class names match.
  if (
    new Set([title, ...periods, ...events]).size !==
    1 + periods.length + events.length
  )
    return;
  return { title, periods, events };
}

/** Before removing style nodes, refuse selectors that could react to a new y1. */
export function independentTimelineHeadPaint(svg: SVGSVGElement): boolean {
  try {
    return Array.from(svg.querySelectorAll<SVGStyleElement>("style")).every(
      (node) => {
        // A missing CSSOM is not proof of inert CSS. The normalizer already rejects escapes.
        const sheet = new CSSStyleSheet();
        const css = node.textContent ?? "";
        sheet.replaceSync(css);
        return (
          (!css.trim() || sheet.cssRules.length > 0) &&
          Array.from(sheet.cssRules).every(
            (rule) =>
              rule instanceof CSSStyleRule &&
              !/\[\s*(?:[-\w*]*\|\s*)?y1\b|\\/iu.test(rule.selectorText),
          )
        );
      },
    );
  } catch {
    return false;
  }
}

function upright(e: SVGGraphicsElement) {
  const m = e.getScreenCTM();
  return m &&
    m.a > 0 &&
    m.d > 0 &&
    m.b === 0 &&
    m.c === 0 &&
    [m.a, m.d, m.e, m.f].every(Number.isFinite)
    ? m
    : undefined;
}

function graphicsBox(e: SVGGraphicsElement, box = e.getBBox()) {
  const m = upright(e);
  if (!m || ![box.x, box.y, box.width, box.height].every(Number.isFinite))
    return;
  return {
    left: m.a * box.x + m.e,
    right: m.a * (box.x + box.width) + m.e,
    top: m.d * box.y + m.f,
    bottom: m.d * (box.y + box.height) + m.f,
  };
}

function coordinates(line: Element) {
  const raw = ["x1", "y1", "x2", "y2"].map((key) => line.getAttribute(key));
  return raw.every((s) => s !== null && /^-?\d+(?:\.\d+)?$/u.test(s))
    ? raw.map(Number)
    : undefined;
}

export function timelineHeadWithinGap(args: {
  current: number;
  titleBottom: number;
  firstSpurInkTop: number;
  axisArrowInkTop: number;
  gap: number;
}): number | undefined {
  const { current, titleBottom, firstSpurInkTop, axisArrowInkTop, gap } = args;
  if (
    ![current, titleBottom, firstSpurInkTop, axisArrowInkTop, gap].every(
      Number.isFinite,
    ) ||
    gap <= 0
  )
    return;
  const head = titleBottom + gap;
  if (
    titleBottom > current &&
    head < firstSpurInkTop - gap &&
    head < axisArrowInkTop
  )
    return head;
}

function cleanPaint(node: Element, root: SVGSVGElement): boolean {
  for (let n: Element | null = node; n; n = n.parentElement) {
    const s = getComputedStyle(n);
    if (
      s.visibility !== "visible" ||
      s.display === "none" ||
      s.opacity !== "1" ||
      s.filter !== "none" ||
      s.clipPath !== "none" ||
      (s.maskImage && s.maskImage !== "none") ||
      (s.getPropertyValue("mix-blend-mode") || "normal") !== "normal"
    )
      return false;
    if (n === root) return true;
  }
  return false;
}

function sameMatrix(a: DOMMatrix, b: DOMMatrix) {
  return a.a === b.a && a.d === b.d && a.e === b.e && a.f === b.f;
}

function oneWhitePaper(svg: SVGSVGElement, root: DOMMatrix) {
  const backgrounds = svg.querySelectorAll<SVGRectElement>(
    'rect[data-zg-role="paper"]',
  );
  if (
    backgrounds.length !== 1 ||
    svg.querySelectorAll('[data-zg-role="paper"]').length !== 1
  )
    return;
  const paper = backgrounds[0],
    body = paper.parentNode;
  if (
    !(body instanceof Element) ||
    body.firstElementChild !== paper ||
    (body !== svg &&
      (!body.matches("g") ||
        body.parentNode !== svg ||
        [...svg.children].some(
          (e) => e !== body && !e.matches("defs,title,desc"),
        ))) ||
    !cleanPaint(paper, svg)
  )
    return;
  const coat = getComputedStyle(paper),
    metric = upright(paper),
    view = svg.viewBox.baseVal;
  const fields = ["x", "y", "width", "height"].map((name) =>
    paper.getAttribute(name),
  );
  if (
    !metric ||
    fields.some((v) => !v || !Number.isFinite(Number(v))) ||
    coat.fill !== "rgb(255, 255, 255)" ||
    coat.fillOpacity !== "1" ||
    coat.stroke !== "none"
  )
    return;
  const [x, y, w, h] = fields.map(Number);
  // resizeNative can wrap all content, including the paper. Match its actual
  // projected edges with the final viewBox, never an arbitrary white overlay.
  const edgeError = [
    metric.a * x + metric.e - (root.a * view.x + root.e),
    metric.d * y + metric.f - (root.d * view.y + root.f),
    metric.a * w - root.a * view.width,
    metric.d * h - root.d * view.height,
  ];
  return w > 0 && h > 0 && edgeError.every((e) => Math.abs(e) <= 1 / 16)
    ? paper
    : undefined;
}

function branchStyle(line: SVGLineElement, width: 2 | 4) {
  const s = getComputedStyle(line);
  return s.stroke === "rgb(32, 35, 38)" &&
    s.strokeWidth === width + "px" &&
    s.strokeLinecap === "butt" &&
    s.strokeOpacity === "1" &&
    (s.strokeDashoffset === "0px" || s.strokeDashoffset === "0") &&
    (width === 4
      ? s.strokeDasharray === "none"
      : /^5px[, ]+5px$/u.test(s.strokeDasharray)) &&
    s.vectorEffect === "none" &&
    s.markerStart === "none" &&
    s.markerMid === "none" &&
    s.markerEnd !== "none"
    ? s
    : undefined;
}

function measuredTitle(title: SVGTextElement) {
  const whole = graphicsBox(title);
  const n = title.getNumberOfChars();
  if (
    !whole ||
    !n ||
    n > 160 ||
    whole.left >= whole.right ||
    whole.top >= whole.bottom
  )
    return;
  const boxes = [whole];
  for (let i = 0; i < n; i++) {
    const b = graphicsBox(title, title.getExtentOfChar(i));
    if (!b) return;
    boxes.push(b);
  }
  return {
    left: Math.min(...boxes.map((b) => b.left)),
    right: Math.max(...boxes.map((b) => b.right)),
    top: Math.min(...boxes.map((b) => b.top)),
    bottom: Math.max(...boxes.map((b) => b.bottom)),
  };
}

/** Post-placement only: shorten the decorative head in physical CSS-pixel space. */
function trimFrozenTimelineHead(svg: SVGSVGElement, parsed: Readings): boolean {
  // All optional reads fail closed. Never transform/reposition artwork.
  let edited: { axis: SVGLineElement; y1: string } | undefined;
  let accepted = false;
  try {
    if (
      svg.getAttribute("aria-roledescription") !== "timeline" ||
      svg.querySelector("style,foreignObject,use,image,svg svg")
    )
      return false;
    const root = upright(svg);
    if (!root) return false;
    const white = oneWhitePaper(svg, root);
    const budget = (name: "width" | "height") =>
      /^([0-9]+(?:\.[0-9]+)?)pt$/u.exec(svg.getAttribute(name) ?? "")?.[1];
    const bounds = svg.getBoundingClientRect();
    const expectedWidth = Number(budget("width")),
      expectedHeight = Number(budget("height"));
    if (
      !white ||
      !(expectedWidth > 0 && expectedHeight > 0) ||
      Math.abs(bounds.width - ptToCssPx(expectedWidth)) > layoutReservePx ||
      Math.abs(bounds.height - ptToCssPx(expectedHeight)) > layoutReservePx
    )
      return false;

    const headings = [...svg.querySelectorAll<SVGTextElement>("text")].filter(
      (text) => text.textContent === parsed.title,
    );
    const title = headings[0];
    const body = title?.parentElement;
    if (
      !title ||
      headings.length !== 1 ||
      title.children.length ||
      !body ||
      !cleanPaint(title, svg) ||
      getComputedStyle(title).stroke !== "none" ||
      getComputedStyle(title).fillOpacity !== "1" ||
      getComputedStyle(title).fill !== "rgb(32, 35, 38)"
    )
      return false;
    const contents = [...body.children];
    const widgets = (klass: string, labels: string[]) => {
      const nodes = contents.filter((node) =>
        node.matches('g[class="' + klass + '"]'),
      );
      return nodes.length === labels.length &&
        nodes.every((node, i) => {
          const child = node.firstElementChild;
          return (
            node.childElementCount === 1 &&
            child?.matches("g.timeline-node") &&
            child.textContent === labels[i] &&
            cleanPaint(node, svg)
          );
        })
        ? (nodes as SVGGElement[])
        : undefined;
    };
    const tasks = widgets("taskWrapper", parsed.periods);
    const events = widgets("eventWrapper", parsed.events);
    const rails = contents.filter((e) => e.matches('g[class="lineWrapper"]'));
    if (!tasks || !events || rails.length !== events.length + 1) return false;
    const owns = new Set<Element>([title, ...tasks, ...events, ...rails]);
    if (white.parentElement !== body) return false;
    if (
      contents.some(
        (e) =>
          !owns.has(e) &&
          e !== white &&
          !e.matches("defs") &&
          !(e.matches("g") && !e.children.length && !e.textContent?.trim()),
      )
    )
      return false;
    const lines: { node: SVGLineElement; coords: number[]; m: DOMMatrix }[] =
      [];
    for (const rail of rails) {
      const node = rail.firstElementChild as SVGLineElement | null;
      if (
        !node?.matches("line") ||
        rail.childElementCount !== 1 ||
        !cleanPaint(node, svg)
      )
        return false;
      const coords = coordinates(node);
      const m = upright(node);
      if (!coords?.every(Number.isFinite) || !m) return false;
      lines.push({ node, coords, m });
    }
    const shafts = lines.filter(
      ({ coords: [x1, y1, x2, y2] }) => x1 === x2 && y2 > y1,
    );
    if (shafts.length !== 1) return false;
    const shaft = shafts[0],
      [x, y, , tail] = shaft.coords,
      axis = shaft.node;
    const axisPaint = branchStyle(axis, shaftStrokeWidth);
    const originalHead = axis.getAttribute("y1");
    if (!axisPaint || originalHead !== "18") return false;
    const spurs = lines
      .filter((l) => l !== shaft)
      .sort((a, b) => a.coords[1] - b.coords[1]);
    for (const [i, spur] of spurs.entries()) {
      const [sx, sy, ex, ey] = spur.coords,
        ink = branchStyle(spur.node, spurStrokeWidth);
      const event = events[i],
        owner = graphicsBox(event),
        eventMatrix = upright(event);
      const crossY = sy * shaft.m.d + shaft.m.f;
      const endpoint = ex * shaft.m.a + shaft.m.e;
      if (
        !ink ||
        ink.markerEnd !== axisPaint.markerEnd ||
        !sameMatrix(spur.m, shaft.m) ||
        sx !== x ||
        sy !== ey ||
        ex <= x ||
        sy <= y + 1 ||
        sy >= tail ||
        (i > 0 && sy <= spurs[i - 1].coords[1]) ||
        !eventMatrix ||
        !owner ||
        crossY <= owner.top ||
        crossY >= owner.bottom ||
        Math.abs(endpoint - eventMatrix.e) > 0.05 ||
        Math.abs(endpoint - owner.left) > 0.05 ||
        endpoint + 2 * shaft.m.a >= owner.right
      )
        return false;
    }
    const marker = svg.querySelector("defs > marker");
    const match = /^url\((?:"|')?#([-\w]+)(?:"|')?\)$/u.exec(
      axis.getAttribute("marker-end") ?? "",
    );
    const arrow = marker?.firstElementChild;
    if (
      !marker ||
      !match ||
      svg.querySelectorAll("marker").length !== 1 ||
      marker.id !== match[1] ||
      !marker.getAttribute("id") ||
      marker.getAttribute("orient") !== "auto" ||
      !["", "strokeWidth"].includes(marker.getAttribute("markerUnits") ?? "") ||
      marker.childElementCount !== 1 ||
      !arrow?.matches("path") ||
      arrow.getAttribute("d") !== stockArrowPath ||
      !cleanPaint(marker, svg) ||
      !cleanPaint(arrow, svg) ||
      getComputedStyle(arrow).stroke !== "none" ||
      ["viewBox", "transform", "style", "overflow"].some((name) =>
        marker.hasAttribute(name),
      ) ||
      [
        "transform",
        "style",
        "filter",
        "clip-path",
        "mask",
        "marker-start",
        "marker-mid",
        "marker-end",
      ].some((name) => arrow.hasAttribute(name)) ||
      marker.getAttribute("markerWidth") !== "6" ||
      marker.getAttribute("markerHeight") !== "4" ||
      marker.getAttribute("refX") !== String(stockArrowRefX) ||
      marker.getAttribute("refY") !== "2"
    )
      return false;

    const gap = ptToCssPx(gapPt) + layoutReservePx;
    const t = measuredTitle(title);
    const first = spurs[0];
    const shaftX = x * shaft.m.a + shaft.m.e;
    const headY = y * shaft.m.d + shaft.m.f;
    const endY = tail * shaft.m.d + shaft.m.f;
    const width = (shaftStrokeWidth / 2) * shaft.m.a;
    if (
      !t ||
      !first ||
      shaftX - width >= t.right ||
      shaftX + width <= t.left ||
      headY >= t.bottom ||
      endY <= t.top
    )
      return false;
    const firstInkTop =
      (first.coords[1] - spurStrokeWidth / 2) * shaft.m.d + shaft.m.f;
    // A downwards axis rotates marker x into positive local y. Keep the
    // arrow below the new head, so the latter is the first painted axis ink.
    const axisArrowInkTop =
      (tail - stockArrowBackward * shaftStrokeWidth) * shaft.m.d + shaft.m.f;
    const newTop = timelineHeadWithinGap({
      current: headY,
      titleBottom: t.bottom,
      firstSpurInkTop: firstInkTop,
      axisArrowInkTop,
      gap,
    });
    if (newTop === undefined) return false;
    // The frozen arrow at each spur lies outside the shaft's swept ink strip.
    if (
      spurs.some(
        ({ coords: [, , ex] }) =>
          ex - x <= shaftStrokeWidth / 2 + stockArrowBackward * spurStrokeWidth,
      )
    )
      return false;

    const strip = {
      left: shaftX - width,
      right: shaftX + width,
      top: headY,
      bottom: newTop,
    };
    const paint = [
      ...svg.querySelectorAll<SVGGraphicsElement>(
        "path,rect,line,polyline,polygon,circle,ellipse,text,tspan",
      ),
    ];
    for (const node of paint) {
      if (
        node === white ||
        node === title ||
        node === axis ||
        node.closest("defs")
      )
        continue;
      const s = getComputedStyle(node);
      if (
        !cleanPaint(node, svg) ||
        s.vectorEffect !== "none" ||
        (!spurs.some(({ node: rail }) => rail === node) &&
          [s.markerStart, s.markerMid, s.markerEnd].some(
            (value) => value !== "none",
          ))
      )
        return false;
      const ink = graphicsBox(node);
      const m = upright(node);
      if (!ink || !m) return false;
      const sw = s.stroke === "none" ? 0 : Number.parseFloat(s.strokeWidth);
      const factor =
        s.strokeLinejoin === "miter" ? Number(s.strokeMiterlimit) : 1;
      const extent = Math.max(
        1,
        factor,
        s.strokeLinecap === "square" ? Math.SQRT2 : 1,
      );
      const h = (sw * extent * Math.max(m.a, m.d)) / 2;
      if (!Number.isFinite(h)) return false;
      if (
        ink.left - h <= strip.right &&
        ink.right + h >= strip.left &&
        ink.top - h <= strip.bottom &&
        ink.bottom + h >= strip.top
      )
        return false;
    }

    const next = (newTop - shaft.m.f) / shaft.m.d;
    const frozen = JSON.stringify([
      t,
      root.a,
      root.d,
      root.e,
      root.f,
      svg.getAttribute("viewBox"),
      svg.getAttribute("width"),
      svg.getAttribute("height"),
      axisPaint.stroke,
      axisPaint.strokeWidth,
      axisPaint.markerEnd,
      first.node.getAttribute("y1"),
      first.node.getAttribute("x1"),
    ]);
    edited = { axis, y1: originalHead };
    axis.setAttribute("y1", String(next));
    const after = upright(svg),
      a = branchStyle(axis, shaftStrokeWidth);
    const echo = coordinates(axis),
      moved = upright(axis);
    const inkHead = axis.getPointAtLength(0);
    const afterTitle = measuredTitle(title);
    const finalY = moved && inkHead.y * moved.d + moved.f;
    accepted =
      !!after &&
      !!a &&
      !!echo &&
      !!moved &&
      sameMatrix(moved, shaft.m) &&
      !!afterTitle &&
      finalY !== undefined &&
      Number.isFinite(finalY) &&
      cssPxToPt(finalY - afterTitle.bottom) >= gapPt &&
      cssPxToPt(firstInkTop - finalY) >= gapPt &&
      finalY < axisArrowInkTop &&
      echo[0] === x &&
      echo[1] === next &&
      echo[2] === x &&
      echo[3] === tail &&
      JSON.stringify([
        afterTitle,
        after.a,
        after.d,
        after.e,
        after.f,
        svg.getAttribute("viewBox"),
        svg.getAttribute("width"),
        svg.getAttribute("height"),
        a.stroke,
        a.strokeWidth,
        a.markerEnd,
        first.node.getAttribute("y1"),
        first.node.getAttribute("x1"),
      ]) === frozen;
    return accepted;
  } catch {
    return false;
  } finally {
    if (edited && !accepted) edited.axis.setAttribute("y1", edited.y1);
  }
}

/** Measure only the already accepted, fitted static output. Preserve exact bytes
 * for a refusal, and never apply output decisions back to native placement. */
export function trimPlacedTimelineTitle(
  markup: string,
  parsed: Readings,
): string {
  let box: HTMLDivElement | undefined;
  try {
    const doc = new DOMParser().parseFromString(markup, "image/svg+xml");
    if (
      doc.documentElement.localName !== "svg" ||
      doc.documentElement.namespaceURI !== "http://www.w3.org/2000/svg" ||
      doc.querySelector("parsererror,style,foreignObject,use,image")
    )
      return markup;
    box = document.createElement("div");
    box.style.cssText =
      "all:initial!important;position:fixed!important;left:0!important;top:0!important;opacity:0!important;pointer-events:none!important";
    const shadow = box.attachShadow({ mode: "closed" });
    const svg = document.importNode(
      doc.documentElement,
      true,
    ) as unknown as SVGSVGElement;
    document.body.append(box);
    shadow.append(svg);
    const serial = new XMLSerializer();
    // DOM import must not change an existing standalone result.
    if (serial.serializeToString(svg) !== markup) return markup;
    return trimFrozenTimelineHead(svg, parsed)
      ? serial.serializeToString(svg)
      : markup;
  } catch {
    return markup;
  } finally {
    box?.remove();
  }
}
