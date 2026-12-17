import type { Point } from "./layout/types";
import {
  type BlockBox,
  type BlockGrid,
  type BlockGridNode,
  planBlockGrid,
} from "./native-block-grid";
import {
  nativeBlockCylinder,
  nativeBlockEdgeOwner,
  nativeBlockEdgeState,
} from "./native-block-provider";

function translation(el: Element): Point | null {
  const m = /^translate\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)$/.exec(
    el.getAttribute("transform") ?? "",
  );
  return m ? { x: Number(m[1]), y: Number(m[2]) } : null;
}
function close(a: number, b: number) {
  return Math.abs(a - b) < 0.025;
}
function translatedOnly(
  el: SVGGraphicsElement,
  inverse: DOMMatrix,
  tx: number,
  ty: number,
) {
  const ctm = el.getScreenCTM();
  if (!ctm) return false;
  const m = inverse.multiply(ctm);
  return (
    Math.abs(m.a - 1) < 0.00001 &&
    Math.abs(m.d - 1) < 0.00001 &&
    Math.abs(m.b) < 0.00001 &&
    Math.abs(m.c) < 0.00001 &&
    close(m.e, tx) &&
    close(m.f, ty)
  );
}
function visible(el: Element) {
  const cs = getComputedStyle(el);
  return (
    cs.display !== "none" &&
    cs.visibility === "visible" &&
    cs.opacity === "1" &&
    cs.filter === "none" &&
    cs.clipPath === "none" &&
    cs.maskImage === "none"
  );
}
function unitStroke(el: Element) {
  const cs = getComputedStyle(el);
  return (
    visible(el) &&
    cs.strokeWidth === "1px" &&
    cs.stroke !== "none" &&
    cs.strokeOpacity === "1" &&
    cs.vectorEffect === "none"
  );
}
function stockMarker(svg: SVGSVGElement, markerId: string) {
  const markers = Array.from(svg.querySelectorAll("[id]")).filter(
    (el) => el.id === markerId,
  );
  if (markers.length !== 1) return false;
  const m = markers[0],
    p = m.firstElementChild;
  const expected = {
    viewBox: "0 0 10 10",
    refX: "5",
    refY: "5",
    markerUnits: "userSpaceOnUse",
    markerWidth: "8",
    markerHeight: "8",
    orient: "auto",
  };
  if (
    m.parentNode !== svg ||
    m.localName !== "marker" ||
    m.children.length !== 1 ||
    !p ||
    p.localName !== "path" ||
    !Object.entries(expected).every(([k, v]) => m.getAttribute(k) === v) ||
    m.hasAttribute("preserveAspectRatio") ||
    p.getAttribute("d")?.replace(/[\s,]/g, "") !== "M00L105L010z" ||
    getComputedStyle(m).overflow !== "hidden" ||
    !unitStroke(p)
  )
    return false;
  const cs = getComputedStyle(p);
  return (
    cs.fill !== "none" &&
    cs.fillOpacity === "1" &&
    cs.transform === "none" &&
    cs.strokeLinejoin === "miter" &&
    cs.strokeLinecap === "butt" &&
    /^(?:none|1px,? 0px)$/.test(cs.strokeDasharray)
  );
}

function readNode(
  el: SVGGraphicsElement,
  node: BlockGridNode,
  rootId: string,
  inverse: DOMMatrix,
): BlockBox | null {
  const t = translation(el);
  if (
    el.localName !== "g" ||
    el.getAttribute("class") !== "node default flowchart-label" ||
    el.id !== `${rootId}-${node.id}` ||
    el.getAttribute("data-look") !== "classic" ||
    !t ||
    !translatedOnly(el, inverse, t.x, t.y) ||
    !visible(el) ||
    el.children.length !== 2
  )
    return null;
  const shape = el.children[0] as SVGGraphicsElement,
    label = el.children[1] as SVGGraphicsElement;
  const expectedShape = node.kind === "rect" ? "rect" : "path";
  if (
    shape.localName !== expectedShape ||
    !shape.matches(".basic.label-container") ||
    shape.children.length ||
    !unitStroke(shape) ||
    getComputedStyle(shape).fill === "none"
  )
    return null;
  if (
    !label.matches("g.label") ||
    !visible(label) ||
    label.textContent !== node.label ||
    label.children.length !== 2 ||
    label.children[0].localName !== "rect" ||
    label.children[1].localName !== "g" ||
    label.children[1].children.length !== 2 ||
    !label.children[1].children[0].matches("rect.background") ||
    label.querySelectorAll("*").length !== 6
  )
    return null;
  const text = label.children[1].children[1] as SVGTextElement;
  if (
    text.localName !== "text" ||
    !text.querySelector(":scope > tspan.row > tspan.text-inner-tspan")
  )
    return null;
  for (const rect of label.querySelectorAll("rect")) {
    const b = rect.getBBox();
    if (b.width !== 0 || b.height !== 0) return null;
  }
  const bounds = shape.getBBox();
  const cylinder =
    node.kind === "cylinder"
      ? nativeBlockCylinder(shape.getAttribute("d") ?? "")
      : null;
  const st = shape.hasAttribute("transform")
    ? translation(shape)
    : { x: 0, y: 0 };
  if (
    !st ||
    !translatedOnly(shape, inverse, t.x + st.x, t.y + st.y) ||
    !close(st.x + bounds.x + bounds.width / 2, 0) ||
    !close(st.y + bounds.y + bounds.height / 2, 0)
  )
    return null;
  if (node.kind === "cylinder") {
    if (
      !cylinder ||
      !close(bounds.width, cylinder.width) ||
      !close(bounds.height, cylinder.height)
    )
      return null;
  } else if (
    shape.hasAttribute("transform") ||
    shape.getAttribute("rx") !== "0" ||
    shape.getAttribute("ry") !== "0"
  )
    return null;
  const matrix = text.getScreenCTM();
  if (!matrix) return null;
  const tm = inverse.multiply(matrix),
    tb = text.getBBox();
  if (
    !visible(text) ||
    !(tb.width > 0 && tb.height > 0) ||
    !translatedOnly(text, inverse, tm.e, tm.f) ||
    Math.abs(tm.e + tb.x + tb.width / 2 - t.x) + tb.width / 2 >
      bounds.width / 2 + 0.05 ||
    Math.abs(tm.f + tb.y + tb.height / 2 - t.y) + tb.height / 2 >
      bounds.height / 2 + 0.05
  )
    return null;
  return {
    id: node.id,
    kind: node.kind,
    cx: t.x,
    cy: t.y,
    width: bounds.width,
    height: bounds.height,
    ...(cylinder ? { ry: cylinder.ry } : {}),
  };
}

/** Operate only on the disposable, mounted copy of the same provider SVG. */
export function repairNativeBlockGrid(
  svg: SVGSVGElement,
  grid: BlockGrid,
  limits: { width: number; height: number },
): boolean {
  const layers = svg.querySelectorAll<SVGGElement>(":scope > g.block"),
    layer = layers[0];
  if (
    layers.length !== 1 ||
    svg.getAttribute("aria-roledescription") !== "block" ||
    !/^zg-[a-z0-9]+-\d+$/.test(svg.id) ||
    layer.hasAttribute("transform") ||
    !visible(layer) ||
    [...svg.children].some(
      (el) =>
        el !== layer &&
        !["style", "defs", "linearGradient", "marker"].includes(el.localName) &&
        !(el.localName === "g" && !el.children.length),
    ) ||
    layer.children.length !== grid.nodes.length + grid.edges.length
  )
    return false;
  const root = svg.getScreenCTM();
  if (!root) return false;
  const inverse = root.inverse();
  if (!translatedOnly(layer, inverse, 0, 0)) return false;
  const marker = `${svg.id}_block-pointEnd`;
  if (!stockMarker(svg, marker)) return false;
  const boxes: BlockBox[] = [];
  for (const [index, node] of grid.nodes.entries()) {
    const box = readNode(
      layer.children[index] as SVGGraphicsElement,
      node,
      svg.id,
      inverse,
    );
    if (!box) return false;
    boxes.push(box);
  }
  const bounds = svg.viewBox.baseVal;
  const margins = [
    Math.min(...boxes.map((b) => b.cx - b.width / 2)) - bounds.x,
    Math.min(...boxes.map((b) => b.cy - b.height / 2)) - bounds.y,
    bounds.x + bounds.width - Math.max(...boxes.map((b) => b.cx + b.width / 2)),
    bounds.y +
      bounds.height -
      Math.max(...boxes.map((b) => b.cy + b.height / 2)),
  ];
  if (!margins.every((m) => close(m, 5))) return false;
  const byId = new Map(boxes.map((box) => [box.id, box]));
  const paths: SVGPathElement[] = [];
  let defective = false;
  for (const [i, edge] of grid.edges.entries()) {
    const path = layer.children[boxes.length + i] as SVGPathElement;
    const cs = getComputedStyle(path),
      start = byId.get(edge.source),
      end = byId.get(edge.target);
    if (
      path.localName !== "path" ||
      path.children.length ||
      !start ||
      !end ||
      !path.matches(".flowchart-link[data-edge='true'][data-et='edge']") ||
      !nativeBlockEdgeOwner(
        svg.id,
        edge.source,
        edge.target,
        path.getAttribute("data-id"),
        path.id,
      ) ||
      path.hasAttribute("transform") ||
      !translatedOnly(path, inverse, 0, 0) ||
      !unitStroke(path) ||
      cs.fill !== "none" ||
      cs.strokeLinecap !== "butt" ||
      !["none", "0px"].includes(cs.strokeDasharray) ||
      cs.markerStart !== "none" ||
      cs.markerMid !== "none" ||
      path.getAttribute("marker-end") !== `url(#${marker})` ||
      cs.markerEnd.replace(/["']/g, "") !== `url(#${marker})`
    )
      return false;
    const state = nativeBlockEdgeState(
      start,
      end,
      path.getAttribute("data-points") ?? "",
      path.getAttribute("d") ?? "",
      path.getTotalLength(),
    );
    if (state === "unknown") return false;
    defective ||= state === "defective";
    paths.push(path);
  }
  if (!defective) return false;
  const plan = planBlockGrid(grid, boxes, limits);
  if (plan.status !== "candidate") return false;
  for (const [i, b] of plan.boxes.entries())
    layer.children[i].setAttribute("transform", `translate(${b.cx}, ${b.cy})`);
  for (const [i, e] of plan.edges.entries()) {
    paths[i].setAttribute(
      "d",
      `M${e.start.x},${e.start.y}L${e.shaftEnd.x},${e.shaftEnd.y}`,
    );
    paths[i].setAttribute(
      "data-points",
      btoa(JSON.stringify([e.start, e.mid, e.end])),
    );
  }
  const { x, y, width, height } = plan.viewBox;
  svg.setAttribute("viewBox", [x, y, width, height].join(" "));
  return true;
}
