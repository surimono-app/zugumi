import { expect, test } from "bun:test";
import { geometryIssues } from "../../src/layout/geometry";
import { breakLabel, wrappingMetrics } from "../../src/layout/measure";
import { arrangeForPaper } from "../../src/layout/plugin";
import type { PaperLayoutOptions } from "../../src/layout/types";
import { options } from "./settings";

const graphemes = new Intl.Segmenter("ja", { granularity: "grapheme" });
const width = (text: string) =>
  Array.from(graphemes.segment(text), ({ segment }) =>
    /^[ -~]+$/.test(segment) ? 5 : 10,
  ).reduce((sum, value) => sum + value, 0);

const automaticFit = {
  mode: "auto",
  ptPerPx: 0.75,
  minBodyPt: 8,
  minEdgePt: 7.5,
  lockPadding: false,
  paginateHeight: false,
} satisfies NonNullable<PaperLayoutOptions["fitPolicy"]>;

test("和文分割の計数は印刷候補だけが明示的に有効にする", () => {
  const source = "02 原本確認";
  const lines = ["02 原", "本確認"];
  expect(wrappingMetrics(source, lines).wordSplits).toBe(0);
  expect(wrappingMetrics(source, lines, true).wordSplits).toBe(1);
  expect(wrappingMetrics("02 原<br/>本確認", lines, true).wordSplits).toBe(0);
  expect(
    wrappingMetrics("OrderService", ["Order", "Service"], true).wordSplits,
  ).toBe(1);
});

test.each(["02 原本確認", "03 入力検証", "07 結果照合", "10 受領確認"])(
  "幅を保ったまま番号付き工程名を単語間で折る: %s",
  (source) => {
    const legacy = breakLabel(source, 35, width);
    const candidate = breakLabel(source, 35, width, true);
    expect(wrappingMetrics(source, legacy, true).wordSplits).toBe(1);
    expect(candidate).toEqual([source.slice(0, 5), source.slice(5)]);
    expect(candidate.join("")).toBe(source);
    expect(candidate.every((line) => width(line) <= 35)).toBe(true);
    expect(wrappingMetrics(source, candidate, true).wordSplits).toBe(0);
  },
);

test("番号と二つの単語が二行では入らない幅は三行の候補にする", () => {
  expect(breakLabel("02 原本確認", 30, width, true)).toEqual([
    "02 ",
    "原本",
    "確認",
  ]);
  expect(breakLabel("02 原本確認", 30, width)).toEqual(["02 原", "本確認"]);
});

test("和文候補でも明示改行、空白、空行を結合しない", () => {
  const source = "02 原<br/>本確認\n\n 注文API\n";
  const candidate = breakLabel(source, 35, width, true);
  expect(candidate).toEqual(["02 原", "本確認", "", " 注文", "API", ""]);
  expect(candidate.join("")).toBe("02 原本確認 注文API");
});

test("和文候補が欧文識別子とURLだけの従来分割を変更しない", () => {
  for (const source of [
    "OrderService",
    "GET /v1/orders",
    "https://example.invalid/orders",
  ]) {
    for (const limit of [25, 40, 75]) {
      const candidate = breakLabel(source, limit, width, true);
      expect(candidate).toEqual(breakLabel(source, limit, width));
      expect(candidate.join("")).toBe(source);
    }
  }
});

test("和文の候補も約物の禁則と複合絵文字を保つ", () => {
  const source = "承認（注文API）を確認、家族👩‍👩‍👧‍👦へ通知。";
  const candidate = breakLabel(source, 50, width, true);
  expect(candidate.join("")).toBe(source);
  expect(
    candidate.every((line) => !/[（「]$/.test(line) && !/^[）、。]/.test(line)),
  ).toBe(true);
  expect(candidate.filter((line) => line.includes("👩‍👩‍👧‍👦"))).toHaveLength(1);
});

test("和文の計数でも濁点と異体字セレクターを単語境界にしない", () => {
  const source = "確認したか\u3099監査記録を送信";
  const candidate = breakLabel(source, 35, width, true);
  expect(candidate.join("")).toBe(source);
  expect(candidate.every((line) => !/^\p{M}/u.test(line))).toBe(true);
  const variant = breakLabel("資料葛\u{e0100}確認", 20, width, true);
  expect(variant.join("")).toBe("資料葛\u{e0100}確認");
  expect(variant.every((line) => !/^\p{M}/u.test(line))).toBe(true);
  expect(variant.some((line) => line.includes("葛\u{e0100}"))).toBe(true);
});

test("長い段落は従来の改行と計測量を保ち、追加の単語探索をしない", () => {
  const source = "受領確認と通知準備を行う。".repeat(100);
  let oldCalls = 0,
    newCalls = 0;
  const oldLines = breakLabel(source, 70, (text) => {
    oldCalls++;
    return width(text);
  });
  const newLines = breakLabel(
    source,
    70,
    (text) => {
      newCalls++;
      return width(text);
    },
    true,
  );
  expect(newLines).toEqual(oldLines);
  expect(newLines.join("")).toBe(source);
  expect(newCalls).toBe(oldCalls);
  expect(newCalls).toBeLessThan(source.length * 6);
});

test("一語も入らない狭い幅で文字を失わず、従来の有限分割へ戻る", () => {
  const source = "原本確認";
  const candidate = breakLabel(source, 9, width, true);
  expect(candidate.join("")).toBe(source);
  expect(candidate).toEqual(breakLabel(source, 9, width));
  expect(candidate).toHaveLength(4);
});

test("自動組版だけが和文の分割を検出して別の改行候補を比較する", () => {
  const source = {
    direction: "TB",
    nodes: [{ id: "n", label: "02 原本確認" }],
    edges: [],
  };
  const paper: PaperLayoutOptions = {
    ...options,
    lineEm: 3.1,
    fitPolicy: automaticFit,
  };
  const measured = (text: string, font: { size: number }) =>
    (width(text) * font.size) / 10;
  const fixed = arrangeForPaper(
    source,
    { ...paper, fitPolicy: { ...automaticFit, mode: "fixed" } },
    measured,
  );
  const automatic = arrangeForPaper(source, paper, measured);
  expect(fixed.nodes[0].label.lines).toEqual(["02 原", "本確認"]);
  expect(fixed.printFit?.candidates).toBe(1);
  expect(automatic.nodes[0].label.lines.join("")).toBe(source.nodes[0].label);
  expect(automatic.nodes[0].label.lines).not.toEqual(
    fixed.nodes[0].label.lines,
  );
  expect(automatic.printFit?.candidates).toBeGreaterThan(1);
  expect(automatic.printFit?.wordSplits).toBe(0);
  expect(automatic.printFit?.bodyPt).toBe(9);
  expect(automatic.printFit?.fits).toBe(true);
  expect(geometryIssues(automatic)).toEqual([]);
});

test("二行へ折り返す番号付き12工程は単語、9pt、接続順、本文収容を保つ", () => {
  const labels = [
    "01 受入",
    "02 原本確認",
    "03 入力検証",
    "04 担当照会",
    "05 保存準備",
    "06 保存",
    "07 結果照合",
    "08 通知準備",
    "09 通知",
    "10 受領確認",
    "11 監査記録",
    "12 完了",
  ];
  const source = {
    direction: "LR",
    nodes: labels.map((label, i) => ({
      id: `n${i}`,
      label,
      shape: i === 3 ? "diamond" : "rect",
    })),
    edges: labels.slice(1).map((_, i) => ({
      id: `e${i}`,
      start: `n${i}`,
      end: `n${i + 1}`,
      arrowTypeEnd: "arrow_point",
    })),
  };
  const paper: PaperLayoutOptions = {
    ...options,
    paperFold: "branches",
    paperFoldLanes: 2,
    paperFoldStyle: "return",
    fitPolicy: automaticFit,
  };
  const measured = (text: string, font: { size: number }) =>
    Array.from(text).reduce(
      (sum, char) => sum + (/\d/.test(char) ? 0.555 : char === " " ? 0.224 : 1),
      0,
    ) * font.size;
  const fixed = arrangeForPaper(
    source,
    { ...paper, fitPolicy: { ...automaticFit, mode: "fixed" } },
    measured,
  );
  const automatic = arrangeForPaper(source, paper, measured);
  expect(fixed.printFit?.wordSplits).toBeGreaterThan(0);
  expect(automatic.printFit?.wordSplits).toBe(0);
  expect(automatic.printFit?.fits).toBe(true);
  expect(automatic.printFit?.bodyPt).toBe(9);
  expect(automatic.fold).toMatchObject({
    lanes: 2,
    style: "return",
    axis: "rows",
  });
  expect(automatic.nodes.map((node) => node.label.lines.join(""))).toEqual(
    labels,
  );
  expect(automatic.edges.map((edge) => [edge.start, edge.end])).toEqual(
    source.edges.map((edge) => [edge.start, edge.end]),
  );
  expect(geometryIssues(automatic)).toEqual([]);
});

test("指定二段の和英混在工程は二段分の幅で識別子を保ち、9ptで収める", () => {
  const labels = [
    "01 注文APIで受付",
    "02 入力JSONを検証",
    "03 OrderServiceで照会",
    "04 注文記録を保存",
    "05 HTTP応答を作成",
    "06 通知APIを呼出",
    "07 結果JSONを照合",
    "08 監査記録を保存",
  ];
  const source = {
    direction: "LR",
    nodes: labels.map((label, i) => ({ id: `n${i}`, label })),
    edges: labels.slice(1).map((_, i) => ({
      id: `e${i}`,
      start: `n${i}`,
      end: `n${i + 1}`,
      arrowTypeEnd: "arrow_point",
    })),
  };
  const paper: PaperLayoutOptions = {
    ...options,
    paperFold: "branches",
    paperFoldLanes: 2,
    paperFoldStyle: "return",
    fitPolicy: automaticFit,
  };
  const measured = (text: string, font: { size: number }) =>
    Array.from(text).reduce(
      (sum, char) =>
        sum +
        (/\d/.test(char)
          ? 0.555
          : char === " "
            ? 0.224
            : /[A-Za-z]/.test(char)
              ? 0.55
              : 1),
      0,
    ) * font.size;
  const automatic = arrangeForPaper(source, paper, measured);
  expect(automatic.printFit?.wordSplits).toBe(0);
  expect(automatic.printFit?.bodyPt).toBe(9);
  expect(automatic.printFit?.fits).toBe(true);
  expect(automatic.fold).toMatchObject({
    lanes: 2,
    style: "return",
    axis: "rows",
  });
  expect(
    automatic.nodes[2].label.lines.some((line) =>
      line.includes("OrderService"),
    ),
  ).toBe(true);
  expect(automatic.nodes.map((node) => node.label.lines.join(""))).toEqual(
    labels,
  );
  expect(automatic.edges.map((edge) => [edge.start, edge.end])).toEqual(
    source.edges.map((edge) => [edge.start, edge.end]),
  );
  expect(geometryIssues(automatic)).toEqual([]);
});
