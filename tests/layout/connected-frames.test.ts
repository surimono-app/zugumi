import { expect, test } from "bun:test";
import { geometryIssues } from "../../src/layout/geometry";
import { brokenWords } from "../../src/layout/measure";
import { arrangeForPaper } from "../../src/layout/plugin";
import { nodeStrokeExtents } from "../../src/layout/rhythm";
import type { OfficialGraph, PrintFont } from "../../src/layout/types";
import { paperPreset } from "../../src/paper";
import { settings } from "../../src/request";
import { builtinThemes, resolveTheme } from "../../src/theme";

const theme = resolveTheme(builtinThemes.senmei);
if (!theme.ok) throw new Error("鮮明テーマを解決できません。");
const fonts = {
  node: "Noto Sans CJK JP",
  edge: "Noto Sans CJK JP",
  group: "Noto Sans CJK JP",
};
const options = settings(theme.value, fonts, paperPreset("A5")).layout;
const measure = (text: string, font: PrintFont) => [...text].length * font.size;
function manuscript(direction: "LR" | "RL"): OfficialGraph {
  const reverse = direction === "RL";
  return {
    direction,
    nodes: [
      { id: "portfolio", isGroup: true, label: "出版" },
      { id: "office", isGroup: true, label: "編集部" },
      { id: "field", isGroup: true, parentId: "office", label: "取材" },
      {
        id: "write",
        parentId: "office",
        label: "原稿に組む",
        shape: reverse ? "diamond" : "circle",
        cssStyles: [`stroke-width:${reverse ? 16 : 8}px`],
      },
      {
        id: "visit",
        parentId: "field",
        label: "海辺を取材",
        shape: reverse ? "stadium" : "rounded",
      },
      {
        id: "select",
        parentId: "field",
        label: "写真を選ぶ",
        shape: reverse ? "circle" : "stadium",
        cssStyles: ["stroke-width:5px"],
      },
      {
        id: "proof",
        parentId: "portfolio",
        label: "校正",
        shape: reverse ? "rect" : "diamond",
      },
      {
        id: "share",
        parentId: "portfolio",
        label: "配布",
        shape: reverse ? "rounded" : "rect",
      },
      { id: "map", label: "地図を公開", shape: "rounded" },
    ],
    edges: [
      {
        id: "fieldwork",
        start: "visit",
        end: "select",
        minlen: 3,
        arrowTypeEnd: "arrow_point",
      },
      {
        id: "edit",
        start: "select",
        end: "write",
        label: reverse ? "条件付き" : undefined,
        arrowTypeEnd: "arrow_point",
      },
      {
        id: "direct",
        start: "visit",
        end: "write",
        label: reverse ? undefined : "再確認",
        arrowTypeStart: "arrow_circle",
        arrowTypeEnd: "arrow_circle",
      },
      {
        id: "handoff",
        start: "write",
        end: "proof",
        arrowTypeStart: "arrow_circle",
        arrowTypeEnd: "arrow_circle",
      },
      {
        id: "publish",
        start: "proof",
        end: "share",
        arrowTypeEnd: "arrow_point",
      },
      { id: "branch", start: "select", end: "map", pattern: "dotted" },
    ],
  };
}

for (const direction of ["LR", "RL"] as const) {
  test(`connected ${direction} frames can continue on a second A5 row at full size`, () => {
    const raw = manuscript(direction);
    const layout = arrangeForPaper(
      raw,
      { ...options, paperFold: "auto" },
      measure,
    );
    expect(layout.fold).toMatchObject({
      axis: "rows",
      lanes: 2,
      style: "return",
      frameRanks: true,
    });
    expect(layout.direction).toBe(direction);
    expect(layout.width).toBeLessThanOrEqual(options.paperWidth);
    expect(layout.height).toBeLessThanOrEqual(options.paperHeight);
    expect(geometryIssues(layout)).toEqual([]);
    for (const group of layout.groups) expect(group.direction).toBe(direction);
    const upper = layout.groups.find((g) => g.id === "office");
    const lower = layout.groups.find((g) => g.id === "portfolio");
    if (!upper || !lower) throw new Error("元原稿の枠が欠落しました。");
    expect(upper.y + upper.height).toBeLessThan(lower.y);
    for (const node of layout.nodes) {
      if (["write", "select"].includes(node.id)) {
        const ink = nodeStrokeExtents(node).y + upper.paint.strokeWidth / 2;
        const visible = upper.y + upper.height - node.y - node.height - ink;
        expect(visible).toBeGreaterThanOrEqual(
          1.25 * node.label.font.size - 0.001,
        );
      }
      expect(node.label.lines.join("")).toBe(
        raw.nodes.find((n) => n.id === node.id)?.label ?? "",
      );
      expect(node.label.font.size).toBe(options.node.size);
      expect(node.label.lines.length).toBeLessThanOrEqual(3);
    }
    expect(layout.edges.map((e) => [e.id, e.start, e.end])).toEqual(
      raw.edges.map((e) => [e.id, e.start ?? "", e.end ?? ""]),
    );
    expect(layout.edges.find((e) => e.id === "branch")?.stroke).toBe("dotted");
  });
}
test("requested reading style, number of rows and physical height constrain a frame fold", () => {
  const raw = manuscript("LR");
  for (const opts of [
    { paperFold: "off" as const },
    { paperFold: "linear" as const },
    { paperFold: "auto" as const, paperFoldStyle: "snake" as const },
    { paperFold: "branches" as const, paperFoldLanes: 3 },
    { paperFold: "auto" as const, paperHeight: 120 },
    { paperFold: "auto" as const, paperWidth: 1200 },
  ]) {
    const layout = arrangeForPaper(raw, { ...options, ...opts }, measure);
    expect(layout.fold).toBeUndefined();
  }
  const manual = arrangeForPaper(
    raw,
    {
      ...options,
      paperFold: "branches",
      paperFoldLanes: 2,
      paperFoldStyle: "return",
    },
    measure,
  );
  expect(manual.fold?.lanes).toBe(2);
});

test("an explicit elongated-page preference can keep a long identifier intact inside a frame", () => {
  const raw: OfficialGraph = {
    direction: "RL",
    nodes: [
      { id: "F", isGroup: true, label: "編集" },
      {
        id: "S",
        isGroup: true,
        label: "記録",
        parentId: "F",
        cssStyles: ["stroke-width:6px"],
      },
      { id: "P", isGroup: true, label: "索引" },
      { id: "A", parentId: "S", label: "EditorialReferenceIdentifier" },
      { id: "B", parentId: "S", label: "索引の表記を<br/><br/>確認する" },
      { id: "C", parentId: "P", label: "初校" },
      { id: "D", parentId: "P", label: "登録" },
    ],
    edges: [
      { id: "AB", start: "A", end: "B" },
      {
        id: "BC",
        start: "B",
        end: "C",
        label: "編集部と係が両方確認した場合",
        pattern: "dotted",
      },
      { id: "CD", start: "C", end: "D" },
    ],
  };
  const localMeasure = (text: string, font: PrintFont) =>
    [...text].reduce(
      (sum, ch) => sum + (ch.charCodeAt(0) < 128 ? 0.5 : 1) * font.size,
      0,
    );
  const paper = {
    ...options,
    paperWidth: 446,
    paperHeight: 680,
    paperFold: "auto" as const,
  };
  const old = arrangeForPaper(
    raw,
    { ...paper, paperFoldWhen: "overflow" },
    localMeasure,
  );
  const chart = arrangeForPaper(
    raw,
    { ...paper, paperFoldWhen: "elongated" },
    localMeasure,
  );
  expect(old.fold).toBeUndefined();
  expect(chart.fold?.frameRanks).toBe(true);
  expect(chart.nodes.find((n) => n.id === "A")?.label.lines).toEqual([
    "EditorialReferenceIdentifier",
  ]);
  expect(chart.nodes.find((n) => n.id === "B")?.label.lines).toContain("");
});

test("hard line breaks and Japanese boundaries are excluded from broken identifiers", () => {
  expect(brokenWords("ab<br/>cd", ["ab", "cd"])).toBe(0);
  expect(brokenWords("ab<br/><br/>cd", ["ab", "", "cd"])).toBe(0);
  expect(
    brokenWords("記録をVersion2で開く", ["記録をVer", "sion2で", "開く"]),
  ).toBe(1);
});
