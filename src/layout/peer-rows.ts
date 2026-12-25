import { geometryIssues, simplify } from "./geometry";
import { makeMeasuredGraph } from "./graph";
import { margin, peerGap, type Section, sections } from "./hierarchy";
import { returnTracks } from "./returns";
import { passageWidth, rankGutter } from "./rhythm";
import {
  directionOf,
  horizontal,
  type OfficialEdge,
  type OfficialGraph,
  type OfficialNode,
  PaperLayoutError,
  type PaperLayoutOptions,
  type PlacedEdge,
  type PrintLayout,
  type RankBound,
  type TextMeasure,
} from "./types";

/** A name for the passages that no name of the author starts with. */
function passageName(data: OfficialGraph) {
  const taken = [...data.nodes, ...data.edges].map(({ id }) => id);
  let name = "zugumi-passage";
  for (let i = 2; taken.some((id) => id.startsWith(name)); i++)
    name = `zugumi-passage${i}`;
  return name;
}

/** The fewest consecutive parts of a row that fit, as even in width as
 * possible, as the positions where each part starts. */
export function evenParts(
  size: number,
  available: number,
  widthOf: (from: number, to: number) => number,
): number[] | undefined {
  // The number of parts comes first. It takes one look at every part, also
  // where no division fits.
  const fewest = [0];
  for (let to = 1; to <= size; to++) {
    fewest[to] = Infinity;
    for (let from = 0; from < to; from++)
      if (fewest[from] + 1 < fewest[to] && widthOf(from, to) <= available)
        fewest[to] = fewest[from] + 1;
  }
  const count = fewest[size];
  if (!Number.isFinite(count)) return;
  let before = Array.from({ length: size }, (_, i) => widthOf(0, i + 1));
  const starts: number[][] = [];
  for (let parts = 2; parts <= count; parts++) {
    const cuts: number[] = [];
    before = before.map((_, last) => {
      let best = Infinity;
      for (let cut = parts - 1; cut <= last; cut++) {
        const width = Math.max(before[cut - 1], widthOf(cut, last + 1));
        if (width < best) {
          best = width;
          cuts[last] = cut;
        }
      }
      return best;
    });
    starts.push(cuts);
  }
  const result: number[] = [];
  let last = size - 1;
  for (const cuts of starts.reverse()) {
    result.unshift(cuts[last]);
    last = cuts[last] - 1;
  }
  return [0, ...result];
}

/** Merges two sequences evenly, so that the boxes of one row stand above the
 * gaps of the next and neither changes its own reading order. */
function interleave(upper: string[], lower: string[]) {
  const place = (list: string[]) =>
    list.map((id, i) => ({ id, at: (i + 0.5) / list.length }));
  return [...place(upper), ...place(lower)]
    .sort((a, b) => a.at - b.at)
    .map(({ id }) => id);
}

/** Boxes side by side share the paper's width, however many they are. Where
 * their words do not fit in one row, the row continues in the next one like a
 * line of text. Every edge that passes a row gets room between its boxes. */
export function divideRows(
  data: OfficialGraph,
  options: PaperLayoutOptions,
  measure: TextMeasure,
): OfficialGraph | undefined {
  const prefix = passageName(data);
  const measured = makeMeasuredGraph(data, options, measure);
  const boxes = new Map(measured.nodes.map((n) => [n.id, n]));
  const edges = new Map(measured.edges.map((e) => [e.id, e]));
  const items = [
    ...measured.nodes.map((n) => ({ ...n, isGroup: false })),
    ...measured.groups.map((g) => ({ ...g, isGroup: true })),
  ];
  const direction = directionOf(data.direction);
  const gap = peerGap(options.node.size),
    lane = passageWidth(options.strokeWidth) + gap,
    rankGap = rankGutter(options, 0, 0, false, 0);
  const bounds: RankBound[] = [];
  /** Columns of each divided row, for the order of boxes and passages. */
  const columns = new Map<string, number>();
  let levels = sections(items, measured.edges, direction);

  const reserved = (section: Section) =>
    returnTracks(section, edges, options).width;
  function widthOf(id: string): number {
    const section = levels.get(id),
      box = boxes.get(id);
    if (section) return contentWidth(section) + 2 * margin;
    return Math.max(box?.wholeWordWidth ?? box?.width ?? 0, 0);
  }
  const rowWidth = (row: string[]) =>
    row.reduce((sum, id) => sum + widthOf(id), gap * (row.length - 1));
  function contentWidth(section: Section): number {
    const rows = section.rows.filter((row) => row.length);
    const content = horizontal(section.direction)
      ? rows.reduce(
          (sum, row) => sum + Math.max(...row.map(widthOf)),
          rankGap * Math.max(0, rows.length - 1),
        )
      : Math.max(0, ...rows.map(rowWidth));
    return content + reserved(section);
  }

  function partition(section: Section, row: string[], available: number) {
    const incoming = new Map<string, number>(),
      outgoing = new Map<string, number>();
    for (const e of section.links) {
      if (section.returns.has(e.id)) continue;
      incoming.set(e.end, (incoming.get(e.end) ?? 0) + 1);
      outgoing.set(e.start, (outgoing.get(e.start) ?? 0) + 1);
    }
    // Sums up to each position give the width of any part at once.
    const upTo = (value: (id: string) => number) => {
      const sums = [0];
      for (const [i, id] of row.entries()) sums.push(sums[i] + value(id));
      return sums;
    };
    const widths = upTo(widthOf),
      arriving = upTo((id) => incoming.get(id) ?? 0),
      leaving = upTo((id) => outgoing.get(id) ?? 0);
    const starts = evenParts(
      row.length,
      available,
      (from, to) =>
        widths[to] -
        widths[from] +
        gap * (to - from - 1) +
        lane * (arriving[row.length] - arriving[to] + leaving[from]),
    );
    return starts?.map((from, i) => row.slice(from, starts[i + 1]));
  }
  function visit(section: Section, width: number): boolean {
    const available = width - reserved(section);
    const across = horizontal(section.direction);
    for (const row of section.rows) {
      const total = across ? contentWidth(section) : rowWidth(row);
      if (!across && row.length > 1 && total > available) {
        const parts = partition(section, row, available);
        if (parts) {
          const order = parts.reduceRight((below, part) =>
            interleave(part, below),
          );
          for (const [i, id] of order.entries()) columns.set(id, i);
          for (const [i, part] of parts.slice(1).entries())
            for (const [j, start] of parts[i].entries())
              bounds.push({
                id: `${prefix}-bound-${bounds.length}`,
                start,
                end: part[Math.min(j, part.length - 1)],
                minLength: 1,
                ranksOnly: true,
              });
          return true;
        }
      }
      for (const id of row) {
        const child = levels.get(id);
        if (child && visit(child, available - total + widthOf(id) - 2 * margin))
          return true;
      }
    }
    return false;
  }
  // A division pushes the boxes below into further ranks, which can be too
  // wide in turn. The bound only guards against a chart that never settles.
  for (let i = 0; i < 12; i++) {
    const root = levels.get(undefined);
    if (!root || !visit(root, options.paperWidth - 2 * margin)) break;
    levels = sections(items, measured.edges, direction, bounds);
  }
  if (!bounds.length) return;

  const divided = new Set(
    bounds.map(
      (bound) => data.nodes.find((n) => n.id === bound.start)?.parentId,
    ),
  );
  const nodes = new Map(data.nodes.map((n) => [n.id, n]));
  const passages: (OfficialNode & { column: number })[] = [];
  const split = new Map<string, OfficialEdge[]>();
  for (const [parent, section] of levels) {
    if (![...divided].some((id) => (id ?? undefined) === parent)) continue;
    const rank = new Map(
      section.rows.flatMap((row, i) => row.map((id) => [id, i] as const)),
    );
    for (const link of section.links) {
      const from = rank.get(link.start) ?? 0,
        to = rank.get(link.end) ?? 0;
      const edge = data.edges.find((e) => e.id === link.id);
      if (!edge || section.returns.has(link.id) || to - from < 2) continue;
      const stops: string[] = [];
      for (let i = from + 1; i < to; i++) {
        const id = `${prefix}-${passages.length}`;
        stops.push(id);
        // Above its own row a box is awaited in its column, below it leaves
        // from there.
        const column =
          columns.get(link.end) ?? columns.get(link.start) ?? passages.length;
        passages.push({ id, passage: true, parentId: parent, column });
      }
      split.set(
        edge.id,
        [...stops, edge.end ?? ""].map((end, i) => {
          const first = i === 0,
            last = i === stops.length;
          return {
            ...edge,
            id: last ? edge.id : `${prefix}-edge-${edge.id}-${i}`,
            start: first ? edge.start : stops[i - 1],
            end,
            minlen: 1,
            arrowTypeStart: first ? edge.arrowTypeStart : "none",
            arrowTypeEnd: last ? edge.arrowTypeEnd : "none",
            label: last ? edge.label : undefined,
          };
        }),
      );
    }
  }
  const position = (node: OfficialNode & { column?: number }) =>
    node.column ?? columns.get(node.id) ?? -1;
  return {
    ...data,
    nodes: [...nodes.values(), ...passages].sort(
      (a, b) => position(a) - position(b),
    ),
    edges: data.edges.flatMap((edge) => split.get(edge.id) ?? [edge]),
    rankBounds: bounds,
  };
}

/** Puts every edge back in one piece and removes the room it passed through. */
export function joinPassages(
  layout: PrintLayout,
  data: OfficialGraph,
): PrintLayout {
  const order = new Map(data.nodes.map((n, i) => [n.id, i]));
  const kept = <T extends { id: string }>(list: T[]) =>
    list
      .filter(({ id }) => order.has(id))
      .sort((a, b) => (order.get(a.id) ?? 0) - (order.get(b.id) ?? 0));
  const incoming = new Map(layout.edges.map((e) => [e.end, e]));
  const placed = new Map(layout.edges.map((e) => [e.id, e]));
  const edges = data.edges.flatMap((edge): PlacedEdge[] => {
    const last = placed.get(edge.id);
    if (!last) return [];
    const parts = [last];
    while (!order.has(parts[0].start)) {
      const previous = incoming.get(parts[0].start);
      if (!previous) return [];
      parts.unshift(previous);
    }
    if (parts.length === 1) return parts;
    const [first] = parts;
    // A passage leads straight across the row.
    const straight = parts.slice(1).every((part, i) => {
      const [from] = part.points,
        to = parts[i].points.at(-1);
      return to && Math.abs(from.x - to.x) < 0.001;
    });
    if (!straight) return [];
    return [
      {
        ...last,
        start: first.start,
        arrowStart: first.arrowStart,
        startMarkerInset: first.startMarkerInset,
        minLength: edge.minlen ?? 1,
        points: simplify(parts.flatMap((part) => part.points)),
      },
    ];
  });
  const joined = {
    ...layout,
    nodes: kept(layout.nodes),
    groups: kept(layout.groups),
    edges,
  };
  const [problem] = geometryIssues(joined);
  if (problem || edges.length !== data.edges.length)
    throw new PaperLayoutError(
      "geometry-conflict",
      problem?.subject ?? "edges",
      "分けた段の間に辺を通す余白がありません。",
    );
  return joined;
}
