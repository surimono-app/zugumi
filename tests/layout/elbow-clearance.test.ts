import { expect, test } from "bun:test";
import { separateElbows } from "../../src/layout/elbow-clearance";
import type { PlacedEdge, PrintLayout } from "../../src/layout/types";
import { options } from "./settings";

function edge(
  id: string,
  points: number[][],
  stroke: PlacedEdge["stroke"] = "normal",
): PlacedEdge {
  return {
    id,
    start: `${id}a`,
    end: `${id}b`,
    arrowStart: "none",
    arrowEnd: "none",
    stroke,
    minLength: 1,
    points: points.map(([x, y]) => ({ x, y })),
  };
}

function layout(edges: PlacedEdge[]): PrintLayout {
  return {
    direction: "TB",
    markerSize: 5,
    nodes: [],
    groups: [],
    width: 100,
    height: 100,
    edges,
  };
}

for (const offset of [0, 0.88]) {
  test(`別々の曲がり角を線幅で判定して離す（中心間 ${offset} px）`, () => {
    const a = edge(
      "one",
      [
        [20, 10],
        [20, 40],
        [40, 40],
        [40, 80],
      ],
      "thick",
    );
    const b = edge(
      "two",
      [
        [80, 40 + offset],
        [40, 40 + offset],
        [40, 20],
        [60, 20],
      ],
      "thick",
    );
    const chart = layout([a, b]);
    const ends = chart.edges.map((e) => [e.points[0], e.points.at(-1)]);
    separateElbows(chart, options);
    const p = a.points[2],
      q = b.points[1];
    expect(Math.hypot(p.x - q.x, p.y - q.y)).toBeGreaterThan(2);
    expect(chart.edges.map((e) => e.points.length)).toEqual([4, 4]);
    expect(chart.edges.map((e) => [e.points[0], e.points.at(-1)])).toEqual(
      ends,
    );
  });
}

test("同じ端点での分岐と直線同士の通常の交差を曲がり角に数えない", () => {
  const chart = layout([
    edge("fan-a", [
      [40, 40],
      [70, 40],
      [70, 80],
    ]),
    edge("fan-b", [
      [40, 40],
      [40, 70],
      [80, 70],
    ]),
    edge("straight", [
      [10, 50],
      [90, 50],
    ]),
  ]);
  const original = structuredClone(chart);
  separateElbows(chart, options);
  expect(chart).toEqual(original);
});

test("固定ラベルの入口や出口を動かさない", () => {
  const a = edge("a", [
    [20, 20],
    [20, 40],
    [40, 40],
    [40, 80],
  ]);
  const b = edge("b", [
    [80, 40],
    [40, 40],
    [40, 20],
    [60, 20],
  ]);
  a.labelBox = { x: 22, y: 35, width: 10, height: 10 };
  b.labelBox = { x: 50, y: 35, width: 10, height: 10 };
  const chart = layout([a, b]),
    original = structuredClone(chart);
  separateElbows(chart, options);
  expect(chart).toEqual(original);
});
