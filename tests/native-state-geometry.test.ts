import { expect, test } from "bun:test";
import { stateLayoutAlternativeEligible } from "../src/native-state";
import {
  safeStateAlternative,
  stateGeometryCounts,
} from "../src/native-state-geometry";

const box = (left: number, top: number, key: string) => ({
  key,
  left,
  top,
  right: left + 20,
  bottom: top + 20,
});
const point = (x: number, y: number) => ({ x, y });
const nodes = [
  box(0, 0, "A"),
  box(100, 0, "B"),
  box(0, 100, "C"),
  box(100, 100, "D"),
];
const edge = (id: string, points: { x: number; y: number }[]) => ({
  id,
  points,
  style: "arrow-solid",
});
const base = [
  edge("ab", [point(20, 10), point(100, 10)]),
  edge("cd", [point(20, 110), point(100, 110)]),
];

test("状態の候補は平坦で小さな原稿に限り、注記・入れ子・過大入力を保つ", () => {
  expect(
    stateLayoutAlternativeEligible(
      'stateDiagram-v2\ndirection LR\nstate "受付" as A\nA --> B',
    ),
  ).toBe(true);
  for (const s of [
    "stateDiagram-v2\nstate S {\nA --> B\n}",
    "stateDiagram-v2\nnote right of A : 注記",
    "stateDiagram-v2\n" +
      Array.from({ length: 33 }, (_, i) => `A${i} --> A${i + 1}`).join("\n"),
    `stateDiagram-v2\n%%${"x".repeat(8192)}`,
  ])
    expect(stateLayoutAlternativeEligible(s)).toBe(false);
});

test("平行した接続は交差せず、端点の意味は座標移動に依存しない", () => {
  const a = stateGeometryCounts({ nodes, edges: base });
  expect(a.complete).toBe(true);
  expect(a.edgeCrossings).toBe(0);
  expect(a.edgeNodeCrossings).toBe(0);
  const moved = stateGeometryCounts({
    nodes: nodes.map((n) => ({ ...n, left: n.left + 5, right: n.right + 5 })),
    edges: base.map((e) => ({
      ...e,
      points: e.points.map((p) => ({ ...p, x: p.x + 5 })),
    })),
  });
  expect(moved.signature).toBe(a.signature);
  expect(safeStateAlternative(a, moved)).toBe(true);
});

test("交差した二本と無関係な図形の貫通を検出して拒否する", () => {
  const old = stateGeometryCounts({ nodes, edges: base });
  const crossing = stateGeometryCounts({
    nodes,
    edges: [
      edge("ab", [point(20, 20), point(100, 100)]),
      edge("cd", [point(20, 100), point(100, 20)]),
    ],
  });
  expect(crossing.edgeCrossings).toBe(1);
  expect(safeStateAlternative(old, crossing)).toBe(false);
  const blocked = stateGeometryCounts({
    nodes: [...nodes, box(50, 0, "obstacle")],
    edges: base,
  });
  expect(blocked.edgeNodeCrossings).toBe(1);
  expect(safeStateAlternative(old, blocked)).toBe(false);
});

test("交差以外でも端点の反転・矢頭・線種・図形・重なり・未計測を拒否する", () => {
  const old = stateGeometryCounts({ nodes, edges: base });
  for (const changed of [
    stateGeometryCounts({
      nodes,
      edges: [{ ...base[0], points: [...base[0].points].reverse() }, base[1]],
    }),
    stateGeometryCounts({
      nodes,
      edges: [{ ...base[0], style: "arrow-dashed" }, base[1]],
    }),
    { ...old, nodeOverlaps: 1 },
    { ...old, complete: false },
    { ...old, signature: `${old.signature}changed` },
  ])
    expect(safeStateAlternative(old, changed)).toBe(false);
});

test("無効座標・無所属端点・曖昧な端点・検査上限を安全側で退ける", () => {
  for (const input of [
    { nodes, edges: [edge("bad", [point(20, 10), point(NaN, 10)])] },
    { nodes, edges: [edge("bad", [point(40, 40), point(80, 40)])] },
    { nodes: [...nodes, nodes[0]], edges: base },
    {
      nodes,
      edges: Array.from({ length: 33 }, (_, i) => ({
        ...base[0],
        id: String(i),
      })),
    },
  ])
    expect(stateGeometryCounts(input).complete).toBe(false);
});

test("サンプリング点上の交差と共線の重なりを見落とさない", () => {
  const crossing = stateGeometryCounts({
    nodes,
    edges: [
      edge("ad", [point(20, 20), point(60, 60), point(100, 100)]),
      edge("cb", [point(20, 100), point(60, 60), point(100, 20)]),
    ],
  });
  expect(crossing.edgeCrossings).toBe(1);
  const overlap = stateGeometryCounts({
    nodes,
    edges: [
      base[0],
      edge("again", [point(20, 10), point(60, 10), point(100, 10)]),
    ],
  });
  expect(overlap.edgeCrossings).toBe(1);
});

test("共通の終点は交差として数えず、途中で合う線とは区別する", () => {
  const touching = stateGeometryCounts({
    nodes,
    edges: [
      base[0],
      edge("cb", [point(20, 110), point(60, 60), point(100, 10)]),
    ],
  });
  expect(touching.complete).toBe(true);
  expect(touching.edgeCrossings).toBe(0);
});
