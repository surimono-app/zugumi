import { expand, segments, segmentsTouch } from "./geometry";
import { sections } from "./hierarchy";
import { SpatialIndex, segmentBox } from "./spatial";
import type { MeasuredGraph, PlacedEdge, Point } from "./types";

export type LaneSide = "near" | "far";

/** For each reading direction, the near bank is above/left of the ranks.
 * Only skip occupied ranks, never a blank rank from a long arrow alone. */
export function bypassLanes(
  graph: MeasuredGraph,
  crowded: ReadonlyMap<string, number>,
) {
  const parts = sections(
    [
      ...graph.nodes.map((n) => ({ ...n, isGroup: false })),
      ...graph.groups.map((g) => ({ ...g, isGroup: true })),
    ],
    graph.edges,
    graph.direction,
    graph.foldRankBounds,
  );
  const result = new Map<string, LaneSide>();
  for (const part of parts.values()) {
    const rank = new Map(
      part.rows
        .filter((row) => row.length)
        .flatMap((row, i) => row.map((id) => [id, i] as const)),
    );
    const intervals = part.links
      .filter((e) => e.start !== e.end)
      .map((e) => {
        const a = rank.get(e.start) ?? 0,
          b = rank.get(e.end) ?? 0;
        return { id: e.id, lo: Math.min(a, b), hi: Math.max(a, b) };
      });
    const candidates = intervals.filter(
      (e) => part.returns.has(e.id) || e.hi > e.lo + 1,
    );
    // In a completely connected pair of ranks the diagonals can be clearer
    // when one goes around an outside edge. Move at most one such connector.
    if (!candidates.length) {
      const pressured = intervals
        .filter((e) => crowded.has(e.id))
        .sort((a, b) => (crowded.get(b.id) ?? 0) - (crowded.get(a.id) ?? 0));
      if (pressured[0]) candidates.push(pressured[0]);
    }
    candidates.sort((a, b) => a.lo - b.lo || b.hi - a.hi);
    const assigned: { lo: number; hi: number; side: LaneSide }[] = [];
    for (const edge of candidates) {
      const cost = { near: 0, far: 0 };
      for (const prev of assigned) {
        if (edge.lo > prev.hi) continue;
        // Interleaved intervals must cross if the two shortcuts use one bank.
        cost[prev.side] +=
          edge.lo > prev.lo && edge.lo < prev.hi && edge.hi > prev.hi ? 4 : 1;
      }
      const side: LaneSide = cost.near < cost.far ? "near" : "far";
      assigned.push({ ...edge, side });
      result.set(edge.id, side);
    }
  }
  return result;
}

/** Count printed crossings independently of routing order. A corner landing
 * on a different connector can look like a junction and must also be charged. */
export function routingQuality(edges: PlacedEdge[], tipRoom = 7) {
  type Line = { a: Point; b: Point; edge: string; horizontal: boolean };
  const paths = new SpatialIndex<Line>();
  let crossings = 0,
    contacts = 0,
    bends = 0,
    shortApproaches = 0,
    length = 0;
  const crowded = new Map<string, number>();
  const sharedPorts = new Map<string, Set<string>>();
  const byId = new Map(edges.map((e) => [e.id, e]));
  for (const edge of edges) {
    bends += Math.max(0, edge.points.length - 2);
    // A bend too close to either printed tip can hide part of a circle, X
    // or arrowhead. On a straight connector there is no bend to distinguish.
    if (edge.points.length > 2) {
      const short = (tip: Point, inner: Point, inset = 0) =>
        Math.hypot(tip.x - inner.x, tip.y - inner.y) - inset < tipRoom - 0.001;
      const last = edge.points.length - 1;
      if (
        edge.arrowStart !== "none" &&
        short(edge.points[0], edge.points[1], edge.startMarkerInset)
      )
        shortApproaches++;
      if (
        edge.arrowEnd !== "none" &&
        short(edge.points[last], edge.points[last - 1], edge.endMarkerInset)
      )
        shortApproaches++;
    }
    for (const [a, b] of segments(edge.points)) {
      const horizontal = Math.abs(a.y - b.y) < 0.001;
      const box = segmentBox(a, b);
      for (const other of paths.near(expand(box, 0.001))) {
        if (other.edge === edge.id || horizontal === other.horizontal) continue;
        if (!segmentsTouch(a, b, other.a, other.b)) continue;
        crowded.set(edge.id, (crowded.get(edge.id) ?? 0) + 1);
        crowded.set(other.edge, (crowded.get(other.edge) ?? 0) + 1);
        const peer = byId.get(other.edge);
        if (peer)
          for (const id of [edge.start, edge.end]) {
            if (
              !(
                (id === edge.start && id === peer.end) ||
                (id === edge.end && id === peer.start)
              )
            )
              continue;
            const group = sharedPorts.get(id) ?? new Set<string>();
            group.add(edge.id).add(peer.id);
            sharedPorts.set(id, group);
          }
        const [h, k, p, q] = horizontal
          ? [a, b, other.a, other.b]
          : [other.a, other.b, a, b];
        if (
          p.x > Math.min(h.x, k.x) + 0.001 &&
          p.x < Math.max(h.x, k.x) - 0.001 &&
          h.y > Math.min(p.y, q.y) + 0.001 &&
          h.y < Math.max(p.y, q.y) - 0.001
        )
          crossings++;
        else contacts++;
      }
      paths.add(box, { a, b, edge: edge.id, horizontal });
      length += box.width + box.height;
    }
  }
  return {
    crossings,
    contacts,
    shortApproaches,
    bends,
    length,
    crowded,
    sharedPorts,
  };
}
