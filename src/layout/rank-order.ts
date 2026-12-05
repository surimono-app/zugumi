import type { Section } from "./hierarchy";

/** Adjacent transpose on the ranks flanking a node. Two links with different
 * endpoints in the same neighboring rank cross if their endpoint order
 * disagrees. Only strictly better swaps change declaration order. */
export function orderByConnections(section: Section) {
  const ranks = new Map<string, number>();
  const column = new Map<string, number>();
  const position = (id: string) => column.get(id) ?? 0;
  for (const [r, row] of section.rows.entries())
    row.forEach((id, i) => {
      ranks.set(id, r);
      column.set(id, i);
    });
  const neighbors = new Map<string, string[]>();
  function connect(a: string, b: string) {
    const list = neighbors.get(a) ?? [];
    list.push(b);
    neighbors.set(a, list);
  }
  for (const { start, end, id } of section.links) {
    if (section.returns.has(id)) continue;
    connect(start, end);
    connect(end, start);
  }
  for (let sweep = 0; sweep < 4; sweep++) {
    let changed = false;
    for (const row of sweep % 2 ? section.rows.toReversed() : section.rows) {
      for (let j = 1; j < row.length; j++) {
        const a = row[j - 1],
          b = row[j];
        let gain = 0;
        for (const u of neighbors.get(a) ?? [])
          for (const v of neighbors.get(b) ?? [])
            if (ranks.get(u) === ranks.get(v))
              gain += Math.sign(position(u) - position(v));
        if (gain <= 0) continue;
        row[j - 1] = b;
        row[j] = a;
        column.set(a, j);
        column.set(b, j - 1);
        changed = true;
      }
    }
    if (!changed) break;
  }
}
