import { feedbackEdges, type Link } from "./hierarchy";
import type { MeasuredGraph } from "./types";

/** Kosaraju's two walks keep every directed cycle indivisible. The existing
 * print-input limit bounds stack depth at 300 graph items. Component numbers
 * are used for equality only; node and edge order remain the author's. */
export function foldComponents(chart: Pick<MeasuredGraph, "nodes" | "edges">) {
  const outgoing = new Map(chart.nodes.map((n) => [n.id, [] as string[]]));
  const incoming = new Map(chart.nodes.map((n) => [n.id, [] as string[]]));
  for (const edge of chart.edges) {
    outgoing.get(edge.start)?.push(edge.end);
    incoming.get(edge.end)?.push(edge.start);
  }
  const visited = new Set<string>();
  const finished: string[] = [];
  function finish(id: string) {
    visited.add(id);
    for (const next of outgoing.get(id) ?? []) {
      if (!visited.has(next)) finish(next);
    }
    finished.push(id);
  }
  for (const { id } of chart.nodes) {
    if (!visited.has(id)) finish(id);
  }
  const owner = new Map<string, number>();
  function collect(id: string, component: number) {
    owner.set(id, component);
    for (const previous of incoming.get(id) ?? []) {
      if (!owner.has(previous)) collect(previous, component);
    }
  }
  for (let i = finished.length - 1; i >= 0; i--) {
    const id = finished[i];
    if (!owner.has(id)) collect(id, i);
  }
  return owner;
}

/** After DFS breaks a return edge for ranking, a revision branch can look
 * like a second terminal and land level with the very last printed step.
 * On a fold trial, give a single-entry/single-exit cycle its own interval.
 * These ordering constraints are never rendered or counted as edges. */
export function foldRankBounds(graph: MeasuredGraph): Link[] {
  const back = feedbackEdges(graph.edges);
  if (!back.size) return [];
  const owner = foldComponents(graph);
  interface Stage {
    entrance: Link[];
    exit: Link[];
    heads: Set<string>;
    tails: Set<string>;
    cycle: boolean;
  }
  const stages = new Map<number, Stage>();
  for (const [id, key] of owner) {
    let stage = stages.get(key);
    if (!stage) {
      stage = {
        entrance: [],
        exit: [],
        heads: new Set(),
        tails: new Set(),
        cycle: false,
      };
      stages.set(key, stage);
    }
    stage.heads.add(id);
    stage.tails.add(id);
  }
  for (const edge of graph.edges) {
    const from = stages.get(owner.get(edge.start) ?? -1);
    const to = stages.get(owner.get(edge.end) ?? -1);
    if (!from || !to) return [];
    if (from !== to) {
      from.exit.push(edge);
      to.entrance.push(edge);
    } else {
      from.cycle = true;
      if (!back.has(edge.id)) {
        from.tails.delete(edge.start);
        from.heads.delete(edge.end);
      }
    }
  }
  const bounds: Link[] = [];
  for (const stage of stages.values()) {
    if (!stage.cycle || stage.entrance.length !== 1 || stage.exit.length !== 1)
      continue;
    const [entry] = stage.entrance,
      [exit] = stage.exit;
    for (const head of stage.heads) {
      if (head !== entry.end)
        bounds.push({ ...entry, end: head, minLength: 1 });
    }
    for (const tail of stage.tails) {
      if (tail !== exit.start)
        bounds.push({ ...exit, start: tail, minLength: 1 });
    }
  }
  return bounds;
}
