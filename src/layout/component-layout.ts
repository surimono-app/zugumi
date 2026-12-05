import { routingQuality } from "./bypass-lanes";
import { translateBody } from "./fold-lanes";
import { geometryIssues } from "./geometry";
import { svgBudget } from "./hierarchy";
import { wrappingMetrics } from "./measure";
import {
  type OfficialGraph,
  PaperLayoutError,
  type PaperLayoutOptions,
  type Point,
  type PrintLayout,
  type TextMeasure,
} from "./types";

/** A group and all of its descendants travel together, even if no edge
 * connects two of its children. Every real edge puts its ends in one component. */
function splitComponents(raw: OfficialGraph): OfficialGraph[] {
  const parent = new Map(raw.nodes.map((n) => [n.id, n.id]));
  function root(id: string): string {
    const next = parent.get(id);
    if (next === undefined || next === id) return id;
    const representative = root(next);
    parent.set(id, representative);
    return representative;
  }
  for (const node of raw.nodes)
    if (node.parentId) parent.set(root(node.id), root(node.parentId));
  for (const edge of raw.edges)
    if (edge.start && edge.end) parent.set(root(edge.end), root(edge.start));
  const parts = new Map<string, OfficialGraph>();
  for (const node of raw.nodes) {
    const key = root(node.id);
    let graph = parts.get(key);
    if (!graph) {
      graph = { direction: raw.direction, nodes: [], edges: [] };
      parts.set(key, graph);
    }
    graph.nodes.push(node);
  }
  for (const edge of raw.edges)
    if (edge.start) parts.get(root(edge.start))?.edges.push(edge);
  return [...parts.values()];
}

type Size = Pick<PrintLayout, "width" | "height">;
interface Shelf {
  start: number;
  end: number;
  along: number;
  across: number;
}
interface Arrangement extends Size {
  points: Point[];
  rows: boolean;
  lanes: number;
  score: number;
}

/** Minimum combined shelf height among contiguous partitions at this width.
 * Paper order is stable, so moving a service never reorders later services. */
function shelves(items: Size[], rows: boolean, limit: number, gap: number) {
  const cost = [0];
  const last: Shelf[] = [];
  for (let end = 1; end <= items.length; end++) {
    let along = 0,
      across = 0;
    cost[end] = Infinity;
    for (let start = end - 1; start >= 0; start--) {
      const item = items[start];
      along +=
        (rows ? item.width : item.height) + (start === end - 1 ? 0 : gap);
      if (along > limit) break;
      across = Math.max(across, rows ? item.height : item.width);
      const total = cost[start] + (start ? gap : 0) + across;
      if (total <= cost[end]) {
        cost[end] = total;
        last[end] = { start, end, along, across };
      }
    }
    if (!last[end]) return;
  }
  const result = [];
  for (let end = items.length; end > 0; end = last[end].start)
    result.push(last[end]);
  return result.reverse();
}

function arrangeShelves(
  items: Size[],
  paper: PaperLayoutOptions,
  direction: PrintLayout["direction"],
) {
  const width = svgBudget(paper.paperWidth),
    height = svgBudget(paper.paperHeight);
  // Each independent layout already carries its own outer ink margin.
  const gap = Math.max(4, paper.node.size * 0.6);
  const area = items.reduce((sum, item) => sum + item.width * item.height, 0);
  let best: Arrangement | undefined;
  for (const rows of [true, false]) {
    const limit = rows ? width : height;
    for (const fullness of [1, 0.84, 0.67]) {
      const packed = shelves(items, rows, limit * fullness, gap);
      if (!packed) continue;
      const along = Math.max(...packed.map((s) => s.along));
      const across =
        packed.reduce((sum, s) => sum + s.across, 0) +
        (packed.length - 1) * gap;
      const w = rows ? along : across,
        h = rows ? across : along;
      if (w > width || h > height) continue;
      const score =
        Math.abs(Math.log(w / width / (h / height))) +
        0.45 * (1 - area / (w * h)) +
        0.025 * (packed.length - 1);
      if (best && score >= best.score) continue;
      const points: Point[] = [];
      const reverseAlong = rows ? direction === "RL" : direction === "BT";
      const reverseAcross = rows ? direction === "BT" : direction === "RL";
      let rowStart = 0;
      for (const [index, lane] of packed.entries()) {
        const reverseLane =
          paper.paperFoldStyle === "snake" && index % 2 === 1
            ? !reverseAlong
            : reverseAlong;
        let offset = 0;
        for (let i = lane.start; i < lane.end; i++) {
          const item = items[i],
            span = rows ? item.width : item.height;
          const a = reverseLane ? along - offset - span : offset;
          const b = reverseAcross
            ? across - rowStart - (rows ? item.height : item.width)
            : rowStart;
          points.push(rows ? { x: a, y: b } : { x: b, y: a });
          offset += span + gap;
        }
        rowStart += lane.across + gap;
      }
      best = { width: w, height: h, points, rows, lanes: packed.length, score };
    }
  }
  return best;
}

function crampedNodes(layout: PrintLayout, raw: OfficialGraph) {
  const labels = new Map(raw.nodes.map((n) => [n.id, n.label ?? n.id]));
  let cramped = 0;
  for (const n of layout.nodes) {
    if (n.label.lines.length < 3) continue;
    const wrap = wrappingMetrics(labels.get(n.id) ?? n.id, n.label.lines);
    if (
      wrap.addedBreaks >= 2 &&
      2 * wrap.singleGlyphLines >= wrap.addedBreaks + 1
    )
      cramped++;
  }
  return cramped;
}

type Compose = (
  data: OfficialGraph,
  paper: PaperLayoutOptions,
  measure: TextMeasure,
) => PrintLayout;

export function arrangeComponents(
  normal: PrintLayout,
  raw: OfficialGraph,
  paper: PaperLayoutOptions,
  measure: TextMeasure,
  compose: Compose,
): PrintLayout {
  if (
    paper.paperFold !== "auto" ||
    paper.paperFoldLanes !== undefined ||
    normal.fold ||
    normal.frameArrangement ||
    raw.nodes.length < 2
  )
    return normal;
  const fits =
    normal.width <= svgBudget(paper.paperWidth) &&
    normal.height <= svgBudget(paper.paperHeight);
  if (
    fits &&
    (paper.paperFoldWhen === "overflow" ||
      !normal.nodes.some((n) => n.label.lines.length >= 3))
  )
    return normal;
  const parts = splitComponents(raw);
  if (parts.length < 2) return normal;
  const cramped = fits ? crampedNodes(normal, raw) : 0;
  if (fits && !cramped) return normal;
  const natural: PrintLayout[] = [];
  try {
    for (const part of parts)
      natural.push(
        compose(
          part,
          { ...paper, paperFold: "off", fillPaperHeight: false },
          measure,
        ),
      );
  } catch (error) {
    if (!(error instanceof PaperLayoutError)) throw error;
    return normal;
  }
  const arrangement = arrangeShelves(natural, paper, normal.direction);
  if (!arrangement) return normal;
  const nodes = new Map<string, PrintLayout["nodes"][number]>(),
    edges = new Map<string, PrintLayout["edges"][number]>(),
    groups = new Map<string, PrintLayout["groups"][number]>();
  for (const [i, part] of natural.entries()) {
    const { x, y } = arrangement.points[i];
    translateBody(part, x, y);
    for (const n of part.nodes) nodes.set(n.id, n);
    for (const e of part.edges) edges.set(e.id, e);
    for (const g of part.groups) {
      g.x += x;
      g.y += y;
      g.headingBox.x += x;
      g.headingBox.y += y;
      groups.set(g.id, g);
    }
  }
  const layout: PrintLayout = {
    ...normal,
    width: arrangement.width,
    height: arrangement.height,
    componentArrangement: {
      components: parts.length,
      lanes: arrangement.lanes,
      axis: arrangement.rows ? "rows" : "columns",
      style: paper.paperFoldStyle === "snake" ? "snake" : "return",
    },
    nodes: normal.nodes.map((n) => nodes.get(n.id) ?? n),
    groups: normal.groups.map((g) => groups.get(g.id) ?? g),
    edges: normal.edges.map((e) => edges.get(e.id) ?? e),
  };
  if (geometryIssues(layout).length) return normal;
  if (fits) {
    const before = routingQuality(normal.edges),
      after = routingQuality(layout.edges);
    if (
      crampedNodes(layout, raw) >= cramped ||
      after.crossings > before.crossings ||
      after.contacts > before.contacts
    )
      return normal;
  }
  return layout;
}
