import { expect, test } from "bun:test";
import { sequenceCaptionAuditRows } from "../src/native-sequence-readability";

const source = "Authentication<br/><br/>Service is ready";
test("生成空行は原稿の同じ文字位置の空行へ照合する", () => {
  expect(
    sequenceCaptionAuditRows(
      source,
      ["Authentication", "\u200b", "Service is ready"],
      [false, true, false],
    ),
  ).toEqual(["Authentication", "", "Service is ready"]);
  expect(
    sequenceCaptionAuditRows(
      "前<br/><br/><br/>後",
      ["前", "\u200b", "\u200b", "後"],
      [false, true, true, false],
    ),
  ).toEqual(["前", "", "", "後"]);
});
test("空行の削除・追加・移動や偽のマーカーを未計測にする", () => {
  for (const [rows, markers] of [
    [
      ["Authentication", "Service is ready"],
      [false, false],
    ],
    [
      ["Authentication", "\u200b", "Service is ready"],
      [false, false, false],
    ],
    [
      ["Authentication", "Service", "\u200b", " is ready"],
      [false, false, true, false],
    ],
    [
      ["Authentication", "\u200b", "\u200b", "Service is ready"],
      [false, true, true, false],
    ],
    [
      ["Authentication", "X", "Service is ready"],
      [false, true, false],
    ],
  ] as const)
    expect(
      sequenceCaptionAuditRows(source, [...rows], [...markers]),
    ).toBeUndefined();
});
test("作者のU+200Bや空白だけの条件を生成空行に変換しない", () => {
  expect(
    sequenceCaptionAuditRows(
      "Authentication<br/>\u200b<br/>Service is ready",
      ["Authentication", "\u200b", "Service is ready"],
      [false, true, false],
    ),
  ).toBeUndefined();
  expect(
    sequenceCaptionAuditRows("\u200b", ["\u200b"], [false]),
  ).toBeUndefined();
  expect(
    sequenceCaptionAuditRows(" <br/> ", ["", ""], [false, false]),
  ).toBeUndefined();
  expect(
    sequenceCaptionAuditRows(
      "<b>Authentication</b><br/><br/>Service",
      ["Authentication", "\u200b", "Service"],
      [false, true, false],
    ),
  ).toBeUndefined();
});
