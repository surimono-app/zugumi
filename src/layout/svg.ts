import { dottedPattern } from "../theme/styles";
import { center } from "./geometry";
import {
  cylinderCapRadius,
  hexagonSlant,
  subroutineRailInset,
} from "./symbols";
import type {
  Box,
  Label,
  Marker,
  NodePaint,
  PaperLayoutOptions,
  Point,
  PrintLayout,
} from "./types";
import { printMarkerSize } from "./types";

const namespace = "http://www.w3.org/2000/svg";
type Attrs = Record<string, string | number>;
function append(parent: Element, name: string, attrs: Attrs): SVGElement {
  const node = parent.ownerDocument.createElementNS(namespace, name);
  for (const [key, value] of Object.entries(attrs))
    node.setAttribute(key, String(value));
  parent.append(node);
  return node;
}
function style(
  node: SVGElement,
  declarations: Record<string, string | number>,
) {
  for (const [key, value] of Object.entries(declarations)) {
    // Also set presentation attributes. Saving a standalone SVG does not depend
    // on the CSS of the Mermaid document in which the plugin was invoked.
    node.setAttribute(key, String(value));
    node.style.setProperty(key, String(value));
  }
}
function rectAttrs(box: Box): Attrs {
  return { x: box.x, y: box.y, width: box.width, height: box.height };
}
function paint(node: SVGElement, ink: NodePaint) {
  style(node, {
    fill: ink.fill,
    stroke: ink.stroke,
    "stroke-width": ink.strokeWidth,
  });
}
function drawLabel(
  parent: Element,
  label: Label,
  box: Box,
  ink: string,
  role: "node" | "edge" | "group",
) {
  const mid = center(box),
    baseline =
      mid.y -
      ((label.lines.length - 1) * label.lineHeight) / 2 +
      label.font.size * 0.35;
  const text = append(parent, "text", {
    "text-anchor": "middle",
    "data-zg-role": role,
  });
  text.setAttributeNS(
    "http://www.w3.org/XML/1998/namespace",
    "xml:space",
    "preserve",
  );
  style(text, {
    fill: ink,
    stroke: "none",
    "font-family": JSON.stringify(label.font.family),
    "font-size": `${label.font.size}px`,
    "font-weight": "400",
    "text-anchor": "middle",
    "white-space": "pre",
  });
  for (const [i, line] of label.lines.entries()) {
    const span = append(text, "tspan", {
      x: mid.x,
      y: baseline + i * label.lineHeight,
    });
    // Mermaid's theme targets edge and group tspans directly. Match the
    // measured run even when auto fitting selected a new physical type size.
    style(span, {
      "font-family": JSON.stringify(label.font.family),
      "font-size": `${label.font.size}px`,
    });
    span.textContent = line;
  }
}
function pathData(points: Point[]) {
  return points
    .map(
      (point, i) =>
        `${i === 0 ? "M" : "L"}${point.x.toFixed(3)} ${point.y.toFixed(3)}`,
    )
    .join(" ");
}
function markerKey(type: Marker, inset = 0) {
  return inset ? `${type}-${inset.toFixed(3)}` : type;
}
function markerDefs(
  root: SVGElement,
  id: string,
  options: PaperLayoutOptions,
  edges: PrintLayout["edges"],
): Map<string, string> {
  const defs = append(root, "defs", {});
  const ids = new Map<string, string>();
  function define(type: Marker, inset = 0) {
    if (type === "none") return;
    const key = markerKey(type, inset);
    if (ids.has(key)) return;
    const mid = inset
      ? `${id}-zugumi-${type}-${ids.size}`
      : `${id}-zugumi-${type}`;
    ids.set(key, `url(#${mid})`);
    const size = printMarkerSize(options.strokeWidth);
    const m = append(defs, "marker", {
      id: mid,
      viewBox: "0 0 8 8",
      refX: 8 + (8 * inset) / size,
      refY: 4,
      markerWidth: size,
      markerHeight: size,
      orient: "auto-start-reverse",
      markerUnits: "userSpaceOnUse",
      overflow: "visible",
    });
    if (type === "arrow_point")
      style(append(m, "path", { d: "M0,0 L8,4 L0,8 Z" }), {
        fill: options.accent,
        stroke: "none",
      });
    if (type === "arrow_circle")
      style(append(m, "circle", { cx: 4, cy: 4, r: 3.25 }), {
        fill: options.paper,
        stroke: options.accent,
        "stroke-width": 1.5,
      });
    if (type === "arrow_cross")
      style(append(m, "path", { d: "M1,1 L7,7 M1,7 L7,1" }), {
        fill: "none",
        stroke: options.accent,
        "stroke-width": 1.5,
      });
  }
  for (const e of edges) {
    define(e.arrowStart, e.startMarkerInset);
    define(e.arrowEnd, e.endMarkerInset);
  }
  return ids;
}
/** Draw into the SVG selected by Mermaid's layout API; text always reaches the
 * DOM through textContent and geometry is constructed from measured numbers. */
export function drawPaperSvg(
  root: SVGElement,
  id: string,
  layout: PrintLayout,
  options: PaperLayoutOptions,
) {
  const wrapper = append(root, "g", { "data-zugumi-print": "1" });
  const canvas = append(wrapper, "rect", {
    x: 0,
    y: 0,
    width: layout.width,
    height: layout.height,
    "data-zg-canvas": "1",
  });
  style(canvas, { fill: options.paper, stroke: "none" });
  const marks = markerDefs(wrapper, id, options, layout.edges);
  for (const group of layout.groups) {
    const g = append(wrapper, "g", {
      class: "cluster",
      "data-group": group.id,
    });
    const boundary = append(g, "rect", {
      ...rectAttrs(group),
      "data-zg-rule": "group",
    });
    paint(boundary, group.paint);
    const h = group.headingBox;
    if (options.headerStyle === "band" || options.headerStyle === "tab") {
      style(
        append(g, "rect", {
          ...rectAttrs(h),
          "data-zg-heading": options.headerStyle,
        }),
        {
          fill: options.headerFill,
          stroke: options.headerStyle === "tab" ? options.accent : "none",
          "stroke-width": options.strokeWidth,
        },
      );
    }
    if (options.headerStyle === "outline")
      style(
        append(g, "path", {
          "data-zg-heading": "outline",
          d: `M${h.x} ${h.y + h.height}h${h.width}`,
        }),
        {
          stroke: options.stroke,
          "stroke-width": options.strokeWidth,
          fill: "none",
        },
      );
    drawLabel(g, group.label, h, group.paint.color, "group");
  }
  for (const edge of layout.edges) {
    const g = append(wrapper, "g", {
      class: "edgePath",
      "data-edge": edge.id,
      "data-start": edge.start,
      "data-end": edge.end,
    });
    const p = append(g, "path", {
      "data-zg-rule": "edge",
      d: pathData(edge.points),
    });
    const strokeWidth = options.strokeWidth * (edge.stroke === "thick" ? 2 : 1);
    style(p, {
      fill: "none",
      stroke: options.stroke,
      "stroke-width": strokeWidth,
      "stroke-linejoin": options.edgeFinish === "bevel" ? "bevel" : "round",
      "stroke-linecap": options.edgeFinish === "round" ? "round" : "butt",
      "stroke-dasharray":
        edge.stroke === "dotted" ? dottedPattern(strokeWidth) : "none",
    });
    for (const [attribute, type, inset] of [
      ["marker-start", edge.arrowStart, edge.startMarkerInset],
      ["marker-end", edge.arrowEnd, edge.endMarkerInset],
    ] as const) {
      const value = marks.get(markerKey(type, inset));
      if (value) p.setAttribute(attribute, value);
    }
  }
  for (const n of layout.nodes) {
    const g = append(wrapper, "g", {
      class: "node",
      "data-node": n.id,
      ...(n.parent ? { "data-parent": n.parent } : {}),
    });
    const a = { "data-zg-rule": "node" },
      m = center(n);
    let shape: SVGElement, detail: string | undefined;
    let labelBox: Box = n;
    if (n.shape === "diamond")
      shape = append(g, "polygon", {
        ...a,
        points: `${m.x},${n.y} ${n.x + n.width},${m.y} ${m.x},${n.y + n.height} ${n.x},${m.y}`,
      });
    else if (n.shape === "hexagon") {
      const slant = hexagonSlant(n.width, n.height),
        right = n.x + n.width,
        bottom = n.y + n.height;
      shape = append(g, "polygon", {
        ...a,
        points: `${n.x + slant},${n.y} ${right - slant},${n.y} ${right},${m.y} ${right - slant},${bottom} ${n.x + slant},${bottom} ${n.x},${m.y}`,
      });
    } else if (n.shape === "circle")
      shape = append(g, "circle", { ...a, cx: m.x, cy: m.y, r: n.width / 2 });
    else if (n.shape === "cylinder") {
      const cap = cylinderCapRadius(n.label.font.size, n.paint.strokeWidth),
        rx = n.width / 2;
      const top = n.y + cap,
        bottom = n.y + n.height - cap,
        right = n.x + n.width;
      shape = append(g, "path", {
        ...a,
        d: `M ${n.x} ${top} A ${rx} ${cap} 0 0 1 ${right} ${top} L ${right} ${bottom} A ${rx} ${cap} 0 0 1 ${n.x} ${bottom} Z`,
      });
      detail = `M ${n.x} ${top} A ${rx} ${cap} 0 0 0 ${right} ${top}`;
      labelBox = { ...n, y: n.y + 2 * cap, height: n.height - 3 * cap };
    } else
      shape = append(g, "rect", {
        ...a,
        ...rectAttrs(n),
        rx:
          n.shape === "rounded"
            ? Math.min(5, n.height / 5)
            : n.shape === "stadium"
              ? n.height / 2
              : 0,
      });
    paint(shape, n.paint);
    if (n.shape === "subroutine") {
      const inset = subroutineRailInset(n.label.font.size, n.paint.strokeWidth);
      const left = n.x + inset,
        right = n.x + n.width - inset,
        bottom = n.y + n.height;
      detail = `M ${left} ${n.y} V ${bottom} M ${right} ${n.y} V ${bottom}`;
    }
    if (detail)
      style(append(g, "path", { d: detail, "data-zg-detail": n.shape }), {
        fill: "none",
        stroke: n.paint.stroke,
        "stroke-width": n.paint.strokeWidth,
      });
    drawLabel(g, n.label, labelBox, n.paint.color, "node");
  }
  for (const e of layout.edges)
    if (e.label && e.labelBox) {
      const g = append(wrapper, "g", {
        class: "edgeLabel",
        "data-edge-label": e.id,
      });
      style(append(g, "rect", rectAttrs(e.labelBox)), {
        opacity: 1,
        fill: options.paper,
        stroke: "none",
      });
      drawLabel(g, e.label, e.labelBox, options.ink, "edge");
    }
}
