import { expect, test } from "bun:test";
import {
  sequenceCaptionNeedsColumnSpace,
  sequenceCaptionRows,
} from "../src/native-sequence-caption";

const measure = (text: string) =>
  [...text].reduce(
    (sum, character) =>
      sum +
      (/[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u.test(character)
        ? 12
        : 6),
    0,
  );

test("日本語の自動四行以上だけが横幅候補を要求し、作者改行は除外する", () => {
  expect(
    sequenceCaptionNeedsColumnSpace("予約処理を確認する", [
      "[予約",
      "処理",
      "を確認",
      "する]",
    ]),
  ).toBe(true);
  expect(
    sequenceCaptionNeedsColumnSpace("予約処理を確認する", [
      "[予約処理",
      "を確認",
      "する]",
    ]),
  ).toBe(false);
  expect(
    sequenceCaptionNeedsColumnSpace("予約<br/>処理を確認する", [
      "[予約",
      "処理",
      "を確認",
      "する]",
    ]),
  ).toBe(false);
  expect(
    sequenceCaptionNeedsColumnSpace("予約\n処理を確認する", [
      "[予約",
      "処理",
      "を確認",
      "する]",
    ]),
  ).toBe(false);
  expect(
    sequenceCaptionNeedsColumnSpace("ReservationService is ready", [
      "[Reservation",
      "Service",
      "is",
      "ready]",
    ]),
  ).toBe(false);
});

test("タブ直下の枠幅で条件名をまとめ、文字と括弧を保つ", () => {
  const old = ["[", "追", "加", "の", "確", "認", "が", "必", "要", "]"];
  const rows = sequenceCaptionRows("追加の確認が必要", old, 77, measure);
  expect(rows?.length).toBeLessThanOrEqual(2);
  expect(rows?.join("")).toBe("[追加の確認が必要]");
  expect(rows?.every((row) => measure(row) <= 77)).toBe(true);
});

test("英文の細切れを減らし、原稿にあるハイフンと単語を残す", () => {
  const old = [
    "[A",
    "ut",
    "he",
    "nt",
    "ica",
    "tio",
    "nS",
    "er",
    "vic",
    "e",
    "is",
    "re",
    "ad",
    "y]",
  ];
  const rows = sequenceCaptionRows(
    "AuthenticationService is ready",
    old,
    88,
    measure,
  );
  expect(rows?.length).toBeLessThanOrEqual(4);
  expect(rows?.join("").replace(/\s/gu, "")).toBe(
    "[AuthenticationServiceisready]",
  );
  const hyphenated = sequenceCaptionRows(
    "pre-approved records remain",
    ["[pre-", "approved", "records", "remain]"],
    154,
    measure,
  );
  expect(hyphenated?.join("").replace(/\s/gu, "")).toBe(
    "[pre-approvedrecordsremain]",
  );
  expect(
    sequenceCaptionRows(
      "pre-approved records remain",
      ["[pre-approv", "ed records", "remain]"],
      120,
      measure,
    )?.length,
  ).toBe(2);
});

test("作者の改行・空行や不明な文字、余裕のない見出しは変更しない", () => {
  expect(
    sequenceCaptionRows(
      "承認済み<br/><br/>の場合",
      ["[承認済み", "", "の場合]"],
      120,
      measure,
    ),
  ).toBeUndefined();
  expect(
    sequenceCaptionRows("追加の確認が必要", ["[別の文字]"], 120, measure),
  ).toBeUndefined();
  expect(sequenceCaptionRows("条件", ["[条件]"], 120, measure)).toBeUndefined();
  expect(
    sequenceCaptionRows(
      "追加の確認が必要",
      ["[追加", "の確認", "が必要]"],
      24,
      measure,
    ),
  ).toBeUndefined();
  expect(
    sequenceCaptionRows("条件", ["[", "条", "件", "]"], Number.NaN, measure),
  ).toBeUndefined();
});

test("作者の改行と空行を残し、その各行の自動改行だけを減らす", () => {
  const rows = sequenceCaptionRows(
    "追加の<br/><br/>確認が必要",
    ["[追", "加", "の", "\u200b", "確", "認", "が", "必", "要", "]"],
    77,
    measure,
  );
  expect(rows?.[0]).toBe("[追加の");
  expect(rows?.[1]).toBe("");
  expect(rows?.slice(2).join("")).toBe("確認が必要]");
});
