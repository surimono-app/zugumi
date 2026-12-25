import { routingQuality } from "./bypass-lanes";
import {
  center,
  expand,
  geometryIssues,
  markerBox,
  overlap,
  segments,
  selfIntersects,
  simplify,
} from "./geometry";
import { gutterLanes } from "./gutter-lanes";
import { alignMergeRails } from "./merge-rails";
import { distance, type Lane, possibleRoute } from "./orthogonal";
import { diagramPorts, type Term, terminalPoints } from "./ports";
import { positionReturns, type ReturnTrack } from "./returns";
import { nodeRoutingInk, routeClearance, terminalApproach } from "./rhythm";
import { SpatialIndex, segmentBox } from "./spatial";
import { straightenCaptions } from "./straight-captions";
import {
  type Box,
  type Direction,
  horizontal,
  type MeasuredEdge,
  PaperLayoutError,
  type PaperLayoutOptions,
  type PlacedEdge,
  type PlacedGroup,
  type PlacedNode,
  type Point,
  printMarkerSize,
} from "./types";

function captionPorts(
  box: Box,
  direction: Direction,
  clearance: number,
): [Point, Point] {
  const mid = center(box),
    flat = horizontal(direction),
    sign = direction === "BT" || direction === "RL" ? -1 : 1;
  const offset = sign * ((flat ? box.width : box.height) / 2 + clearance);
  return [
    { x: mid.x - (flat ? offset : 0), y: mid.y - (flat ? 0 : offset) },
    { x: mid.x + (flat ? offset : 0), y: mid.y + (flat ? 0 : offset) },
  ];
}
function inside(point: Point, box: Box) {
  return (
    point.x > box.x + 0.001 &&
    point.x < box.x + box.width - 0.001 &&
    point.y > box.y + 0.001 &&
    point.y < box.y + box.height - 0.001
  );
}
function labelPosition(
  edge: MeasuredEdge,
  from: Term,
  to: Term,
  direction: Direction,
  width: number,
  height: number,
  barriers: SpatialIndex<Box>,
  constraints: SpatialIndex<Box>,
  groups: PlacedGroup[],
  padding: number,
  clearance: number,
  bias: number,
  aligned: boolean,
): Box {
  const label = edge.label;
  if (!label) throw new Error("ラベル寸法がありません。");
  const w = label.width + 2 * padding,
    h = label.height + 2 * padding;
  const flat = horizontal(direction);
  const cross = flat ? "y" : "x",
    along = flat ? "x" : "y";
  const a = from.outside,
    b = to.outside;
  const idealCross = a[cross] * (1 - bias) + b[cross] * bias;
  const idealAlong = (a[along] + b[along]) / 2;
  const crossSteps = [
    0,
    ...[1, 2, 3, 4, 5, 6, 8, 10, 15, 20, 28, 36].flatMap((i) => [
      i * 4,
      -i * 4,
    ]),
  ];
  // An inline caption on either endpoint axis can share its straight shaft.
  // A weighted average alone inserts tiny jogs on both sides of the text.
  const columns = new Set<number>(aligned ? [a[cross], b[cross]] : []);
  for (const shift of crossSteps) columns.add(idealCross + shift);
  let best: Box | undefined,
    score = Number.POSITIVE_INFINITY;
  for (const c of columns) {
    const offset = Math.abs(c - idealCross);
    const turns =
      Number(Math.abs(c - a[cross]) >= 0.001) +
      Number(Math.abs(c - b[cross]) >= 0.001);
    const excursion = Math.max(
      0,
      Math.min(a[cross], b[cross]) - c,
      c - Math.max(a[cross], b[cross]),
    );
    const crossPenalty = aligned
      ? turns * label.lineHeight +
        2 * excursion +
        Math.min(label.lineHeight * 2, offset) * 0.4
      : offset;
    if (crossPenalty >= score) continue;
    for (const fraction of [0.5, 0.36, 0.64, 0.23, 0.77, 0.1, 0.9, 0, 1]) {
      const v = a[along] + (b[along] - a[along]) * fraction;
      const cost = crossPenalty + Math.abs(v - idealAlong) * 0.7;
      if (cost >= score) continue;
      const box = {
        x: (flat ? v : c) - w / 2,
        y: (flat ? c : v) - h / 2,
        width: w,
        height: h,
      };
      if (
        box.x < 1 ||
        box.y < 1 ||
        box.x + w > width - 1 ||
        box.y + h > height - 1
      )
        continue;
      const zone = expand(box, clearance + 0.05);
      if (barriers.near(zone).some((other) => overlap(zone, other))) continue;
      const gates = captionPorts(box, direction, clearance);
      if (
        gates.some(
          (p) =>
            p.x < 0 ||
            p.x > width ||
            p.y < 0 ||
            p.y > height ||
            constraints
              .near({ ...p, width: 0, height: 0 })
              .some((b) => inside(p, b)),
        )
      )
        continue;
      // Avoid printing an edge caption astride a group border.
      let border = false;
      for (const group of groups) {
        if (!overlap(box, group)) continue;
        if (
          box.x < group.x + 1 ||
          box.x + w > group.x + group.width - 1 ||
          box.y < group.y + 1 ||
          box.y + h > group.y + group.height - 1
        ) {
          border = true;
          break;
        }
      }
      if (border) continue;
      score = cost;
      best = box;
    }
    if (score === 0) break;
  }
  if (!best)
    throw new PaperLayoutError(
      "label-obstructed",
      edge.id,
      "この辺のラベルを罫やノードに重ねずに配置する余白がありません。",
    );
  return best;
}
interface RoutingSpace {
  width: number;
  height: number;
  nodes: PlacedNode[];
  groups: PlacedGroup[];
  directions: Map<string, Direction>;
  tracks: Map<string, ReturnTrack>;
  balanced?: boolean;
  protectMarkers?: boolean;
  dividedRows?: boolean;
  sharedPorts?: ReadonlyMap<string, ReadonlySet<string>>;
}

/** Prefer the reading-end face of a terminal revision step. A side exit from
 * that step can skirt a later peer and appear to originate at the wrong box.
 * Keep shared faces, self-loops, and forward bypasses on their existing ports. */
function forwardReturnDepartures(edges: MeasuredEdge[], packed: RoutingSpace) {
  const nodes = new Map(packed.nodes.map((node) => [node.id, node]));
  const outdegree = new Map<string, number>();
  for (const edge of edges)
    outdegree.set(edge.start, (outdegree.get(edge.start) ?? 0) + 1);
  const occupied = diagramPorts(
    edges,
    packed.directions,
    packed.tracks,
    (id) => !!packed.tracks.get(id)?.near,
  );
  const preferred = new Set<string>();
  for (const edge of edges) {
    if (
      !packed.tracks.has(edge.id) ||
      edge.start === edge.end ||
      outdegree.get(edge.start) !== 1
    )
      continue;
    const direction = packed.directions.get(edge.id) ?? "TB";
    const source = nodes.get(edge.start),
      target = nodes.get(edge.end);
    if (!source || !target) continue;
    const flat = horizontal(direction),
      axis = flat ? "x" : "y";
    const positive = direction === "TB" || direction === "LR";
    const side = flat
      ? positive
        ? "right"
        : "left"
      : positive
        ? "bottom"
        : "top";
    if (occupied.get(source.id)?.get(side)?.length) continue;
    if (
      (center(source)[axis] - center(target)[axis]) * (positive ? 1 : -1) <=
      0.001
    )
      continue;
    preferred.add(edge.id);
  }
  return preferred;
}

export function route(
  edges: MeasuredEdge[],
  packed: RoutingSpace,
  options: PaperLayoutOptions,
): PlacedEdge[] {
  // The automatic paper composition may choose new terminal positions. Keep
  // fixed typography and coordinate replays on their original routing.
  if (options.fitPolicy?.mode !== "auto" || packed.balanced === false)
    return routeWithPorts(edges, packed, options);
  const forward = forwardReturnDepartures(edges, packed);
  // Alignment never moves ports on a return track. If every edge has such
  // a track and no departure can change, the alternate routing has exactly
  // the same terminals. Avoid repeating its obstacle searches and audits;
  // the normal finish path still performs the complete geometry check.
  if (
    !forward.size &&
    (options.balanceBranches ||
      edges.every((edge) => packed.tracks.has(edge.id)))
  )
    return routeWithPorts(edges, packed, options);
  let candidate: PlacedEdge[] | undefined;
  let quality: ReturnType<typeof routingQuality> | undefined;
  try {
    const trial = routeWithPorts(edges, packed, options, forward, true);
    if (
      !geometryIssues({
        ...packed,
        direction: packed.directions.values().next().value ?? "TB",
        markerSize: printMarkerSize(options.strokeWidth),
        edges: trial,
      }).length
    ) {
      candidate = trial;
      quality = routingQuality(trial);
      // A valid collection of straight connectors is already at the minimum
      // for every route metric. Other candidates get one baseline comparison.
      if (
        !quality.crossings &&
        !quality.contacts &&
        !quality.shortApproaches &&
        !quality.bends
      )
        return trial;
    }
  } catch (error) {
    if (!(error instanceof PaperLayoutError)) throw error;
  }
  let ordinary: PlacedEdge[];
  try {
    ordinary = routeWithPorts(edges, packed, options);
  } catch (error) {
    if (candidate && error instanceof PaperLayoutError) return candidate;
    throw error;
  }
  const before = routingQuality(ordinary);
  function acceptable(
    trial: PlacedEdge[],
    after: ReturnType<typeof routingQuality>,
    departures?: ReadonlySet<string>,
  ) {
    const previous = new Map(ordinary.map((edge) => [edge.id, edge]));
    // A return may need one extra corner to leave the reading-end face. Do
    // not trade away the simplicity of any ordinary connector to obtain it.
    const bendsPreserved = trial.every((edge) => {
      const old = previous.get(edge.id);
      return (
        old &&
        edge.points.length <=
          old.points.length + (departures?.has(edge.id) ? 1 : 0)
      );
    });
    return (
      after.crossings <= before.crossings &&
      after.contacts <= before.contacts &&
      after.shortApproaches <= before.shortApproaches &&
      bendsPreserved
    );
  }
  if (candidate && quality && acceptable(candidate, quality, forward))
    return candidate;
  // Large manuscripts already receive two complete routing attempts above.
  if (edges.length > 96) return ordinary;
  // Labelled parallel branches depend on the established candidate search for
  // readable captions. A local routing gain can otherwise select a smaller
  // type candidate even when the previous enlarged layout fits the page.
  // Keep both original routing attempts, and skip only this new fallback.
  const pairs = new Map<string, { count: number; labelled: boolean }>();
  for (const edge of edges) {
    const key = JSON.stringify([edge.start, edge.end]);
    const pair = pairs.get(key) ?? { count: 0, labelled: false };
    pair.count += 1;
    pair.labelled ||= !!edge.label;
    if (pair.count > 1 && pair.labelled) return ordinary;
    pairs.set(key, pair);
  }
  const near = Math.max(1, options.strokeWidth * 2);
  const tinyJogs = new Set<string>();
  const nodes = new Map(packed.nodes.map((node) => [node.id, node]));
  for (const edge of ordinary) {
    if (
      packed.tracks.has(edge.id) ||
      edge.points.length < 4 ||
      before.crowded.has(edge.id) ||
      [edge.start, edge.end].some(
        (id) =>
          (nodes.get(id)?.paint.strokeWidth ?? 0) > options.strokeWidth + 0.001,
      )
    )
      continue;
    const cross = horizontal(packed.directions.get(edge.id) ?? "TB")
      ? "y"
      : "x";
    const distance = Math.abs(
      edge.points[0][cross] - edge.points[edge.points.length - 1][cross],
    );
    if (distance > 0.001 && distance <= near) tinyJogs.add(edge.id);
  }
  // A broad alignment can alter unrelated routing choices. If it was
  // rejected, retry only near-coincident ports on untouched connectors.
  // Existing contacts stay put: straightening one can turn a corner contact
  // into a crossing, even when the required movement is less than one pixel.
  if (tinyJogs.size) {
    try {
      const trial = routeWithPorts(edges, packed, options, undefined, tinyJogs);
      const after = routingQuality(trial);
      if (
        after.bends < before.bends &&
        after.length <= before.length + 0.001 &&
        acceptable(trial, after) &&
        !geometryIssues({
          ...packed,
          direction: packed.directions.values().next().value ?? "TB",
          markerSize: printMarkerSize(options.strokeWidth),
          edges: trial,
        }).length
      )
        return trial;
    } catch (error) {
      if (!(error instanceof PaperLayoutError)) throw error;
    }
  }
  return ordinary;
}

function routeWithPorts(
  edges: MeasuredEdge[],
  packed: RoutingSpace,
  options: PaperLayoutOptions,
  forwardReturns?: ReadonlySet<string>,
  alignBranches:
    | boolean
    | ReadonlySet<string>
    | undefined = options.balanceBranches,
): PlacedEdge[] {
  const { width, height, directions } = packed;
  const balanced = packed.balanced ?? true;
  const nodes = new Map(packed.nodes.map((n) => [n.id, n]));
  const clearance = routeClearance(options.strokeWidth);
  const approach =
    terminalApproach(options.strokeWidth) +
    (packed.protectMarkers ? clearance : 0);
  const { starts, ends } = terminalPoints(
    diagramPorts(
      edges,
      directions,
      packed.tracks,
      (id) => !!packed.tracks.get(id)?.near,
      forwardReturns,
    ),
    nodes,
    approach,
    packed.tracks,
    options.strokeWidth,
    balanced,
    packed.sharedPorts,
    alignBranches,
  );
  const initial: Box[] = [
    ...packed.nodes.map((n) => {
      const ink = nodeRoutingInk(n, options.strokeWidth);
      return ink
        ? {
            x: n.x - ink.x,
            y: n.y - ink.y,
            width: n.width + 2 * ink.x,
            height: n.height + 2 * ink.y,
          }
        : n;
    }),
    ...packed.groups.map((g) => g.headingBox),
  ];
  const barriers = new SpatialIndex<Box>();
  const constraints = new SpatialIndex<Box>();
  function reserve(b: Box) {
    barriers.add(b, b);
    const padded = expand(b, clearance);
    constraints.add(padded, padded);
  }
  for (const box of initial) reserve(box);
  if (packed.protectMarkers) {
    // A crossing beside a thick circle can pass through the X printed on a
    // different edge. Reserve the real marker box. The extended straight
    // stub lets its owner start the routed path just outside this obstacle.
    const size = printMarkerSize(options.strokeWidth);
    for (const edge of edges) {
      for (const [marker, term] of [
        [edge.arrowStart, starts.get(edge.id)],
        [edge.arrowEnd, ends.get(edge.id)],
      ] as const) {
        if (marker !== "none" && term)
          reserve(markerBox(term.anchor, term.outside, size, term.markerInset));
      }
    }
  }
  // A label cannot occupy a different edge's approach to a node. These
  // corridors constrain captions only: the owning edge must still traverse them.
  for (const terminal of [...starts.values(), ...ends.values()]) {
    const stub = expand(segmentBox(terminal.anchor, terminal.outside), 0.15);
    barriers.add(stub, stub);
  }
  const labels = new Map<string, Box>();
  const outgoing = new Map<string, number>();
  for (const edge of edges)
    outgoing.set(edge.start, (outgoing.get(edge.start) ?? 0) + 1);
  function spec(edge: MeasuredEdge) {
    const from = starts.get(edge.id),
      to = ends.get(edge.id);
    if (!from || !to)
      throw new PaperLayoutError(
        "unknown-endpoint",
        edge.id,
        "辺の接続位置を決定できません。",
      );
    return { from, to, direction: directions.get(edge.id) ?? "TB" };
  }
  const returns = positionReturns(
    edges,
    packed.tracks,
    starts,
    ends,
    packed,
    barriers,
    options.edgePadding ?? 2,
  );
  for (const [id, pos] of returns) {
    const guard = expand(segmentBox(...pos.gates), 0.2);
    barriers.add(guard, guard);
    if (pos.box) {
      labels.set(id, pos.box);
      reserve(pos.box);
    }
  }
  for (const edge of edges
    .filter((e) => e.label && !packed.tracks.has(e.id))
    .sort((a, b) => (b.label?.width ?? 0) - (a.label?.width ?? 0))) {
    const { from, to, direction } = spec(edge);
    const box = labelPosition(
      edge,
      from,
      to,
      direction,
      width,
      height,
      barriers,
      constraints,
      packed.groups,
      options.edgePadding ?? 2,
      clearance,
      (outgoing.get(edge.start) ?? 1) > 1 ? 0.82 : 0.18,
      balanced,
    );
    labels.set(edge.id, box);
    reserve(box);
    for (const gate of captionPorts(box, direction, clearance)) {
      const guard = expand({ ...gate, width: 0, height: 0 }, 0.15);
      barriers.add(guard, guard);
    }
  }
  const previous = new SpatialIndex<Lane>();
  // Crossing a frame is expected. Running along its border makes two
  // separate rules look like a single thick rule when reduced on paper.
  for (const g of packed.groups) {
    const l = g.x,
      r = g.x + g.width,
      t = g.y,
      b = g.y + g.height;
    for (const line of segments([
      { x: l, y: t },
      { x: r, y: t },
      { x: r, y: b },
      { x: l, y: b },
      { x: l, y: t },
    ]))
      previous.add(segmentBox(...line), { line, frame: true });
  }
  for (const terminals of [starts, ends])
    for (const [owner, t] of terminals) {
      const line: [Point, Point] = [t.anchor, t.outside];
      previous.add(segmentBox(...line), { line, frame: false, owner });
    }
  for (const [owner, { gates: line }] of returns) {
    previous.add(segmentBox(...line), { line, frame: false, owner });
  }
  const placed = new Map<string, PlacedEdge>();
  const planned = packed.dividedRows
    ? gutterLanes(
        edges,
        directions,
        nodes,
        { starts, ends },
        packed.tracks,
        constraints,
      )
    : new Map<string, Point[]>();
  for (const points of planned.values())
    for (const line of segments(points))
      previous.add(segmentBox(...line), { line, frame: false });

  // Lay straight and short edges first so a longer detour cannot steal their lane.
  const ordered = [...edges].sort((a, b) => {
    const x = spec(a),
      y = spec(b);
    return (
      distance(x.from.anchor, x.to.anchor) -
      distance(y.from.anchor, y.to.anchor)
    );
  });
  for (const edge of ordered) {
    const area = {
      barriers: constraints,
      prior: previous,
      width,
      height,
      // The saved path uses three decimal places. Reserve the painted side
      // of a heavy edge when the original 1px outer rail would cut its ink.
      inkInset:
        Math.ceil(
          options.strokeWidth * (edge.stroke === "thick" ? 1 : 0.5) * 1000,
        ) / 1000,
      owner: edge.id,
    };
    const { from, to, direction } = spec(edge);
    const box = labels.get(edge.id);
    const gates =
      returns.get(edge.id)?.gates ??
      (box ? captionPorts(box, direction, clearance) : undefined);
    const leg = Math.max(2.25 * approach, options.edge.size * 1.25);
    function draw(protect: boolean): Point[] {
      const points = [from.anchor, from.outside];
      // A protected leg may meet earlier legs at its joints only. This also
      // prevents the outer detour from turning back across its own arrowhead.
      const exclusive: [Point, Point][] | undefined = protect
        ? [
            [from.anchor, from.outside],
            [to.outside, to.anchor],
          ]
        : undefined;
      const find = (a: Point, b: Point, before: Point, after: Point) =>
        possibleRoute(a, b, {
          ...area,
          continuation:
            balanced && !packed.tracks.has(edge.id)
              ? { before, after, leg }
              : undefined,
          exclusive: exclusive
            ? { lines: exclusive, start: a, end: b }
            : undefined,
        });
      if (gates) {
        const [entry, exit] = gates;
        exclusive?.push(gates);
        const first = find(from.outside, entry, from.anchor, exit);
        exclusive?.push(...segments(first));
        points.push(
          ...first,
          exit,
          ...find(exit, to.outside, entry, to.anchor),
        );
      } else {
        points.push(...find(from.outside, to.outside, from.anchor, to.anchor));
      }
      return simplify([...points, to.outside, to.anchor]);
    }
    let clean = planned.get(edge.id) ?? [];
    try {
      // Returns get a protected path from the outset. Ordinary edges need
      // the extra visibility-grid coordinates only when a candidate revisits itself.
      if (!clean.length) clean = draw(returns.size > 0);
      let crossesItself = selfIntersects(clean);
      if (crossesItself && !returns.size) {
        clean = draw(true);
        crossesItself = selfIntersects(clean);
      }
      if (crossesItself)
        throw new PaperLayoutError(
          "route-obstructed",
          edge.id,
          "この辺が自分の経路を横切らずに接続するための余白を確保できません。",
        );
    } catch (error) {
      if (error instanceof PaperLayoutError)
        throw new PaperLayoutError(error.code, edge.id, error.message);
      throw error;
    }

    for (const line of planned.has(edge.id) ? [] : segments(clean))
      previous.add(segmentBox(...line), { line, frame: false });
    placed.set(edge.id, {
      ...edge,
      points: clean,
      ...(from.markerInset ? { startMarkerInset: from.markerInset } : {}),
      ...(to.markerInset ? { endMarkerInset: to.markerInset } : {}),
      ...(box ? { labelBox: box } : {}),
    });
  }
  const result = edges.map((e) => {
    const item = placed.get(e.id);
    if (!item) throw new Error("辺の割付結果がありません。");
    return item;
  });
  if (balanced)
    alignMergeRails(
      result,
      packed.nodes,
      packed.groups,
      directions,
      new Set(packed.tracks.keys()),
      options,
    );
  if (balanced)
    straightenCaptions(
      result,
      packed.nodes,
      packed.groups,
      packed.tracks,
      options,
      packed,
    );
  return result;
}
