import { expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { center, segmentHits, segments } from "../../src/layout/geometry";
import { alignMergeRails } from "../../src/layout/merge-rails";
import { route } from "../../src/layout/router";
import {
  type Direction,
  horizontal,
  type MeasuredGraph,
  type PaperLayoutOptions,
  type PlacedEdge,
} from "../../src/layout/types";
import { options } from "./settings";

const fixture: { measured: MeasuredGraph; options: PaperLayoutOptions } =
  await Bun.file(
    new URL("../../fixtures/layout/field-notes-a5.json", import.meta.url),
  ).json();

function rail(edge: PlacedEdge, axis: "x" | "y") {
  expect(edge.points, edge.id).toHaveLength(4);
  expect(edge.points[1][axis]).toBeCloseTo(edge.points[2][axis], 9);
  return edge.points[1][axis];
}

test("同じ特集に合流する実線と破線をグループの間の同じ高さで曲げる", () => {
  const chart = placeGraph(fixture.measured, fixture.options);
  const incoming = chart.edges.filter((e) => e.end === "outline");
  const [left, middle, right] = ["coast", "woods", "excerpt"].map((start) => {
    const e = incoming.find((e) => e.start === start);
    if (!e) throw new Error("合流辺がありません。");
    return e;
  });
  const [gather, publish] = chart.groups;
  const y = rail(left, "y");
  expect(rail(right, "y")).toBeCloseTo(y, 8);
  expect(y - gather.y - gather.height).toBeGreaterThan(4);
  expect(publish.y - y).toBeGreaterThan(4);
  expect(middle.points).toHaveLength(2);
  expect(middle.points[0].x).toBeCloseTo(middle.points[1].x, 8);
  expect(right.stroke).toBe("dotted");
  const box = right.labelBox;
  if (!box) throw new Error("比較記事の注記がありません。");
  expect(center(box).x).toBeCloseTo(right.points[0].x, 8);
  expect(box.y - gather.y - gather.height).toBeGreaterThan(2);
  expect(y - box.y - box.height).toBeGreaterThan(2);
  expect(geometryIssues(chart)).toEqual([]);
});

function threeWay(direction: Direction, blocked = false) {
  const graph = makeMeasuredGraph(
    {
      direction,
      nodes: [
        "left",
        "center",
        "right",
        "next",
        ...(blocked ? ["obstacle"] : []),
      ].map((id) => ({ id })),
      edges: ["left", "center", "right"].map((start) => ({
        id: start,
        start,
        end: "next",
        arrowTypeEnd: "arrow_point",
        ...(start === "right" ? { label: "条件", pattern: "dotted" } : {}),
      })),
    },
    options,
    (t, f) => t.length * f.size,
  );
  const across = horizontal(direction),
    backwards = direction === "BT" || direction === "RL";
  const nodes = graph.nodes.map((n, i) => {
    const cross = [50, 150, 250, 150, 89][i];
    let along = [50, 50, 70, 215, 135][i];
    if (backwards) along = 300 - along;
    const crossSize = i === 4 ? 28 : 50;
    const alongSize = i === 4 ? 138 : 30;
    return {
      ...n,
      x: across ? along - alongSize / 2 : cross - crossSize / 2,
      y: across ? cross - crossSize / 2 : along - alongSize / 2,
      width: across ? alongSize : crossSize,
      height: across ? crossSize : alongSize,
    };
  });
  const edges = route(
    graph.edges,
    {
      width: 300,
      height: 300,
      groups: [],
      nodes,
      tracks: new Map(),
      directions: new Map(graph.edges.map((e) => [e.id, direction])),
    },
    options,
  );
  return { edges, nodes };
}

test.each(["TB", "BT", "LR", "RL"] as const)(
  "%sの合流も向きと注記を保ち、左右の折れを同じ段に置く",
  (direction) => {
    const {
      edges: [left, middle, right],
    } = threeWay(direction);
    const axis = horizontal(direction) ? "x" : "y";
    const cross = horizontal(direction) ? "y" : "x";
    expect(rail(left, axis)).toBeCloseTo(rail(right, axis), 8);
    expect(middle.points).toHaveLength(2);
    expect(middle.points[0][cross]).toBeCloseTo(middle.points[1][cross], 8);
    const box = right.labelBox;
    if (!box) throw new Error("条件の注記がありません。");
    expect(center(box)[cross]).toBeCloseTo(right.points[0][cross], 8);
    expect(
      right.points[0][axis] < right.points[right.points.length - 1][axis],
    ).toBe(direction === "TB" || direction === "LR");
  },
);

test("片側の通路が塞がっていれば、別々に迂回しても辺と文字をすべて残す", () => {
  const { edges, nodes } = threeWay("TB", true);
  const blocker = nodes.find((n) => n.id === "obstacle");
  if (!blocker) throw new Error("障害物がありません。");
  expect(edges).toHaveLength(3);
  expect(edges[2].labelBox).toBeDefined();
  for (const edge of edges) {
    for (const [a, b] of segments(edge.points)) {
      expect(segmentHits(a, b, blocker)).toBe(false);
    }
  }
});

test("既に同じ段で折れる合流と戻り辺の経路を保存する", () => {
  const { edges, nodes } = threeWay("TB");
  const directions = new Map(edges.map((e) => [e.id, "TB" as const]));
  const fixed = structuredClone(edges);
  alignMergeRails(edges, nodes, [], directions, new Set(), options);
  expect(edges).toEqual(fixed);
  const right = edges[2];
  for (const p of right.points.slice(1, 3)) p.y += 13;
  const withReturn = structuredClone(edges);
  alignMergeRails(edges, nodes, [], directions, new Set([right.id]), options);
  expect(edges).toEqual(withReturn);
});

test("左右の通路の空きが異なる高さにしかなければ元の両経路を保持する", () => {
  const { edges, nodes } = threeWay("TB");
  for (const p of edges[0].points.slice(1, 3)) p.y = 118;
  for (const p of edges[2].points.slice(1, 3)) p.y = 174;
  const bars = [
    { ...nodes[0], id: "westWall", x: 78, y: 140, width: 24, height: 94 },
    { ...nodes[0], id: "eastWall", x: 195, y: 45, width: 20, height: 110 },
  ];
  const before = structuredClone(edges);
  alignMergeRails(
    edges,
    [...nodes, ...bars],
    [],
    new Map(),
    new Set(),
    options,
  );
  expect(edges).toEqual(before);
  for (const edge of edges)
    for (const [a, b] of segments(edge.points))
      for (const bar of bars) expect(segmentHits(a, b, bar)).toBe(false);
});

test("矢頭側に置いた注記は同段化後もその縦線上で読める", () => {
  const { edges, nodes } = threeWay("TB");
  const [left, , right] = edges;
  const box = right.labelBox;
  if (!box) throw new Error("条件の注記がありません。");
  const last = right.points[3];
  Object.assign(box, {
    x: last.x - box.width / 2,
    y: last.y - box.height - 15,
  });
  for (const p of right.points.slice(1, 3)) p.y -= 15;
  expect(rail(left, "y")).not.toBeCloseTo(rail(right, "y"), 5);
  alignMergeRails(edges, nodes, [], new Map(), new Set(), options);
  expect(rail(left, "y")).toBeCloseTo(rail(right, "y"), 8);
  const moved = right.labelBox;
  if (!moved) throw new Error("注記が消えました。");
  expect(center(moved).x).toBeCloseTo(last.x, 8);
  expect(moved.y - rail(right, "y")).toBeGreaterThan(2);
  expect(last.y - moved.y - moved.height).toBeGreaterThan(5);
});
