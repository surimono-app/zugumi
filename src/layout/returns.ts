import { expand, overlap } from "./geometry";
import type { Section } from "./hierarchy";
import type { Term } from "./ports";
import { SpatialIndex, segmentBox } from "./spatial";
import type { Box, PlacedGroup, Point } from "./types";
import {
  horizontal,
  type MeasuredEdge,
  type PaperLayoutOptions,
  printMarkerSize,
} from "./types";

export interface ReturnTrack {
  group?: string;
  flat: boolean;
  rail: number;
  near?: boolean;
  /** Only an automatic bank comparison may shorten a newly selected near loop. */
  compactNear?: boolean;
}
interface Tracks {
  offsets: Map<string, number>;
  width: number;
  minLength: number;
}
/** Non-overlapping rank intervals share a rail and its caption column. Ranges
 * meeting the same rank use separate rails even if just one end is shared. */
export function returnTracks(
  section: Section,
  edges: ReadonlyMap<string, MeasuredEdge>,
  options: PaperLayoutOptions,
  laneClearance = 0,
  loopsInside = false,
): Tracks {
  const offsets = new Map<string, number>();
  if (!section.returns.size) return { offsets, width: 0, minLength: 0 };
  const ranks = new Map<string, number>();
  section.rows.forEach((row, i) => {
    for (const id of row) ranks.set(id, i);
  });
  const intervals = section.links
    .filter((edge) => section.returns.has(edge.id))
    .map((edge) => {
      const a = ranks.get(edge.start) ?? 0,
        b = ranks.get(edge.end) ?? 0;
      return {
        id: edge.id,
        start: Math.min(a, b),
        end: Math.max(a, b),
        loop: edge.start === edge.end,
      };
    })
    // When both banks are compared, keep the short loops next to their node.
    // A longer return on the same bank then travels outside them; reversing
    // that nesting would make each short loop cross the long return twice.
    .sort(
      (a, b) =>
        (loopsInside ? Number(b.loop) - Number(a.loop) : 0) ||
        a.start - b.start ||
        b.end - a.end,
    );
  const flat = horizontal(section.direction);
  const lanes: {
    end: number;
    captionEnd: number;
    depth: number;
    span: number;
    ids: string[];
  }[] = [];
  const padding = 2 * (options.edgePadding ?? 2);
  const approach = printMarkerSize(options.strokeWidth) + 0.3;
  const gap = Math.max(8, approach + 3, laneClearance);
  const minRankGap = 2 * printMarkerSize(options.strokeWidth) + 1;
  let minLength = 0;
  for (const interval of intervals) {
    const edge = edges.get(interval.id);
    const label = edge?.label;
    const labelLength = label
      ? (flat ? label.width : label.height) + padding
      : 0;
    // Even an empty rank from Mermaid's long-link notation has a routing gap.
    // Plan against this lower bound because final node measurements and group
    // offsets are not available while distributing a narrow page's width.
    const labelStart = interval.start * minRankGap - labelLength;
    let lane = lanes.find(
      (lane) =>
        lane.end < interval.start &&
        (!label || labelStart >= lane.captionEnd + 2),
    );
    if (!lane) {
      lane = {
        end: interval.end,
        captionEnd: Number.NEGATIVE_INFINITY,
        depth: gap,
        span: 0,
        ids: [],
      };
      lanes.push(lane);
    }
    lane.end = interval.end;
    lane.ids.push(interval.id);
    if (edge && edge.start === edge.end) {
      lane.depth = Math.max(
        lane.depth,
        gap + (edge.minLength - 1) * minRankGap,
      );
    }
    if (label) {
      lane.captionEnd = interval.end * minRankGap + labelLength;
      minLength = Math.max(minLength, labelLength);
      lane.span = Math.max(
        lane.span,
        (flat ? label.height : label.width) + padding + 4,
      );
    }
  }
  let width = 0;
  for (const lane of lanes) {
    width += lane.depth;
    for (const id of lane.ids) offsets.set(id, width);
    width += lane.span;
  }
  return { offsets, width, minLength };
}

interface ReturnPosition {
  gates: [Point, Point];
  box?: Box;
}
function position(
  track: ReturnTrack,
  from: Term,
  to: Term,
  edge: MeasuredEdge,
  frame: Box,
  heading: number,
  padding: number,
): ReturnPosition {
  const project = (p: Point) =>
    track.flat ? { x: p.x, y: track.rail } : { x: track.rail, y: p.y };
  const gates: [Point, Point] = [project(from.outside), project(to.outside)];
  if (!edge.label) return { gates };
  const width = edge.label.width + 2 * padding,
    height = edge.label.height + 2 * padding;
  const axis = track.flat ? "x" : "y",
    size = track.flat ? width : height;
  const lo = frame[axis] + (track.flat ? 0 : heading) + 1;
  const hi = frame[axis] + (track.flat ? frame.width : frame.height) - size - 1;
  const center = (gates[0][axis] + gates[1][axis]) / 2;
  const along = Math.max(lo, Math.min(hi, center - size / 2));
  const caption = track.near
    ? track.rail - 4 - (track.flat ? height : width)
    : track.rail + 4;
  return {
    gates,
    box: {
      x: track.flat ? along : caption,
      y: track.flat ? caption : along,
      width,
      height,
    },
  };
}
function contains(frame: Box, box: Box) {
  return (
    box.x >= frame.x &&
    box.y >= frame.y &&
    box.x + box.width <= frame.x + frame.width &&
    box.y + box.height <= frame.y + frame.height
  );
}
/** Normally each link uses the band reserved by its own lowest common group.
 * A self-loop may fold closer to its node if its shaft, feeders and caption all
 * fit into empty space. Reserve other rails before shortening any of them. */
export function positionReturns(
  edges: MeasuredEdge[],
  tracks: Map<string, ReturnTrack>,
  starts: Map<string, Term>,
  ends: Map<string, Term>,
  packed: { width: number; height: number; groups: PlacedGroup[] },
  barriers: SpatialIndex<Box>,
  padding: number,
) {
  const positions = new Map<string, ReturnPosition>();
  if (!tracks.size) return positions;
  const frames = new Map(packed.groups.map((g) => [g.id, g]));
  const page = { x: 0, y: 0, width: packed.width, height: packed.height };
  const occupied = new SpatialIndex<string>();
  for (const edge of edges) {
    const track = tracks.get(edge.id),
      from = starts.get(edge.id),
      to = ends.get(edge.id);
    if (!track || !from || !to) continue;
    const frame = track.group ? frames.get(track.group) : undefined;
    const pos = position(
      track,
      from,
      to,
      edge,
      frame ?? page,
      frame ? frame.headingBox.y - frame.y + frame.headingBox.height : 0,
      padding,
    );
    positions.set(edge.id, pos);
    occupied.add(expand(segmentBox(...pos.gates), 2), edge.id);
    if (pos.box) occupied.add(expand(pos.box, 2), edge.id);
  }
  for (const edge of edges) {
    if (edge.start !== edge.end || edge.minLength > 1) continue;
    const track = tracks.get(edge.id),
      from = starts.get(edge.id),
      to = ends.get(edge.id);
    if (!track || !from || !to) continue;
    if (track.near && !track.compactNear) continue;
    const cross = track.flat ? "y" : "x",
      along = track.flat ? "x" : "y";
    const outside = from.outside[cross];
    const sign = track.near ? -1 : 1;
    const rail =
      outside +
      sign *
        Math.max(
          7,
          Math.min(20, Math.abs(from.anchor[along] - to.anchor[along])),
        );
    if (track.near ? rail <= track.rail + 3 : rail >= track.rail - 3) continue;
    const frame = track.group ? frames.get(track.group) : undefined;
    const pos = position(
      { ...track, rail },
      from,
      to,
      edge,
      frame ?? page,
      frame ? frame.headingBox.y - frame.y + frame.headingBox.height : 0,
      padding,
    );
    const shaft = expand(segmentBox(...pos.gates), 2),
      caption = pos.box ?? shaft;
    const outward = track.near
      ? Math.min(shaft[cross], caption[cross]) - 2
      : Math.max(
          shaft[cross] + (track.flat ? shaft.height : shaft.width),
          caption[cross] + (track.flat ? caption.height : caption.width),
        ) + 2;
    const low = Math.min(shaft[along], caption[along]) - 2;
    const high =
      Math.max(
        shaft[along] + (track.flat ? shaft.width : shaft.height),
        caption[along] + (track.flat ? caption.width : caption.height),
      ) + 2;
    const inside = outside + sign * 0.4;
    const near = Math.min(inside, outward),
      far = Math.max(inside, outward);
    const zone = track.flat
      ? { x: low, y: near, width: high - low, height: far - near }
      : { x: near, y: low, width: far - near, height: high - low };
    if (
      barriers.near(zone).length ||
      occupied.near(zone).some((id) => id !== edge.id)
    )
      continue;
    if (
      packed.groups.some(
        (g) =>
          overlap(zone, g) &&
          !(
            contains(g, zone) &&
            contains(g, { ...from.anchor, width: 0, height: 0 })
          ),
      )
    )
      continue;
    positions.set(edge.id, pos);
    occupied.add(zone, edge.id);
  }
  return positions;
}
