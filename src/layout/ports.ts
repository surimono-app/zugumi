import { center } from "./geometry";
import type { ReturnTrack } from "./returns";
import { nodeRoutingInk, nodeStrokeExtents } from "./rhythm";
import {
  cylinderCapRadius,
  cylinderPortDepth,
  hexagonSide,
  hexagonSlant,
} from "./symbols";
import {
  type Direction,
  horizontal,
  type Marker,
  type MeasuredEdge,
  type PlacedNode,
  type Point,
  printMarkerSize,
} from "./types";

type Side = "top" | "right" | "bottom" | "left";
interface Port {
  edge: string;
  peer: string;
  start: boolean;
  marker: Marker;
}
type PortTable = Map<string, Map<Side, Port[]>>;
export interface Term {
  anchor: Point;
  outside: Point;
  markerInset?: number;
}
const usableFraction = 0.62;
function sideOf(direction: Direction, start: boolean): Side {
  const positive = (direction === "TB" || direction === "LR") === start;
  return horizontal(direction)
    ? positive
      ? "right"
      : "left"
    : positive
      ? "bottom"
      : "top";
}
export function diagramPorts(
  edges: MeasuredEdge[],
  directions: Map<string, Direction>,
  returns: Pick<ReadonlySet<string>, "has">,
  near?: (id: string) => boolean,
  forwardReturns?: ReadonlySet<string>,
): PortTable {
  const result: PortTable = new Map();
  for (const e of edges)
    for (const start of [true, false]) {
      const id = start ? e.start : e.end,
        direction = directions.get(e.id) ?? "TB";
      let side = sideOf(direction, start);
      if (returns.has(e.id) && !(start && forwardReturns?.has(e.id))) {
        const onNearSide = near?.(e.id);
        side = horizontal(direction)
          ? onNearSide
            ? "top"
            : "bottom"
          : onNearSide
            ? "left"
            : "right";
      }
      let bySide = result.get(id);
      if (!bySide) {
        bySide = new Map();
        result.set(id, bySide);
      }
      let list = bySide.get(side);
      if (!list) {
        list = [];
        bySide.set(side, list);
      }
      list.push({
        edge: e.id,
        peer: start ? e.end : e.start,
        start,
        marker: start ? e.arrowStart : e.arrowEnd,
      });
    }
  return result;
}
export function portSpans(ports: PortTable, rule: number) {
  const sizes = new Map<string, { x: number; y: number }>();
  for (const [id, bySide] of ports) {
    const size = { x: 0, y: 0 };
    for (const [side, list] of bySide) {
      const axis = side === "top" || side === "bottom" ? "x" : "y";
      size[axis] = Math.max(
        size[axis],
        ((printMarkerSize(rule) + 1.5) * (list.length - 1)) / usableFraction,
      );
    }
    sizes.set(id, size);
  }
  return sizes;
}
function term(
  node: PlacedNode,
  face: Side,
  fraction: number,
  markerGap: number,
  rule: number,
  marker: Marker,
): Term {
  const flat = face === "left" || face === "right";
  const sign = face === "right" || face === "bottom" ? 1 : -1;
  const along = flat ? node.width : node.height;
  const cross = flat ? node.height : node.width;
  const ink = nodeRoutingInk(node, rule);
  const radius = ink ? node.paint.strokeWidth / 2 : 0;
  const outer = along / 2 + (ink ? (flat ? ink.x : ink.y) : 0);
  const offset = Math.abs(fraction - 0.5) * cross;
  let depth = along / 2 + radius;
  const hexagon =
    node.shape === "hexagon"
      ? hexagonSide(node.width, node.height, flat, offset)
      : undefined;
  if (hexagon) {
    depth = Math.min(
      outer,
      hexagon.depth + radius * Math.hypot(1, hexagon.slope),
    );
  } else if (node.shape === "diamond") {
    // An offset sloping edge moves farther along the routing axis than its
    // normal stroke radius. The end cap bounds a bevelled acute vertex.
    depth = Math.min(
      outer,
      (along / 2) * (1 - Math.abs(fraction * 2 - 1)) +
        (radius * Math.hypot(along, cross)) / cross,
    );
  } else if (node.shape === "cylinder") {
    depth = cylinderPortDepth(
      node.width,
      node.height,
      cylinderCapRadius(node.label.font.size, node.paint.strokeWidth),
      flat,
      offset,
      radius,
    );
  } else if (node.shape !== "rect" && node.shape !== "subroutine") {
    const corner =
      node.shape === "rounded"
        ? Math.min(5, node.height / 5, node.width / 2)
        : Math.min(node.width, node.height) / 2;
    const intoCorner = Math.max(0, offset - (cross / 2 - corner));
    if (intoCorner > 0)
      depth =
        along / 2 -
        corner +
        Math.sqrt(Math.max(0, (corner + radius) ** 2 - intoCorner ** 2));
  }
  const c = center(node);
  const pointAt = (distance: number) =>
    flat
      ? { x: c.x + sign * distance, y: node.y + fraction * cross }
      : { x: node.x + fraction * cross, y: c.y + sign * distance };
  const terminal: Term = {
    anchor: pointAt(depth),
    outside: pointAt(outer + markerGap),
  };
  if (
    (node.shape === "diamond" || hexagon?.slope) &&
    marker !== "none" &&
    offset > 0.001
  ) {
    // Off-centre ports meet a sloping side. Project the marker's painted
    // outline onto the side normal; its reference point alone is not enough.
    // A short extension of the shaft still reaches the actual connection.
    const slope = hexagon?.slope ?? along / cross,
      size = printMarkerSize(rule);
    const support =
      marker === "arrow_point"
        ? Math.max(0, slope / 2 - 1)
        : marker === "arrow_circle"
          ? (Math.hypot(1, slope) - 1) / 2
          : 0.375 * slope - 0.125 + (0.75 / 8) * Math.hypot(1, slope);
    const stroke = nodeStrokeExtents(node);
    const maxDepth = along / 2 + (flat ? stroke.x : stroke.y);
    const surface =
      (hexagon?.depth ?? (along / 2) * (1 - Math.abs(fraction * 2 - 1))) +
      (node.paint.strokeWidth / 2) * Math.hypot(1, slope);
    const inset = Math.max(
      0,
      Math.min(maxDepth - depth, surface - depth + size * support),
    );
    if (inset > 0.001) terminal.markerInset = inset;
  }
  return terminal;
}

export function terminalPoints(
  ports: PortTable,
  nodes: Map<string, PlacedNode>,
  markerGap: number,
  tracks: ReadonlyMap<string, ReturnTrack>,
  rule: number,
  balanced = true,
  sharedPorts?: ReadonlyMap<string, ReadonlySet<string>>,
  alignBranches: boolean | ReadonlySet<string> = false,
) {
  const starts = new Map<string, Term>(),
    ends = new Map<string, Term>();
  for (const [id, bySide] of ports) {
    const node = nodes.get(id);
    if (!node) continue;
    for (const [side, list] of bySide) {
      const axis = side === "top" || side === "bottom" ? "x" : "y";
      const coordinate = (p: Port) => {
        const n = nodes.get(p.peer);
        return n ? center(n)[axis] : 0;
      };
      list.sort((a, b) => {
        const distance = coordinate(a) - coordinate(b);
        if (distance) return distance;
        const aLoop = a.peer === id,
          bLoop = b.peer === id;
        if (aLoop !== bLoop) return aLoop ? -1 : 1;
        if (!aLoop) return 0;
        // Concentric self-loops enclose each other. The outermost return
        // leaves first and arrives last, so its feeders avoid inner captions.
        if (a.start !== b.start) return a.start ? -1 : 1;
        const rails =
          (tracks.get(a.edge)?.rail ?? 0) - (tracks.get(b.edge)?.rail ?? 0);
        return a.start ? -rails : rails;
      });
      // In a mixed-direction frame, a returning leg can approach the
      // opposite side of the other leg from its peer's centre. Try swapping
      // only the two occupied ports implicated by the actual printed crossing.
      const touching = sharedPorts?.get(id);
      if (
        list.length === 2 &&
        list[0].start !== list[1].start &&
        touching &&
        list.every((p) => p.peer !== id && touching.has(p.edge))
      )
        list.reverse();
      // Two branches can land on the sloping sides of a diamond directly
      // above their targets; reserve enough room for both marker heads.
      let spread = usableFraction;
      let midpoint = 0.5;
      if (
        balanced &&
        list.length === 2 &&
        list[0].start === list[1].start &&
        list[0].peer !== list[1].peer &&
        list.every((p) => !tracks.has(p.edge))
      ) {
        const extent = axis === "x" ? node.width : node.height;
        const left = coordinate(list[0]),
          right = coordinate(list[1]);
        const middle = center(node)[axis];
        if (left < middle && middle < right) {
          spread = Math.min(
            usableFraction,
            Math.max((markerGap + 1.5) / extent, (right - left) / extent),
          );
          // Unequal child widths can put their median a few pixels off the
          // diamond's centre. Keep both shafts straight whenever the two
          // individual axes are safe ports on its sloping faces.
          const opposite = {
            top: "bottom",
            bottom: "top",
            left: "right",
            right: "left",
          } as const;
          const room = (usableFraction * extent) / 2;
          if (
            node.shape === "diamond" &&
            list[0].start &&
            list.every(
              (port) => ports.get(port.peer)?.get(opposite[side])?.length === 1,
            ) &&
            left >= middle - room &&
            right <= middle + room &&
            right - left >= markerGap + 1.5
          )
            midpoint = ((left + right) / 2 - node[axis]) / extent;
        }
      }
      for (const [i, p] of list.entries()) {
        const fraction =
          list.length === 1
            ? 0.5
            : midpoint - spread / 2 + (spread * i) / (list.length - 1);
        (p.start ? starts : ends).set(
          p.edge,
          term(node, side, fraction, markerGap, rule, p.marker),
        );
      }
    }
  }
  if (alignBranches)
    alignPorts(
      ports,
      nodes,
      starts,
      ends,
      markerGap,
      rule,
      tracks,
      typeof alignBranches === "boolean" ? undefined : alignBranches,
    );
  return { starts, ends };
}

/** A shaft may meet a shape anywhere on its usable side. Partition each
 * face between its existing ports, leaving space for the markers even when
 * both neighbors move. Align an edge only when both safe intervals overlap. */
function alignPorts(
  ports: PortTable,
  nodes: Map<string, PlacedNode>,
  starts: Map<string, Term>,
  ends: Map<string, Term>,
  gap: number,
  rule: number,
  tracks: ReadonlyMap<string, ReturnTrack>,
  eligible?: ReadonlySet<string>,
) {
  interface Slot {
    side: Side;
    lo: number;
    hi: number;
    current: number;
    move(coordinate: number): void;
  }
  const origins = new Map<string, Slot>(),
    destinations = new Map<string, Slot>();
  for (const [id, faces] of ports) {
    const node = nodes.get(id);
    if (!node) continue;
    for (const [side, list] of faces) {
      if (list.some((p) => tracks.has(p.edge))) continue;
      const vertical = side === "top" || side === "bottom";
      const axis = vertical ? "x" : "y";
      const extent = vertical ? node.width : node.height;
      const start = node[axis];
      // A hexagon offers only the flat part of its top and bottom.
      const corner =
        vertical && node.shape === "hexagon"
          ? hexagonSlant(node.width, node.height) + rule
          : 0;
      const inside = Math.max(gap, extent * 0.1, rule * 2, corner);
      const offset = list.map(
        (p) => (p.start ? starts : ends).get(p.edge)?.anchor[axis] ?? NaN,
      );
      if (!offset.every(Number.isFinite)) continue;
      const halfGap = (printMarkerSize(rule) + 1.5) / 2;
      list.forEach((p, i) => {
        const current = offset[i];
        const lo = i ? (offset[i - 1] + current) / 2 + halfGap : start + inside;
        const hi =
          i + 1 < list.length
            ? (current + offset[i + 1]) / 2 - halfGap
            : start + extent - inside;
        if (lo > hi || current < lo - 0.001 || current > hi + 0.001) return;
        (p.start ? origins : destinations).set(p.edge, {
          side,
          lo,
          hi,
          current,
          move(coordinate) {
            (p.start ? starts : ends).set(
              p.edge,
              term(
                node,
                side,
                (coordinate - start) / extent,
                gap,
                rule,
                p.marker,
              ),
            );
          },
        });
      });
    }
  }
  const opposite = {
    top: "bottom",
    bottom: "top",
    left: "right",
    right: "left",
  } as const;
  for (const [id, from] of origins) {
    if (eligible && !eligible.has(id)) continue;
    const to = destinations.get(id);
    if (!to || to.side !== opposite[from.side]) continue;
    const lo = Math.max(from.lo, to.lo),
      hi = Math.min(from.hi, to.hi);
    if (lo > hi) continue;
    const position = Math.max(
      lo,
      Math.min(hi, (from.current + to.current) / 2),
    );
    from.move(position);
    to.move(position);
  }
}
