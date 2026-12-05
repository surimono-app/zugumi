import { expect, test } from "bun:test";
import specimen from "../../fixtures/layout/bypass-a5.json";
import mixedPorts from "../../fixtures/layout/mixed-ports-a5.json";
import nestedRoute from "../../fixtures/layout/nested-route-a5.json";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { segments } from "../../src/layout/geometry";
import { route } from "../../src/layout/router";
import type {
  MeasuredGraph,
  PaperLayoutOptions,
  Point,
} from "../../src/layout/types";

function crossings(edges: { points: Point[] }[]) {
  let total = 0;
  for (const [i, edge] of edges.entries())
    for (const other of edges.slice(i + 1))
      for (const [a, b] of segments(edge.points))
        for (const [c, d] of segments(other.points)) {
          const vertical = a.x === b.x;
          if (vertical === (c.x === d.x)) continue;
          const [h, k, p, q] = vertical ? [c, d, a, b] : [a, b, c, d];
          if (
            p.x > Math.min(h.x, k.x) + 0.001 &&
            p.x < Math.max(h.x, k.x) - 0.001 &&
            h.y > Math.min(p.y, q.y) + 0.001 &&
            h.y < Math.max(p.y, q.y) - 0.001
          )
            total++;
        }
  return total;
}

test("A5の申込経路は短絡する2辺に紙面の上下を使い、工程と接続口が密集するのを避ける", () => {
  const graph = specimen.graph as MeasuredGraph;
  const options = specimen.options as PaperLayoutOptions;
  const chart = placeGraph(graph, options);
  expect(chart.width).toBeLessThanOrEqual(options.paperWidth);
  expect(chart.height).toBeLessThanOrEqual(options.paperHeight);
  expect(geometryIssues(chart)).toEqual([]);
  expect(crossings(chart.edges)).toBe(0);
  expect(chart.edges.reduce((n, e) => n + e.points.length - 2, 0)).toBeLessThan(
    16,
  );
  const shortcut = chart.edges.find((e) => e.start === "N0" && e.end === "N3");
  const condition = chart.edges.find((e) => e.start === "N1" && e.end === "N4");
  expect(chart.edges.find((e) => e.stroke === "thick")?.points).toHaveLength(2);
  expect(shortcut?.arrowStart).toBe("arrow_point");
  expect(shortcut?.arrowEnd).toBe("arrow_point");
  expect(condition?.label?.lines.join("")).toBe("通常");
  expect(condition?.labelBox).toBeDefined();
});

test("左右の箱幅が異なる分岐でも、菱形の面内で両方の行き先の軸を使う", () => {
  const options = specimen.options as PaperLayoutOptions;
  const graph = makeMeasuredGraph(
    {
      nodes: [
        { id: "choice", shape: "diamond" },
        { id: "coast" },
        { id: "woods" },
      ],
      edges: ["coast", "woods"].map((id) => ({
        id,
        start: "choice",
        end: id,
        label: id === "coast" ? "海辺" : "林",
        arrowTypeEnd: "arrow_point",
      })),
    },
    options,
    (v, f) => v.length * f.size,
  );
  const boxes = [
    { x: 10, y: 10, width: 216, height: 48 },
    { x: 8, y: 112, width: 108, height: 24 },
    { x: 130, y: 112, width: 96, height: 24 },
  ];
  const chart = route(
    graph.edges,
    {
      width: 250,
      height: 180,
      nodes: graph.nodes.map((n, i) => ({ ...n, ...boxes[i] })),
      groups: [],
      tracks: new Map(),
      directions: new Map(),
    },
    options,
  );
  expect(chart.map((e) => e.points.length)).toEqual([2, 2]);
});

test("全体LR・枠内RLの同一面で入出力が交差したとき、接続先を保って矢印と×印を読み分けられる", () => {
  const graph = mixedPorts.graph as MeasuredGraph;
  const chart = placeGraph(graph, mixedPorts.options as PaperLayoutOptions);
  expect(crossings(chart.edges)).toBe(0);
  expect(geometryIssues(chart)).toEqual([]);
  expect(
    chart.edges.map((e) => [e.id, e.start, e.end, e.arrowStart, e.arrowEnd]),
  ).toEqual(
    graph.edges.map((e) => [e.id, e.start, e.end, e.arrowStart, e.arrowEnd]),
  );
});

test("幅を使い切った入れ子のA5原稿は箱の寸法と横位置を固定して上下の余白に配線する", () => {
  const graph = nestedRoute.graph as MeasuredGraph;
  const options = nestedRoute.options as PaperLayoutOptions;
  const chart = placeGraph(graph, options);
  expect(crossings(chart.edges)).toBe(0);
  expect(geometryIssues(chart)).toEqual([]);
  expect(chart.width).toBeLessThanOrEqual(options.paperWidth);
  expect(chart.height).toBeLessThanOrEqual(options.paperHeight);
  expect(chart.height).toBeGreaterThan(280);
  const x = Object.fromEntries(
    chart.nodes.map((n) => [n.id, Number(n.x.toFixed(1))]),
  );
  expect(x).toEqual({
    N0: 19.3,
    N1: 93.6,
    N2: 201.5,
    N3: 357.5,
    N4: 404.2,
    N5: 364.4,
  });
  expect(chart.nodes.map((n) => [n.id, n.width, n.height]).sort()).toEqual(
    graph.nodes.map((n) => [n.id, n.width, n.height]).sort(),
  );
});
