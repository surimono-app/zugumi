import { expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { routingQuality } from "../../src/layout/bypass-lanes";
import { markerBox } from "../../src/layout/geometry";
import { arrangeForPaper } from "../../src/layout/plugin";
import type { OfficialGraph, PrintFont } from "../../src/layout/types";
import { paperPreset } from "../../src/paper";
import { settings } from "../../src/request";
import { builtinThemes, resolveTheme } from "../../src/theme";
import { options } from "./settings";

const width = (text: string, font: PrintFont) =>
  Array.from(text).length * font.size;

function decision(text: string, budget: number) {
  return makeMeasuredGraph(
    {
      direction: "TB",
      nodes: [{ id: "choice", label: text, shape: "diamond" }],
      edges: [],
    },
    options,
    width,
    new Map([["choice", budget]]),
  ).nodes[0];
}

test("横幅120pxの菱形は和文の判定文を原寸と余白を保って三行までに組む", () => {
  const source = "申込書の内容を確認できますか？";
  const n = decision(source, 120);
  expect(n.width).toBeLessThanOrEqual(120.001);
  expect(n.label.lines.join("")).toBe(source);
  expect(n.label.lines.length).toBeLessThanOrEqual(3);
  expect(n.height).toBeLessThan(125);
  expect(n.label.font.size).toBe(options.node.size);
  const half = (n.label.lines.length - 1) / 2;
  n.label.lines.forEach((s, i) => {
    const x = width(s, n.label.font) / 2 + options.paddingX;
    const y =
      (Math.abs(half - i) + 0.5) * n.label.lineHeight + options.paddingY;
    expect((2 * x) / n.width + (2 * y) / n.height).toBeLessThanOrEqual(1.00001);
  });
});

test("用紙が狭くても一文字ずつ五行を超えて積まず、元の文と指定改行を残す", () => {
  const source = "所在を確認する";
  const n = decision(source, 44);
  expect(n.label.lines.join("")).toBe(source);
  expect(n.label.lines.length).toBeLessThanOrEqual(5);
  expect(n.label.lines.some((line) => line.length >= 2)).toBe(true);
  expect(n.width).toBeLessThanOrEqual(48);
  const forced = decision("例<br/>示", 44);
  expect(forced.label.lines).toEqual(["例", "示"]);
  expect(forced.label.font.size).toBe(options.node.size);
});

test("十分な幅の短い問いは従来の字面幅のまま一行で描く", () => {
  const short = decision("例示", 190);
  expect(short.label.lines).toEqual(["例示"]);
  expect(short.width).toBe(72);
});

test("短い二字は狭い枠なら上下二行に組み、紙幅に余裕があれば一行になる", () => {
  const narrow = decision("例示", 50);
  const roomy = decision("例示", 160);
  expect(narrow.label.lines).toEqual(["例", "示"]);
  expect(narrow.width).toBeLessThanOrEqual(50);
  expect(roomy.label.lines).toEqual(["例示"]);
  expect(narrow.label.font).toEqual(roomy.label.font);
});

test("長い判定文も細い一文字列に潰さず、句読点と文字を保つ", () => {
  const source = "登録票を照合し、申込書の修正点を確認する。".repeat(4);
  const node = decision(source, 40);
  expect(node.label.lines.join("")).toBe(source);
  expect(node.label.lines.length).toBeLessThan(source.length * 0.5);
  expect(node.label.lines.every((line) => !/^[、。]/u.test(line))).toBe(true);
  expect(node.width).toBeGreaterThan(40);
});

test("七分岐の合流で縦方向の矢頭が浮動小数点の横ずれによって横向きにならない", () => {
  const x = 300;
  const exact = markerBox({ x, y: 120 }, { x, y: 109 }, 6, 1);
  const residue = markerBox(
    { x, y: 120 },
    { x: x + Number.EPSILON * x, y: 109 },
    6,
    1,
  );
  expect(residue).toEqual(exact);
  const left = markerBox({ x, y: 120 }, { x: x - 11, y: 120 }, 6, 1);
  expect(markerBox({ x, y: 120 }, { x: x - 11, y: 120 + 1e-12 }, 6, 1)).toEqual(
    left,
  );
});

test("句読点を含む菱形で幅だけが超過する時に、両寸法が収まる組み直しを選ぶ", () => {
  const labels = [
    "「再校（第二版）」ですか？",
    "「推敲」済み？",
    "参照は必要ですか？",
  ];
  const raw: OfficialGraph = {
    direction: "TB",
    nodes: [
      { id: "start", label: "受付" },
      ...labels.map((label, i) => ({ id: `q${i}`, shape: "diamond", label })),
      { id: "done", label: "完了" },
    ],
    edges: labels.flatMap((_, i) => [
      {
        id: `s${i}`,
        start: "start",
        end: `q${i}`,
        arrowTypeEnd: "arrow_point",
      },
      { id: `e${i}`, start: `q${i}`, end: "done", arrowTypeEnd: "arrow_point" },
    ]),
  };
  const paper = { ...options, paperWidth: 205 };
  const original = placeGraph(makeMeasuredGraph(raw, paper, width), paper);
  expect(original.width).toBeGreaterThan(paper.paperWidth);
  const chart = arrangeForPaper(raw, paper, width);
  expect(chart.width).toBeLessThanOrEqual(paper.paperWidth);
  expect(chart.height).toBeLessThanOrEqual(paper.paperHeight);
  expect(geometryIssues(chart)).toEqual([]);
  expect(chart.nodes.map((n) => n.label.lines.join(""))).toEqual(
    raw.nodes.map((n) => n.label ?? n.id),
  );
  const shallow = { ...paper, paperHeight: 275 };
  expect(arrangeForPaper(raw, shallow, width)).toEqual(
    placeGraph(makeMeasuredGraph(raw, shallow, width), shallow),
  );
});

test("横組みの入れ子で判定を細くすると、A5の枠と配線を原寸で収められる", () => {
  const theme = resolveTheme(builtinThemes.benigara);
  if (!theme.ok) throw Error("紅殻テーマを解決できません");
  const fonts = {
    node: options.node.family,
    edge: options.edge.family,
    group: options.heading.family,
  };
  const paper = settings(theme.value, fonts, paperPreset("A5")).layout;
  // Mermaid's interpreted nodes, groups, arrows and local strokes for nested-exit-LR-11.
  const input: OfficialGraph = {
    direction: "LR",
    nodes: [
      { id: "P", label: "出版", isGroup: true },
      { id: "F", label: "編集部", isGroup: true },
      { id: "D", label: "取材", isGroup: true, parentId: "F" },
      {
        id: "N2",
        label: "原稿に組む",
        shape: "diamond",
        parentId: "F",
        cssStyles: ["stroke-width:12px"],
      },
      { id: "N0", label: "海辺を取材", shape: "stadium", parentId: "D" },
      { id: "N1", label: "写真を選ぶ", shape: "circle", parentId: "D" },
      { id: "N3", label: "校正", shape: "squareRect", parentId: "P" },
      {
        id: "N4",
        label: "配布",
        shape: "roundedRect",
        parentId: "P",
        cssStyles: ["stroke-width:2.5px"],
      },
      {
        id: "N5",
        label: "地図を公開",
        shape: "stadium",
        cssStyles: ["stroke-width:5px"],
      },
    ],
    edges: [
      {
        id: "L_N0_N1_0",
        start: "N0",
        end: "N1",
        arrowTypeStart: "arrow_point",
        arrowTypeEnd: "arrow_point",
      },
      { id: "L_N1_N2_0", start: "N1", end: "N2", label: "条件付き" },
      {
        id: "L_N0_N2_0",
        start: "N0",
        end: "N2",
        arrowTypeStart: "arrow_point",
        arrowTypeEnd: "arrow_point",
      },
      {
        id: "L_N2_N3_0",
        start: "N2",
        end: "N3",
        arrowTypeStart: "arrow_circle",
        arrowTypeEnd: "arrow_circle",
      },
      {
        id: "L_N3_N4_0",
        start: "N3",
        end: "N4",
        arrowTypeEnd: "arrow_point",
        pattern: "dotted",
      },
      {
        id: "L_N1_N5_0",
        start: "N1",
        end: "N5",
        label: "臨時",
        arrowTypeStart: "arrow_circle",
        arrowTypeEnd: "arrow_circle",
      },
    ],
  };
  const chart = arrangeForPaper(input, paper, width);
  expect(chart.width).toBeLessThanOrEqual(paper.paperWidth);
  expect(chart.height).toBeLessThanOrEqual(paper.paperHeight);
  expect(routingQuality(chart.edges).crossings).toBe(0);
  expect(geometryIssues(chart)).toEqual([]);
  expect(chart.edges).toHaveLength(input.edges.length);
  const decision = chart.nodes.find((n) => n.id === "N2");
  expect(decision?.label.lines.join("")).toBe("原稿に組む");
  expect(decision?.label.font.size).toBe(paper.node.size);
});
