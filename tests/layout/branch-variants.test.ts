import { expect, test } from "bun:test";
import { geometryIssues } from "../../src/layout/geometry";
import { arrangeForPaper } from "../../src/layout/plugin";
import type {
  Direction,
  OfficialGraph,
  PaperLayoutOptions,
} from "../../src/layout/types";
import { paperPreset } from "../../src/paper";
import { settings } from "../../src/request";
import { builtinThemes, resolveTheme } from "../../src/theme";
import { options } from "./settings";

const measure = (label: string, font: { size: number }) =>
  Array.from(label).reduce(
    (width, c) => width + (c.charCodeAt(0) > 255 ? 1 : 0.6) * font.size,
    0,
  );
const names = [
  ["api", "HTTP受付"],
  ["service", "注文サービス"],
  ["batch", "バッチ受付"],
  ["repository", "注文保存契約"],
  ["payment", "決済契約"],
  ["sql", "SQL実装"],
  ["adapter", "決済アダプター"],
];
const links = [
  ["api", "service"],
  ["batch", "service"],
  ["service", "repository"],
  ["service", "payment"],
  ["sql", "repository"],
  ["adapter", "payment"],
];
function graph(shape: string, direction: Direction, depth = 0): OfficialGraph {
  return {
    direction,
    nodes: [
      ...Array.from({ length: depth }, (_, i) => ({
        id: `group${i}`,
        label: i ? "注文処理" : "販売システム",
        isGroup: true,
        ...(i ? { parentId: `group${i - 1}` } : {}),
      })),
      ...names.map(([id, label]) => ({
        id,
        label,
        shape,
        ...(depth ? { parentId: `group${depth - 1}` } : {}),
      })),
    ],
    edges: links.map(([start, end], i) => ({
      id: `edge${i}`,
      start,
      end,
      arrowTypeEnd: "arrow_point",
      ...(i >= 4 ? { label: "実装", thickness: "dotted" } : {}),
    })),
  };
}
const fit: NonNullable<PaperLayoutOptions["fitPolicy"]> = {
  mode: "auto",
  ptPerPx: 0.75,
  minBodyPt: 8,
  minEdgePt: 7.5,
  lockPadding: false,
  paginateHeight: false,
};

function sumikeiPaper(): PaperLayoutOptions {
  const theme = resolveTheme(builtinThemes.sumikei);
  if (!theme.ok) throw new Error("墨罫テーマを解決できません。");
  const family = "Noto Sans CJK JP";
  return {
    ...settings(
      theme.value,
      { node: family, edge: family, group: family },
      paperPreset("A5"),
    ).layout,
    fitPolicy: fit,
    paperFold: "auto",
    paperFoldStyle: "return",
  };
}
for (const direction of ["TB", "BT"] as const)
  for (const shape of [
    "roundedRect",
    "stadium",
    "cylinder",
    "subroutine",
    "circle",
    "diam",
    "hexagon",
  ])
    test(`${direction} ${shape} の接続点も同じ軸に揃える`, () => {
      const source = graph(shape, direction);
      const chart = arrangeForPaper(
        source,
        { ...options, fitPolicy: fit },
        measure,
      );
      expect(geometryIssues(chart)).toEqual([]);
      expect(chart.printFit?.fits).toBe(true);
      expect(chart.edges.every((e) => e.points.length === 2)).toBe(true);
      expect(chart.edges.map((e) => [e.start, e.end])).toEqual(links);
      expect(chart.edges.slice(4).every((e) => e.stroke === "dotted")).toBe(
        true,
      );
      expect(chart.nodes.every((n) => n.shape !== "rect")).toBe(true);
    });
for (const depth of [1, 2])
  for (const direction of ["TB", "BT"] as const)
    test(`${direction} の${depth}重の枠でも原稿の所属と線種を保って分岐を整列する`, () => {
      const source = graph("squareRect", direction, depth);
      const paper = { ...options, fitPolicy: fit };
      const before = arrangeForPaper(
        source,
        { ...paper, fitPolicy: { ...fit, mode: "fixed" } },
        measure,
      );
      const after = arrangeForPaper(source, paper, measure);
      expect(geometryIssues(after)).toEqual([]);
      expect(after.printFit?.fits).toBe(true);
      expect(after.printFit?.bends).toBeLessThan(before.printFit?.bends ?? 0);
      expect(after.printFit?.crossings).toBeLessThanOrEqual(
        before.printFit?.crossings ?? 0,
      );
      expect(after.nodes.map((n) => [n.id, n.parent]).sort()).toEqual(
        before.nodes.map((n) => [n.id, n.parent]).sort(),
      );
      expect(after.groups.map((g) => [g.id, g.parent]).sort()).toEqual(
        before.groups.map((g) => [g.id, g.parent]).sort(),
      );
      expect(
        after.edges.map((e) => [
          e.start,
          e.end,
          e.stroke,
          e.arrowEnd,
          e.label?.lines,
        ]),
      ).toEqual(
        before.edges.map((e) => [
          e.start,
          e.end,
          e.stroke,
          e.arrowEnd,
          e.label?.lines,
        ]),
      );
    });

test("直線化で折れが減っても、交差の残る菱形の注文図では配置の比較を続ける", () => {
  const source = graph("diam", "TB");
  const chart = arrangeForPaper(source, sumikeiPaper(), measure);
  const original = chart.printFit?.trials[0];
  expect(original?.crossings).toBe(1);
  expect(original?.bends).toBeLessThan(source.edges.length * 2);
  expect(chart.printFit?.crossings).toBe(0);
  expect(chart.printFit?.contacts).toBe(0);
  expect(chart.printFit?.bends).toBe(0);
  expect(chart.printFit?.fits).toBe(true);
  expect(chart.printFit?.smallestTextPt).toBeGreaterThanOrEqual(7.5);
  expect(geometryIssues(chart)).toEqual([]);
  expect(chart.edges.map((edge) => [edge.start, edge.end])).toEqual(links);
  expect(chart.edges.slice(4).every((edge) => edge.stroke === "dotted")).toBe(
    true,
  );
});

for (const [shape, direction] of [
  ["roundedRect", "TB"],
  ["diam", "LR"],
] as const)
  test(`${direction} ${shape}: 二重枠の通常線に折れが残れば、交差がなくても配置を比較する`, () => {
    const source = graph(shape, direction, 2);
    const chart = arrangeForPaper(source, sumikeiPaper(), measure);
    const original = chart.printFit?.trials[0];
    expect(original?.crossings).toBe(0);
    expect(original?.bends).toBeGreaterThan(0);
    expect(original?.bends).toBeLessThan(source.edges.length * 2);
    expect(chart.printFit?.crossings).toBe(0);
    expect(chart.printFit?.contacts).toBe(0);
    expect(chart.printFit?.bends).toBe(0);
    expect(chart.printFit?.fits).toBe(true);
    expect(chart.printFit?.smallestTextPt).toBeGreaterThanOrEqual(7.5);
    expect(geometryIssues(chart)).toEqual([]);
    expect(chart.edges.map((edge) => [edge.start, edge.end])).toEqual(links);
    expect(chart.edges.slice(4).every((edge) => edge.stroke === "dotted")).toBe(
      true,
    );
  });

test("戻り線の必要な曲がりだけなら、拡大や枝順の候補を追加しない", () => {
  const source: OfficialGraph = {
    direction: "TB",
    nodes: ["受付", "確認", "再確認"].map((label, i) => ({
      id: `node${i}`,
      label,
    })),
    edges: [
      { id: "a", start: "node0", end: "node1" },
      { id: "b", start: "node1", end: "node2" },
      { id: "return", start: "node2", end: "node0" },
    ].map((edge) => ({ ...edge, arrowTypeEnd: "arrow_point" })),
  };
  const chart = arrangeForPaper(source, sumikeiPaper(), measure);
  expect(chart.printFit?.bends).toBeGreaterThan(0);
  expect(chart.printFit?.crossings).toBe(0);
  expect(chart.printFit?.contacts).toBe(0);
  expect(chart.printFit?.candidates).toBe(1);
  expect(chart.printFit?.bodyPt).toBe(9);
  expect(chart.printFit?.fits).toBe(true);
  expect(geometryIssues(chart)).toEqual([]);
});

for (const [direction, local] of [
  ["TB", "BT"],
  ["BT", "TB"],
] as const)
  test(`全体${direction}・枠内${local}でも、通常辺の折れを戻り線と取り違えない`, () => {
    const source = graph("roundedRect", direction, 2);
    for (const node of source.nodes) if (node.isGroup) node.dir = local;
    const chart = arrangeForPaper(source, sumikeiPaper(), measure);
    expect(chart.printFit?.trials[0].bends).toBe(8);
    expect(chart.printFit?.crossings).toBe(0);
    expect(chart.printFit?.contacts).toBe(0);
    expect(chart.printFit?.bends).toBe(0);
    expect(chart.printFit?.fits).toBe(true);
    expect(chart.nodes.every((node) => node.parent === "group1")).toBe(true);
    expect(chart.groups.every((group) => group.direction === local)).toBe(true);
    expect(chart.edges.map((edge) => [edge.start, edge.end])).toEqual(links);
    expect(geometryIssues(chart)).toEqual([]);
  });
