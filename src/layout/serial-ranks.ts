import { peerGap, type Section, sections } from "./hierarchy";
import { returnTracks } from "./returns";
import { nodeStrokeExtents, rankGutter } from "./rhythm";
import {
  type Direction,
  horizontal,
  type MeasuredGraph,
  type MeasuredGroup,
  type MeasuredNode,
  type PaperLayoutOptions,
} from "./types";

export interface Rank {
  nodes: MeasuredNode[];
  length: number;
  breadth: number;
  gap: number;
  canEnd: boolean;
  seamCost: number;
}
export interface Row {
  returnBand?: ReturnType<typeof returnTracks>;
  nearBand?: ReturnType<typeof returnTracks>;
  start: number;
  end: number;
  length: number;
  breadth: number;
}
export interface FramePlan {
  direction: Direction;
  wrappers: MeasuredGroup[];
  perimeter?: boolean;
  frame?: MeasuredGroup;
  ranks: Rank[];
  rows: Row[];
}
interface Topology {
  wrappers: MeasuredGroup[];
  frame?: MeasuredGroup;
  part: Section;
}
export function extent(node: MeasuredNode, flat: boolean) {
  const ink = nodeStrokeExtents(node);
  return flat ? node.width + 2 * ink.x : node.height + 2 * ink.y;
}

/** Each top-level frame owns a consecutive run of lanes. Preserve the
 * declared groups as single enclosures; a fork and its merge share a lane. */
export function serialSections(graph: MeasuredGraph): Topology[] | undefined {
  const parts = sections(
    [
      ...graph.nodes.map((n) => ({ ...n, isGroup: false })),
      ...graph.groups.map((g) => ({ ...g, isGroup: true })),
    ],
    graph.edges,
    graph.direction,
  );
  const root = parts.get(undefined);
  if (!root?.rows.length) return;
  if (!graph.groups.length) {
    const forward = root.links.filter((link) => !root.returns.has(link.id));
    const starts = new Set(forward.map((link) => link.start)),
      ends = new Set(forward.map((link) => link.end));
    if (
      graph.nodes.filter((n) => !ends.has(n.id)).length !== 1 ||
      graph.nodes.filter((n) => !starts.has(n.id)).length !== 1
    )
      return;
    return [{ part: root, wrappers: [] }];
  }
  const groups = new Map(graph.groups.map((g) => [g.id, g]));
  const result: Topology[] = [];
  // A parent can contain consecutive child frames, its own work before or
  // after a handoff, or both. Split only the sequence of rank bands. A frame
  // beside another item on the same rank cannot become a sequential lane.
  function visit(part: Section, wrappers: MeasuredGroup[]): boolean {
    const frame = groups.get(part.id ?? "");
    const hasChildren = part.rows.some((row) =>
      row.some((id) => groups.has(id)),
    );
    if (!hasChildren) {
      if (!part.rows.length) return false;
      result.push({ part, frame, wrappers });
      return true;
    }
    const path = frame ? [...wrappers, frame] : wrappers;
    let rows: string[][] = [];
    function flush() {
      if (!rows.length) return;
      const ids = new Set(rows.flat());
      const links = part.links.filter(
        (e) => ids.has(e.start) && ids.has(e.end),
      );
      result.push({
        wrappers: path,
        part: {
          ...part,
          rows,
          links,
          returns: new Set(
            links.filter((e) => part.returns.has(e.id)).map((e) => e.id),
          ),
        },
      });
      rows = [];
    }
    for (const row of part.rows) {
      const child = row.find((id) => groups.has(id));
      if (!child) {
        if (!row.length) return false;
        rows.push(row);
        continue;
      }
      const section = parts.get(child);
      if (row.length !== 1 || !section) return false;
      flush();
      if (!visit(section, path)) return false;
    }
    flush();
    return true;
  }
  if (!visit(root, []) || !result.length) return;
  // A horizontal sequence of departments can contain vertical work lists
  // and vice versa. Only a singleton has no preferred reading axis of its own.
  const sequences = result.filter(
    (t) => t.part.rows.length > 1 || t.part.rows[0].length > 1,
  );
  const direction = sequences[0]?.part.direction ?? graph.direction;
  if (
    sequences.some(
      (t) => horizontal(t.part.direction) !== horizontal(direction),
    )
  )
    return;
  return result.map((t) =>
    horizontal(t.part.direction) === horizontal(direction)
      ? t
      : { ...t, part: { ...t.part, direction } },
  );
}

export function ranksOf(
  part: Section,
  graph: MeasuredGraph,
  paper: PaperLayoutOptions,
): Rank[] {
  const flat = horizontal(part.direction);
  const nodes = new Map(graph.nodes.map((n) => [n.id, n]));
  const positions = new Map(
    part.rows.flatMap((row, i) => row.map((id) => [id, i] as const)),
  );
  const edges = new Map(graph.edges.map((e) => [e.id, e]));
  const loopFrontier = new Int32Array(part.rows.length + 1);
  const frontier = new Int32Array(part.rows.length + 1);
  const captions = new Float64Array(part.rows.length);
  for (const link of part.links) {
    const start = positions.get(link.start),
      end = positions.get(link.end);
    if (start === undefined || end === undefined)
      throw new Error("グループ内の接続先が見つかりません。");
    if (part.returns.has(link.id)) {
      // A single long review return can use the outside perimeter, across
      // all intervening lanes. Local loops share tracks inside their lane.
      if (
        !graph.groups.length &&
        part.returns.size === 1 &&
        Math.abs(start - end) >= part.rows.length / 2
      )
        continue;
      loopFrontier[Math.min(start, end)]++;
      loopFrontier[Math.max(start, end)]--;
      continue;
    }
    frontier[start]++;
    frontier[end]--;
    const label = edges.get(link.id)?.label;
    if (label && end > start)
      captions[start] = Math.max(
        captions[start],
        (flat ? label.width : label.height) + 2 * (paper.edgePadding ?? 2),
      );
  }
  let pending = 0,
    loops = 0;
  return part.rows.map((row, i) => {
    const items = row.map((id) => {
      const node = nodes.get(id);
      if (!node) throw new Error("グループ内の工程が見つかりません。");
      return node;
    });
    pending += frontier[i];
    loops += loopFrontier[i];
    const singleRun =
      !graph.groups.length &&
      row.length === 1 &&
      part.rows[i + 1]?.length === 1;
    return {
      nodes: items,
      length: Math.max(0, ...items.map((n) => extent(n, flat))),
      breadth:
        items.reduce((s, n) => s + extent(n, !flat), 0) +
        Math.max(0, items.length - 1) * peerGap(paper.node.size),
      gap: rankGutter(paper, 0, captions[i], false, 0),
      seamCost: !graph.groups.length ? Math.max(0, pending - 1) * 75 : 0,
      canEnd:
        !!row.length &&
        ((!!part.rows[i + 1]?.length &&
          loops === 0 &&
          (pending === 1 || singleRun)) ||
          i === part.rows.length - 1),
    };
  });
}

/** Compare every legal seam at most once per prefix and lane count. Among
 * printable partitions favour shorter total height, then balanced lengths. */
export function partition(
  ranks: Rank[],
  count: number,
  limit: number,
): Row[] | undefined {
  let previous = new Map<number, { score: number; rows: Row[] }>([
    [0, { score: 0, rows: [] }],
  ]);
  for (let lane = 0; lane < count; lane++) {
    const next = new Map<number, { score: number; rows: Row[] }>();
    for (const [start, prior] of previous) {
      let length = 0,
        breadth = 0;
      for (let i = start; i <= ranks.length - count + lane; i++) {
        const rank = ranks[i];
        length += rank.length + (i > start ? ranks[i - 1].gap : 0);
        if (length > limit) break;
        breadth = Math.max(breadth, rank.breadth);
        if (!rank.canEnd || (lane === count - 1 && i + 1 !== ranks.length))
          continue;
        const score =
          prior.score + breadth + (length / limit) ** 2 * 100 + rank.seamCost;
        if (score >= (next.get(i + 1)?.score ?? Infinity)) continue;
        next.set(i + 1, {
          score,
          rows: [...prior.rows, { start, end: i + 1, length, breadth }],
        });
      }
    }
    if (!next.size) return;
    previous = next;
  }
  return previous.get(ranks.length)?.rows;
}

export function frameInset(
  frame: MeasuredGroup | undefined,
  ranks: Rank[],
  paper: PaperLayoutOptions,
) {
  if (!frame) return 0;
  return (
    1.25 *
      Math.max(
        paper.node.size,
        ...ranks.flatMap((r) => r.nodes.map((n) => n.label.font.size)),
      ) +
    frame.paint.strokeWidth / 2
  );
}

/** Reserve a rail for each active revision interval inside its own lane.
 * No cut spans a back edge, and a self-loop stays on the authored node. */
export function reserveLaneRails(
  plan: FramePlan,
  section: Section,
  graph: MeasuredGraph,
  paper: PaperLayoutOptions,
): FramePlan {
  if (!section.returns.size && graph.groups.length) return plan;
  const positions = new Map(
    section.rows.flatMap((row, i) => row.map((id) => [id, i] as const)),
  );
  const sideLinks = new Set(section.returns);
  if (!graph.groups.length) {
    const destinations = new Map<string, Set<string>>();
    for (const link of section.links) {
      const prior = destinations.get(link.start) ?? new Set<string>();
      const distance =
        (positions.get(link.end) ?? 0) - (positions.get(link.start) ?? 0);
      if (prior.has(link.end) || distance > 1) sideLinks.add(link.id);
      prior.add(link.end);
      destinations.set(link.start, prior);
    }
  }
  if (!sideLinks.size) return plan;
  const byId = new Map(graph.edges.map((e) => [e.id, e]));
  const rows = plan.rows.map((row) => {
    const localRows = section.rows.slice(row.start, row.end);
    const ids = new Set(localRows.flat());
    const links = section.links.filter(
      (e) => sideLinks.has(e.id) && ids.has(e.start) && ids.has(e.end),
    );
    if (!links.length) return row;
    // A parallel check and a two-rank bypass can leave the same shape. On
    // the same bank the short connector must cross the long connector's
    // feeder. Opposite banks provide a distinct real port for each route.
    const far: typeof links = [],
      near: typeof links = [];
    const use = new Map<string, [number, number]>();
    for (const link of links) {
      const a = use.get(link.start) ?? [0, 0];
      const b = use.get(link.end) ?? [0, 0];
      const side =
        !section.returns.has(link.id) && a[0] + b[0] > a[1] + b[1] ? 1 : 0;
      (side ? near : far).push(link);
      a[side]++;
      b[side]++;
      use.set(link.start, a);
      use.set(link.end, b);
    }
    const band = (side: typeof links) =>
      returnTracks(
        {
          ...section,
          rows: localRows,
          links: side,
          returns: new Set(side.map((link) => link.id)),
        },
        byId,
        paper,
      );
    return {
      ...row,
      returnBand: band(far),
      ...(near.length && { nearBand: band(near) }),
    };
  });
  const placedIds = new Set(
    rows.flatMap((row) => [...(row.returnBand?.offsets.keys() ?? [])]),
  );
  return {
    ...plan,
    rows,
    perimeter: [...section.returns].some((id) => !placedIds.has(id)),
  };
}
