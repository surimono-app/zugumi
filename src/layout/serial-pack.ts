import { peerGap, svgBudget } from "./hierarchy";
import type { ReturnTrack } from "./returns";
import { framePageMargin, positionPanels } from "./serial-enclosures";
import { extent, type FramePlan } from "./serial-ranks";
import {
  type Direction,
  type FoldStyle,
  horizontal,
  type MeasuredGraph,
  type PaperLayoutOptions,
  type PlacedNode,
} from "./types";

const reverse = (direction: Direction) =>
  direction === "RL" || direction === "BT";

export function packFrames(
  plans: FramePlan[],
  graph: MeasuredGraph,
  paper: PaperLayoutOptions,
  style: FoldStyle,
) {
  const flat = horizontal(plans[0].direction);
  const panels = positionPanels(
    plans,
    flat,
    graph.direction,
    framePageMargin(graph.groups),
    paper,
  );
  if (!panels) return;
  const { width, groups, gutter } = panels;
  let height = panels.height;
  const nodes: PlacedNode[] = [];
  const tracks = new Map<string, ReturnTrack>();
  const placement = new Map<string, { lane: number; direction: Direction }>();
  const physicalBands: { lane: number; cross: number }[] = [];
  let lanes = 0;
  for (const plan of plans) {
    const { frame, ranks, rows } = plan;
    const origin = panels.origins.get(plan);
    if (!origin) return;
    let across = origin.across;
    for (const row of rows) {
      across += row.nearBand?.width ?? 0;
      physicalBands.push({ lane: lanes, cross: across });
      for (const [id, offset] of row.nearBand?.offsets ?? [])
        tracks.set(id, {
          flat,
          near: true,
          rail: across - offset,
          ...(frame && { group: frame.id }),
        });
      const backward =
        reverse(plan.direction) !== (style === "snake" && lanes % 2 === 1);
      const direction: Direction = flat
        ? backward
          ? "RL"
          : "LR"
        : backward
          ? "BT"
          : "TB";
      let along = origin.along + (backward ? origin.line : 0);
      for (let i = row.start; i < row.end; i++) {
        const rank = ranks[i];
        let peer = across + (row.breadth - rank.breadth) / 2;
        for (const item of rank.nodes) {
          const middle = along + ((backward ? -1 : 1) * rank.length) / 2;
          const midpoint = peer + extent(item, !flat) / 2;
          nodes.push({
            ...item,
            x: (flat ? middle : midpoint) - item.width / 2,
            y: (flat ? midpoint : middle) - item.height / 2,
          });
          placement.set(item.id, { lane: lanes, direction });
          peer += extent(item, !flat) + peerGap(paper.node.size);
        }
        along += (backward ? -1 : 1) * (rank.length + rank.gap);
      }
      for (const [id, offset] of row.returnBand?.offsets ?? [])
        tracks.set(id, {
          flat,
          rail: across + row.breadth + offset,
          ...(frame && { group: frame.id }),
        });
      across += row.breadth + (row.returnBand?.width ?? 0) + gutter;
      lanes++;
    }
  }
  // Fold parity follows the manuscript, whereas entry ports and exterior
  // shortcuts depend on the physical order after a BT/RL parent is packed.
  const number = new Map(
    physicalBands
      .sort((a, b) => a.cross - b.cross)
      .map((band, i) => [band.lane, i]),
  );
  for (const entry of placement.values())
    entry.lane = number.get(entry.lane) ?? entry.lane;
  if (!flat) {
    const label = graph.edges.find(
      (e) =>
        Math.abs(
          (placement.get(e.start)?.lane ?? -1) -
            (placement.get(e.end)?.lane ?? -1),
        ) ===
        lanes - 1,
    )?.label;
    if (label) {
      const extra =
        label.height + 2 * (paper.edgePadding ?? 2) + paper.edge.size;
      if (height + extra <= svgBudget(paper.paperHeight)) height += extra;
    }
  }
  if (
    width > svgBudget(paper.paperWidth) ||
    height > svgBudget(paper.paperHeight)
  )
    return;
  const directions = new Map<string, Direction>();
  for (const e of graph.edges) {
    const a = placement.get(e.start),
      b = placement.get(e.end);
    if (!a || !b) return;
    const across: Direction = flat
      ? a.lane < b.lane
        ? "TB"
        : "BT"
      : a.lane < b.lane
        ? "LR"
        : "RL";
    directions.set(e.id, a.lane === b.lane ? a.direction : across);
  }
  return {
    nodes,
    groups,
    width,
    height,
    directions,
    tracks,
    placement,
  };
}

export type Packed = NonNullable<ReturnType<typeof packFrames>>;
