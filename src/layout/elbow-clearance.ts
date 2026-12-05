import { routingQuality } from "./bypass-lanes";
import {
  expand,
  geometryIssues,
  markerBox,
  overlap,
  selfIntersects,
} from "./geometry";
import { nodeStrokeExtents, routeClearance } from "./rhythm";
import { SpatialIndex, segmentBox } from "./spatial";
import type {
  PaperLayoutOptions,
  PlacedEdge,
  Point,
  PrintLayout,
} from "./types";

interface Elbow {
  index: number;
  edge: PlacedEdge;
  point: Point;
  radius: number;
}

/** Two turning connectors that touch on paper can be read as a junction.
 * Node ports and points along a straight segment are not corners. */
function contacts(edges: PlacedEdge[], rule: number, stopAt: number) {
  const known = new SpatialIndex<Elbow>();
  const result: [Elbow, Elbow][] = [];
  for (const edge of edges) {
    const p = edge.points;
    const radius = rule * (edge.stroke === "thick" ? 1 : 0.5);
    for (let i = 1; i < p.length - 1; i++) {
      const point = p[i];
      const area = expand(segmentBox(point, point), radius);
      const elbow = { point, index: i, edge, radius };
      for (const peer of known.near(area)) {
        if (
          peer.edge !== edge &&
          Math.hypot(point.x - peer.point.x, point.y - peer.point.y) <
            radius + peer.radius
        ) {
          result.push([elbow, peer]);
          if (result.length >= stopAt) return result;
        }
      }
      known.add(area, elbow);
    }
  }
  return result;
}

/** Slide a whole interior leg sideways. The two ports, their orientation,
 * explicit label positions and the number of bends must all survive. */
function shifted(layout: PrintLayout, bend: Elbow, i: number, offset: number) {
  const { edge, radius } = bend;
  const p = edge.points;
  if (i < 1 || i + 2 >= p.length || edge.labelBox) return;
  const a = p[i],
    b = p[i + 1];
  const axis = Math.abs(a.x - b.x) < 0.001 ? "x" : "y";
  const a1 = { ...a, [axis]: a[axis] + offset };
  const b1 = { ...b, [axis]: b[axis] + offset };
  const legA = a[axis] - p[i - 1][axis],
    legB = b[axis] - p[i + 2][axis];
  // Do not flip a leg or leave a short approach to an arrow.
  const minA =
    i === 1 ? layout.markerSize + (edge.startMarkerInset ?? 0) : 2 * radius;
  const minB =
    i + 2 === p.length - 1
      ? layout.markerSize + (edge.endMarkerInset ?? 0)
      : 2 * radius;
  if (
    (legA + offset) * Math.sign(legA) < minA ||
    (legB + offset) * Math.sign(legB) < minB
  )
    return;
  const zone = expand(segmentBox(a1, b1), radius);
  if (
    zone.x < 0 ||
    zone.y < 0 ||
    zone.x + zone.width > layout.width ||
    zone.y + zone.height > layout.height
  )
    return;
  // Reserve the swept strip: it includes the change in length of both
  // neighbouring legs. A caption or a different arrowhead can occupy it
  // even when its edge centerline does not cross the moved connector.
  const swept = expand(segmentBox(a, b1), radius);
  for (const other of layout.edges) {
    if (other.labelBox && overlap(swept, other.labelBox)) return;
    if (other === edge) continue;
    const pts = other.points;
    if (
      other.arrowStart !== "none" &&
      overlap(
        swept,
        markerBox(pts[0], pts[1], layout.markerSize, other.startMarkerInset),
      )
    )
      return;
    if (
      other.arrowEnd !== "none" &&
      overlap(
        swept,
        markerBox(
          pts[pts.length - 1],
          pts[pts.length - 2],
          layout.markerSize,
          other.endMarkerInset,
        ),
      )
    )
      return;
  }
  for (const n of layout.nodes) {
    const ink = nodeStrokeExtents(n);
    if (
      overlap(swept, {
        x: n.x - ink.x,
        y: n.y - ink.y,
        width: n.width + 2 * ink.x,
        height: n.height + 2 * ink.y,
      })
    )
      return;
  }
  for (const g of layout.groups) {
    const span = axis === "x" ? "width" : "height";
    if (!overlap(zone, expand(g, g.paint.strokeWidth / 2 + radius))) continue;
    if (
      Math.min(
        Math.abs(a1[axis] - g[axis]),
        Math.abs(a1[axis] - g[axis] - g[span]),
      ) <
      g.paint.strokeWidth / 2 + radius + 1
    )
      return;
  }
  const trial = [...p];
  trial[i] = a1;
  trial[i + 1] = b1;
  if (!selfIntersects(trial)) return trial;
}

function* laneShifts(pairs: [Elbow, Elbow][], gap: number) {
  for (const pair of pairs)
    for (const elbow of pair)
      for (const leg of [elbow.index - 1, elbow.index])
        for (const offset of [gap, -gap, gap / 2, -gap / 2])
          yield { elbow, leg, offset };
}

export function separateElbows(
  layout: PrintLayout,
  options: PaperLayoutOptions,
) {
  if (layout.edges.length < 2) return layout;
  let pairs = contacts(layout.edges, options.strokeWidth, 32);
  if (!pairs.length || pairs.length === 32) return layout;
  let quality = routingQuality(layout.edges);
  const gap = Math.max(
    2 * options.strokeWidth + 1,
    routeClearance(options.strokeWidth) * 2,
  );
  // Only reconsider the two edges involved. The upper bound keeps adversarial
  // dense inputs from multiplying the cost of validating the whole diagram.
  let attempts = 0;
  search: while (pairs.length) {
    for (const { elbow, leg, offset } of laneShifts(pairs, gap)) {
      if (++attempts > 96) return layout;
      const replacement = shifted(layout, elbow, leg, offset);
      if (!replacement) continue;
      const previous = elbow.edge.points;
      elbow.edge.points = replacement;
      const next = contacts(layout.edges, options.strokeWidth, pairs.length);
      if (next.length < pairs.length) {
        const after = routingQuality(layout.edges);
        if (
          after.crossings <= quality.crossings &&
          after.contacts <= quality.contacts &&
          after.shortApproaches <= quality.shortApproaches &&
          !geometryIssues(layout).length
        ) {
          pairs = next;
          quality = after;
          continue search;
        }
      }
      elbow.edge.points = previous;
    }
    break;
  }
  return layout;
}
