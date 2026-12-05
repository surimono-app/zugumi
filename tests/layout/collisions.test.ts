import { expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { options } from "./settings";

const three = () => {
  const raw = {
    nodes: ["a", "b", "c", "out"].map((id) => ({ id, label: "枠" })),
    edges: ["a", "b", "c"].map((start) => ({
      id: `${start}out`,
      start,
      end: "out",
      arrowTypeEnd: "arrow_point",
    })),
  };
  return placeGraph(
    makeMeasuredGraph(raw, options, (text, font) => text.length * font.size),
    options,
  );
};
test("異なる辺の矢頭を同じ位置へずらした破損を検出する", () => {
  const chart = three();
  const first = chart.edges[0],
    second = chart.edges[1];
  second.points = first.points.map((p) => ({ ...p }));
  expect(geometryIssues(chart).map((i) => i.kind)).toContain("arrow-overlap");
});
test("別の経路を同じ線上へ重ねた破損を検出する", () => {
  const chart = three();
  chart.edges[1].points = [...chart.edges[0].points];
  expect(geometryIssues(chart).map((i) => i.kind)).toContain("shared-route");
});
test("関係のない辺がラベルを貫く破損を検出する", () => {
  const chart = three();
  const e = chart.edges[0],
    p = e.points[0];
  chart.edges[1].labelBox = { x: p.x - 3, y: p.y - 2, width: 6, height: 8 };
  expect(
    geometryIssues(chart).find(
      (i) => i.subject === e.id && i.other === chart.edges[1].id,
    )?.kind,
  ).toBe("route-obstruction");
});
test("九つの進入端が短いラベルのノードでも別々に読める", () => {
  const inlets = Array.from({ length: 9 }, (_, i) => ({
    id: `n${i}`,
    label: "記",
  }));
  const raw = {
    nodes: [...inlets, { id: "out", label: "済" }],
    edges: inlets.map(({ id }) => ({
      id: `${id}e`,
      start: id,
      end: "out",
      arrowTypeEnd: "arrow_point",
    })),
  };
  const chart = placeGraph(
    makeMeasuredGraph(raw, options, (text, font) => text.length * font.size),
    options,
  );
  const xs = chart.edges
    .map((e) => e.points.at(-1)?.x ?? 0)
    .sort((a, b) => a - b);
  for (let i = 1; i < xs.length; i++)
    expect(xs[i] - xs[i - 1]).toBeGreaterThan(5.5);
});

test("小さな円と多ポートの円は描画・配線とも真円の外周を使用する", () => {
  const nodes = Array.from({ length: 7 }, (_, i) => ({
    id: `n${i}`,
    label: "記",
  }));
  const raw = {
    nodes: [...nodes, { id: "circle", label: "済", shape: "circle" }],
    edges: nodes.map((n) => ({
      id: `${n.id}e`,
      start: n.id,
      end: "circle",
      arrowTypeEnd: "arrow_point",
    })),
  };
  const chart = placeGraph(
    makeMeasuredGraph(raw, options, (text, font) => text.length * font.size),
    options,
  );
  const circle = chart.nodes.find((n) => n.id === "circle");
  if (!circle) throw new Error("円が欠落しました。");
  expect(circle.width).toBe(circle.height);
  for (const e of chart.edges) {
    const tip = e.points.at(-1);
    if (!tip) throw new Error("端点がありません。");
    expect(
      Math.hypot(
        tip.x - circle.x - circle.width / 2,
        tip.y - circle.y - circle.height / 2,
      ),
    ).toBeCloseTo(circle.width / 2, 5);
  }
});

test("全体TBとグループ内BTの辺が同じ物理面を使う際も入出力の端点を分ける", () => {
  const raw = {
    direction: "TB",
    nodes: [
      { id: "grp", isGroup: true, dir: "BT", label: "内側" },
      { id: "one", label: "開始", parentId: "grp" },
      { id: "two", label: "終了", parentId: "grp" },
      { id: "outside", label: "依頼" },
    ],
    edges: [
      { id: "inner", start: "one", end: "two", arrowTypeEnd: "arrow_point" },
      {
        id: "incoming",
        start: "outside",
        end: "one",
        arrowTypeEnd: "arrow_point",
      },
    ],
  };
  const chart = placeGraph(
    makeMeasuredGraph(raw, options, (text, font) => text.length * font.size),
    options,
  );
  const outgoing = chart.edges.find((e) => e.id === "inner")?.points[0];
  const incoming = chart.edges.find((e) => e.id === "incoming")?.points.at(-1);
  expect(outgoing?.y).toBe(incoming?.y);
  expect(outgoing?.x).not.toBe(incoming?.x);
  expect(geometryIssues(chart)).toEqual([]);
});

test("別の辺の到着・出発直後に長い経路の条件ラベルを置かず、8工程を全て結ぶ", () => {
  const links: [number, number, boolean][] = [
    [0, 4, false],
    [0, 6, false],
    [1, 4, true],
    [1, 7, true],
    [2, 3, false],
    [3, 5, false],
    [4, 6, false],
    [5, 6, false],
    [5, 7, true],
    [6, 7, true],
  ];
  const raw = {
    nodes: Array.from({ length: 8 }, (_, i) => ({
      id: `n${i}`,
      label: `工程${i}`,
      shape: i === 4 ? "diamond" : "squareRect",
    })),
    edges: links.map(([a, b, label]) => ({
      id: `e-${a}-${b}`,
      start: `n${a}`,
      end: `n${b}`,
      arrowTypeEnd: "arrow_point",
      label: label ? "確認" : "",
    })),
  };
  const placed = placeGraph(
    makeMeasuredGraph(raw, options, (text, font) => text.length * font.size),
    options,
  );
  expect(placed.edges).toHaveLength(10);
  expect(placed.edges.filter((e) => e.labelBox)).toHaveLength(4);
  expect(geometryIssues(placed)).toEqual([]);
});
