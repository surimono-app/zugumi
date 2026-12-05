import { SpatialIndex, segmentBox } from "./spatial";
import type { Box, PlacedEdge, Point, PrintLayout } from "./types";

const epsilon = 0.001;
export function center(box: Box): Point {
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}
export function expand(box: Box, amount: number): Box {
  return {
    x: box.x - amount,
    y: box.y - amount,
    width: box.width + 2 * amount,
    height: box.height + 2 * amount,
  };
}
export function overlap(a: Box, b: Box): boolean {
  return (
    a.x < b.x + b.width - epsilon &&
    a.x + a.width > b.x + epsilon &&
    a.y < b.y + b.height - epsilon &&
    a.y + a.height > b.y + epsilon
  );
}
export function samePoint(a: Point, b: Point): boolean {
  return Math.abs(a.x - b.x) < epsilon && Math.abs(a.y - b.y) < epsilon;
}
export function segmentHits(a: Point, b: Point, box: Box): boolean {
  if (Math.abs(a.x - b.x) < epsilon)
    return (
      a.x > box.x + epsilon &&
      a.x < box.x + box.width - epsilon &&
      Math.min(a.y, b.y) < box.y + box.height - epsilon &&
      Math.max(a.y, b.y) > box.y + epsilon
    );
  if (Math.abs(a.y - b.y) < epsilon)
    return (
      a.y > box.y + epsilon &&
      a.y < box.y + box.height - epsilon &&
      Math.min(a.x, b.x) < box.x + box.width - epsilon &&
      Math.max(a.x, b.x) > box.x + epsilon
    );
  throw new Error("直交線分を指定してください。");
}
export function segments(points: Point[]): [Point, Point][] {
  return points.slice(1).map((b, i) => [points[i], b]);
}
export function simplify(points: Point[]): Point[] {
  const output: Point[] = [];
  for (const p of points) {
    const a = output.at(-2),
      b = output.at(-1);
    if (b && samePoint(b, p)) continue;
    if (
      a &&
      b &&
      ((Math.abs(a.x - b.x) < epsilon &&
        Math.abs(b.x - p.x) < epsilon &&
        (b.y - a.y) * (p.y - b.y) >= 0) ||
        (Math.abs(a.y - b.y) < epsilon &&
          Math.abs(b.y - p.y) < epsilon &&
          (b.x - a.x) * (p.x - b.x) >= 0))
    )
      output.pop();
    output.push(p);
  }
  return output;
}
/** Positive collinear length shared by orthogonal segments, measured in CSS pixels. */
export function sharedSegment(a: Point, b: Point, c: Point, d: Point): number {
  if (
    Math.abs(a.x - b.x) < epsilon &&
    Math.abs(a.x - c.x) < epsilon &&
    Math.abs(a.x - d.x) < epsilon
  )
    return Math.max(
      0,
      Math.min(Math.max(a.y, b.y), Math.max(c.y, d.y)) -
        Math.max(Math.min(a.y, b.y), Math.min(c.y, d.y)),
    );
  if (
    Math.abs(a.y - b.y) < epsilon &&
    Math.abs(a.y - c.y) < epsilon &&
    Math.abs(a.y - d.y) < epsilon
  )
    return Math.max(
      0,
      Math.min(Math.max(a.x, b.x), Math.max(c.x, d.x)) -
        Math.max(Math.min(a.x, b.x), Math.min(c.x, d.x)),
    );
  return 0;
}
/** Orthogonal segments intersect if their closed projections overlap on
 * both axes. Include endpoint contacts: grid vertices can split a crossing. */
export function segmentsTouch(a: Point, b: Point, c: Point, d: Point): boolean {
  return (
    Math.max(a.x, b.x) >= Math.min(c.x, d.x) - epsilon &&
    Math.max(c.x, d.x) >= Math.min(a.x, b.x) - epsilon &&
    Math.max(a.y, b.y) >= Math.min(c.y, d.y) - epsilon &&
    Math.max(c.y, d.y) >= Math.min(a.y, b.y) - epsilon
  );
}

export function selfIntersects(points: Point[]): boolean {
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1],
      b = points[i];
    if (i > 1 && sharedSegment(points[i - 2], a, a, b) > epsilon) return true;
    for (let j = 1; j < i - 1; j++)
      if (segmentsTouch(a, b, points[j - 1], points[j])) return true;
  }
  return false;
}

export interface GeometryIssue {
  kind: string;
  subject: string;
  other: string;
}
interface Obstacle extends Box {
  id: string;
  kind: "node" | "heading" | "caption";
}
export function markerBox(
  tip: Point,
  inner: Point,
  size: number,
  inset = 0,
): Box {
  // Simplified orthogonal routes may keep a subpixel residue on their
  // transverse axis. SVG orients the marker along its actual final leg.
  const deltaX = inner.x - tip.x,
    deltaY = inner.y - tip.y;
  const alongX = Math.abs(deltaX) > Math.abs(deltaY);
  const dx = alongX ? Math.sign(deltaX) : 0;
  const dy = alongX ? 0 : Math.sign(deltaY);
  tip = { x: tip.x + dx * inset, y: tip.y + dy * inset };
  if (dx !== 0)
    return {
      x: tip.x + (dx < 0 ? -size : 0),
      y: tip.y - size / 2,
      width: size,
      height: size,
    };
  return {
    x: tip.x - size / 2,
    y: tip.y + (dy < 0 ? -size : 0),
    width: size,
    height: size,
  };
}
export function edgeInk(
  edge: PlacedEdge,
  p: Point[],
  rule: number,
  marker: number,
): Box[] {
  const radius = rule * (edge.stroke === "thick" ? 1 : 0.5);
  const boxes = segments(p).map((line) => expand(segmentBox(...line), radius));
  if (edge.arrowStart !== "none")
    boxes.push(markerBox(p[0], p[1], marker, edge.startMarkerInset));
  if (edge.arrowEnd !== "none")
    boxes.push(
      markerBox(p[p.length - 1], p[p.length - 2], marker, edge.endMarkerInset),
    );
  return boxes;
}
export function geometryIssues(layout: PrintLayout): GeometryIssue[] {
  const issues: GeometryIssue[] = [];
  const seen = new Set<string>();
  function report(kind: string, subject: string, other: string) {
    const key = JSON.stringify([kind, subject, other]);
    if (!seen.has(key)) {
      seen.add(key);
      issues.push({ kind, subject, other });
    }
  }
  const obstacles = new SpatialIndex<Obstacle>();
  const groups = new Map(layout.groups.map((g) => [g.id, g]));
  for (const g of layout.groups)
    obstacles.add(g.headingBox, { ...g.headingBox, id: g.id, kind: "heading" });
  for (const n of layout.nodes) {
    for (const other of obstacles.near(n))
      if (overlap(n, other)) report("node-overlap", n.id, other.id);
    obstacles.add(n, { ...n, kind: "node" });
    const parent = n.parent ? groups.get(n.parent) : undefined;
    if (
      parent &&
      (n.x < parent.x - epsilon ||
        n.y < parent.y - epsilon ||
        n.x + n.width > parent.x + parent.width + epsilon ||
        n.y + n.height > parent.y + parent.height + epsilon)
    )
      report("outside-group", n.id, parent.id);
  }
  for (const e of layout.edges)
    if (e.labelBox) {
      for (const o of obstacles.near(e.labelBox))
        if (overlap(e.labelBox, o)) report("label-overlap", e.id, o.id);
      obstacles.add(e.labelBox, { ...e.labelBox, id: e.id, kind: "caption" });
    }
  const arrows = new SpatialIndex<{ box: Box; id: string }>();
  const paths = new SpatialIndex<{ a: Point; b: Point; id: string }>();
  for (const edge of layout.edges) {
    for (const [a, b] of segments(edge.points)) {
      const extents = segmentBox(a, b);
      for (const o of obstacles.near(extents)) {
        if (o.kind === "node" && (o.id === edge.start || o.id === edge.end))
          continue;
        if (o.kind === "caption" && o.id === edge.id) continue;
        if (segmentHits(a, b, o)) report("route-obstruction", edge.id, o.id);
      }
      for (const line of paths.near(extents))
        if (line.id !== edge.id && sharedSegment(a, b, line.a, line.b) > 0.8)
          report("shared-route", edge.id, line.id);
      paths.add(extents, { a, b, id: edge.id });
    }
    for (const start of [true, false]) {
      if ((start ? edge.arrowStart : edge.arrowEnd) === "none") continue;
      const tip = start ? edge.points[0] : edge.points.at(-1),
        inside = start ? edge.points[1] : edge.points.at(-2);
      if (!tip || !inside) continue;
      const box = markerBox(
        tip,
        inside,
        layout.markerSize,
        start ? edge.startMarkerInset : edge.endMarkerInset,
      );
      for (const arrow of arrows.near(box))
        if (overlap(box, arrow.box)) report("arrow-overlap", edge.id, arrow.id);
      for (const o of obstacles.near(box))
        if (o.kind === "caption" && overlap(box, o))
          report("arrow-caption", edge.id, o.id);
      arrows.add(box, { box, id: edge.id });
    }
  }
  return issues;
}
