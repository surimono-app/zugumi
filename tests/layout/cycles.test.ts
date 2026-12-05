import { describe, expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  type OfficialGraph,
  placeGraph,
} from "../../src/layout";
import { segments, sharedSegment } from "../../src/layout/geometry";
import { options } from "./settings";

const size = (text: string, font: { size: number }) =>
  Array.from(text).length * font.size;
function draw(input: OfficialGraph) {
  const measured = makeMeasuredGraph(input, options, size);
  const layout = placeGraph(measured, options);
  expect(geometryIssues(layout)).toEqual([]);
  expect(
    layout.edges.map((e) => [
      e.id,
      e.start,
      e.end,
      e.label?.lines,
      e.stroke,
      e.arrowStart,
      e.arrowEnd,
    ]),
  ).toEqual(
    measured.edges.map((e) => [
      e.id,
      e.start,
      e.end,
      e.label?.lines,
      e.stroke,
      e.arrowStart,
      e.arrowEnd,
    ]),
  );
  for (const e of layout.edges) {
    expect(e.points.length).toBeGreaterThan(1);
    for (const p of e.points) {
      expect(p.x).toBeWithin(0, layout.width);
      expect(p.y).toBeWithin(0, layout.height);
    }
  }
  expect(placeGraph(JSON.parse(JSON.stringify(measured)), options)).toEqual(
    layout,
  );
  return layout;
}
const returnEdge = {
  id: "rev",
  start: "c",
  end: "a",
  label: "再編集",
  stroke: "dotted",
  arrowTypeEnd: "arrow_point",
};
describe("循環を含む印刷図", () => {
  test.each(["TB", "BT", "LR", "RL"])(
    "%s の外周で条件付きの戻り辺を行き先へ結ぶ",
    (direction) => {
      const layout = draw({
        direction,
        nodes: ["a", "b", "c", "z"].map((id) => ({ id })),
        edges: [
          { id: "ab", start: "a", end: "b" },
          { id: "bc", start: "b", end: "c" },
          returnEdge,
          { id: "cz", start: "c", end: "z" },
        ],
      });
      const flat = direction === "LR" || direction === "RL";
      const cross = flat ? "y" : "x",
        along = flat ? "x" : "y",
        extra = flat ? "height" : "width";
      const back = layout.edges[2];
      expect(Math.max(...back.points.map((p) => p[cross]))).toBeGreaterThan(
        Math.max(...layout.nodes.map((n) => n[cross] + n[extra])),
      );
      const [a, c] = ["a", "c"].map((id) =>
        layout.nodes.find((n) => n.id === id),
      );
      if (!a || !c) throw new Error("戻り辺の端点がありません。");
      expect(
        (c[along] - a[along]) *
          (direction === "BT" || direction === "RL" ? -1 : 1),
      ).toBeGreaterThan(0);
    },
  );
  test.each(["TB", "BT", "LR", "RL"])(
    "%s の二重自己ループで丸端・破線・矢頭・条件が分かれる",
    (direction) => {
      const layout = draw({
        direction,
        nodes: [{ id: "a", shape: "diam", label: "校正" }],
        edges: [
          {
            id: "again",
            start: "a",
            end: "a",
            label: "要追記",
            stroke: "dotted",
            arrowTypeStart: "arrow_circle",
            arrowTypeEnd: "arrow_point",
          },
          {
            id: "recheck",
            start: "a",
            end: "a",
            label: "再校",
            arrowTypeEnd: "arrow_cross",
          },
        ],
      });
      const points = layout.edges.flatMap((e) => [
        JSON.stringify(e.points[0]),
        JSON.stringify(e.points.at(-1)),
      ]);
      expect(new Set(points).size).toBe(4);
      const axis = direction === "TB" || direction === "BT" ? "y" : "x";
      const pairs = layout.edges.map((e) => [
        e.points[0][axis],
        e.points[e.points.length - 1][axis],
      ]);
      expect(pairs[1][0]).toBeLessThan(pairs[0][0]);
      expect(pairs[1][1]).toBeGreaterThan(pairs[0][1]);
      for (const edge of layout.edges)
        expect(edge.points.length).toBeGreaterThanOrEqual(4);
    },
  );
  test("異なる局所方向を持つグループ内外に複数の閉路があっても、所属と全接続を保つ", () => {
    const layout = draw({
      direction: "LR",
      nodes: [
        { id: "left", label: "編集", isGroup: true, dir: "TB" },
        { id: "right", label: "印刷", isGroup: true, dir: "BT" },
        { id: "a", parentId: "left" },
        { id: "b", parentId: "left" },
        { id: "c", parentId: "right" },
        { id: "d", parentId: "right" },
      ],
      edges: [
        ["a", "b"],
        ["b", "a"],
        ["c", "d"],
        ["d", "c"],
        ["b", "c"],
        ["d", "a"],
      ].map(([start, end], i) => ({
        id: String(i),
        start,
        end,
        arrowTypeEnd: "arrow_point",
        label: i === 5 ? "再入稿" : "",
      })),
    });
    expect(layout.nodes.map((n) => n.parent).sort()).toEqual([
      "left",
      "left",
      "right",
      "right",
    ]);
  });
  test("グループ自体を端点にした辺と親子関係の循環には従来の診断を返す", () => {
    expect(() =>
      draw({
        nodes: [
          { id: "g", isGroup: true },
          { id: "a", parentId: "g" },
        ],
        edges: [{ id: "internal", start: "a", end: "g" }],
      }),
    ).toThrow("グループ");
    expect(() =>
      draw({
        nodes: [
          { id: "g", parentId: "h", isGroup: true },
          { id: "h", parentId: "g", isGroup: true },
        ],
        edges: [],
      }),
    ).toThrow("循環");
  });
});

test("隣接する自己ループの長文条件を別の列に置く", () => {
  const layout = draw({
    direction: "LR",
    nodes: [{ id: "a" }, { id: "b" }, { id: "c" }],
    edges: [
      { id: "ab", start: "a", end: "b" },
      { id: "bc", start: "b", end: "c" },
      {
        id: "aa",
        start: "a",
        end: "a",
        label: "本文の確認をもう一度依頼する<br/>編集を続ける",
      },
      {
        id: "bb",
        start: "b",
        end: "b",
        label: "本文の確認をもう一度依頼する<br/>校閲を続ける",
      },
    ],
  });
  const boxes = layout.edges.flatMap((edge) =>
    edge.labelBox ? [edge.labelBox] : [],
  );
  expect(boxes).toHaveLength(2);
  expect(boxes[0].y).not.toBe(boxes[1].y);
});

test("160件の固定循環図で複数の戻り先、長文条件、分岐と合流の各辺を一筆で描く", () => {
  let seed = 38733509;
  const random = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 2 ** 32;
  };
  for (let k = 0; k < 160; k++) {
    const n = 4 + (k % 12);
    const raw: OfficialGraph = {
      direction: ["TB", "BT", "LR", "RL"][k % 4],
      nodes: Array.from({ length: n }, (_, i) => ({
        id: `n${i}`,
        label: `工程${i}`,
        shape: random() < 0.2 ? "diam" : "squareRect",
      })),
      edges: [],
    };
    function link(start: number, end: number, label = "") {
      raw.edges.push({
        id: `e${raw.edges.length}`,
        start: `n${start}`,
        end: `n${end}`,
        arrowTypeEnd: "arrow_point",
        label,
      });
    }
    for (let i = 0; i < n - 1; i++) {
      const next = k % 2 ? i + 1 : i + 1 + Math.floor(random() * (n - i - 1));
      link(i, next, random() < 0.18 ? "進む" : "");
    }
    link(n - 1, 0, "再試行");
    for (let i = 0; i < 2 + Math.floor(n / 5); i++) {
      const start = Math.floor(random() * n);
      link(
        start,
        Math.floor(random() * (start + 1)),
        random() < 0.55
          ? k % 3
            ? "戻る"
            : "本文の確認をもう一度依頼する<br/>編集を続ける"
          : "",
      );
    }
    const graph = makeMeasuredGraph(raw, options, size);
    const layout = placeGraph(graph, options);
    expect(
      layout.edges.map((e) => [e.id, e.start, e.end, e.label?.lines]),
    ).toEqual(graph.edges.map((e) => [e.id, e.start, e.end, e.label?.lines]));
    for (const edge of layout.edges) {
      const lines = segments(edge.points);
      for (const [i, [a, b]] of lines.entries()) {
        expect(
          lines.slice(i + 1).some(([c, d]) => sharedSegment(a, b, c, d) > 0.8),
        ).toBe(false);
      }
    }
  }
}, 15000);

test("前段の幅の広いグループから離れた自己ループは自分のノードの脇で折り返す", () => {
  const layout = draw({
    direction: "TB",
    nodes: [
      { id: "g", isGroup: true, label: "編集部" },
      { id: "a", parentId: "g", label: "編集会議で専門用語の統一を検討する" },
      { id: "c", label: "校閲" },
    ],
    edges: [
      { id: "ac", start: "a", end: "c" },
      {
        id: "cc",
        start: "c",
        end: "c",
        label: "再読",
        arrowTypeEnd: "arrow_point",
      },
    ],
  });
  const node = layout.nodes.find((n) => n.id === "c");
  if (!node) throw new Error("自己ループのノードがありません。");
  const loop = layout.edges[1];
  expect(
    Math.max(...loop.points.map((p) => p.x)) - (node.x + node.width),
  ).toBeLessThanOrEqual(node.height);
  const right = Math.max(
    ...layout.groups.map((g) => g.x + g.width),
    ...layout.nodes.map((n) => n.x + n.width),
    (loop.labelBox?.x ?? 0) + (loop.labelBox?.width ?? 0),
  );
  expect(layout.width - right).toBeLessThanOrEqual(7.01);
});

test("長く指定された戻り辺は端点の段間を広げ、長い自己ループは外へ折り返す", () => {
  function cycle(minlen: number, self: boolean) {
    const nodes = self ? [{ id: "a" }] : [{ id: "a" }, { id: "b" }];
    const forward = self ? [] : [{ id: "ab", start: "a", end: "b" }];
    const layout = draw({
      direction: "TB",
      nodes,
      edges: [
        ...forward,
        { id: "back", start: self ? "a" : "b", end: "a", minlen },
      ],
    });
    return self ? layout.width : layout.height;
  }
  expect(cycle(4, false)).toBeGreaterThan(cycle(1, false) + 20);
  expect(cycle(4, true)).toBeGreaterThan(cycle(1, true) + 20);
});

test("格子の頂点を通る自己ループにも原稿にない交差を生じさせない", () => {
  // Three separate nodes occupy the same rank as the two-node feedback loop.
  // In the A5 layout the outgoing and incoming legs detour through this rank.
  const raw: OfficialGraph = {
    direction: "TB",
    nodes: ["n1", "n2", "n6", "n3", "n4"].map((id, i) => ({
      id,
      label: i < 3 ? "原稿" : id,
    })),
    edges: [
      { id: "forward", start: "n3", end: "n4", thickness: "thick" },
      { id: "back", start: "n4", end: "n3" },
      { id: "again", start: "n4", end: "n4" },
    ].map((edge) => ({ ...edge, arrowTypeEnd: "arrow_point" })),
  };
  const paper = { ...options, paddingY: 4.2 };
  const graph = makeMeasuredGraph(raw, paper, (text) =>
    text === "原稿" ? 24 : 13,
  );
  const layout = placeGraph(graph, paper);
  expect(layout.edges.map((e) => [e.start, e.end])).toEqual(
    raw.edges.map((e) => [e.start ?? "", e.end ?? ""]),
  );
  for (const edge of layout.edges) {
    const lines = segments(edge.points);
    // Independent interval check. Nonadjacent segments cannot share even a
    // bend point: two collinear grid steps can each end on a previous segment.
    for (const [i, [a, b]] of lines.entries())
      for (const [c, d] of lines.slice(i + 2)) {
        const separate = (axis: "x" | "y") =>
          Math.max(a[axis], b[axis]) < Math.min(c[axis], d[axis]) - 0.001 ||
          Math.max(c[axis], d[axis]) < Math.min(a[axis], b[axis]) - 0.001;
        expect(separate("x") || separate("y")).toBe(true);
      }
  }
});
