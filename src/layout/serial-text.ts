import { peerGap } from "./hierarchy";
import { extent, type FramePlan, type Rank } from "./serial-ranks";
import type { MeasuredGraph, MeasuredNode, PaperLayoutOptions } from "./types";

function raggedness(node: MeasuredNode) {
  const lines = node.label.lines;
  if (lines.length < 2) return 0;
  const singles = lines.filter(
    (line) => Array.from(line.trim()).length === 1,
  ).length;
  return (
    lines.length -
    1 +
    0.65 * singles +
    0.55 * Math.max(0, lines.length - 3) ** 2
  );
}
export function textPenalty(nodes: MeasuredNode[]) {
  const mean = nodes.reduce((sum, n) => sum + raggedness(n), 0) / nodes.length;
  const longest = nodes.reduce(
    (n, item) => Math.max(n, item.label.lines.length),
    1,
  );
  return 0.4 * mean + 0.16 * Math.max(0, longest - 3);
}

export function textAlternatives(graphs: MeasuredGraph[]) {
  const variants = new Map<string, MeasuredNode[]>();
  for (const graph of graphs)
    for (const node of graph.nodes) {
      const list = variants.get(node.id) ?? [];
      if (!list.some((n) => n.width === node.width && n.height === node.height))
        list.push(node);
      variants.set(node.id, list);
    }
  return variants;
}

function rankWidths(
  rank: Rank,
  alternatives: Map<string, MeasuredNode[]>,
  paper: PaperLayoutOptions,
) {
  const peers = rank.nodes.map((n) =>
    (alternatives.get(n.id) ?? [n])
      .map((node) => ({
        node,
        ink: extent(node, true),
        cost: raggedness(node),
      }))
      .sort(
        (a, b) =>
          a.cost - b.cost || a.node.height - b.node.height || a.ink - b.ink,
      ),
  );
  const widths = new Set(peers.flatMap((list) => list.map((n) => n.ink)));
  const result: { rank: Rank; cost: number }[] = [];
  for (const width of [...widths].sort((a, b) => a - b)) {
    const chosen = peers.flatMap(
      (list) => list.find((v) => v.ink <= width) ?? [],
    );
    if (chosen.length !== peers.length) continue;
    const cost = chosen.reduce((sum, choice) => sum + choice.cost, 0);
    if (result.length && cost >= result[result.length - 1].cost) continue;
    const nodes = chosen.map((c) => c.node);
    result.push({
      rank: {
        ...rank,
        nodes,
        length: Math.max(...chosen.map((c) => c.ink)),
        breadth:
          nodes.reduce((sum, n) => sum + extent(n, false), 0) +
          (nodes.length - 1) * peerGap(paper.node.size),
      },
      cost,
    });
  }
  return result;
}

/** For each legal lane, distribute its available width among text labels.
 * Drop combinations that consume more width without improving readability.
 * Other rows can independently use a different measure for the same font. */
export function expandRowText(
  plan: FramePlan,
  alternatives: Map<string, MeasuredNode[]>,
  limit: number,
  paper: PaperLayoutOptions,
): FramePlan {
  const ranks = [...plan.ranks];
  const rows = plan.rows.map((row) => {
    let front = [{ width: 0, cost: 0, breadth: 0, ranks: [] as Rank[] }];
    for (let i = row.start; i < row.end; i++) {
      const choices = rankWidths(ranks[i], alternatives, paper);
      const next: typeof front = [];
      for (const state of front)
        for (const choice of choices) {
          const width =
            state.width +
            choice.rank.length +
            (i === row.start ? 0 : ranks[i - 1].gap);
          if (width > limit) continue;
          next.push({
            width,
            cost: state.cost + choice.cost,
            breadth: Math.max(state.breadth, choice.rank.breadth),
            ranks: [...state.ranks, choice.rank],
          });
        }
      if (!next.length) return row;
      next.sort(
        (a, b) => a.width - b.width || a.cost - b.cost || a.breadth - b.breadth,
      );
      front = [];
      let cost = Infinity;
      for (const state of next)
        if (state.cost < cost - 0.001) {
          front.push(state);
          cost = state.cost;
        }
    }
    const best = front[front.length - 1];
    ranks.splice(row.start, row.end - row.start, ...best.ranks);
    return { ...row, length: best.width, breadth: best.breadth };
  });
  return { ...plan, ranks, rows };
}
