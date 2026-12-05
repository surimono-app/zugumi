// Test-only browser entry. Explore condensed layouts of the generated A5
// exceptions with the actual Mermaid graph and the exact installed fonts.
import { makeMeasuredGraph } from "../src/layout/graph";
import {
  canvasMeasure,
  measuredTextCache,
  measureLabel,
} from "../src/layout/measure";
import { pack } from "../src/layout/packing";
import { nodeStrokeExtents } from "../src/layout/rhythm";
import type { MeasuredGraph, OfficialGraph } from "../src/layout/types";
import { paperPreset } from "../src/paper";
import { settings } from "../src/request";
import { type FontMap, resolveTheme } from "../src/theme";

function inspect(raw: OfficialGraph, theme: unknown, fonts: FontMap<string>) {
  const preset = resolveTheme(theme);
  if (!preset.ok) throw new Error("テーマを解決できません。");
  const options = settings(preset.value, fonts, paperPreset("A5")).layout;
  const measure = measuredTextCache(canvasMeasure(document));
  const original = makeMeasuredGraph(raw, options, measure);
  const nodes = original.nodes.map((n) => [n]),
    edges = original.edges.map((e) => [e]);
  const captions = new Map(raw.edges.map((e) => [e.id, e.label ?? ""]));
  const max = Math.ceil(
    Math.max(
      ...nodes.map(([n]) => n.width),
      ...edges.map(([e]) => e.label?.width ?? 0),
    ),
  );
  const step = 0.25;
  for (let width = 1; width <= max; width += step) {
    const limits = new Map(original.nodes.map((n) => [n.id, width]));
    const trial = makeMeasuredGraph(raw, options, measure, limits);
    for (const [index, node] of trial.nodes.entries()) {
      if (
        !nodes[index].some(
          (n) =>
            Math.abs(n.width - node.width) < 0.001 &&
            Math.abs(n.height - node.height) < 0.001,
        )
      )
        nodes[index].push(node);
    }
    for (const [index, e] of original.edges.entries()) {
      if (!e.label) continue;
      const label = measureLabel(
        captions.get(e.id) ?? "",
        options.edge,
        Math.max(options.edge.size, width),
        measure,
      );
      if (
        !edges[index].some(
          (other) =>
            other.label &&
            Math.abs(other.label.width - label.width) < 0.001 &&
            Math.abs(other.label.height - label.height) < 0.001,
        )
      )
        edges[index].push({ ...e, label });
    }
  }

  const variants = [...nodes, ...edges];
  const combinations = variants.reduce((n, items) => n * items.length, 1);
  if (combinations > 25000)
    throw Error("この個別分析の組合せ上限を超えています。");
  const selection = variants.map(() => 0);
  const least = [Infinity, Infinity];
  const best: (null | object)[] = [null, null];
  for (let run = 0; run < combinations; run++) {
    const graph: MeasuredGraph = {
      ...original,
      nodes: nodes.map((variants, i) => variants[selection[i]]),
      edges: edges.map((variants, i) => variants[selection[nodes.length + i]]),
    };
    for (const [index, balanced] of [true, false].entries()) {
      // No optional rank spacing, side lanes, frame padding or height expansion.
      // Compare the span of the actual painted shapes before placing connectors.
      const p = pack(graph, options, 0, balanced, 0, 0);
      let left = Infinity,
        right = -Infinity;
      for (const item of [...p.nodes, ...p.groups]) {
        const dx =
          "shape" in item
            ? nodeStrokeExtents(item).x
            : item.paint.strokeWidth / 2;
        left = Math.min(left, item.x - dx);
        right = Math.max(right, item.x + item.width + dx);
      }
      const span = right - left;
      if (span < least[index]) {
        least[index] = span;
        best[index] = {
          nodes: Object.fromEntries(
            graph.nodes.map((n) => [n.id, n.label.lines]),
          ),
          captions: Object.fromEntries(
            graph.edges
              .filter((e) => e.label)
              .map((e) => [e.id, e.label?.lines]),
          ),
        };
      }
    }
    for (let i = 0; i < selection.length; i++) {
      selection[i]++;
      if (selection[i] < variants[i].length) break;
      selection[i] = 0;
    }
  }
  return {
    paperWidthPx: options.paperWidth,
    measurementStepPx: step,
    combinations,
    nodeVariants: nodes.map((list) => [list[0].id, list.length]),
    edgeVariants: edges.map((list) => [list[0].id, list.length]),
    smallestShapeSpanPx: { balanced: least[0], centered: least[1] },
    exampleBreaksForMinimum: { balanced: best[0], centered: best[1] },
  };
}
Object.assign(globalThis, { inspectOverflowWraps: inspect });
