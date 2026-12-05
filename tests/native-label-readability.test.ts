import { expect, test } from "bun:test";
import { assessNativeLabelLines } from "../src/native-label-readability";

test("英語の語途中の分断を数え、自然な識別子境界は許容する", () => {
  expect(
    assessNativeLabelLines("AuthenticationService", [
      "AuthenticationServ",
      "ice",
    ]),
  ).toEqual({ wordSplits: 1, stacked: false });
  for (const [original, lines] of [
    ["AuthenticationService", ["Authentication", "Service"]],
    ["HTTPResponse", ["HTTP", "Response"]],
    ["OAuth2Token", ["OAuth", "2", "Token"]],
    ["save_order", ["save_", "order"]],
    ["save-order", ["save", "-order"]],
    ["token received", ["token", "received"]],
    ["認証結果を記録", ["認証結果", "を記録"]],
  ] as const) {
    expect(assessNativeLabelLines(original, [...lines])).toEqual({
      wordSplits: 0,
      stacked: false,
    });
  }
});

test("短い条件が三行以上の一字縦積みになったラベルを検出する", () => {
  expect(
    assessNativeLabelLines("追加の確認が必要", [..."追加の確認が必要"]),
  ).toEqual({ wordSplits: 0, stacked: true });
  expect(assessNativeLabelLines("ready", [..."ready"])).toEqual({
    wordSplits: 4,
    stacked: true,
  });
  expect(assessNativeLabelLines("確認", ["確", "認"])).toEqual({
    wordSplits: 0,
    stacked: false,
  });
  expect(assessNativeLabelLines("追加の確認", ["追加", "の", "確認"])).toEqual({
    wordSplits: 0,
    stacked: false,
  });
});

test("単独語や識別子の自然な境界で三行に分かれても縦積みとは判定しない", () => {
  for (const [original, lines] of [
    ["A B C", ["A", "B", "C"]],
    ["aB2", ["a", "B", "2"]],
    ["x-y-z", ["x", "-", "y", "-", "z"]],
    ["一 二 三", ["一", "二", "三"]],
  ] as const) {
    expect(assessNativeLabelLines(original, [...lines])).toEqual({
      wordSplits: 0,
      stacked: false,
    });
  }
});

test("作者の明示改行と空行を不自然な分断や縦積みと誤診断しない", () => {
  for (const [original, lines] of [
    ["AuthenticationServ<br/>ice", ["AuthenticationServ", "ice"]],
    ["r<br/>e<br/>a<br/>d<br/>y", [..."ready"]],
    ["追\n加\n\nの\n確\n認", ["追", "加", "", "の", "確", "認"]],
    ["追<br/>加の確認", ["追", "加", "の確認"]],
    ["保存 &amp; 検証", ["保存 &", "検証"]],
  ] as const) {
    expect(assessNativeLabelLines(original, [...lines])).toEqual({
      wordSplits: 0,
      stacked: false,
    });
  }
});

test("同一行の空白、結合文字、絵文字を文字数として誤解しない", () => {
  expect(
    assessNativeLabelLines("  token   received  ", ["token", " received"]),
  ).toEqual({
    wordSplits: 0,
    stacked: false,
  });
  expect(
    assessNativeLabelLines("Cafe\u0301Service", ["Cafe\u0301", "Service"]),
  ).toEqual({
    wordSplits: 0,
    stacked: false,
  });
  expect(assessNativeLabelLines("👩‍💻確認", ["👩‍💻", "確認"])).toEqual({
    wordSplits: 0,
    stacked: false,
  });
});

test("不一致、未知の装飾、過大な入力を計測済みのゼロにしない", () => {
  for (const [original, lines] of [
    ["AuthenticationService", ["Authentication", "Server"]],
    ["<b>保存</b>", ["保存"]],
    ["保存 &unknown;", ["保存 unknown"]],
    ["保存", []],
    ["x".repeat(2049), ["x".repeat(2049)]],
    ["x".repeat(65), Array.from({ length: 65 }, () => "x")],
  ] as const) {
    expect(assessNativeLabelLines(original, [...lines])).toBeUndefined();
  }
});
