import { expect, test } from "bun:test";
import { cssPxToPt, paperPreset } from "../src/paper";
import { settings } from "../src/request";
import { builtinThemes, resolveTheme } from "../src/theme";

const resolved = resolveTheme(builtinThemes.sumikei);
if (!resolved.ok) throw new Error("標準テーマを読み込めません。");
const theme = resolved.value;
const fonts = {
  node: "Noto Sans CJK JP",
  group: "Noto Sans CJK JP",
  edge: "Noto Sans CJK JP",
};

// Frozen RC16 settings for Sumikei/A5. The optional body minimum must not
// change ordinary calls or publisher-required node and heading dimensions.
const legacy = {
  engine: {
    nodeFont: "Noto Sans CJK JP",
    edgeFont: "Noto Sans CJK JP",
    headingFont: "Noto Sans CJK JP",
    nodeSizePx: 12,
    edgeSizePx: 10,
    headingSizePx: 12,
    strokeWidthPx: 0.666667,
    paper: "#ffffff",
    ink: "#202326",
    stroke: "#303437",
    nodeFill: "#ffffff",
    edgeFinish: "native",
    headerFill: "#e2e4e5",
    accent: "#404b51",
  },
  layout: {
    paperWidth: 445.98425196850394,
    paperHeight: 680.3149606299213,
    node: { family: "Noto Sans CJK JP", size: 12 },
    edge: { family: "Noto Sans CJK JP", size: 10 },
    heading: { family: "Noto Sans CJK JP", size: 12 },
    strokeWidth: 0.666667,
    paddingX: 6,
    paddingY: 4.199999999999999,
    edgePadding: 2.6666666666666665,
    ink: "#202326",
    stroke: "#303437",
    paper: "#ffffff",
    headerFill: "#e2e4e5",
    accent: "#404b51",
    headerStyle: "band",
    edgeFinish: "native",
    nodeFill: "#ffffff",
  },
} satisfies ReturnType<typeof settings>;

test.each([
  [1, 13.3334],
  [0.8, 16.6667],
  [0.7, 19.0477],
])("本文下限10ptはCSSの6桁直列化後も下回らない: 倍率%s", (scale, px) => {
  const result = settings(theme, fonts, paperPreset("A5", 15, scale), 10);
  expect(result.engine.nodeSizePx).toBe(px);
  expect(result.engine.headingSizePx).toBe(px);
  for (const value of [result.engine.nodeSizePx, result.engine.headingSizePx]) {
    const serialized = Number(value.toPrecision(6));
    expect(cssPxToPt(serialized) * scale).toBeGreaterThanOrEqual(10);
    expect(cssPxToPt(serialized) * scale).toBeLessThan(10.0001);
  }
  expect(result.layout.node.size).toBe(result.engine.nodeSizePx);
  expect(result.layout.heading.size).toBe(result.engine.headingSizePx);
});

test("下限未指定と既存寸法以下の下限はRC16の全設定を保つ", () => {
  const paper = paperPreset("A5");
  expect(settings(theme, fonts, paper)).toEqual(legacy);
  expect(settings(theme, fonts, paper, undefined)).toEqual(legacy);
  expect(settings(theme, fonts, paper, 8)).toEqual(legacy);
});

test.each(["nodePt", "groupPt"] as const)(
  "出版社が必須にした%sは本文下限によって変更しない",
  (name) => {
    const fixed = { ...theme, requiredProperties: [`sizes.${name}`] };
    const result = settings(fixed, fonts, paperPreset("A5"), 10);
    expect(result.engine.nodeSizePx).toBe(name === "nodePt" ? 12 : 13.3334);
    expect(result.engine.headingSizePx).toBe(name === "groupPt" ? 12 : 13.3334);
    expect(result.engine.edgeSizePx).toBe(legacy.engine.edgeSizePx);
    expect(result.engine.strokeWidthPx).toBe(legacy.engine.strokeWidthPx);
  },
);

test("本文と見出しを両方必須にした場合は従来設定を保つ", () => {
  const fixed = {
    ...theme,
    requiredProperties: ["sizes.nodePt", "sizes.groupPt"],
  };
  expect(settings(fixed, fonts, paperPreset("A5"), 10)).toEqual(legacy);
});
