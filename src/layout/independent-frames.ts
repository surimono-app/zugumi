import { geometryIssues } from "./geometry";
import { margin, svgBudget } from "./hierarchy";
import { printedInkBounds } from "./place";
import type {
  PaperLayoutOptions,
  PlacedEdge,
  PlacedGroup,
  PlacedNode,
  Point,
  PrintLayout,
} from "./types";

interface FrameContents {
  id: string;
  groups: PlacedGroup[];
  nodes: PlacedNode[];
  edges: PlacedEdge[];
}

/** A panel can move as a whole only if every shape and every end of each
 * connector belongs to one outer frame. Nested frames move with their owner. */
function independentPanels(chart: PrintLayout) {
  const roots = chart.groups.filter((g) => !g.parent);
  if (roots.length < 2) return;
  const frames = new Map(chart.groups.map((g) => [g.id, g]));
  const panels = new Map<string, FrameContents>(
    roots.map((g) => [g.id, { id: g.id, groups: [], nodes: [], edges: [] }]),
  );
  const owner = new Map<string, FrameContents>();
  function panelFor(id: string): FrameContents | undefined {
    const known = owner.get(id) ?? panels.get(id);
    if (known) return known;
    const parent = frames.get(id)?.parent;
    if (!parent) return;
    const panel = panelFor(parent);
    if (panel) owner.set(id, panel);
    return panel;
  }
  for (const frame of chart.groups) panelFor(frame.id)?.groups.push(frame);
  for (const node of chart.nodes) {
    const panel = node.parent && panelFor(node.parent);
    if (!panel) return;
    panel.nodes.push(node);
    owner.set(node.id, panel);
  }
  for (const edge of chart.edges) {
    const panel = owner.get(edge.start);
    if (!panel || owner.get(edge.end) !== panel) return;
    panel.edges.push(edge);
  }
  return [...panels.values()];
}

export function arrangeIndependentFrames(
  chart: PrintLayout,
  options: PaperLayoutOptions,
): PrintLayout {
  if (
    options.paperFold !== "auto" ||
    options.paperFoldLanes !== undefined ||
    chart.fold
  )
    return chart;
  const width = svgBudget(options.paperWidth),
    height = svgBudget(options.paperHeight);
  if (chart.width <= width && chart.height <= height) return chart;
  const panels = independentPanels(chart);
  if (!panels) return chart;
  const rows = chart.width / width >= chart.height / height;
  const budget = rows ? width : height,
    crossBudget = rows ? height : width;
  const gap = Math.max(2 * margin, options.node.size * 1.5);
  const parts = panels
    .map((panel) => {
      const ink = printedInkBounds(
        { ...panel, markerSize: chart.markerSize },
        options,
      );
      const w = ink.right - ink.left,
        h = ink.bottom - ink.top;
      return { panel, ink, along: rows ? w : h, across: rows ? h : w };
    })
    .sort((a, b) => (rows ? a.ink.left - b.ink.left : a.ink.top - b.ink.top));

  const lanes: { parts: typeof parts; along: number; across: number }[] = [];
  for (const part of parts) {
    if (
      part.along + 2 * margin > budget ||
      part.across + 2 * margin > crossBudget
    )
      return chart;
    let lane = lanes.at(-1);
    if (!lane || lane.along + gap + part.along + 2 * margin > budget) {
      lane = { parts: [], along: 0, across: 0 };
      lanes.push(lane);
    }
    lane.along += (lane.parts.length ? gap : 0) + part.along;
    lane.across = Math.max(lane.across, part.across);
    lane.parts.push(part);
  }
  const packedAcross =
    lanes.reduce((sum, lane) => sum + lane.across, 0) +
    (lanes.length - 1) * gap;
  if (packedAcross + 2 * margin > crossBudget) return chart;
  const packedAlong = Math.max(...lanes.map((l) => l.along));
  const shift = new Map<string, Point>();
  // A bottom-up manuscript starts at the lower panel, a right-to-left
  // manuscript at the right panel. The flow inside each frame is untouched.
  const reverse = rows ? chart.direction === "BT" : chart.direction === "RL";
  let across = margin;
  for (const lane of reverse ? [...lanes].reverse() : lanes) {
    let along = margin + (packedAlong - lane.along) / 2;
    for (const part of lane.parts) {
      const middle = across + (lane.across - part.across) / 2;
      const delta = {
        x: (rows ? along : middle) - part.ink.left,
        y: (rows ? middle : along) - part.ink.top,
      };
      for (const item of [...part.panel.nodes, ...part.panel.groups])
        shift.set(item.id, delta);
      along += part.along + gap;
    }
    across += lane.across + gap;
  }
  function move<T extends Point>(point: T, id: string): T {
    const d = shift.get(id);
    if (!d) return point;
    return { ...point, x: point.x + d.x, y: point.y + d.y };
  }
  const result: PrintLayout = {
    ...chart,
    width: 2 * margin + (rows ? packedAlong : packedAcross),
    height: 2 * margin + (rows ? packedAcross : packedAlong),
    frameArrangement: {
      frames: parts.length,
      lanes: lanes.length,
      axis: rows ? "rows" : "columns",
    },
    groups: chart.groups.map((g) => ({
      ...move(g, g.id),
      headingBox: move(g.headingBox, g.id),
    })),
    nodes: chart.nodes.map((n) => move(n, n.id)),
    edges: chart.edges.map((e) => ({
      ...e,
      points: e.points.map((p) => move(p, e.start)),
      ...(e.labelBox ? { labelBox: move(e.labelBox, e.start) } : {}),
    })),
  };
  return geometryIssues(result).length ? chart : result;
}
