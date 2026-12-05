interface Point {
  x: number;
  y: number;
}
interface NodeBox {
  key: string;
  left: number;
  top: number;
  right: number;
  bottom: number;
}
interface StateEdge {
  id: string;
  style: string;
  points: Point[];
}
export interface StateGeometryAudit {
  complete: boolean;
  nodeOverlaps: number;
  /** Edge pairs that cross, touch internally, or overlap along a segment. */
  edgeCrossings: number;
  /** Edge / unrelated node bounding-box pairs with an interior passage. */
  edgeNodeCrossings: number;
  /** Ordered node labels/shapes and each edge's ends and arrow/line styles. */
  signature: string;
}
const empty = (): StateGeometryAudit => ({
  complete: false,
  nodeOverlaps: 0,
  edgeCrossings: 0,
  edgeNodeCrossings: 0,
  signature: "",
});
const distance = (p: Point, b: NodeBox) =>
  Math.hypot(
    Math.max(b.left - p.x, p.x - b.right, 0),
    Math.max(b.top - p.y, p.y - b.bottom, 0),
  );

function crossesBox(a: Point, b: Point, box: NodeBox) {
  let enter = 0,
    exit = 1;
  for (const [p, d, low, high] of [
    [a.x, b.x - a.x, box.left + 0.5, box.right - 0.5],
    [a.y, b.y - a.y, box.top + 0.5, box.bottom - 0.5],
  ]) {
    if (low >= high) return false;
    if (Math.abs(d) < 1e-6) {
      if (p < low || p > high) return false;
      continue;
    }
    const t = (low - p) / d,
      u = (high - p) / d;
    enter = Math.max(enter, Math.min(t, u));
    exit = Math.min(exit, Math.max(t, u));
    if (enter > exit) return false;
  }
  return true;
}
function intersects(a: Point, b: Point, c: Point, d: Point, shared: Point[]) {
  const u = { x: b.x - a.x, y: b.y - a.y },
    v = { x: d.x - c.x, y: d.y - c.y };
  const cross = (p: Point, q: Point) => p.x * q.y - p.y * q.x;
  const offset = { x: c.x - a.x, y: c.y - a.y },
    denominator = cross(u, v);
  if (Math.abs(denominator) < 1e-7) {
    if (Math.abs(cross(offset, u)) > 1e-7) return false;
    const axis = Math.abs(u.x) >= Math.abs(u.y) ? "x" : "y";
    return (
      Math.min(Math.max(a[axis], b[axis]), Math.max(c[axis], d[axis])) -
        Math.max(Math.min(a[axis], b[axis]), Math.min(c[axis], d[axis])) >
      0.5
    );
  }
  const t = cross(offset, v) / denominator,
    q = cross(offset, u) / denominator;
  if (t < -1e-7 || t > 1 + 1e-7 || q < -1e-7 || q > 1 + 1e-7) return false;
  const p = { x: a.x + t * u.x, y: a.y + t * u.y };
  // An endpoint shared by the complete paths is a connection. An interior
  // sample point remains a crossing; subdividing a path cannot hide it.
  return !shared.some((end) => Math.hypot(p.x - end.x, p.y - end.y) < 0.25);
}

/** Count geometry on bounded polylines and bind it to the rendered topology.
 * Ambiguous/unowned endpoints and over-budget input never approve a candidate. */
export function stateGeometryCounts(input: {
  nodes: NodeBox[];
  edges: StateEdge[];
}): StateGeometryAudit {
  const result = empty(),
    { nodes, edges } = input;
  if (
    !nodes.length ||
    nodes.length > 24 ||
    edges.length > 32 ||
    new Set(edges.map((e) => e.id)).size !== edges.length ||
    nodes.some(
      (n) =>
        ![n.left, n.top, n.right, n.bottom].every(Number.isFinite) ||
        n.left >= n.right ||
        n.top >= n.bottom,
    ) ||
    edges.some(
      (e) =>
        !e.id ||
        e.points.length < 2 ||
        e.points.length > 129 ||
        e.points.some((p) => !Number.isFinite(p.x) || !Number.isFinite(p.y)),
    )
  )
    return result;
  const owner = (p: Point) => {
    const ranked = nodes
      .map((n, i) => ({ i, gap: distance(p, n) }))
      .sort((a, b) => a.gap - b.gap);
    if (
      ranked[0].gap > 3 ||
      (ranked[1] && Math.abs(ranked[1].gap - ranked[0].gap) < 0.01)
    )
      return -1;
    return ranked[0].i;
  };
  const ends = edges.map((e) => [
    owner(e.points[0]),
    owner(e.points[e.points.length - 1]),
  ]);
  if (ends.some((pair) => pair.includes(-1))) return result;
  for (let i = 0; i < nodes.length; i++)
    for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i],
        b = nodes[j];
      if (
        Math.min(a.right, b.right) > Math.max(a.left, b.left) + 0.5 &&
        Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top) + 0.5
      )
        result.nodeOverlaps++;
    }
  for (let i = 0; i < edges.length; i++) {
    const points = edges[i].points;
    for (let j = 0; j < nodes.length; j++)
      if (
        !ends[i].includes(j) &&
        points.slice(1).some((p, k) => crossesBox(points[k], p, nodes[j]))
      )
        result.edgeNodeCrossings++;
    for (let j = i + 1; j < edges.length; j++) {
      const other = edges[j].points;
      const shared = [points[0], points[points.length - 1]].filter((a) =>
        [other[0], other[other.length - 1]].some(
          (b) => Math.hypot(a.x - b.x, a.y - b.y) < 0.25,
        ),
      );
      if (
        points
          .slice(1)
          .some((p, k) =>
            other
              .slice(1)
              .some((q, l) => intersects(points[k], p, other[l], q, shared)),
          )
      )
        result.edgeCrossings++;
    }
  }
  result.signature = JSON.stringify({
    nodes: nodes.map((n) => n.key),
    edges: edges
      .map((e, i) => [e.id, ...ends[i], e.style])
      .sort((a, b) => String(a[0]).localeCompare(String(b[0]))),
  });
  result.complete = true;
  return result;
}
export function safeStateAlternative(
  before: StateGeometryAudit | undefined,
  after: StateGeometryAudit | undefined,
) {
  return (
    !!before?.complete &&
    !!after?.complete &&
    before.signature === after.signature &&
    after.nodeOverlaps <= before.nodeOverlaps &&
    after.edgeCrossings <= before.edgeCrossings &&
    after.edgeNodeCrossings <= before.edgeNodeCrossings
  );
}

/** Sample actual SVG paths at <=4 SVG px. Long paths exceed the audit budget
 * rather than quietly lowering its resolution. No Mermaid internal graph API. */
export function auditStateGeometry(svg: SVGSVGElement): StateGeometryAudit {
  const root = svg.getScreenCTM();
  if (!root || root.a <= 0 || root.d <= 0 || root.b || root.c) return empty();
  const inverse = root.inverse();
  const groups = [...svg.querySelectorAll<SVGGElement>("g.node")];
  const paths = [
    ...svg.querySelectorAll<SVGPathElement>('path[data-edge="true"]'),
  ];
  if (groups.length > 24 || paths.length > 32) return empty();
  const nodes = groups.map((group) => {
    const rect = group.getBoundingClientRect(),
      a = new DOMPoint(rect.left, rect.top).matrixTransform(inverse),
      b = new DOMPoint(rect.right, rect.bottom).matrixTransform(inverse);
    const label = [...group.querySelectorAll("text")]
      .map((t) => (t.textContent ?? "").replace(/\s+/gu, ""))
      .join("|");
    const shapes = [
      ...group.querySelectorAll("rect,path,circle,ellipse,polygon"),
    ]
      .filter((n) => !n.closest("defs"))
      .map((n) => [n.localName, n.getAttribute("class")]);
    return {
      key: JSON.stringify([label, shapes]),
      left: a.x,
      top: a.y,
      right: b.x,
      bottom: b.y,
    };
  });
  const marker = (value: string | null) => {
    if (!value) return null;
    const id = /url\(["']?#([^"')]+)["']?\)/u.exec(value)?.[1];
    const mark = id ? svg.querySelector(`[id="${CSS.escape(id)}"]`) : null;
    if (!mark) return value;
    return [...mark.children].map((n) => [
      n.localName,
      ...["d", "points", "r", "cx", "cy", "fill", "stroke"].map((a) =>
        n.getAttribute(a),
      ),
    ]);
  };
  const edges: StateEdge[] = [];
  for (const path of paths) {
    const length = path.getTotalLength(),
      matrix = path.getScreenCTM();
    if (!Number.isFinite(length) || length <= 0 || length > 512 || !matrix)
      return empty();
    const transform = inverse.multiply(matrix);
    if (
      Math.abs(transform.a - 1) > 0.0001 ||
      Math.abs(transform.d - 1) > 0.0001 ||
      transform.b ||
      transform.c
    )
      return empty();
    const steps = Math.max(1, Math.ceil(length / 4));
    edges.push({
      id: path.getAttribute("data-id") ?? "",
      style: JSON.stringify([
        marker(path.getAttribute("marker-start")),
        marker(path.getAttribute("marker-end")),
        getComputedStyle(path).strokeDasharray,
        getComputedStyle(path).strokeWidth,
        getComputedStyle(path).stroke,
      ]),
      points: Array.from({ length: steps + 1 }, (_, i) =>
        path.getPointAtLength((length * i) / steps).matrixTransform(transform),
      ),
    });
  }
  return stateGeometryCounts({ nodes, edges });
}
