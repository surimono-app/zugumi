import {
  type ErBox,
  erBoxContains,
  erBoxesTouch,
  erExpanded,
  erFiniteBox,
  erUnion,
} from "../native-er-clearance";
import {
  erBendPoints,
  erStartBranch,
  movedErBend,
  planErStartBend,
} from "../native-er-start-bend";
import {
  captionBounds,
  downwardErMarker,
  erPaintBounds,
  opaqueBackground,
} from "../native-er-visibility";
import type { PaperInput } from "../paper";
import { nativeRelativeMatrix } from "./class-reflow";

function rect(b: DOMRect | SVGRect): ErBox {
  return { left: b.x, top: b.y, right: b.x + b.width, bottom: b.y + b.height };
}

function tables(svg: SVGSVGElement) {
  const result = new Map<string, { port: ErBox; ink: ErBox }>();
  for (const node of svg.querySelectorAll<SVGGElement>("g.node")) {
    const name = node.querySelector(":scope > .label.name text")?.textContent;
    const outer = node.querySelector<SVGGElement>(":scope > g.outer-path");
    const port = outer && erPaintBounds(outer, svg, false);
    if (
      !name ||
      !port ||
      result.has(name) ||
      node.getAttribute("data-look") !== "classic"
    )
      return;
    if (node.querySelector("line,polyline,polygon,circle,ellipse")) return;
    const ink: ErBox[] = [];
    for (const element of node.querySelectorAll<SVGGraphicsElement>(
      "path,rect,text",
    )) {
      if (
        element.matches("rect.background") &&
        !element.getBBox().width &&
        !element.getBBox().height
      )
        continue;
      const box = erPaintBounds(element, svg);
      if (!box) return;
      ink.push(box);
    }
    if (!ink.length) return;
    result.set(name, { port, ink: erUnion(ink) });
  }
  return result.size === 3 ? result : undefined;
}

function inspectEdge(
  svg: SVGSVGElement,
  relation: { from: string; to: string; label: string },
  right: boolean,
  records: NonNullable<ReturnType<typeof tables>>,
) {
  const owners = [
    ...svg.querySelectorAll<SVGGElement>("g.edgeLabels > g.edgeLabel"),
  ].filter((g) => g.querySelector("text")?.textContent === relation.label);
  if (owners.length !== 1) return;
  const group = owners[0];
  const id = group.querySelector(":scope > g.label")?.getAttribute("data-id");
  const matches = [
    ...svg.querySelectorAll<SVGPathElement>(
      "g.edgePaths > path.relationshipLine",
    ),
  ].filter((p) => p.getAttribute("data-id") === id);
  if (
    !id ||
    matches.length !== 1 ||
    group.hasAttribute("data-zg-er-label-clearance")
  )
    return;
  const path = matches[0],
    style = getComputedStyle(path);
  if (
    !path.classList.contains("edge-pattern-solid") ||
    path.getAttribute("data-look") !== "classic" ||
    path.getAttribute("data-edge") !== "true" ||
    style.fill !== "none" ||
    !/^rgb\(/u.test(style.stroke) ||
    Number(style.strokeOpacity) !== 1 ||
    (style.markerMid && style.markerMid !== "none") ||
    !/^(?:none|0(?:px)?(?:,\s*0(?:px)?)*)$/u.test(style.strokeDasharray)
  )
    return;
  for (let e: Element | null = path; e; e = e.parentElement) {
    const paint = getComputedStyle(e);
    if (
      Number(paint.opacity) !== 1 ||
      paint.visibility !== "visible" ||
      paint.display === "none"
    )
      return;
    if (e === svg) break;
  }
  const points = erBendPoints(path.getAttribute("d") ?? "", right ? 1 : -1);
  const m = nativeRelativeMatrix(path, svg);
  if (
    !points ||
    !m ||
    Math.max(
      Math.abs(m.a - 1),
      Math.abs(m.d - 1),
      Math.abs(m.b),
      Math.abs(m.c),
    ) > 1e-8
  )
    return;
  const [start, , , , , , , end] = points.map((p) => ({
    x: p.x + m.e,
    y: p.y + m.f,
  }));
  const parent = records.get(relation.from)?.port,
    child = records.get(relation.to)?.port;
  if (
    !parent ||
    !child ||
    Math.abs(start.y - parent.bottom) > 0.02 ||
    Math.abs(end.y - child.top) > 0.02 ||
    start.x <= parent.left ||
    start.x >= parent.right ||
    end.x <= child.left ||
    end.x >= child.right
  )
    return;
  const startMark = downwardErMarker(
      svg,
      path,
      "start",
      start,
      right ? "zeroOrMore" : "onlyOne",
    ),
    endMark = downwardErMarker(
      svg,
      path,
      "end",
      end,
      right ? "onlyOne" : "oneOrMore",
    );
  const ink = erPaintBounds(path, svg),
    label = captionBounds(group, svg);
  const bg = group.querySelector<SVGRectElement>("rect.background");
  const bgBox = bg && erPaintBounds(bg, svg, false);
  const half = Number.parseFloat(style.strokeWidth) / 2;
  if (
    !startMark ||
    !endMark ||
    !ink ||
    !label ||
    !bg ||
    !bgBox ||
    !opaqueBackground(bg, svg) ||
    !(half > 0 && half <= 1.5) ||
    !(path.compareDocumentPosition(bg) & Node.DOCUMENT_POSITION_FOLLOWING) ||
    bgBox.left + half >= end.x ||
    bgBox.right - half <= end.x
  )
    return;
  return { path, group, points, m, startMark, endMark, ink, label, half };
}

function inspect(svg: SVGSVGElement, source: string, paper: PaperInput) {
  const branch = erStartBranch(source);
  if (
    !branch ||
    svg.querySelector("svg,foreignObject,image,use,.cluster,.clusters > g") ||
    svg.querySelectorAll("g.edgeLabel").length !== 2 ||
    svg.querySelectorAll('path[data-edge="true"]').length !== 2
  )
    return;
  const ids = [...svg.querySelectorAll("[id]"), svg]
    .map((e) => e.id)
    .filter(Boolean);
  if (new Set(ids).size !== ids.length) return;
  // Refuse unowned paint before moving either the line or its caption.
  for (const shape of svg.querySelectorAll(
    "path,text,rect,circle,ellipse,line,polyline,polygon",
  )) {
    if (
      !shape.closest("defs,g.node,g.edgeLabel,g.edgePaths,marker") &&
      shape.getAttribute("data-zg-role") !== "paper"
    )
      return;
    if (
      shape.closest("g.edgePaths") &&
      !shape.matches('path.relationshipLine[data-edge="true"]')
    )
      return;
  }
  const records = tables(svg);
  if (!records) return;
  const edge = inspectEdge(svg, branch.target, true, records),
    other = inspectEdge(svg, branch.sibling, false, records);
  if (!edge || !other || edge.path === other.path) return;
  const frame = rect(svg.viewBox.baseVal);
  // includeNativeLabels expands the viewport by at most one unit past the
  // outermost text box. All moved ink must stay inside the existing viewport.
  const envelope = erExpanded(
    erUnion([
      frame,
      rect(svg.getBBox()),
      edge.ink,
      edge.startMark,
      edge.endMark,
      edge.label,
      other.ink,
      other.startMark,
      other.endMark,
      other.label,
      ...[...records.values()].map((t) => t.ink),
    ]),
    1,
  );
  const scale = Math.min(
    paper.plannedScale,
    paper.widthPt / (0.75 * (envelope.right - envelope.left)),
    paper.heightPt / (0.75 * (envelope.bottom - envelope.top)),
  );
  if (
    !erFiniteBox(envelope) ||
    !Number.isFinite(scale) ||
    scale <= 0 ||
    !erBoxContains(frame, edge.label)
  )
    return;
  const inputs = {
    first: edge.points[1].y + edge.m.f,
    last: edge.points[6].y + edge.m.f,
    startFar: edge.startMark.bottom,
    endNear: edge.endMark.top,
    top: edge.label.top,
    bottom: edge.label.bottom,
    half: edge.half,
    scale,
  };
  const obstacles = [
    other.ink,
    other.startMark,
    other.endMark,
    other.label,
    ...[...records.values()].map((t) => t.ink),
  ];
  return { edge, frame, inputs, obstacles };
}

export function clearErStartBend(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
): boolean {
  try {
    const before = inspect(svg, source, paper);
    if (!before) return false;
    const plan = planErStartBend(before.inputs);
    if (!plan) return false;
    const { edge } = before;
    const original = edge.path.getAttribute("d"),
      transform = edge.group.getAttribute("transform");
    if (
      !original ||
      !transform ||
      !/^(?:\s*translate\([^()]+\)\s*)+$/u.test(transform)
    )
      return false;
    const next = movedErBend(edge.points, plan.bend);
    let accepted = false;
    try {
      edge.path.setAttribute("d", next);
      edge.group.setAttribute(
        "transform",
        `translate(0,${plan.caption}) ${transform}`,
      );
      const after = inspect(svg, source, paper);
      if (
        !after ||
        after.edge.path !== edge.path ||
        after.edge.group !== edge.group
      )
        return false;
      const { first, last, startFar, endNear, top, bottom, half, scale } =
        after.inputs;
      // Only the two bends and adjacent shaft intervals change. This envelope
      // also covers the previously traversed corridor back to the first turn.
      const changed = erExpanded(
        {
          left: edge.points[0].x + edge.m.e,
          right: edge.points[7].x + edge.m.e,
          top: before.inputs.first,
          bottom: last,
        },
        half,
      );
      if (
        Math.min(first - half - startFar, top - last - half, endNear - bottom) *
          scale <
          3 ||
        !erBoxContains(after.frame, changed) ||
        after.obstacles.some(
          (o) => erBoxesTouch(changed, o) || erBoxesTouch(after.edge.label, o),
        )
      )
        return false;
      edge.path.removeAttribute("data-points");
      accepted = true;
      return true;
    } finally {
      if (!accepted) {
        edge.path.setAttribute("d", original);
        edge.group.setAttribute("transform", transform);
      }
    }
  } catch {
    return false;
  }
}
