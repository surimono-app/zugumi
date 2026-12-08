import { expect, test } from "bun:test";
import { sequenceSameRowHeadingLines } from "../src/native-sequence-self-heading";

test("automatic Japanese headings break at natural word boundaries", () => {
  const measure = (text: string) => text.length * 16;
  for (const [text, expected] of [
    ["受付窓口", ["受付", "窓口"]],
    ["認証基盤", ["認証", "基盤"]],
    ["注文受付", ["注文", "受付"]],
    ["在庫管理", ["在庫", "管理"]],
    ["決済処理", ["決済", "処理"]],
    ["配送手配", ["配送", "手配"]],
  ] as const) {
    const rows = sequenceSameRowHeadingLines(text, measure);
    expect(rows).toEqual([...expected]);
    expect(rows?.join("")).toBe(text);
  }
});

test("heading donation preserves explicit rows and indivisible identifiers", () => {
  const measure = (text: string) => text.length * 16;
  for (const text of [
    "受付<br>窓口",
    "受付\n窓口",
    "受付 窓口",
    "InventoryService",
    "受付API",
    "窓口",
    "",
  ])
    expect(sequenceSameRowHeadingLines(text, measure)).toBeUndefined();
  expect(sequenceSameRowHeadingLines("受付窓口", () => NaN)).toBeUndefined();
  expect(
    sequenceSameRowHeadingLines("受付窓口", () => Infinity),
  ).toBeUndefined();
  expect(sequenceSameRowHeadingLines("受付窓口", () => 0)).toBeUndefined();
});

test("a heading must release substantial measured width", () => {
  expect(
    sequenceSameRowHeadingLines("受付窓口", (text) =>
      text === "受付窓口" ? 100 : text === "受付" ? 90 : 10,
    ),
  ).toBeUndefined();
});
