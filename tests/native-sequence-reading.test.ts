import { expect, test } from "bun:test";
import type { NativeLabelReadabilityAudit } from "../src/native-label-readability";
import { preferNativeCandidate } from "../src/native-paper";

const condition = (label: string, lines: string[]) => ({
  role: "condition" as const,
  label,
  lines,
  wordSplits: 0,
  stacked: false,
});
const label = "[予約処理を実行できる場合]";
const narrow = condition(label, ["[予約", "処理を", "実行", "できる", "場合]"]);
const wide = condition(label, ["[予約処理を", "実行できる場合]"]);
const audit = (
  details: NativeLabelReadabilityAudit["details"],
): NativeLabelReadabilityAudit => ({
  complete: true,
  measuredLabels: details.length,
  unmeasuredLabels: 0,
  wordSplitLabels: 0,
  wordSplits: 0,
  stackedLabels: 0,
  signature: "same sequence source",
  reasons: [],
  details,
});
const geometry = (details: NativeLabelReadabilityAudit["details"]) => ({
  outsideLabels: 0,
  overlappingLabels: 0,
  overfullLabels: 0,
  textCount: 30,
  textKey: "same original sequence text",
  smallestTextPt: 9,
  sequenceCaptionsCrowded: true,
  readability: audit(details),
});

test("同じ文字寸法で日本語条件の細い列を減らす", () => {
  expect(preferNativeCandidate(geometry([narrow]), geometry([wide]))).toBe(
    true,
  );
  expect(
    preferNativeCandidate(
      { ...geometry([narrow]), sequenceCaptionsCrowded: false },
      geometry([wide]),
    ),
  ).toBe(false);
});

test("日本語条件の改行削減も文字寸法と幾何の保護を越えない", () => {
  const before = geometry([narrow]);
  const after = geometry([wide]);
  for (const change of [
    { smallestTextPt: 8.99 },
    { outsideLabels: 1 },
    { overlappingLabels: 1 },
    { overfullLabels: 1 },
    { textKey: "missing condition" },
    { readability: { ...after.readability, complete: false } },
    { readability: { ...after.readability, signature: "another source" } },
    { readability: { ...after.readability, wordSplits: 1 } },
  ]) {
    expect(preferNativeCandidate(before, { ...after, ...change })).toBe(false);
  }
});

test("ある条件の改善で別条件の行数増加を相殺しない", () => {
  const second = "[確認結果に応じて再処理する]";
  const before = geometry([narrow, condition(second, [second])]);
  const after = geometry([
    wide,
    condition(second, ["[確認結果に応じて", "再処理する]"]),
  ]);
  expect(preferNativeCandidate(before, after)).toBe(false);
});

test("同文の複数条件を取り違えて片方の悪化を隠さない", () => {
  const before = geometry([narrow, wide]);
  const third = condition(label, ["[予約処理を", "実行できる", "場合]"]);
  expect(preferNativeCandidate(before, geometry([wide, third]))).toBe(false);
  expect(preferNativeCandidate(before, geometry([wide, wide]))).toBe(true);
});

test("作者改行と空行を行数削減の理由にしない", () => {
  const authored = "[予約<br/>処理を<br/><br/>実行できる場合]";
  const before = geometry([
    condition(authored, ["[予約", "処理を", "", "実行できる場合]"]),
  ]);
  const after = geometry([
    condition(authored, ["[予約処理を", "実行できる場合]"]),
  ]);
  expect(preferNativeCandidate(before, after)).toBe(false);
});

test("同文の作者条件を入れ替えて個別の行数増加を隠さない", () => {
  const authored = "確認<br/>結果を保存";
  const first = condition(authored, ["確認", "結果を保存"]);
  const second = condition(authored, ["確認", "結果を", "保存"]);
  expect(
    preferNativeCandidate(
      geometry([narrow, first, second]),
      geometry([wide, second, first]),
    ),
  ).toBe(false);
  expect(
    preferNativeCandidate(
      geometry([narrow, first, first]),
      geometry([wide, first, first]),
    ),
  ).toBe(true);
});

test("英語条件や短い日本語条件の改行には今回の優先を付けない", () => {
  for (const [first, second] of [
    [
      condition("[request is ready now]", ["[request", "is", "ready", "now]"]),
      condition("[request is ready now]", ["[request is ready now]"]),
    ],
    [condition(label, ["[予約処理を", "実行できる", "場合]"]), wide],
  ]) {
    expect(preferNativeCandidate(geometry([first]), geometry([second]))).toBe(
      false,
    );
  }
});

test("欠落・重複した文字と条件の数が違う候補は採用しない", () => {
  expect(
    preferNativeCandidate(
      geometry([narrow]),
      geometry([condition(label, ["[予約処理を実行できる]"])]),
    ),
  ).toBe(false);
  expect(
    preferNativeCandidate(geometry([narrow, narrow]), geometry([wide])),
  ).toBe(false);
});
