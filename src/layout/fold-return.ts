import {
  expand,
  markerBox,
  segmentHits,
  segments,
  segmentsTouch,
  selfIntersects,
  simplify,
} from "./geometry";
import { diagramPorts, terminalPoints } from "./ports";
import { terminalApproach } from "./rhythm";
import { SpatialIndex, segmentBox } from "./spatial";
import type {
  Box,
  Direction,
  PaperLayoutOptions,
  Point,
  PrintLayout,
} from "./types";

/** A folded cyclic block can fill an entire row. Its existing revision rail
 * may stand between the exit node and the free inter-row gutter. Continue
 * toward the reading end in the clear space beside the node, skirt the end
 * of the entire row, and then return through the original reserved gutter.
 * Only the two transverse legs of a cut are eligible for this adjustment. */
export function clearFoldReturns(
  layout: PrintLayout,
  cuts: ReadonlySet<string>,
  flat: boolean,
  options: PaperLayoutOptions,
) {
  const along = flat ? "x" : "y",
    cross = flat ? "y" : "x";
  const span = flat ? layout.width : layout.height;
  const forward = layout.direction === "TB" || layout.direction === "LR";
  const shafts = new SpatialIndex<[Point, Point]>();
  const ink = new SpatialIndex<Box>();
  const occupied = (box: Box, extra = 0) => {
    const area = expand(box, extra);
    ink.add(area, area);
  };
  for (const node of layout.nodes) occupied(node, node.paint.strokeWidth / 2);
  for (const edge of layout.edges) {
    if (edge.labelBox) occupied(edge.labelBox);
    if (cuts.has(edge.id)) continue;
    const pts = edge.points;
    for (const line of segments(pts)) shafts.add(segmentBox(...line), line);
    if (edge.arrowStart !== "none")
      occupied(
        markerBox(pts[0], pts[1], layout.markerSize, edge.startMarkerInset),
      );
    if (edge.arrowEnd !== "none")
      occupied(
        markerBox(
          pts[pts.length - 1],
          pts[pts.length - 2],
          layout.markerSize,
          edge.endMarkerInset,
        ),
      );
  }
  function clear(path: Point[], excludeOwnInkAtContact = false) {
    return segments(path).every(([a, b], i) => {
      const area = segmentBox(a, b);
      if (
        shafts
          .near(expand(area, 0.001))
          .some(([c, d]) => segmentsTouch(a, b, c, d))
      )
        return false;
      // The very first leg starts at the node's painted edge and extends
      // straight out. Its neighbouring legs must clear all boxes and symbols.
      return (
        (excludeOwnInkAtContact && i === 0) ||
        !ink.near(area).some((box) => segmentHits(a, b, box))
      );
    });
  }
  const point = (reading: number, side: number): Point =>
    flat ? { x: reading, y: side } : { x: side, y: reading };
  const inset = Math.max(1.5, options.strokeWidth + 0.8);
  const tip = terminalApproach(options.strokeWidth) + 1;
  const cutEdges = layout.edges.filter((e) => cuts.has(e.id));
  const oppositeDirection: Direction = flat ? "BT" : "RL";
  const terminals = terminalPoints(
    diagramPorts(
      cutEdges,
      new Map(cutEdges.map((e) => [e.id, oppositeDirection])),
      new Set(),
    ),
    new Map(layout.nodes.map((n) => [n.id, n])),
    tip,
    new Map(),
    options.strokeWidth,
  );
  const crossSpan = flat ? layout.height : layout.width;
  for (const edge of layout.edges) {
    if (!cuts.has(edge.id) || edge.points.length !== 4) continue;
    const [a, p, q, b] = edge.points;
    const startClear = clear([a, p], true),
      endClear = clear([b, q], true);
    if (startClear && endClear) continue;
    let start = [a, p],
      end = [b, q];
    function skirt(anchor: Point | undefined, side: 1 | -1, extent: number) {
      if (!anchor) return;
      for (const length of [tip, tip + 0.5 * options.edge.size, 2 * tip]) {
        const turn = anchor[cross] + side * length;
        if (
          turn < inset ||
          turn > crossSpan - inset ||
          Math.abs(p[cross] - turn) <= tip
        )
          continue;
        const leg = [
          anchor,
          point(anchor[along], turn),
          point(extent, turn),
          point(extent, p[cross]),
        ];
        if (clear(leg, true)) return leg;
      }
    }
    if (!startClear) {
      const extent = forward ? span - inset : inset;
      const leg =
        skirt(a, 1, extent) ??
        skirt(terminals.starts.get(edge.id)?.anchor, -1, extent);
      if (!leg) continue;
      start = leg;
    }
    if (!endClear) {
      const extent = forward ? inset : span - inset;
      const leg =
        skirt(b, -1, extent) ??
        skirt(terminals.ends.get(edge.id)?.anchor, 1, extent);
      if (!leg) continue;
      end = leg;
    }
    const adjusted = simplify([...start, ...end.toReversed()]);
    if (!selfIntersects(adjusted)) edge.points = adjusted;
  }
}
