import {
  type InkPoint,
  polygonTouchesBox,
  stateArrowEnd,
  stateArrowPaint,
} from "./native-marker-ink";
import { flatStateLabels } from "./native-state-labels";

interface Box {
  left: number;
  top: number;
  right: number;
  bottom: number;
}
const overlaps = (a: Box, b: Box) =>
  a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
const expanded = (box: Box, pad: number): Box => ({
  left: box.left - pad,
  top: box.top - pad,
  right: box.right + pad,
  bottom: box.bottom + pad,
});
function transformed(box: Box, matrix: DOMMatrix): Box | undefined {
  const points = [
    [box.left, box.top],
    [box.right, box.top],
    [box.left, box.bottom],
    [box.right, box.bottom],
  ].map(([x, y]) => new DOMPoint(x, y).matrixTransform(matrix));
  if (points.some((p) => !Number.isFinite(p.x) || !Number.isFinite(p.y)))
    return;
  return {
    left: Math.min(...points.map((p) => p.x)),
    top: Math.min(...points.map((p) => p.y)),
    right: Math.max(...points.map((p) => p.x)),
    bottom: Math.max(...points.map((p) => p.y)),
  };
}
function segmentTouches(a: DOMPoint, b: DOMPoint, box: Box) {
  let enter = 0,
    exit = 1;
  for (const [origin, delta, low, high] of [
    [a.x, b.x - a.x, box.left, box.right],
    [a.y, b.y - a.y, box.top, box.bottom],
  ]) {
    if (Math.abs(delta) < 1e-8) {
      if (origin < low || origin > high) return false;
    } else {
      const first = (low - origin) / delta,
        last = (high - origin) / delta;
      enter = Math.max(enter, Math.min(first, last));
      exit = Math.min(exit, Math.max(first, last));
      if (enter > exit) return false;
    }
  }
  return true;
}

// WebKit reports the whole parent text box from a row tspan's getBBox().
// Character extents are bounded, local to this row, and agree in both engines.
function rowBox(row: SVGTextContentElement): Box | undefined {
  const count = row.getNumberOfChars();
  if (count < 1 || count > 512) return;
  const cells = Array.from({ length: count }, (_, i) => row.getExtentOfChar(i));
  if (
    cells.some(
      (cell) =>
        ![cell.x, cell.y, cell.width, cell.height].every(Number.isFinite),
    )
  )
    return;
  return {
    left: Math.min(...cells.map((cell) => cell.x)),
    top: Math.min(...cells.map((cell) => cell.y)),
    right: Math.max(...cells.map((cell) => cell.x + cell.width)),
    bottom: Math.max(...cells.map((cell) => cell.y + cell.height)),
  };
}

/** Cover only a transition's own line beneath its text. The native half-opaque
 * background remains unchanged; per-row paper patches avoid the arrowhead that
 * can touch the wider original rectangle. Unknown styles and ink fail closed. */
export function protectStateLabelInk(
  svg: SVGSVGElement,
  source: string,
  paperColor: string,
) {
  const opaquePaper = paperColor.replace(
    /^#([a-f0-9])([a-f0-9])([a-f0-9])$/iu,
    "#$1$1$2$2$3$3",
  );
  if (!flatStateLabels(source) || !/^#[a-f0-9]{6}$/iu.test(opaquePaper))
    return 0;
  const paper = `rgb(${[1, 3, 5].map((i) => Number.parseInt(opaquePaper.slice(i, i + 2), 16)).join(", ")})`;
  const rootMatrix = svg.getCTM();
  if (!rootMatrix) return 0;
  const inverse = rootMatrix.inverse();
  const relative = (element: SVGGraphicsElement) => {
    const matrix = element.getCTM();
    return matrix ? inverse.multiply(matrix) : undefined;
  };
  const bounds = (element: SVGGraphicsElement) => {
    const box = element.getBBox(),
      matrix = relative(element);
    return matrix
      ? transformed(
          {
            left: box.x,
            top: box.y,
            right: box.x + box.width,
            bottom: box.y + box.height,
          },
          matrix,
        )
      : undefined;
  };
  const paths = [
    ...svg.querySelectorAll<SVGPathElement>('path[data-edge="true"]'),
  ];
  const primitives = [
    ...svg.querySelectorAll<SVGGraphicsElement>(
      "text,rect,line,path,polygon,polyline,circle,ellipse,foreignObject",
    ),
  ];
  const ids = paths.map((path) => path.getAttribute("data-id"));
  if (
    paths.length > 32 ||
    primitives.length > 1024 ||
    ids.some((id) => !id) ||
    new Set(ids).size !== ids.length
  )
    return 0;

  // A rotated bounding box includes empty corners around the concave arrow.
  // Check the known filled polygon and its complete stroke, including miters.
  const markers: InkPoint[][] = [];
  for (const path of paths) {
    const pathStyle = getComputedStyle(path);
    if (
      ["marker-start", "marker-mid"].some((key) => {
        const value = pathStyle.getPropertyValue(key);
        return value && value !== "none";
      })
    )
      return 0;
    const reference = pathStyle.markerEnd;
    if (!reference || reference === "none") continue;
    const id = /^url\(["']?#([^"')]+)["']?\)$/u.exec(reference)?.[1];
    const marker = [...svg.querySelectorAll<SVGMarkerElement>("marker")].find(
      (element) => element.id === id,
    );
    const tip = marker?.firstElementChild as SVGPathElement | undefined;
    if (
      marker?.children.length !== 1 ||
      tip?.localName !== "path" ||
      tip.getAttribute("d")?.replace(/[\s,]/gu, "") !== "M197L913L147L91Z" ||
      marker.getAttribute("markerUnits") !== "userSpaceOnUse" ||
      marker.getAttribute("orient") !== "auto" ||
      marker.hasAttribute("viewBox") ||
      marker.hasAttribute("transform") ||
      getComputedStyle(marker).transform !== "none" ||
      tip.hasAttribute("transform") ||
      getComputedStyle(tip).transform !== "none"
    )
      return 0;
    const markerStyle = getComputedStyle(marker);
    if (
      markerStyle.filter !== "none" ||
      markerStyle.clipPath !== "none" ||
      markerStyle.mask !== "none" ||
      markerStyle.vectorEffect !== "none"
    )
      return 0;
    const length = path.getTotalLength(),
      matrix = relative(path);
    if (!matrix || !Number.isFinite(length) || length <= 0 || length > 512)
      return 0;
    const end = stateArrowEnd(path.getAttribute("d") ?? "");
    if (!end) return 0;
    const style = getComputedStyle(tip);
    if (
      style.vectorEffect !== "none" ||
      style.filter !== "none" ||
      style.clipPath !== "none" ||
      style.mask !== "none"
    )
      return 0;
    const local = stateArrowPaint(
      style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth),
      style.strokeLinejoin,
      Number.parseFloat(style.strokeMiterlimit),
    );
    if (!local) return 0;
    const transform = matrix
      .translate(end.x, end.y)
      .rotate(end.angle)
      .translate(-marker.refX.baseVal.value, -marker.refY.baseVal.value);
    for (const polygon of local) {
      const painted = polygon.map((point) =>
        new DOMPoint(point.x, point.y).matrixTransform(transform),
      );
      if (
        painted.some(
          (point) => !Number.isFinite(point.x) || !Number.isFinite(point.y),
        )
      )
        return 0;
      markers.push(painted);
    }
  }

  let protectedLabels = 0;
  for (const label of svg.querySelectorAll<SVGGElement>("g.edgeLabel")) {
    if (label.querySelector("[data-zg-state-label-background]")) continue;
    const backgrounds =
      label.querySelectorAll<SVGRectElement>("rect.background");
    const texts = label.querySelectorAll<SVGTextElement>("text");
    if (backgrounds.length !== 1 || texts.length !== 1) continue;
    const background = backgrounds[0],
      text = texts[0],
      style = getComputedStyle(background),
      backgroundBox = bounds(background);
    if (
      background.classList.length !== 1 ||
      background.style.getPropertyValue("opacity") ||
      style.fill !== paper ||
      Number(style.opacity) !== 0.5 ||
      Number(style.fillOpacity) !== 1 ||
      style.stroke !== "none" ||
      !backgroundBox
    )
      continue;
    let ancestor: Element | null = background.parentElement;
    while (ancestor && ancestor !== svg) {
      const paint = getComputedStyle(ancestor);
      if (
        Number(paint.opacity) !== 1 ||
        paint.clipPath !== "none" ||
        paint.mask !== "none" ||
        paint.filter !== "none"
      )
        break;
      ancestor = ancestor.parentElement;
    }
    if (ancestor !== svg) continue;
    const id = label.querySelector("[data-id]")?.getAttribute("data-id");
    const owner = paths.find((path) => path.getAttribute("data-id") === id);
    const matrix = relative(text);
    if (
      !owner ||
      !matrix ||
      matrix.a <= 0 ||
      matrix.d <= 0 ||
      Math.abs(matrix.b) > 1e-6 ||
      Math.abs(matrix.c) > 1e-6 ||
      text.hasAttribute("transform")
    )
      continue;
    const ownerMatrix = relative(owner),
      length = owner.getTotalLength();
    if (!ownerMatrix || !Number.isFinite(length) || length <= 0 || length > 512)
      continue;
    const steps = Math.ceil(length / 4);
    const points = Array.from({ length: steps + 1 }, (_, i) =>
      owner.getPointAtLength((length * i) / steps).matrixTransform(ownerMatrix),
    );
    const rows = [...text.querySelectorAll<SVGTSpanElement>("tspan.row")];
    if (rows.length > 8 || text.querySelector("[transform]")) continue;
    const patches: { local: Box; root: Box }[] = [];
    for (const row of rows.length ? rows : [text]) {
      const box = rowBox(row);
      if (
        !row.textContent?.trim() ||
        !box ||
        box.right <= box.left ||
        box.bottom <= box.top
      )
        continue;
      const local = {
        left: box.left - 0.25,
        top: box.top - 0.2,
        right: box.right + 0.25,
        bottom: box.bottom + 0.2,
      };
      const root = transformed(local, matrix);
      if (
        !root ||
        root.left < backgroundBox.left ||
        root.right > backgroundBox.right ||
        root.top < backgroundBox.top ||
        root.bottom > backgroundBox.bottom
      )
        continue;
      if (
        points
          .slice(1)
          .some((point, i) => segmentTouches(points[i], point, root))
      )
        patches.push({ local, root });
    }
    if (
      !patches.length ||
      patches.some((p) => markers.some((m) => polygonTouchesBox(m, p.root)))
    )
      continue;
    const unsafe = primitives.some((element) => {
      if (
        element === background ||
        element === text ||
        element === owner ||
        element.closest("defs,marker,clipPath,mask,pattern") ||
        (element.hasAttribute("data-zg-role") &&
          element.getAttribute("data-zg-role") === "paper")
      )
        return false;
      const paint = getComputedStyle(element);
      if (
        paint.display === "none" ||
        paint.visibility === "hidden" ||
        Number(paint.opacity) === 0 ||
        (paint.fill === "none" && paint.stroke === "none")
      )
        return false;
      const box = bounds(element),
        transform = relative(element);
      if (!box || !transform) return true;
      const stroke =
        paint.stroke === "none" ? 0 : Number.parseFloat(paint.strokeWidth) / 2;
      const painted = expanded(
        box,
        stroke *
          Math.max(
            Math.hypot(transform.a, transform.b),
            Math.hypot(transform.c, transform.d),
          ),
      );
      return patches.some((patch) => overlaps(patch.root, painted));
    });
    if (unsafe) continue;
    for (const { local } of patches) {
      const patch = svg.ownerDocument.createElementNS(
        svg.namespaceURI,
        "rect",
      ) as SVGRectElement;
      patch.setAttribute("x", String(local.left));
      patch.setAttribute("y", String(local.top));
      patch.setAttribute("width", String(local.right - local.left));
      patch.setAttribute("height", String(local.bottom - local.top));
      patch.setAttribute("data-zg-state-label-background", "paper");
      patch.setAttribute("aria-hidden", "true");
      patch.style.setProperty("fill", paperColor, "important");
      patch.style.setProperty("stroke", "none", "important");
      patch.style.setProperty("opacity", "1", "important");
      text.before(patch);
    }
    protectedLabels++;
  }
  return protectedLabels;
}
