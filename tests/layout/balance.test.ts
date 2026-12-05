import { expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { pack } from "../../src/layout/packing";
import type { Direction, OfficialGraph } from "../../src/layout/types";
import { options } from "./settings";

function specimen(direction: Direction): OfficialGraph {
  const edges = [
    ["begin", "sort"],
    ["sort", "choice"],
    ["choice", "left"],
    ["choice", "right"],
    ["index", "search"],
    ["left", "combine"],
    ["right", "combine"],
    ["search", "combine"],
    ["combine", "send"],
  ];
  const names = [
    "begin",
    "sort",
    "choice",
    "index",
    "left",
    "right",
    "search",
    "combine",
    "send",
  ];
  return {
    direction,
    nodes: [
      { id: "first", isGroup: true, label: "記録" },
      { id: "second", isGroup: true, label: "配付" },
      ...names.map((id, i) => ({
        id,
        parentId: i < 7 ? "first" : "second",
        shape: id === "choice" ? "diamond" : "rect",
        label:
          id === "choice"
            ? direction === "LR" || direction === "RL"
              ? "居住<br/>地域<br/>を選ぶ"
              : "居住地域を選ぶ"
            : "工程",
      })),
    ],
    edges: edges.map(([start, end], i) => ({
      id: `line${i}`,
      start,
      end,
      arrowTypeEnd: "arrow_point",
    })),
  };
}
for (const direction of ["TB", "BT", "LR", "RL"] as const) {
  test(`複合工程 ${direction} の主軸、分岐の両脚、中央の合流が直進する`, () => {
    const flat = direction === "LR" || direction === "RL";
    const cross = flat ? "y" : "x",
      span = flat ? "height" : "width";
    const settings = { ...options, paperWidth: 540, paperHeight: 820 };
    const measured = makeMeasuredGraph(
      specimen(direction),
      settings,
      (text, font) => [...text].length * font.size,
    );
    const chart = placeGraph(measured, settings);
    for (const id of [
      "line0",
      "line1",
      "line2",
      "line3",
      "line4",
      "line6",
      "line8",
    ]) {
      const edge = chart.edges.find((e) => e.id === id);
      expect(edge?.points.length, id).toBe(2);
      expect(edge?.points[0][cross], id).toBeCloseTo(
        edge?.points[1][cross] ?? -1,
        6,
      );
    }
    const byId = new Map(
      chart.nodes.map((n) => [n.id, n[cross] + n[span] / 2]),
    );
    expect(byId.get("choice")).toBeCloseTo(
      ((byId.get("left") ?? 0) + (byId.get("right") ?? 0)) / 2,
      6,
    );
    expect(geometryIssues(chart)).toEqual([]);
    expect(placeGraph(measured, settings)).toEqual(chart);
  });
}

test("用紙がわずかに狭いときは、外枠のインクを残して外周余白を均等に詰める", () => {
  const measured = makeMeasuredGraph(
    specimen("RL"),
    options,
    (text, font) => text.length * font.size,
  );
  const packed = pack(measured, options, 0);
  const paperWidth = packed.width - options.strokeWidth;
  const result = placeGraph(measured, { ...options, paperWidth });
  expect(result.width).toBeLessThanOrEqual(paperWidth);
  for (const group of result.groups) {
    expect(group.x - group.paint.strokeWidth / 2).toBeGreaterThanOrEqual(1);
    expect(
      result.width - group.x - group.width - group.paint.strokeWidth / 2,
    ).toBeGreaterThanOrEqual(1);
  }
  expect(result.edges.map((e) => [e.start, e.end])).toEqual(
    measured.edges.map((e) => [e.start, e.end]),
  );
  expect(geometryIssues(result)).toEqual([]);
});

test("用紙に余裕があると複数工程の段間が広がり、小図の段間は一定になる", () => {
  const large = { ...options, paperWidth: 900, paperHeight: 1400 };
  const measure = (text: string, font: { size: number }) =>
    text.length * font.size;
  const input = makeMeasuredGraph(specimen("TB"), large, measure);
  const roomy = placeGraph(input, large);
  const budget = roomy.height - 32;
  const compact = placeGraph(input, { ...large, paperHeight: budget });
  expect(compact.height).toBeLessThanOrEqual(budget);
  const run = (result: typeof roomy) => {
    const [head, tail] = result.edges[0].points;
    return Math.abs(head.y - tail.y);
  };
  expect(run(roomy)).toBeGreaterThan(run(compact));
  expect(compact.nodes.map((n) => [n.id, n.width, n.height])).toEqual(
    roomy.nodes.map((n) => [n.id, n.width, n.height]),
  );
  const tiny = makeMeasuredGraph(
    {
      nodes: [{ id: "x" }, { id: "y" }],
      edges: [{ id: "xy", start: "x", end: "y" }],
    },
    options,
    measure,
  );
  expect(placeGraph(tiny, large)).toEqual(placeGraph(tiny, options));
});

test("グループを使わない原稿でも同じ分岐と合流の主軸が揃う", () => {
  const source = specimen("TB");
  source.nodes = source.nodes
    .filter((n) => !n.isGroup)
    .map(({ parentId, ...node }) => node);
  const g = makeMeasuredGraph(source, options, (t, f) => t.length * f.size);
  const c = placeGraph(g, options);
  for (const i of [0, 1, 2, 3, 4, 6, 8])
    expect(c.edges[i].points.length, `edge${i}`).toBe(2);
  expect(geometryIssues(c)).toEqual([]);
});
