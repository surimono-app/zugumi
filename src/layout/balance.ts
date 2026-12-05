import type { Section } from "./hierarchy";
import type { MeasuredEdge, PlacedNode } from "./types";

interface Part {
  width: number;
  height: number;
  nodes: PlacedNode[];
}

interface Rank {
  packed: Part[];
  nodeCross: number;
  peerGaps: number[];
}

interface Column {
  row: number;
  base: number;
  incoming: Constraint[];
  outgoing: Constraint[];
}

interface Constraint {
  source: number;
  target: number;
  sourceOffset: number;
  targetOffset: number;
}

function median(values: number[]) {
  values.sort((a, b) => a - b);
  const mid = Math.floor(values.length / 2);
  return (values[mid] + values[Math.floor((values.length - 1) / 2)]) / 2;
}

/** Project desired offsets onto nondecreasing offsets. Subtracting the packed
 * widths and minimum gaps reduces collision-free placement to isotonic
 * regression. Pool adjacent violators computes its squared-error minimum. */
function project(desired: number[], slack: number) {
  const blocks: { n: number; sum: number }[] = [];
  for (const value of desired) {
    let n = 1,
      sum = value;
    while (blocks.length) {
      const prev = blocks[blocks.length - 1];
      if (prev.sum / prev.n <= sum / n) break;
      n += prev.n;
      sum += prev.sum;
      blocks.pop();
    }
    blocks.push({ n, sum });
  }
  return blocks.flatMap(({ n, sum }) =>
    Array<number>(n).fill(Math.min(slack, Math.max(0, sum / n))),
  );
}

/** Keep rank order, minimum gaps and measured extents fixed. Compare the
 * centered packing with sweeps anchored at the widest and both end ranks.
 * An edge to another frame uses its real descendant, not the frame center. */
export function balancedRanks(
  ranks: Rank[],
  contentCross: number,
  gap: number,
  across: boolean,
  section: Section,
  edgesById: ReadonlyMap<string, MeasuredEdge>,
): number[][] {
  const axis = across ? "y" : "x",
    span = across ? "height" : "width";
  const items: Column[] = [],
    centered: number[] = [],
    rows: number[][] = [];
  const owners = new Map<string, { item: number; offset: number }>();
  const slacks = ranks.map((row) => Math.max(0, contentCross - row.nodeCross));
  let widest = 0;
  for (const [r, row] of ranks.entries()) {
    let base = 0;
    const cols: number[] = [];
    if (row.nodeCross > ranks[widest].nodeCross) widest = r;
    for (const [col, child] of row.packed.entries()) {
      const item = items.length;
      cols.push(item);
      items.push({ row: r, base, incoming: [], outgoing: [] });
      centered.push(base + slacks[r] / 2);
      for (const n of child.nodes)
        owners.set(n.id, { item, offset: n[axis] + n[span] / 2 });
      base += child[span] + (row.peerGaps[col] ?? 0);
    }
    rows.push(cols);
  }
  const links: Constraint[] = [];
  for (const link of section.links) {
    if (section.returns.has(link.id)) continue;
    const edge = edgesById.get(link.id);
    if (!edge) continue;
    const from = owners.get(edge.start),
      to = owners.get(edge.end);
    if (!from || !to || from.item === to.item) continue;
    const c = {
      source: from.item,
      target: to.item,
      sourceOffset: from.offset,
      targetOffset: to.offset,
    };
    links.push(c);
    items[from.item].outgoing.push(c);
    items[to.item].incoming.push(c);
  }

  function score(x: number[]) {
    let result = 0;
    for (const c of links) {
      const offset = Math.abs(
        x[c.source] + c.sourceOffset - x[c.target] - c.targetOffset,
      );
      // A 1:1 connection should stay straight. A split or merge may require
      // lateral travel, so preserve its median axis before saving length.
      const chain =
        items[c.source].outgoing.length === 1 &&
        items[c.target].incoming.length === 1;
      result += offset * (chain ? 3 : 1) + (offset > 0.01 && chain ? gap : 0);
    }
    for (const [i, item] of items.entries()) {
      const imbalance = (a: Constraint[], incoming: boolean) => {
        if (a.length < 2) return 0;
        const ideals = a.map((c) =>
          incoming
            ? x[c.source] + c.sourceOffset - c.targetOffset
            : x[c.target] + c.targetOffset - c.sourceOffset,
        );
        return Math.abs(
          x[i] -
            (incoming
              ? median(ideals)
              : (Math.min(...ideals) + Math.max(...ideals)) / 2),
        );
      };
      result +=
        2 * (imbalance(item.incoming, true) + imbalance(item.outgoing, false));
    }
    return result;
  }
  let best = centered,
    smallest = score(best);
  if (smallest > 0.001)
    for (const anchor of new Set([widest, 0, ranks.length - 1])) {
      const x = [...centered];
      const placed = new Set([anchor]);
      function fit(r: number) {
        const cols = rows[r];
        const desired = cols.map((i) => {
          const item = items[i];
          const before = item.incoming
            .filter((c) => placed.has(items[c.source].row))
            .map((c) => x[c.source] + c.sourceOffset - c.targetOffset);
          const after = item.outgoing
            .filter((c) => placed.has(items[c.target].row))
            .map((c) => x[c.target] + c.targetOffset - c.sourceOffset);
          const ideals: number[] = [];
          if (before.length) ideals.push(median(before));
          if (after.length)
            ideals.push((Math.min(...after) + Math.max(...after)) / 2);
          return (ideals.length ? median(ideals) : centered[i]) - item.base;
        });
        const free = project(desired, slacks[r]);
        cols.forEach((i, j) => {
          x[i] = items[i].base + free[j];
        });
        placed.add(r);
      }
      for (let r = anchor - 1; r >= 0; r--) fit(r);
      for (let r = anchor + 1; r < ranks.length; r++) fit(r);
      const cost = score(x);
      if (cost < smallest - 0.001) {
        smallest = cost;
        best = x;
      }
    }
  return rows.map((row) => row.map((i) => best[i]));
}
