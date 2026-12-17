import {
  CAPTION_BBOX_EPSILON,
  type CaptionBox,
  captionInCard,
  captionSweepAvoids,
  journeyCaptionNudge,
} from "./journey-caption-placement";
import { frozenSvgProperties } from "./svg";
import { captureGeometry } from "./svg-geometry";

// Mermaid 12.2 places three 14 px dots with a 1 px stroke 10 px apart.
// Apply this only to ordinary tasks, not author directives, score experiments,
// or alternate renderer geometries. This predicate never changes the source.
export function ordinaryJourneySource(source: string): boolean {
  const lines = source
    .split(/\r?\n/u)
    .map((x) => x.trim())
    .filter(Boolean);
  if (lines.shift() !== "journey") return false;
  let trios = 0;
  for (const line of lines) {
    if (/^(?:title|section)\s+[^:]+$/u.test(line)) continue;
    const parts = line.split(":").map((x) => x.trim());
    if (parts.length !== 3 || !parts[0] || !/^[1-5]$/u.test(parts[1]))
      return false;
    const names = parts[2].split(",").map((x) => x.trim());
    if (names.some((x) => !x) || new Set(names).size !== names.length)
      return false;
    if (names.length === 3) trios++;
  }
  return trios > 0 && trios <= 8;
}

type Box = CaptionBox;
const ink = 7.5,
  inset = 2,
  pitch = 2 * ink + 1.5;

export function journeyTrioCenters(
  left: number,
  width: number,
  old: readonly number[],
) {
  if (
    !Number.isFinite(left) ||
    !(width === 95 || width === 62) ||
    old.length !== 3 ||
    !old.every((x, i) => Number.isFinite(x) && x === left + 14 + 10 * i)
  )
    return;
  const first = Math.max(left + inset + ink, old[1] - pitch);
  if (first + 2 * pitch + ink > left + width - inset) return;
  return [first, first + pitch, first + 2 * pitch];
}

// Keep a conservative box over the complete path, not just its endpoints.
export function sweptTrioClears(
  old: readonly number[],
  next: readonly number[],
  y: number,
  box: Box,
) {
  const pad = ink + 0.25;
  return (
    old.length === 3 &&
    next.length === 3 &&
    [y, ...old, ...next, box.x, box.y, box.width, box.height].every(
      Number.isFinite,
    ) &&
    box.width >= 0 &&
    box.height >= 0 &&
    (box.x > Math.max(...old, ...next) + pad ||
      box.x + box.width < Math.min(...old, ...next) - pad ||
      box.y > y + pad ||
      box.y + box.height < y - pad)
  );
}

function opaque(value: string) {
  return /^rgb\(\d+,\s*\d+,\s*\d+\)$/u.test(value);
}

function plain(cs: CSSStyleDeclaration) {
  return (
    cs.opacity === "1" &&
    cs.visibility === "visible" &&
    cs.display !== "none" &&
    [
      "filter",
      "mask",
      "clip-path",
      "vector-effect",
      "translate",
      "rotate",
      "scale",
      "marker-start",
      "marker-mid",
    ].every((key) => {
      const value = cs.getPropertyValue(key);
      return !value || value === "none";
    })
  );
}

function stroke(cs: CSSStyleDeclaration) {
  return cs.stroke === "none"
    ? 0
    : /^\d+(?:\.\d+)?px$/u.test(cs.strokeWidth)
      ? Number.parseFloat(cs.strokeWidth)
      : Number.NaN;
}

function exactly(node: SVGGraphicsElement, box: Box) {
  const b = node.getBBox();
  return (
    b.x === box.x &&
    b.y === box.y &&
    b.width === box.width &&
    b.height === box.height
  );
}

function unitStroke(cs: CSSStyleDeclaration) {
  return (
    opaque(cs.stroke) &&
    cs.strokeOpacity === "1" &&
    stroke(cs) === 1 &&
    cs.strokeLinecap === "butt" &&
    cs.markerEnd === "none"
  );
}

function ordinaryDot(actor: SVGCircleElement, x: number, y: number) {
  const cs = getComputedStyle(actor);
  return (
    actor.cx.baseVal.value === x &&
    actor.cy.baseVal.value === y &&
    actor.r.baseVal.value === 7 &&
    opaque(cs.fill) &&
    cs.fillOpacity === "1" &&
    unitStroke(cs) &&
    cs.strokeDasharray === "none" &&
    exactly(actor, { x: x - 7, y: y - 7, width: 14, height: 14 })
  );
}

// Only the covered part of this task's own shaft may be excluded from
// obstacle tests. Never cut, shorten or reorder the line in the output.
function coveredShaft(card: SVGRectElement, line: SVGLineElement, box: Box) {
  const a = getComputedStyle(card),
    b = getComputedStyle(line);
  const center = box.x + box.width / 2,
    bottom = line.y2.baseVal.value;
  return (
    card.parentElement?.firstElementChild === line &&
    box.height === 69 &&
    card.rx.baseVal.value === 3 &&
    card.ry.baseVal.value === 3 &&
    exactly(card, box) &&
    opaque(a.fill) &&
    a.fillOpacity === "1" &&
    unitStroke(a) &&
    a.strokeDasharray === "none" &&
    unitStroke(b) &&
    line.x1.baseVal.value === center &&
    line.x2.baseVal.value === center &&
    line.y1.baseVal.value === box.y &&
    bottom > box.y + box.height &&
    exactly(line, { x: center, y: box.y, width: 0, height: bottom - box.y })
  );
}

// This is the only stock marker. Bound its entire viewport below the row;
// unsupported or transformed arrows are not grounds to guess a clearance.
function stockArrow(
  svg: SVGSVGElement,
  node: SVGGraphicsElement,
  cs: CSSStyleDeclaration,
) {
  const marker = svg.querySelector("defs > marker");
  if (
    !marker?.id ||
    node.localName !== "line" ||
    node.parentNode !== svg ||
    !(stroke(cs) > 0) ||
    cs.markerEnd.replace(/['"]/gu, "") !== `url(#${marker.id})`
  )
    return false;
  const path = marker.firstElementChild;
  return (
    marker.children.length === 1 &&
    path?.localName === "path" &&
    path.getAttribute("d") === "M 0,0 V 4 L6,2 Z" &&
    !marker.hasAttribute("viewBox") &&
    !marker.hasAttribute("markerUnits") &&
    !marker.hasAttribute("transform") &&
    !path.hasAttribute("transform") &&
    [marker, path].every((part) => {
      const style = getComputedStyle(part);
      return plain(style) && style.markerEnd === "none";
    }) &&
    getComputedStyle(path).stroke === "none" &&
    ["5", "2", "6", "4", "auto"].every(
      (v, i) =>
        marker.getAttribute(
          ["refX", "refY", "markerWidth", "markerHeight", "orient"][i],
        ) === v,
    )
  );
}

function obstacle(
  svg: SVGSVGElement,
  node: SVGGraphicsElement,
  cs: CSSStyleDeclaration,
  m: DOMMatrix,
): Box | undefined {
  const box = node.getBBox(),
    width = stroke(cs);
  if (
    !(width >= 0 && width <= 4) ||
    cs.strokeLinejoin !== "miter" ||
    !(Number(cs.strokeMiterlimit) <= 4)
  )
    return;
  let margin =
    width === 0 ? 0 : node.matches("line,circle") ? width : 2 * width;
  if (cs.markerEnd !== "none") {
    if (!stockArrow(svg, node, cs)) return;
    margin += 8 * width;
  }
  return {
    x: box.x + m.e - margin,
    y: box.y + m.f - margin,
    width: box.width + 2 * margin,
    height: box.height + 2 * margin,
  };
}

type Row = {
  card: SVGRectElement;
  line: SVGLineElement;
  actors: SVGCircleElement[];
  caption: SVGTextElement;
  box: Box;
  old: number[];
  next: number[];
};

type CaptionNudge = {
  down: number;
  box: Box;
  boxes: ReadonlyMap<SVGGraphicsElement, Box>;
  lines: { node: SVGTSpanElement; y: string }[];
};

function rectangle(node: SVGGraphicsElement): Box {
  const { x, y, width, height } = node.getBBox();
  return { x, y, width, height };
}

function planCaptionNudge(row: Row): CaptionNudge | undefined {
  const { caption } = row;
  // fitJourneyLabels has replaced this single source label with three simple
  // native runs. Preserve their exact text, breaks, x positions and style.
  if (
    caption.children.length !== 3 ||
    [...caption.childNodes].some((node) => node.nodeType !== Node.ELEMENT_NODE)
  )
    return;
  const box = rectangle(caption);
  if (sweptTrioClears(row.old, row.next, row.box.y, box)) return;
  const down = journeyCaptionNudge(row.box, box);
  if (down === undefined) return;
  const boxes = new Map<SVGGraphicsElement, Box>([[caption, box]]);
  const lines = [];
  let previous: number | undefined;
  for (const node of caption.children) {
    if (
      !(node instanceof SVGTextPositioningElement) ||
      node.localName !== "tspan" ||
      node.children.length !== 0 ||
      !node.textContent?.trim() ||
      ["dx", "dy", "rotate", "textLength", "lengthAdjust"].some((key) =>
        node.hasAttribute(key),
      )
    )
      return;
    const y = node.getAttribute("y") ?? "";
    if (
      !/^\d+(?:\.\d+)?$/u.test(y) ||
      node.x.baseVal.numberOfItems !== 1 ||
      node.x.baseVal.getItem(0).value !== row.box.x + row.box.width / 2 ||
      (previous !== undefined && !(Number(y) > previous))
    )
      return;
    const run = rectangle(node);
    if (
      !(run.width > 0 && run.height > 0) ||
      run.x < box.x ||
      run.y < box.y ||
      run.x + run.width > box.x + box.width ||
      run.y + run.height > box.y + box.height
    )
      return;
    boxes.set(node, run);
    previous = Number(y);
    lines.push({ node: node as SVGTSpanElement, y });
  }
  return { down, box, boxes, lines };
}

function sameCaptionInk(before: Box, actual: Box, delta: number) {
  // Tolerate a single text-layout quantum. Actual moved bounds still pass the
  // inset and marker checks; the foreign-ink sweep covers the resulting drift.
  return (
    Math.abs(before.x - actual.x) <= CAPTION_BBOX_EPSILON &&
    Math.abs(before.width - actual.width) <= CAPTION_BBOX_EPSILON &&
    Math.abs(before.height - actual.height) <= CAPTION_BBOX_EPSILON &&
    Math.abs(before.y + delta - actual.y) <= CAPTION_BBOX_EPSILON
  );
}

// Compare every value downstream serialization can freeze, not just the
// glyph metrics. A supplied Mermaid adapter can attach conditional selectors
// to a different shape, its group, or even a definition when cx changes.
function witness(
  svg: SVGSVGElement,
  nodes: SVGElement[],
  row: Row,
  centers: number[],
  paper: SVGRectElement,
  captionPlan?: CaptionNudge,
  after = false,
) {
  const root = svg.getScreenCTM();
  if (root?.a !== 1 || root.d !== 1 || root.b !== 0 || root.c !== 0) return;
  // No CSS geometry override is needed by the native template. This also
  // rejects rules that start matching only after tentative placement.
  if (captureGeometry(svg).size !== 0) return;
  const { box, actors, card, line, old, next } = row;
  if (
    !coveredShaft(card, line, box) ||
    !actors.every((actor, i) => ordinaryDot(actor, centers[i], box.y))
  )
    return;
  const observations = [];
  for (const node of nodes) {
    const cs = getComputedStyle(node);
    const paint = frozenSvgProperties.map((key) => cs.getPropertyValue(key));
    observations.push(paint);
    if (node.closest("defs") || node.matches("desc,title")) continue;
    if (!plain(cs) || !(node instanceof SVGGraphicsElement)) return;
    // The geometry of decorations may not appear in getBBox, and they may
    // propagate from an ancestor. Check all visible nodes for this fallback.
    if (captionPlan && cs.textDecorationLine !== "none") return;
    const screen = node.getScreenCTM();
    if (!screen) return;
    const m = root.inverse().multiply(screen);
    if (m.a !== 1 || m.b !== 0 || m.c !== 0 || m.d !== 1) return;
    if (
      !node.matches("path.mouth") &&
      (m.e !== 0 ||
        m.f !== 0 ||
        node.hasAttribute("transform") ||
        cs.transform !== "none")
    )
      return;
    if (node === svg || node.localName === "g" || node === paper) continue;
    if (!node.matches("circle,line,rect,path.mouth,text,tspan")) return;
    if (
      node === card ||
      node === line ||
      actors.some((actor) => actor === node)
    )
      continue;
    const bounds = obstacle(svg, node, cs, m);
    if (!bounds) return;
    const captionBefore = captionPlan?.boxes.get(node);
    if (captionPlan && captionBefore) {
      // Match the actual, translated run boxes, never suppress the final ink
      // check. The only tolerated starting collision is this caption itself.
      if (
        stroke(cs) !== 0 ||
        !opaque(cs.fill) ||
        cs.fillOpacity !== "1" ||
        !captionInCard(box, bounds) ||
        !sameCaptionInk(captionBefore, bounds, after ? captionPlan.down : 0) ||
        (after && !sweptTrioClears(old, next, box.y, bounds))
      )
        return;
      continue;
    }
    if (!sweptTrioClears(old, next, box.y, bounds)) return;
    if (
      captionPlan &&
      !captionSweepAvoids(captionPlan.box, captionPlan.down, bounds)
    )
      return;
    observations.push([bounds.x, bounds.y, bounds.width, bounds.height]);
  }
  return JSON.stringify(observations);
}

function trio(card: SVGRectElement): Row | undefined {
  const group = card.parentElement;
  if (
    group?.localName !== "g" ||
    group.parentNode !== card.ownerSVGElement ||
    group.querySelectorAll(":scope > line.task-line").length !== 1 ||
    group.querySelectorAll(":scope > text.task").length !== 1 ||
    group.querySelectorAll(":scope > rect.task").length !== 1
  )
    return;
  const line = group.querySelector<SVGLineElement>(":scope > line.task-line");
  const caption = group.querySelector<SVGTextElement>(":scope > text.task");
  const actors = [
    ...group.querySelectorAll<SVGCircleElement>(":scope > circle"),
  ].filter((c) => [...c.classList].some((name) => name.startsWith("actor-")));
  if (
    !line ||
    !caption ||
    actors.length !== 3 ||
    new Set(actors.map((a) => a.getAttribute("class"))).size !== 3 ||
    new Set(actors.map((a) => a.textContent?.trim())).size !== 3 ||
    !actors.every(
      (a, i) =>
        /^actor-\d+$/u.test(a.getAttribute("class") ?? "") &&
        a.previousElementSibling === (i ? actors[i - 1] : card) &&
        a.children.length === 1 &&
        a.firstElementChild?.localName === "title" &&
        a.textContent?.trim(),
    )
  )
    return;
  const box = {
    x: card.x.baseVal.value,
    y: card.y.baseVal.value,
    width: card.width.baseVal.value,
    height: card.height.baseVal.value,
  };
  const old = actors.map((a) => a.cx.baseVal.value);
  const next = journeyTrioCenters(box.x, box.width, old);
  if (next) return { card, line, actors, caption, box, old, next };
}

function tryRow(
  svg: SVGSVGElement,
  nodes: SVGElement[],
  row: Row,
  paper: SVGRectElement,
  captionPlan?: CaptionNudge,
): boolean {
  const raw = row.actors.map((a) => a.getAttribute("cx"));
  if (raw.some((value) => value === null)) return false;
  let wrote = false,
    keep = false;
  try {
    const before = witness(svg, nodes, row, row.old, paper, captionPlan);
    if (!before) return false;
    wrote = true;
    for (const [i, actor] of row.actors.entries())
      actor.setAttribute("cx", String(row.next[i]));
    if (captionPlan)
      for (const { node, y } of captionPlan.lines)
        node.setAttribute("y", String(Number(y) + captionPlan.down));
    keep =
      witness(svg, nodes, row, row.next, paper, captionPlan, true) === before;
  } catch {
    // A missing measurement is not evidence of clearance.
  } finally {
    if (wrote && !keep) {
      for (const [i, actor] of row.actors.entries())
        actor.setAttribute("cx", String(raw[i]));
      if (captionPlan)
        for (const { node, y } of captionPlan.lines) node.setAttribute("y", y);
    }
  }
  return keep;
}

export function separateJourneyActorTriples(
  svg: SVGSVGElement,
  source: string,
  paper: SVGRectElement,
) {
  if (!ordinaryJourneySource(source)) return;
  const nodes = [svg, ...svg.querySelectorAll<SVGElement>("*:not(style)")];
  if (
    nodes.length > 512 ||
    svg.querySelectorAll("g").length > 128 ||
    svg.querySelectorAll("circle,line,rect,path,text,tspan").length > 256
  )
    return;
  const rows = [
    ...svg.querySelectorAll<SVGRectElement>(":scope > g > rect.task"),
  ]
    .map(trio)
    .filter((row) => row !== undefined);
  if (rows.length > 8) return;
  for (const row of rows) {
    if (tryRow(svg, nodes, row, paper)) continue;
    try {
      const captionPlan = planCaptionNudge(row);
      if (captionPlan) tryRow(svg, nodes, row, paper, captionPlan);
    } catch {
      // Keep the existing readable caption when the fallback cannot prove it.
    }
  }
}
