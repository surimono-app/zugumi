import { expect, test } from "bun:test";
import type { EngineTheme } from "../src/engines/types";
import {
  chartPaperConfig,
  kanbanColumns,
  prepareChartSource,
} from "../src/native-chart-profiles";
import { paperPreset } from "../src/paper";
import { luminance } from "../src/theme/readability";

const theme: EngineTheme = {
  nodeFont: "Noto Sans CJK JP",
  edgeFont: "Noto Sans CJK JP",
  headingFont: "Noto Sans CJK JP",
  nodeSizePx: 12,
  edgeSizePx: 12,
  headingSizePx: 14,
  strokeWidthPx: 1,
  paper: "#fff",
  ink: "#111",
  stroke: "#222",
  nodeFill: "#eee",
  headerFill: "#ddd",
  accent: "#333",
};

test("新しい図種のキャンバスは本文の物理寸法から決まり、未知の図種は扱わない", () => {
  const a4 = chartPaperConfig("xychart-beta", paperPreset("A4"), theme, false);
  const a5 = chartPaperConfig("xychart-beta", paperPreset("A5"), theme, false);
  if (!a4?.xyChart || !a5?.xyChart) throw new Error("missing XY profile");
  expect(a4.xyChart.width).toBeGreaterThan(a5.xyChart.width);
  expect(a5.xyChart.useMaxWidth).toBe(false);
  expect(
    chartPaperConfig("flowchart", paperPreset("A5"), theme, false),
  ).toBeUndefined();
});

test("Treemapの追加候補は高さを使い、ホスト倍率があっても紙面を越えない", () => {
  const paper = { ...paperPreset("A5"), plannedScale: 1.25 };
  const standard = chartPaperConfig("treemap-beta", paper, theme, false);
  const alternate = chartPaperConfig("treemap-beta", paper, theme, true);
  if (!standard?.treemap || !alternate?.treemap)
    throw new Error("missing Treemap profile");
  expect(alternate.treemap.nodeWidth).toBe(standard.treemap.nodeWidth);
  expect(alternate.treemap.nodeHeight).toBeGreaterThan(
    standard.treemap.nodeHeight,
  );
  expect(
    alternate.treemap.nodeHeight * 10 * 0.75 * paper.plannedScale,
  ).toBeLessThanOrEqual(paper.heightPt);
});

test("Kanbanは原稿の列を数え、工程の順序や段数を書き換えない", () => {
  const source =
    "kanban\n todo[準備]\n  task[API契約]\n doing[実装]\n  job[処理]\n done[完了]\n";
  expect(kanbanColumns(source)).toBe(3);
  expect(
    kanbanColumns("kanban\n %% note\n todo[準備]\n  task[API契約]\n"),
  ).toBe(1);
  const result = chartPaperConfig(
    "kanban",
    paperPreset("A5"),
    theme,
    true,
    source,
  );
  if (!result?.kanban) throw new Error("missing Kanban profile");
  expect(result.kanban.sectionWidth).toBeLessThan(150);
  expect(source).toContain("todo[準備]");
});

test("Packetのビット数と番号方向を固定せず、全図種の作者データを保持する", () => {
  const result = chartPaperConfig(
    "packet-beta",
    paperPreset("A5"),
    theme,
    false,
  );
  if (!result?.packet) throw new Error("missing packet profile");
  expect(result.packet).not.toHaveProperty("bitsPerRow");
  expect(result.packet).not.toHaveProperty("bitOrder");
  expect(result.themeVariables).toMatchObject({
    packet: { byteFontSize: "12px" },
  });
  expect(result.themeVariables).not.toHaveProperty("fontFamily");
});

test("XYの系列と凡例には白紙でも読めるテーマ由来の濃淡を使う", () => {
  const result = chartPaperConfig(
    "xychart-beta",
    paperPreset("A5"),
    { ...theme, paper: "#ffffff", ink: "#202326" },
    false,
  );
  expect(result?.themeVariables).toHaveProperty("xyChart.plotColorPalette");
  const palette = result?.themeVariables?.xyChart?.plotColorPalette;
  if (!palette) throw new Error("missing palette");
  const values = palette
    .split(",")
    .map((color) =>
      luminance(
        `rgb(${[1, 3, 5].map((i) => Number.parseInt(color.slice(i, i + 2), 16)).join(",")})`,
      ),
    );
  expect(values).toHaveLength(6);
  for (const value of values)
    expect(1.05 / ((value ?? 1) + 0.05)).toBeGreaterThanOrEqual(3);
});

test("Sankeyの日本語CSVはラベルだけを符号化し、値・引用内カンマ・二重引用を保持する", () => {
  const source =
    'sankey-beta\n"注文,受付","確定""済",12.5\n"確定""済",Archive,12.5\n';
  const plan = prepareChartSource("sankey-beta", source);
  expect([...plan.labels.values()]).toEqual(["注文,受付", '確定"済']);
  expect(plan.source.split(",12.5")).toHaveLength(3);
  expect(plan.source).toContain("Archive");
  expect(prepareChartSource("sankey-beta", "sankey-beta\nA,B,3\n").source).toBe(
    "sankey-beta\nA,B,3\n",
  );
  expect(
    prepareChartSource("sankey-beta", 'sankey-beta\n"未完了,A,3\n').labels.size,
  ).toBe(0);
});

test("CSVに見える日本語コメントを辺へ変えず、引用中の%%はラベルとして保つ", () => {
  const source =
    'sankey-beta\n%% 説明,後段,10\n　%% 全角字下げ,後段,10\n"注文","確定",20\n"%% 注記","確定",3\n';
  const plan = prepareChartSource("sankey-beta", source);
  expect(plan.source).toContain("%% 説明,後段,10\n");
  expect(plan.source).toContain("　%% 全角字下げ,後段,10\n");
  expect([...plan.labels.values()]).toEqual(["注文", "確定", "%% 注記"]);
});

test("Sankeyの改行付き引用・空欄・既存トークン風識別子・数値表記を保持する", () => {
  const source =
    'sankey-beta\nZUGUMI_U0_0__,"注文\n受付",2.50\n"注文\n受付","",2.50\n';
  const plan = prepareChartSource("sankey-beta", source);
  expect([...plan.labels.values()]).toEqual(["注文\n受付"]);
  expect(plan.source).toContain("ZUGUMI_U0_0__,");
  expect(plan.source).toContain(',"",2.50\n');
  expect(plan.source.split("2.50")).toHaveLength(3);
  expect(
    [...plan.labels.keys()].every((token) => !source.includes(token)),
  ).toBe(true);
  const invalid = 'sankey-beta\n"注文","確定",20,extra\n';
  expect(prepareChartSource("sankey-beta", invalid).source).toBe(invalid);
});
