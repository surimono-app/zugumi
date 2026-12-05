import { expect, test } from "bun:test";
import { makeMeasuredGraph } from "../../src/layout";
import { center, segments, selfIntersects } from "../../src/layout/geometry";
import { distance } from "../../src/layout/orthogonal";
import { route } from "../../src/layout/router";
import { type Direction, horizontal } from "../../src/layout/types";
import { options } from "./settings";

function connector(direction: Direction, label = "") {
  const across = horizontal(direction);
  const reverse = direction === "BT" || direction === "RL";
  const measured = makeMeasuredGraph(
    {
      nodes: [{ id: "first" }, { id: "last" }],
      edges: [
        {
          id: "connection",
          start: "first",
          end: "last",
          label,
          arrowTypeEnd: "arrow_point",
        },
      ],
      direction,
    },
    options,
    (text, font) => text.length * font.size,
  );
  const nodes = measured.nodes.map((node, index) => {
    const cross = 75 + index * 88;
    const along = 40 + ((index === 0) === reverse ? 136 : 0);
    return {
      ...node,
      width: 60,
      height: 30,
      x: (across ? along : cross) - 30,
      y: (across ? cross : along) - 15,
    };
  });
  return route(
    measured.edges,
    {
      width: 280,
      height: 250,
      nodes,
      groups: [],
      directions: new Map([["connection", direction]]),
      tracks: new Map(),
    },
    options,
  )[0];
}

for (const direction of ["TB", "BT", "LR", "RL"] as const) {
  test(`${direction}の空いた段間では中央で曲がり、箱と矢頭に同じ長さの直線を与える`, () => {
    const edge = connector(direction);
    const lens = segments(edge.points).map(([a, b]) => distance(a, b));
    expect(lens).toHaveLength(3);
    expect(lens[0]).toBeGreaterThan(25);
    expect(lens[2]).toBeCloseTo(lens[0], 4);
  });
  test(`${direction}の条件ラベルで自由な直線を細かいクランクに分割しない`, () => {
    const edge = connector(direction, "保留");
    const axis = horizontal(direction) ? "y" : "x";
    if (!edge.labelBox) throw new Error("条件ラベルがありません。");
    const labelAxis = center(edge.labelBox)[axis];
    const ends = [
      edge.points[0][axis],
      edge.points[edge.points.length - 1][axis],
    ];
    expect(ends.some((x) => Math.abs(x - labelAxis) < 0.001)).toBe(true);
    const lens = segments(edge.points).map(([a, b]) => distance(a, b));
    expect(lens).toHaveLength(3);
    expect(lens[0]).toBeGreaterThan(options.edge.size);
    expect(lens[2]).toBeGreaterThan(options.edge.size);
  });
}

test("中央の水平レーンが他の箱で塞がれていれば、箱を避けて両端に直線を残す", () => {
  const source = {
    direction: "TB" as const,
    nodes: [{ id: "from" }, { id: "to" }, { id: "unrelated" }],
    edges: [
      { id: "route", start: "from", end: "to", arrowTypeEnd: "arrow_point" },
    ],
  };
  const measured = makeMeasuredGraph(
    source,
    options,
    (text, font) => text.length * font.size,
  );
  const boxes = [
    { x: 30, y: 10, width: 40, height: 24 },
    { x: 150, y: 150, width: 40, height: 24 },
    { x: 80, y: 70, width: 60, height: 40 },
  ];
  const nodes = measured.nodes.map((n, i) => ({ ...n, ...boxes[i] }));
  const edge = route(
    measured.edges,
    {
      width: 230,
      height: 210,
      nodes,
      groups: [],
      directions: new Map([["route", "TB"]]),
      tracks: new Map(),
    },
    options,
  )[0];
  expect(edge.points).toHaveLength(4);
  const lengths = segments(edge.points).map(([a, b]) => distance(a, b));
  expect(Math.min(lengths[0], lengths[2])).toBeGreaterThan(25);
  expect(edge.points[1].y === edge.points[2].y).toBe(true);
  expect(
    edge.points[1].y < boxes[2].y ||
      edge.points[1].y > boxes[2].y + boxes[2].height,
  ).toBe(true);
});

test("狭い段間でも矢頭が入るときには、理想の直線長を満たさないことだけで辺を消さない", () => {
  const input = {
    direction: "TB" as const,
    nodes: [{ id: "from" }, { id: "to" }],
    edges: [
      { id: "tight", start: "from", end: "to", arrowTypeEnd: "arrow_point" },
    ],
  };
  const graph = makeMeasuredGraph(
    input,
    options,
    (text, font) => text.length * font.size,
  );
  const nodes = graph.nodes.map((n, i) => ({
    ...n,
    x: 20 + 70 * i,
    y: 20 + 32 * i,
    width: 40,
    height: 20,
  }));
  const edge = route(
    graph.edges,
    {
      width: 185,
      height: 100,
      nodes,
      groups: [],
      directions: new Map([["tight", "TB"]]),
      tracks: new Map(),
    },
    options,
  )[0];
  const lengths = segments(edge.points).map(([a, b]) => distance(a, b));
  expect(lengths).toHaveLength(3);
  expect(lengths[0]).toBeCloseTo(6, 3);
  expect(lengths[2]).toBeCloseTo(6, 3);
});

for (const scenario of [
  { balanced: true, left: 90, top: 15, nextLeft: 60, nextTop: 45 },
  { balanced: false, left: 75, top: 35, nextLeft: 90, nextTop: 65 },
]) {
  test(`段間からはみ出す条件ラベルを迂回する辺が自分の最初の線を横切らない（軸揃え ${scenario.balanced}）`, () => {
    const graph = makeMeasuredGraph(
      {
        nodes: [{ id: "from" }, { id: "to" }],
        edges: [
          {
            id: "conditional",
            start: "from",
            end: "to",
            label: "確認",
            arrowTypeEnd: "arrow_point",
          },
        ],
        direction: "TB",
      },
      options,
      (text, font) => text.length * font.size,
    );
    // The 10px gap can accommodate a shaft, but the inline caption must be
    // routed around the outside of the two nodes.
    const nodes = graph.nodes.map((node, i) => ({
      ...node,
      x: i === 0 ? scenario.left : scenario.nextLeft,
      y: i === 0 ? scenario.top : scenario.nextTop,
      width: 30,
      height: 20,
    }));
    const [edge] = route(
      graph.edges,
      {
        nodes,
        width: 170,
        height: 190,
        groups: [],
        directions: new Map([["conditional", "TB"]]),
        tracks: new Map(),
        balanced: scenario.balanced,
      },
      options,
    );
    expect(edge.labelBox).toBeDefined();
    expect(selfIntersects(edge.points)).toBe(false);
  });
}
