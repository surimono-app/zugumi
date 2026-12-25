import { balancedRanks } from "./balance";
import type { LaneSide } from "./bypass-lanes";
import { laneStep } from "./gutter-lanes";
import { distributeWidth, margin, peerGap, sections } from "./hierarchy";
import { orderByConnections } from "./rank-order";
import { type ReturnTrack, returnTracks } from "./returns";
import {
  groupHeading,
  localStrokeRadius,
  nodeRoutingInk,
  nodeStrokeExtents,
  rankGutter,
  routeClearance,
  terminalApproach,
} from "./rhythm";
import {
  type Direction,
  horizontal,
  type MeasuredGraph,
  type PaperLayoutOptions,
  type PlacedGroup,
  type PlacedNode,
} from "./types";

interface Packed {
  width: number;
  height: number;
  nodes: PlacedNode[];
  groups: PlacedGroup[];
}
function shift(part: Packed, x: number, y: number) {
  for (const item of [...part.nodes, ...part.groups]) {
    item.x += x;
    item.y += y;
  }
  for (const group of part.groups) {
    group.headingBox.x += x;
    group.headingBox.y += y;
  }
}
export function pack(
  graph: MeasuredGraph,
  options: PaperLayoutOptions,
  spacing = 1,
  balanced = true,
  bypass = spacing,
  framePaddingFloor = margin,
  extraVerticalGap = 0,
  exitFraction = 1,
  room?: {
    lanes?: ReadonlyMap<string, LaneSide>;
    peerGap?: number;
    loopsInside?: boolean;
  },
): Packed & {
  balanced: boolean;
  protectMarkers: boolean;
  dividedRows: boolean;
  directions: Map<string, Direction>;
  tracks: Map<string, ReturnTrack>;
} {
  const nodes = new Map(graph.nodes.map((n) => [n.id, n]));
  const groups = new Map(graph.groups.map((g) => [g.id, g]));
  const all = [
    ...graph.nodes.map((n) => ({ ...n, isGroup: false })),
    ...graph.groups.map((g) => ({ ...g, isGroup: true })),
  ];
  const parts = sections(
    all,
    graph.edges,
    graph.direction,
    graph.foldRankBounds,
  );
  if (options.balanceBranches && !graph.foldRankBounds && !graph.framePortOrder)
    for (const section of parts.values()) orderByConnections(section);
  const dividedRows = !!graph.foldRankBounds?.some((bound) => bound.ranksOnly);
  const portOrder = graph.framePortOrder;
  if (portOrder) {
    for (const row of parts.get(undefined)?.rows ?? [])
      row.sort((a, b) => (portOrder.get(a) ?? 0) - (portOrder.get(b) ?? 0));
  }
  const edges = new Map(graph.edges.map((e) => [e.id, e]));
  // Only the folded boundaries use the new axis. Leave enough visible shaft
  // between each original terminal and every containing frame it must cross.
  const departures = new Set<string>(),
    arrivals = new Set<string>();
  if (portOrder) {
    for (const link of parts.get(undefined)?.links ?? []) {
      const edge = edges.get(link.id);
      if (edge) {
        departures.add(edge.start);
        arrivals.add(edge.end);
      }
    }
  }
  const outside = room?.lanes;
  // A new outside rail must leave a full printed arrow before its first
  // bend, measured from the heaviest local ink rather than the box centreline.
  const laneClearance = outside
    ? 1.1 * options.node.size +
      Math.max(
        0,
        ...graph.nodes.map((n) => {
          const ink = nodeStrokeExtents(n);
          return Math.max(ink.x, ink.y);
        }),
      )
    : 0;
  const nearPlans = new Map<
    string | undefined,
    ReturnType<typeof returnTracks>
  >();
  const plans = new Map(
    [...parts].map(([id, section]) => {
      if (!outside) return [id, returnTracks(section, edges, options)] as const;
      const near = new Set<string>(),
        far = new Set(section.returns);
      for (const edge of section.links) {
        const side = outside.get(edge.id);
        if (side === "near") {
          near.add(edge.id);
          far.delete(edge.id);
        }
        if (side === "far") far.add(edge.id);
      }
      if (near.size)
        nearPlans.set(
          id,
          returnTracks(
            { ...section, returns: near },
            edges,
            options,
            laneClearance,
            room?.loopsInside,
          ),
        );
      return [
        id,
        returnTracks(
          { ...section, returns: far },
          edges,
          options,
          laneClearance,
          room?.loopsInside,
        ),
      ] as const;
    }),
  );
  const reserved = new Map(
    [...plans].map(([id, p]) => [
      id,
      p.width + (nearPlans.get(id)?.width ?? 0),
    ]),
  );
  const widths = distributeWidth(
    parts,
    options.paperWidth,
    options.node.size,
    undefined,
    reserved,
  );
  const directions = new Map<string, Direction>();
  const tracks = new Map<string, ReturnTrack>();
  const topPorts = new Map<string, number>();
  for (const section of parts.values()) {
    for (const link of section.links) {
      directions.set(link.id, section.direction);
      if (horizontal(section.direction) || section.returns.has(link.id))
        continue;
      const edge = edges.get(link.id);
      if (!edge) continue;
      const node = section.direction === "BT" ? edge.start : edge.end;
      topPorts.set(node, (topPorts.get(node) ?? 0) + 1);
    }
  }
  const gap = peerGap(options.node.size) + (room?.peerGap ?? 0),
    edgePadding = options.edgePadding ?? 2;
  function arrange(id?: string): Packed {
    const node = id ? nodes.get(id) : undefined;
    if (node)
      return {
        width: node.width,
        height: node.height,
        nodes: [{ ...node, x: 0, y: 0 }],
        groups: [],
      };
    const group = id ? groups.get(id) : undefined;
    const part = parts.get(id);
    if (!part) throw new Error("グループの配置情報がありません。");
    const across = horizontal(part.direction);
    const plan = plans.get(id);
    const nearPlan = nearPlans.get(id);
    const reverse = part.direction === "BT" || part.direction === "RL";
    const ordered = reverse ? part.rows.toReversed() : part.rows;
    const heading = group ? groupHeading(group, options) : undefined;
    let childOutset = 0;
    const rankRules = ordered.map((row) => {
      const crossInk: number[] = [];
      let widestFrame = 0,
        nodeOutset = 0;
      for (const child of row) {
        const frame = groups.get(child);
        if (frame) {
          crossInk.push(localStrokeRadius(frame.paint, options.strokeWidth));
          widestFrame = Math.max(widestFrame, frame.paint.strokeWidth);
          childOutset = Math.max(childOutset, frame.paint.strokeWidth / 2);
        } else {
          const leaf = nodes.get(child);
          if (leaf) {
            if (group) {
              const stroke = nodeStrokeExtents(leaf);
              childOutset = Math.max(childOutset, stroke.x, stroke.y);
            }
            const ink = nodeRoutingInk(leaf, options.strokeWidth);
            crossInk.push(ink ? (across ? ink.y : ink.x) : 0);
            if (ink) nodeOutset = Math.max(nodeOutset, across ? ink.x : ink.y);
          }
        }
      }
      const peerGaps = crossInk.slice(1).map((next, i) => {
        const ink = crossInk[i] + next;
        return ink
          ? Math.max(gap, ink + 2 * terminalApproach(options.strokeWidth))
          : gap;
      });
      return { frame: widestFrame, nodeOutset, peerGaps };
    });
    const padding = group
      ? Math.max(
          framePaddingFloor,
          group.paint.strokeWidth / 2 + childOutset + 0.25 * options.node.size,
        )
      : margin;
    const rows = ordered.map((ids, index) => {
      const packed = ids.map((child) => arrange(child));
      let transverse =
        packed.reduce((sum, p) => sum + (across ? p.height : p.width), 0) +
        rankRules[index].peerGaps.reduce((a, b) => a + b, 0);
      const length = Math.max(
        0,
        ...packed.map((p) => (across ? p.width : p.height)),
      );
      // Space for labels belongs to the outgoing band, including multi-line labels.
      const sources = new Set(ids);
      const outgoing = part.links
        .filter(
          (e) =>
            !part.returns.has(e.id) &&
            !outside?.has(e.id) &&
            sources.has(reverse ? e.end : e.start),
        )
        .map((e) => edges.get(e.id));
      const labels = outgoing.flatMap((e) => (e?.label ? [e.label] : []));
      const captionWidth =
        labels.reduce(
          (sum, l) => sum + (across ? l.height : l.width) + 2 * edgePadding,
          0,
        ) +
        Math.max(0, labels.length - 1) * gap;
      // A slim chain can still need two parallel captions beside one another.
      // Reserve a bounded lateral band; position the nodes centered within it.
      const trackSpace = Math.max(
        0,
        (id ? (widths.get(id) ?? options.paperWidth) : options.paperWidth) -
          padding * 2,
      );
      const nodeCross = transverse;
      transverse = Math.max(
        transverse,
        Math.min(
          across ? options.paperHeight - padding * 2 : trackSpace,
          captionWidth + 2 * edgePadding,
        ),
      );
      const largest = Math.max(
        0,
        ...outgoing.map((e) =>
          e?.label
            ? (across ? e.label.width : e.label.height) + 2 * edgePadding
            : 0,
        ),
      );
      const current = rankRules[index],
        next = rankRules[index + 1];
      const frameRadii = (current.frame + (next?.frame ?? 0)) / 2;
      const approachInk =
        Math.max(current.frame / 2, current.nodeOutset) +
        Math.max((next?.frame ?? 0) / 2, next?.nodeOutset ?? 0);
      const gutter =
        Math.max(
          rankGutter(
            options,
            spacing,
            largest,
            current.frame > 0 && (next?.frame ?? 0) > 0,
            frameRadii,
          ),
          2 * terminalApproach(options.strokeWidth) + approachInk,
        ) +
        (across ? 0 : extraVerticalGap) +
        // Half of the edges turn to either side, each in a lane of its own.
        (dividedRows && !across
          ? laneStep * Math.ceil((outgoing.length - 1) / 2)
          : 0);
      return {
        packed,
        transverse,
        nodeCross,
        length,
        gutter,
        peerGaps: current.peerGaps,
      };
    });
    let contentCross = Math.max(0, ...rows.map((r) => r.transverse));
    const packed: Packed = { width: 0, height: 0, nodes: [], groups: [] };
    if (group && heading && !across) {
      const header = heading.box.x + heading.box.width;
      // The title occupies the left of the border. Give incoming arrows a
      // different column even for groups whose content is a single narrow chain.
      const reserved = Math.min(
        widths.get(group.id) ?? options.paperWidth,
        header + contentCross + gap * 2,
      );
      contentCross = Math.max(contentCross, header, reserved - padding * 2);
    }
    if (bypass >= 3) {
      // A bypass edge can require a caption beside an intervening node even
      // when the ordinary content itself fits into a single narrow column.
      const available =
        (across
          ? options.paperHeight
          : (widths.get(id ?? "") ?? options.paperWidth)) -
        padding * 2;
      contentCross += Math.max(
        0,
        Math.min(
          available - contentCross,
          (bypass - 1) * options.edge.size * 3,
        ),
      );
    }
    // Centered rows already put a chain of single nodes on one exact axis.
    // Grouped ranks can have an off-center descendant endpoint even when the
    // frame itself is the sole entry in its row.
    const align =
      balanced &&
      rows.length > 1 &&
      rows.some(
        (row) =>
          row.packed.length > 1 ||
          row.packed.some((child) => child.groups.length > 0),
      );
    const aligned = align
      ? balancedRanks(rows, contentCross, gap, across, part, edges)
      : undefined;
    let along = 0;
    for (const [i, row] of rows.entries()) {
      let centered = (contentCross - row.nodeCross) / 2;
      for (const [j, child] of row.packed.entries()) {
        const cross = aligned?.[i][j] ?? centered;
        const offset = (row.length - (across ? child.width : child.height)) / 2;
        shift(
          child,
          across ? along + offset : cross,
          across ? cross : along + offset,
        );
        packed.nodes.push(...child.nodes);
        packed.groups.push(...child.groups);
        centered +=
          (across ? child.height : child.width) + (row.peerGaps[j] ?? 0);
      }
      along += row.length + (i < rows.length - 1 ? row.gutter : 0);
    }
    let titleReserve = heading?.bodyOffset ?? 0;
    if (heading) {
      const h = heading.box;
      const clear = routeClearance(options.strokeWidth);
      const entry = terminalApproach(options.strokeWidth);
      // A node reading upward, or receiving an edge from another section,
      // can use its top port directly below the title. Leave enough room
      // to turn outside the title's routing exclusion zone before entry.
      for (const node of packed.nodes) {
        const count = topPorts.get(node.id);
        if (!count) continue;
        const left = node.x + padding;
        const min = count === 1 ? left + node.width / 2 : left;
        const max = count === 1 ? min : left + node.width;
        if (min < h.x + h.width + clear && max > h.x - clear) {
          titleReserve = Math.max(
            titleReserve,
            h.y + h.height + clear + entry - padding - node.y,
          );
        }
      }
    }
    // Nested rails are stored relative to their own frame until all its ancestors
    // have been packed. Translating ancestors cannot change a rail's identity.
    if (nearPlan) {
      const reserve = nearPlan.width;
      shift(packed, across ? 0 : reserve, across ? reserve : 0);
      for (const [edge, offset] of nearPlan.offsets)
        tracks.set(edge, {
          group: id,
          flat: across,
          near: true,
          compactNear: room?.loopsInside,
          rail: padding + (across ? titleReserve : 0) + reserve - offset,
        });
      contentCross += reserve;
      along = Math.max(along, nearPlan.minLength);
    }
    if (plan?.width) {
      for (const [edge, offset] of plan.offsets)
        tracks.set(edge, {
          group: id,
          flat: across,
          rail: padding + (across ? titleReserve : 0) + contentCross + offset,
        });
      contentCross += plan.width;
      along = Math.max(along, plan.minLength);
    }
    // Measure the finished ink of this frame's own nodes along its reading
    // direction. A child frame has already provided space for its contents.
    // A tall peer, a long heading or a return lane can supply all the room.
    let reverseInset = 0;
    if (group && heading) {
      const minimum = 0.25 * options.node.size;
      const border = group.paint.strokeWidth / 2;
      for (const child of packed.nodes) {
        if (child.parent !== id) continue;
        const preferred =
          1.25 * Math.max(options.node.size, child.label.font.size);
        const inkGap =
          minimum +
          (preferred - minimum) * (framePaddingFloor / margin) * exitFraction;
        const ink = nodeStrokeExtents(child);
        if (reverse) {
          const offset = across ? child.x : child.y;
          const boundary = across ? border : heading.bodyOffset - titleReserve;
          reverseInset = Math.max(
            reverseInset,
            inkGap + boundary + (across ? ink.x : ink.y) - padding - offset,
          );
        } else {
          const far = across ? child.x + child.width : child.y + child.height;
          along = Math.max(
            along,
            far + (across ? ink.x : ink.y) + inkGap + border - padding,
          );
        }
      }
    }
    along += reverseInset;
    packed.width = Math.max(
      (across ? along : contentCross) + padding * 2,
      heading?.minFrameWidth ?? 0,
    );
    packed.height =
      (across ? contentCross : along) + padding * 2 + titleReserve;
    shift(
      packed,
      padding + (part.direction === "RL" ? reverseInset : 0),
      padding + titleReserve + (part.direction === "BT" ? reverseInset : 0),
    );
    if (group && portOrder) {
      const cross = horizontal(graph.direction);
      const axis = cross ? "x" : "y",
        size = cross ? "width" : "height";
      let before = 0,
        after = 0;
      for (const n of packed.nodes) {
        if (!departures.has(n.id) && !arrivals.has(n.id)) continue;
        const ink = nodeStrokeExtents(n)[axis] + group.paint.strokeWidth / 2;
        const wanted =
          ink + 1.25 * Math.max(options.node.size, n.label.font.size);
        if (arrivals.has(n.id)) before = Math.max(before, wanted - n[axis]);
        if (departures.has(n.id))
          after = Math.max(after, wanted - (packed[size] - n[axis] - n[size]));
      }
      if (before) shift(packed, cross ? before : 0, cross ? 0 : before);
      packed[size] += before + after;
    }
    if (group && heading)
      packed.groups.unshift({
        ...group,
        x: 0,
        y: 0,
        width: packed.width,
        height: packed.height,
        headingBox: heading.box,
      });
    return packed;
  }
  const packed = arrange();
  const frames = new Map(packed.groups.map((g) => [g.id, g]));
  for (const track of tracks.values()) {
    const frame = track.group ? frames.get(track.group) : undefined;
    if (frame) track.rail += track.flat ? frame.y : frame.x;
  }
  return {
    ...packed,
    balanced,
    directions,
    tracks,
    protectMarkers: !!graph.protectMarkers,
    dividedRows,
  };
}
