import { expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { fitHorizontalText } from "../../src/layout/horizontal-fit";
import type {
  Direction,
  OfficialGraph,
  PrintFont,
} from "../../src/layout/types";
import { options } from "./settings";

const measure = (text: string, font: PrintFont) => text.length * font.size;

function make(direction: Direction): OfficialGraph {
  return {
    direction,
    nodes: [
      { id: "open", label: "窓口" },
      { id: "choice", shape: "diamond", label: "利用する時間帯はどれですか？" },
      { id: "first", label: "午前" },
      { id: "second", label: "午後" },
      { id: "close", label: "予約を記録する" },
    ],
    edges: [
      ["open", "choice"],
      ["choice", "first"],
      ["choice", "second"],
      ["first", "close"],
      ["second", "close"],
    ].map(([start, end], i) => ({
      id: `edge${i}`,
      start,
      end,
      arrowTypeEnd: "arrow_point",
    })),
  };
}
for (const direction of ["LR", "RL"] as const) {
  test(`${direction}で本文を超えた幅だけを折返しで回復する`, () => {
    const raw = make(direction),
      opts = { ...options, paperWidth: 335 };
    const g = makeMeasuredGraph(raw, opts, measure);
    const natural = placeGraph(g, opts);
    expect(natural.width).toBeGreaterThan(opts.paperWidth);
    const result = fitHorizontalText(raw, g, natural, opts, measure);
    expect(result.width).toBeLessThanOrEqual(opts.paperWidth);
    expect(result.height).toBeLessThanOrEqual(opts.paperHeight);
    expect(
      result.nodes.map((n) => [n.id, n.label.lines.join(""), n.shape, n.paint]),
    ).toEqual(
      natural.nodes.map((n) => [
        n.id,
        n.label.lines.join(""),
        n.shape,
        n.paint,
      ]),
    );
    expect(
      result.nodes.find((n) => n.id === "choice")?.label.lines.length,
    ).toBeGreaterThan(1);
    expect(geometryIssues(result)).toEqual([]);
    const roomy = { ...opts, paperWidth: 1000 };
    const rg = makeMeasuredGraph(raw, roomy, measure),
      rl = placeGraph(rg, roomy);
    expect(
      fitHorizontalText(raw, rg, rl, roomy, () => {
        throw Error("紙面に収まる図の再計測");
      }),
    ).toBe(rl);
    const tiny = { ...opts, paperHeight: 10 };
    expect(fitHorizontalText(raw, g, natural, tiny, measure)).toBe(natural);
  });
}

test("横並びの二つのグループをまたいでも本文幅に合わせて和文を改行できる", () => {
  const opts = { ...options, paperWidth: 280 };
  const raw: OfficialGraph = {
    direction: "LR",
    nodes: [
      { id: "g", label: "制作", isGroup: true },
      { id: "h", label: "編集", isGroup: true },
      ...["写真を選ぶ", "原稿を組む", "校正する", "配布する"].map(
        (label, i) => ({ id: `n${i}`, label, parentId: i < 2 ? "g" : "h" }),
      ),
    ],
    edges: [0, 1, 2].map((i) => ({
      id: `e${i}`,
      start: `n${i}`,
      end: `n${i + 1}`,
      arrowTypeEnd: "arrow_point",
    })),
  };
  const measured = makeMeasuredGraph(raw, opts, measure);
  const natural = placeGraph(measured, opts);
  expect(natural.width).toBeGreaterThan(opts.paperWidth);
  const result = fitHorizontalText(raw, measured, natural, opts, measure);
  expect(result.width).toBeLessThanOrEqual(opts.paperWidth);
  expect(result.height).toBeLessThanOrEqual(opts.paperHeight);
  expect(result.nodes.map((n) => n.label.lines.join(""))).toEqual(
    natural.nodes.map((n) => n.label.lines.join("")),
  );
  expect(geometryIssues(result)).toEqual([]);
});

test("横方向で条件ラベルの幅が紙面を占めるとき、その文字とサイズを保って折り返す", () => {
  const opts = { ...options, paperWidth: 235 };
  const raw: OfficialGraph = {
    direction: "RL",
    nodes: ["受付", "判断", "完了"].map((label, i) => ({ id: `n${i}`, label })),
    edges: ["承認された場合", "記録がある場合"].map((label, i) => ({
      id: `e${i}`,
      start: `n${i}`,
      end: `n${i + 1}`,
      label,
      arrowTypeEnd: "arrow_point",
    })),
  };
  const measured = makeMeasuredGraph(raw, opts, measure);
  const natural = placeGraph(measured, opts);
  expect(natural.width).toBeGreaterThan(opts.paperWidth);
  const result = fitHorizontalText(raw, measured, natural, opts, measure);
  expect(result.width).toBeLessThanOrEqual(opts.paperWidth);
  expect(result.edges.some((e) => (e.label?.lines.length ?? 0) > 1)).toBe(true);
  expect(
    result.edges.map((e) => [e.label?.lines.join(""), e.label?.font]),
  ).toEqual(natural.edges.map((e) => [e.label?.lines.join(""), e.label?.font]));
  expect(geometryIssues(result)).toEqual([]);
});

for (const direction of ["LR", "RL"] as const) {
  test(`${direction}の追加折返しでURL、語、空行、結合文字を保持する`, () => {
    const opts = { ...options, paperWidth: 220, paperHeight: 980 };
    const segmenter = new Intl.Segmenter("ja", { granularity: "grapheme" });
    const graphemes = (value: string) =>
      Array.from(segmenter.segment(value), (part) => part.segment);
    const mixedMeasure = (value: string, font: PrintFont) =>
      graphemes(value).reduce(
        (sum, c) => sum + (c.charCodeAt(0) < 128 ? 0.55 : 1) * font.size,
        0,
      );
    const link = "参照 https://example.test/a?x=1";
    const raw: OfficialGraph = {
      direction,
      nodes: [
        { id: "A", label: "受付<br/><br/> 入口" },
        { id: "B", label: "校正 PDF 版" },
        { id: "C", label: "か\u3099・𠮷・👩‍💻" },
      ],
      edges: [
        {
          id: "url",
          start: "A",
          end: "B",
          label: link,
          arrowTypeEnd: "arrow_point",
        },
        {
          id: "proof",
          start: "B",
          end: "C",
          label: "最終<br>確認",
          arrowTypeEnd: "arrow_point",
        },
      ],
    };
    const graph = makeMeasuredGraph(raw, opts, mixedMeasure),
      original = placeGraph(graph, opts);
    expect(original.width).toBeGreaterThan(opts.paperWidth);
    const result = fitHorizontalText(raw, graph, original, opts, mixedMeasure);
    expect(result.width).toBeLessThanOrEqual(opts.paperWidth);
    expect(result.height).toBeLessThanOrEqual(opts.paperHeight);
    const labels = Object.fromEntries(
      result.nodes.map((n) => [n.id, n.label.lines]),
    );
    const empty = labels.A.indexOf("");
    expect(empty).toBeGreaterThan(0);
    expect(labels.A.slice(0, empty).join("")).toBe("受付");
    expect(labels.A.slice(empty + 1).join("")).toBe(" 入口");
    expect(labels.B.join("")).toBe("校正 PDF 版");
    expect(labels.B.some((s) => s.includes("PDF"))).toBe(true);
    expect(labels.C.flatMap(graphemes)).toEqual(
      graphemes("か\u3099・𠮷・👩‍💻"),
    );
    const lines = result.edges[0].label?.lines ?? [];
    expect(lines.join("")).toBe(link);
    expect(lines.some((s) => s.includes("example"))).toBe(true);
    expect(result.edges[1].label?.lines.join("")).toBe("最終確認");
    expect(result.edges[1].label?.lines.some((s) => s.includes("終確"))).toBe(
      false,
    );
  });
}
