import { expect, test } from "bun:test";
import { ganttTaskLines } from "../src/engines/gantt-labels";
import { breakLabel } from "../src/layout/measure";

const task = "新しい注文管理テーブルへデータを移行する ";
const measure = (text: string) =>
  Array.from(text).reduce((width, c) => width + (c === " " ? 0.33 : 1), 0);

test("keep a Japanese Gantt task word intact within the same two rows", () => {
  const before = breakLabel(task, 13, measure);
  expect(before).toEqual(["新しい注文管理テーブ", "ルへデータを移行する "]);
  const after = ganttTaskLines(task, 13, measure);
  expect(after).toEqual(["新しい注文管理テーブルへ", "データを移行する "]);
  expect(after.join("")).toBe(task);
  expect(after.every((line) => measure(line) <= 13)).toBe(true);
});

test("keep the existing Gantt wrap if avoiding a split needs an extra row", () => {
  expect(breakLabel(task, 10.5, measure, true)).toHaveLength(3);
  expect(ganttTaskLines(task, 10.5, measure)).toEqual(
    breakLabel(task, 10.5, measure),
  );
});

test("preserve explicit Japanese breaks and unaffected Latin labels", () => {
  for (const label of [
    "新しい注文管理テーブ<br>ルへデータを移行する ",
    "database schema migration ",
    "データ移行",
    "既存の注文と顧客データの関係を照合する ",
  ]) {
    expect(ganttTaskLines(label, 13, measure)).toEqual(
      breakLabel(label, 13, measure),
    );
  }
});

for (const [description, label, width] of [
  ["without kana", "验证新的订单管理界面并迁移数据库", 9],
  ["with Arabic semicolon", "新しい注文管理؛テーブルへデータを移行する ", 13],
  ["with Arabic tatweel", "新しい注文管理ـテーブルへデータを移行する ", 13],
  ["with RTL script", "مرحبا 新しい注文管理テーブルへデータ移行", 12],
  [
    "with literal bidi override",
    "新しい注文管理\u202eテーブルへ\u202cデータを移行する ",
    13,
  ],
  [
    "with encoded bidi override",
    "新しい注文管理&#x202e;テーブルへ&#x202c;データを移行する ",
    13,
  ],
] as const) {
  test(`preserve existing wrap ${description}`, () => {
    const visibleWidth = (text: string) =>
      measure(text.replace(/\p{Bidi_Control}/gu, ""));
    const baseline = breakLabel(label, width, visibleWidth);
    expect(baseline).toHaveLength(2);
    expect(ganttTaskLines(label, width, visibleWidth)).toEqual(baseline);
  });
}

test("retain word boundaries with ordinary Japanese punctuation and Latin text", () => {
  for (const [label, width, expected] of [
    [
      "新しい注文管理「テーブル」へデータを移行する ",
      14,
      ["新しい注文管理「テーブル」へ", "データを移行する "],
    ],
    [
      "SQLの注文管理テーブルへデータを移行する ",
      13,
      ["SQLの注文管理テーブルへ", "データを移行する "],
    ],
  ] as const) {
    expect(breakLabel(label, width, measure)).not.toEqual(expected);
    expect(ganttTaskLines(label, width, measure)).toEqual([...expected]);
  }
});
