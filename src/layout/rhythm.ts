import { hexagonSide } from "./symbols";
import {
  type MeasuredGroup,
  type MeasuredNode,
  type NodePaint,
  type PaperLayoutOptions,
  printMarkerSize,
} from "./types";

/** Distance from the measured geometry to the outside of its SVG stroke.
 * A diamond's default miter join extends to radius / sin(angle/2). Corners
 * that exceed SVG's default miter limit of four are bevelled instead. The
 * wide angles of a hexagon always keep their miter. */
export function nodeStrokeExtents(node: MeasuredNode) {
  const radius = node.paint.strokeWidth / 2;
  if (node.shape === "hexagon") {
    const { slope } = hexagonSide(node.width, node.height, true, 0);
    return { x: radius * Math.hypot(1, slope), y: radius };
  }
  if (node.shape !== "diamond") return { x: radius, y: radius };
  const diagonal = Math.hypot(node.width, node.height);
  const extent = (opposite: number) => {
    const ratio = diagonal / opposite;
    return ratio <= 4 ? radius * ratio : radius / ratio;
  };
  return { x: extent(node.height), y: extent(node.width) };
}

/** Normal theme rules already meet the shaft at a shared centreline. A
 * heavier local rule can hide an entire endpoint marker, so reserve its
 * painted exterior when placing terminals, paths and captions. */
export function localStrokeRadius(paint: NodePaint, rule: number) {
  return paint.strokeWidth > rule + 0.001 ? paint.strokeWidth / 2 : 0;
}
export function nodeRoutingInk(node: MeasuredNode, rule: number) {
  return localStrokeRadius(node.paint, rule)
    ? nodeStrokeExtents(node)
    : undefined;
}

/** Measure from the inside edge of the frame's ink to the outside edge of
 * the heading's ink. Both stroke widths may come from different sources. */
export function groupHeading(
  group: MeasuredGroup,
  options: PaperLayoutOptions,
) {
  const headingRule = options.headerStyle === "band" ? 0 : options.strokeWidth;
  const clearInk = group.label.font.size * 0.4;
  const inset = clearInk + (group.paint.strokeWidth + headingRule) / 2;
  const width = group.label.width + 2 * options.paddingX;
  const height = group.label.height + 2 * options.paddingY;
  return {
    box: { x: inset, y: inset, width, height },
    minFrameWidth: width + 2 * inset,
    bodyOffset: inset + height + headingRule / 2,
  };
}

/** Gap along the reading direction, from shape geometry to shape geometry.
 * Captions keep their measured size even when the paper calls for compact ranks.
 * A frame-to-frame transition separates sections by an extra line of type. */
export function rankGutter(
  options: PaperLayoutOptions,
  spacing: number,
  captionSpan: number,
  groupBoundary: boolean,
  borderRadii: number,
) {
  const minimum = 2 * printMarkerSize(options.strokeWidth) + 1;
  const comfortable = options.node.size * (groupBoundary ? 2.72 : 1.65);
  const textClearance = Math.max(3, options.edge.size * 0.32);
  return (
    minimum +
    Math.max(0, comfortable - minimum) * spacing +
    borderRadii +
    (captionSpan ? captionSpan + 2 * textClearance : 0)
  );
}

/** Clear the occupied box on all four sides before beginning a routed leg. */
export function routeClearance(rule: number) {
  return Math.max(2.6, rule + 1);
}
/** The room that one shaft needs between two boxes beside each other. */
export function passageWidth(rule: number) {
  return 2 * routeClearance(rule) + rule;
}
export function terminalApproach(rule: number) {
  return printMarkerSize(rule) + 0.3;
}
