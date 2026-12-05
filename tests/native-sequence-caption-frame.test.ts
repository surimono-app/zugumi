import { expect, test } from "bun:test";
import { wrappingMetrics } from "../src/layout/measure";
import { sequenceCaptionFramePlan } from "../src/native-sequence-caption-frame";

const measure = (value: string) => [...value].length * 6;
const original = "AuthenticationService is ready";
const previous = ["[Authentica", "tionService ", "is ready]"];

test("不足する条件枠だけを広げ、英単語と他の参加者の領域を守る", () => {
  const plan = sequenceCaptionFramePlan(
    original,
    previous,
    { left: 100, right: 176 },
    { left: 40, right: 232 },
    measure,
  );
  expect(plan).toBeDefined();
  if (!plan) return;
  expect(plan.left).toBeGreaterThanOrEqual(40);
  expect(plan.right).toBeLessThanOrEqual(232);
  expect(plan.left).toBeLessThanOrEqual(100);
  expect(plan.right).toBeGreaterThanOrEqual(176);
  expect(plan.rows.join("").replace(/\s/gu, "")).toBe(
    "[AuthenticationServiceisready]",
  );
  expect(wrappingMetrics(`[${original}]`, plan.rows).wordSplits).toBe(0);
  expect(plan.rows.length).toBeLessThanOrEqual(previous.length);
});

test("片側の空間が足りない場合は空いている側だけを使う", () => {
  const plan = sequenceCaptionFramePlan(
    original,
    previous,
    { left: 100, right: 176 },
    { left: 100, right: 250 },
    measure,
  );
  expect(plan?.left).toBe(100);
  expect(plan?.right).toBeGreaterThan(176);
  expect(plan?.right).toBeLessThanOrEqual(250);
});

test("単語に必要な幅がない場合、外の参加者や親枠へはみ出さない", () => {
  expect(
    sequenceCaptionFramePlan(
      original,
      previous,
      { left: 100, right: 176 },
      { left: 90, right: 186 },
      measure,
    ),
  ).toBeUndefined();
});

test("作者の空行を残しながら識別子の分断を直す", () => {
  const plan = sequenceCaptionFramePlan(
    "AuthenticationService<br/><br/>is ready",
    ["[Authentica", "tionService", "", "is ready]"],
    { left: 100, right: 176 },
    { left: 40, right: 250 },
    measure,
  );
  expect(plan?.rows).toEqual(["[AuthenticationService", "", "is ready]"]);
});

test("作者が指定した3行が枠を超すときは行数と空行を保って幅を配分する", () => {
  const plan = sequenceCaptionFramePlan(
    "Authentication<br/><br/>Service is ready",
    ["[Authentication", "\u200b", "Service is ready]"],
    { left: 100, right: 176 },
    { left: 40, right: 250 },
    measure,
  );
  expect(plan?.rows).toEqual(["[Authentication", "", "Service is ready]"]);
});

test("タブ用の先行行を除くときも括弧を含めた単語幅を確保する", () => {
  const plan = sequenceCaptionFramePlan(
    original,
    ["[", "\u200b", "AuthenticationService", " is ready]"],
    { left: 100, right: 176 },
    { left: 40, right: 250 },
    measure,
  );
  expect(plan?.rows.length).toBe(2);
  expect(plan?.rows[0]).toBe("[AuthenticationService");
});

test("分断がない条件、曖昧な文字、有限でない計測では枠を変えない", () => {
  const box = { left: 100, right: 176 };
  const bounds = { left: 40, right: 250 };
  expect(
    sequenceCaptionFramePlan(
      "short condition",
      ["[short", "condition]"],
      box,
      bounds,
      measure,
    ),
  ).toBeUndefined();
  expect(
    sequenceCaptionFramePlan(original, ["[別の文字]"], box, bounds, measure),
  ).toBeUndefined();
  expect(
    sequenceCaptionFramePlan(original, previous, box, bounds, () => Number.NaN),
  ).toBeUndefined();
  expect(
    sequenceCaptionFramePlan(
      original,
      previous,
      box,
      { left: 120, right: 250 },
      measure,
    ),
  ).toBeUndefined();
});
