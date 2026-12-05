import { expect, test } from "bun:test";
import { makeMeasuredGraph } from "../../src/layout";
import { geometryIssues, selfIntersects } from "../../src/layout/geometry";
import { diagramPorts, terminalPoints } from "../../src/layout/ports";
import { terminalApproach } from "../../src/layout/rhythm";
import { route } from "../../src/layout/router";
import {
  type Box,
  type Direction,
  horizontal,
  type OfficialGraph,
  type PaperLayoutOptions,
  printMarkerSize,
} from "../../src/layout/types";
import { options } from "./settings";

const measure = (text: string, font: { size: number }) =>
  Array.from(text).length * font.size;
const automatic = {
  ...options,
  fitPolicy: {
    mode: "auto",
    ptPerPx: 0.75,
    minBodyPt: 9,
    minEdgePt: 7.5,
    lockPadding: false,
    paginateHeight: false,
  },
} satisfies PaperLayoutOptions;

function orient(box: Box, direction: Direction, height: number): Box {
  const y =
    direction === "BT" || direction === "RL"
      ? height - box.y - box.height
      : box.y;
  return horizontal(direction)
    ? { x: y, y: box.x, width: box.height, height: box.width }
    : { ...box, y };
}

for (const direction of ["TB", "BT", "LR", "RL"] as const) {
  test(`${direction}: 重なる面の空きに直線を通し、保存・受付完了・配送通知の小さな横折れをなくす`, () => {
    const data: OfficialGraph = {
      direction,
      nodes: [
        "client",
        "edge",
        "order",
        "save",
        "worker",
        "done",
        "notify",
      ].map((id) => ({ id })),
      edges: [
        { id: "client-edge", start: "client", end: "edge" },
        { id: "edge-order", start: "edge", end: "order" },
        { id: "order-save", start: "order", end: "save" },
        { id: "save-done", start: "save", end: "done" },
        {
          id: "save-worker",
          start: "save",
          end: "worker",
          label: horizontal(direction) ? "通知" : "通知予定を取得",
          stroke: "dotted",
        },
        { id: "worker-notify", start: "worker", end: "notify" },
      ].map((edge) => ({ ...edge, arrowTypeEnd: "arrow_point" })),
    };
    const graph = makeMeasuredGraph(data, options, measure);
    const width = 147.441,
      height = 276.814;
    const boxes = [
      { x: 43, y: 7, width: 60, height: 23.28 },
      { x: 55, y: 50.08, width: 36, height: 23.28 },
      { x: 45.8, y: 93.16, width: 54.4, height: 23.28 },
      { x: 7, y: 136.24, width: 132, height: 23.28 },
      { x: 56.44, y: 203.453, width: 84, height: 23.28 },
      { x: 7, y: 246.533, width: 60, height: 23.28 },
      { x: 80.44, y: 246.533, width: 60, height: 23.28 },
    ];
    const nodes = graph.nodes.map((node, i) => ({
      ...node,
      ...orient(boxes[i], direction, height),
    }));
    const saved = JSON.stringify(nodes);
    const flat = horizontal(direction);
    const packed = {
      nodes,
      groups: [],
      width: flat ? height : width,
      height: flat ? width : height,
      directions: new Map(graph.edges.map((e) => [e.id, direction])),
      tracks: new Map(),
    };
    const fixed = route(graph.edges, packed, {
      ...automatic,
      fitPolicy: { ...automatic.fitPolicy, mode: "fixed" },
    });
    expect(fixed).toEqual(route(graph.edges, packed, options));
    for (const id of ["save-done", "save-worker", "worker-notify"])
      expect(fixed.find((edge) => edge.id === id)?.points).toHaveLength(4);
    const edges = route(graph.edges, packed, automatic);
    const cross = flat ? "y" : "x";
    for (const edge of edges) {
      expect(edge.points).toHaveLength(2);
      expect(edge.points[0][cross]).toBeCloseTo(edge.points[1][cross], 8);
    }
    expect(edges.find((e) => e.id === "save-worker")?.label?.lines).toEqual([
      horizontal(direction) ? "通知" : "通知予定を取得",
    ]);
    expect(edges.find((e) => e.id === "save-worker")?.stroke).toBe("dotted");
    expect(JSON.stringify(nodes)).toBe(saved);
    expect(
      geometryIssues({
        ...packed,
        edges,
        direction,
        markerSize: printMarkerSize(options.strokeWidth),
      }),
    ).toEqual([]);
  });

  test(`${direction}: 最終段から戻る線は元の工程の読順側から出て、隣の工程から出たように見せない`, () => {
    const graph = makeMeasuredGraph(
      {
        direction,
        nodes: ["audit", "inspect", "final"].map((id) => ({ id })),
        edges: [
          { id: "review", start: "audit", end: "inspect" },
          { id: "publish", start: "audit", end: "final" },
          {
            id: "return",
            start: "inspect",
            end: "audit",
            arrowTypeEnd: "arrow_point",
          },
        ],
      },
      options,
      measure,
    );
    const width = 359.743,
      height = 257.014;
    const boxes = [
      { x: 76.72, y: 7, width: 192, height: 23.28 },
      { x: 7, y: 226.733, width: 168, height: 23.28 },
      { x: 188.44, y: 226.733, width: 156, height: 23.28 },
    ];
    const flat = horizontal(direction);
    const nodes = graph.nodes.map((node, i) => ({
      ...node,
      ...orient(boxes[i], direction, height),
    }));
    const packed = {
      nodes,
      groups: [],
      width: flat ? height : width,
      height: flat ? width : height,
      directions: new Map(graph.edges.map((e) => [e.id, direction])),
      tracks: new Map([["return", { flat, rail: width - 7 }]]),
    };
    const edges = route(graph.edges, packed, automatic);
    const returned = edges.find((e) => e.id === "return");
    if (!returned) throw new Error("戻り辺がありません。");
    const from = nodes[1],
      [first, next] = returned.points,
      along = flat ? "x" : "y",
      cross = flat ? "y" : "x",
      extent = flat ? "width" : "height",
      sign = direction === "TB" || direction === "LR" ? 1 : -1;
    expect(returned.start).toBe("inspect");
    expect(returned.end).toBe("audit");
    expect(first[along]).toBeCloseTo(
      from[along] + (sign > 0 ? from[extent] : 0),
      8,
    );
    expect(next[cross]).toBeCloseTo(first[cross], 8);
    expect((next[along] - first[along]) * sign).toBeGreaterThan(4);
    expect(selfIntersects(returned.points)).toBe(false);
    expect(
      geometryIssues({
        ...packed,
        edges,
        direction,
        markerSize: printMarkerSize(options.strokeWidth),
      }),
    ).toEqual([]);
  });

  test(`${direction}: 読順側の出口直後に別の工程があれば、戻り線を無理に変更しない`, () => {
    const graph = makeMeasuredGraph(
      {
        direction,
        nodes: ["audit", "inspect", "obstacle"].map((id) => ({ id })),
        edges: [
          { id: "review", start: "audit", end: "inspect" },
          {
            id: "return",
            start: "inspect",
            end: "audit",
            arrowTypeEnd: "arrow_point",
          },
        ],
      },
      options,
      measure,
    );
    const width = 220,
      height = 180;
    const boxes = [
      { x: 60, y: 7, width: 100, height: 30 },
      { x: 20, y: 80, width: 100, height: 30 },
      { x: 55, y: 112, width: 30, height: 30 },
    ];
    const flat = horizontal(direction);
    const packed = {
      nodes: graph.nodes.map((node, i) => ({
        ...node,
        ...orient(boxes[i], direction, height),
      })),
      groups: [],
      width: flat ? height : width,
      height: flat ? width : height,
      directions: new Map(graph.edges.map((edge) => [edge.id, direction])),
      tracks: new Map([["return", { flat, rail: width - 7 }]]),
    };
    const before = route(graph.edges, packed, options);
    const after = route(graph.edges, packed, automatic);
    expect(after.find((edge) => edge.id === "return")?.points).toEqual(
      before.find((edge) => edge.id === "return")?.points,
    );
    expect(
      geometryIssues({
        ...packed,
        edges: after,
        direction,
        markerSize: printMarkerSize(options.strokeWidth),
      }),
    ).toEqual([]);
  });
}

test("戻り元に後続の工程があるときは、その通常線と同じ出口へ戻り線を追加しない", () => {
  const graph = makeMeasuredGraph(
    {
      direction: "TB",
      nodes: ["audit", "inspect", "publish"].map((id) => ({ id })),
      edges: [
        { id: "review", start: "audit", end: "inspect" },
        { id: "continue", start: "inspect", end: "publish" },
        {
          id: "return",
          start: "inspect",
          end: "audit",
          arrowTypeEnd: "arrow_point",
        },
      ],
    },
    options,
    measure,
  );
  const boxes = [
    { x: 30, y: 7, width: 100, height: 30 },
    { x: 30, y: 80, width: 100, height: 30 },
    { x: 30, y: 153, width: 100, height: 30 },
  ];
  const packed = {
    nodes: graph.nodes.map((node, i) => ({ ...node, ...boxes[i] })),
    groups: [],
    width: 220,
    height: 200,
    directions: new Map(graph.edges.map((edge) => [edge.id, "TB" as const])),
    tracks: new Map([["return", { flat: false, rail: 213 }]]),
  };
  const before = route(graph.edges, packed, options);
  const after = route(graph.edges, packed, automatic);
  expect(after).toEqual(before);
  expect(after.find((edge) => edge.id === "return")?.points[0]).toEqual({
    x: 130,
    y: 95,
  });
  expect(
    geometryIssues({
      ...packed,
      edges: after,
      direction: "TB",
      markerSize: printMarkerSize(options.strokeWidth),
    }),
  ).toEqual([]);
});

test("紙端の太い工程は、必要な出射余白が紙外へ出る面を採用しない", () => {
  const graph = makeMeasuredGraph(
    {
      direction: "RL",
      nodes: [{ id: "audit" }, { id: "inspect" }],
      edges: [
        { id: "review", start: "audit", end: "inspect" },
        {
          id: "return",
          start: "inspect",
          end: "audit",
          arrowTypeEnd: "arrow_point",
          stroke: "thick",
        },
      ],
    },
    options,
    measure,
  );
  const boxes = [
    { x: 120, y: 30, width: 60, height: 30 },
    { x: 7, y: 30, width: 56, height: 31.28 },
  ];
  const packed = {
    nodes: graph.nodes.map((node, i) => ({
      ...node,
      ...boxes[i],
      paint: { ...node.paint, ...(i === 1 ? { strokeWidth: 8 } : {}) },
    })),
    groups: [],
    width: 220,
    height: 100,
    directions: new Map(graph.edges.map((edge) => [edge.id, "RL" as const])),
    tracks: new Map([["return", { flat: true, rail: 80 }]]),
  };
  const before = route(graph.edges, packed, options);
  const after = route(graph.edges, packed, automatic);
  expect(after).toEqual(before);
  const returned = after.find((edge) => edge.id === "return");
  const preferred = terminalPoints(
    diagramPorts(
      graph.edges,
      packed.directions,
      packed.tracks,
      undefined,
      new Set(["return"]),
    ),
    new Map(packed.nodes.map((node) => [node.id, node])),
    terminalApproach(options.strokeWidth),
    packed.tracks,
    options.strokeWidth,
  );
  expect(preferred.starts.get("return")?.anchor.x).toBeCloseTo(3, 8);
  expect(preferred.starts.get("return")?.outside.x).toBeCloseTo(-2.3, 8);
  expect(returned?.points[0]).toEqual({ x: 35, y: 65.28 });
  expect(returned?.points.every((point) => point.x >= 0)).toBe(true);
  expect(
    geometryIssues({
      ...packed,
      edges: after,
      direction: "RL",
      markerSize: printMarkerSize(options.strokeWidth),
    }),
  ).toEqual([]);
});
