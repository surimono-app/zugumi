import { expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import type { MeasuredGraph, PaperLayoutOptions } from "../../src/layout/types";
import { options } from "./settings";

const cssPxPerMm = 96 / 25.4;
const field = (await Bun.file(
  new URL("../../fixtures/layout/field-notes-a5.json", import.meta.url),
).json()) as { options: PaperLayoutOptions; measured: MeasuredGraph };

test("本文高さ220mmを明示すると、縦の段間で割り付け、原稿の文字・罫と枠内余白を保つ", () => {
  const paper = {
    ...field.options,
    paperWidth: 180 * cssPxPerMm,
    paperHeight: 220 * cssPxPerMm,
  };
  const standard = placeGraph(field.measured, paper);
  const requested = { ...paper, fillPaperHeight: true };
  const chart = placeGraph(field.measured, requested);
  expect(paper.paperHeight - standard.height).toBeGreaterThan(10 * cssPxPerMm);
  expect(chart.height).toBeLessThanOrEqual(requested.paperHeight);
  expect(requested.paperHeight - chart.height).toBeLessThan(0.1 * cssPxPerMm);
  const advance = (layout: typeof chart) => {
    const a = layout.nodes.find((n) => n.id === "deliver");
    const b = layout.nodes.find((n) => n.id === "record");
    if (!a || !b) throw Error("配布工程がありません。");
    return b.y - (a.y + a.height);
  };
  expect(advance(chart)).toBeGreaterThan(advance(standard));
  for (let i = 0; i < chart.nodes.length; i++) {
    const original = standard.nodes[i];
    const node = chart.nodes[i];
    expect([node.height, node.width, node.label, node.paint]).toEqual([
      original.height,
      original.width,
      original.label,
      original.paint,
    ]);
  }
  expect(geometryIssues(chart)).toEqual([]);
});
test("既に高さを使い切る図は手動指定でも余分に縮めず、極端に高い用紙では段間の拡張に上限を持つ", () => {
  const tight = { ...field.options, paperHeight: 162 * cssPxPerMm };
  const manualTight = { ...tight, fillPaperHeight: true };
  expect(placeGraph(field.measured, manualTight)).toEqual(
    placeGraph(field.measured, tight),
  );
  const tall = {
    ...field.options,
    paperHeight: 10000 * cssPxPerMm,
    fillPaperHeight: true,
  };
  expect(placeGraph(field.measured, tall).height).toBeLessThan(
    1000 * cssPxPerMm,
  );
});

test.each(["TB", "LR"] as const)(
  "%s の単一段または横方向の原稿を縦に引き延ばさない",
  (direction) => {
    const source = {
      direction,
      nodes: [
        { id: "a", label: "編集" },
        { id: "b", label: "配布" },
      ],
      edges:
        direction === "TB"
          ? []
          : [{ id: "e", start: "a", end: "b", arrowTypeEnd: "arrow_point" }],
    };
    const paper = { ...options, paperHeight: 220 * cssPxPerMm };
    const measured = makeMeasuredGraph(
      source,
      paper,
      (s, f) => s.length * f.size,
    );
    const manual = { ...paper, fillPaperHeight: true };
    expect(placeGraph(measured, manual)).toEqual(placeGraph(measured, paper));
  },
);

test("縦の用紙に横向きの小工程を含む場合、横の段間は手動で高さを増やす前のままにする", () => {
  const paper = { ...options, paperWidth: 800, paperHeight: 600 };
  const measured = makeMeasuredGraph(
    {
      direction: "TB",
      nodes: [
        { id: "across", isGroup: true, dir: "LR", label: "編集" },
        { id: "a", parentId: "across", label: "取材" },
        { id: "b", parentId: "across", label: "校正" },
        { id: "c", label: "配布" },
        { id: "d", label: "記録" },
      ],
      edges: [
        { id: "ab", start: "a", end: "b" },
        { id: "bc", start: "b", end: "c" },
        { id: "cd", start: "c", end: "d" },
      ],
    },
    paper,
    (s, f) => s.length * f.size,
  );
  const natural = placeGraph(measured, paper);
  const manual = { ...paper, fillPaperHeight: true };
  const tall = placeGraph(measured, manual);
  expect(tall.height).toBeGreaterThan(natural.height + 20);
  const distance = (chart: typeof tall) => {
    const a = chart.nodes.find((n) => n.id === "a");
    const b = chart.nodes.find((n) => n.id === "b");
    if (!a || !b) throw Error("横工程がありません。");
    return b.x - a.x - a.width;
  };
  expect(distance(tall)).toBeCloseTo(distance(natural), 6);
});

test("太い矢頭の最低段間が通常段の目標を超えても、手動指定で各工程を均等に広げる", () => {
  const paper = {
    ...field.options,
    paperWidth: 180 * cssPxPerMm,
    paperHeight: 240 * cssPxPerMm,
    strokeWidth: 2,
  };
  const normal = placeGraph(field.measured, paper);
  const manual = { ...paper, fillPaperHeight: true };
  const chart = placeGraph(field.measured, manual);
  function between(layout: typeof chart, from: string, to: string) {
    const a = layout.nodes.find((n) => n.id === from),
      b = layout.nodes.find((n) => n.id === to);
    if (!a || !b) throw Error("工程が足りません。");
    return b.y - a.y - a.height;
  }
  const gain = (from: string, to: string) =>
    between(chart, from, to) - between(normal, from, to);
  expect(paper.paperHeight - chart.height).toBeLessThan(0.1 * cssPxPerMm);
  expect(paper.paperHeight - chart.height).toBeGreaterThanOrEqual(0);
  expect(gain("invite", "collect")).toBeGreaterThan(2);
  expect(gain("deliver", "record")).toBeCloseTo(gain("invite", "collect"), 5);
  expect(geometryIssues(chart)).toEqual([]);
});
