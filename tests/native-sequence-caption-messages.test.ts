import { expect, test } from "bun:test";
import {
  auditSequenceMessageLifelines,
  sequenceFragmentLayoutNeeded,
  sequenceMessageLifelinesNotWorse,
} from "../src/native-sequence-caption-messages";

const original = {
  signature: JSON.stringify({
    actors: ["P1", "P3", "P4", "P7"],
    messages: [["i11", "P1", "P7", "結果を通知"]],
  }),
  contacts: [JSON.stringify(["i11", "P4"])],
};

test("紙面縮小・activation不足・語分断に必要な候補は既存の評価へ渡す", () => {
  const fitting = { scale: 0.99, plannedScale: 1, captionsClear: true };
  expect(sequenceFragmentLayoutNeeded({ ...fitting, scale: 0.95 })).toBe(true);
  expect(
    sequenceFragmentLayoutNeeded({ ...fitting, captionsClear: false }),
  ).toBe(true);
  expect(
    sequenceFragmentLayoutNeeded({
      ...fitting,
      readability: { complete: true, wordSplits: 1, stackedLabels: 0 },
    }),
  ).toBe(true);
  expect(
    sequenceFragmentLayoutNeeded({
      ...fitting,
      readability: { complete: true, wordSplits: 0, stackedLabels: 1 },
    }),
  ).toBe(true);
});

test("文字寸法とactivationに余裕がある図の追加条件改善には接触証明を要求する", () => {
  expect(
    sequenceFragmentLayoutNeeded({
      scale: 0.981695,
      plannedScale: 1,
      captionsClear: true,
    }),
  ).toBe(false);
  expect(
    sequenceFragmentLayoutNeeded({
      scale: 0.98,
      plannedScale: 1,
      captionsClear: undefined,
    }),
  ).toBe(false);
  expect(
    sequenceFragmentLayoutNeeded({
      scale: 1,
      plannedScale: 1,
      captionsClear: true,
      readability: { complete: false, wordSplits: 1, stackedLabels: 0 },
    }),
  ).toBe(false);
});

test("同じメッセージに新たな途中参加者との接触を作る候補を拒否する", () => {
  expect(
    sequenceMessageLifelinesNotWorse(original, {
      ...original,
      contacts: [...original.contacts, JSON.stringify(["i11", "P3"])],
    }),
  ).toBe(false);
});

test("接触件数が同じでも異なる参加者への接触に置き換えない", () => {
  expect(
    sequenceMessageLifelinesNotWorse(original, {
      ...original,
      contacts: [JSON.stringify(["i11", "P3"])],
    }),
  ).toBe(false);
});

test("同じ意味と既存の接触を保持する候補および接触が減る候補を許す", () => {
  expect(sequenceMessageLifelinesNotWorse(original, { ...original })).toBe(
    true,
  );
  expect(
    sequenceMessageLifelinesNotWorse(original, { ...original, contacts: [] }),
  ).toBe(true);
});

test("メッセージや参加者の対応が変わる候補と未確認の幾何を拒否する", () => {
  expect(
    sequenceMessageLifelinesNotWorse(original, {
      ...original,
      signature: "different",
    }),
  ).toBe(false);
  expect(sequenceMessageLifelinesNotWorse(undefined, original)).toBe(false);
  expect(sequenceMessageLifelinesNotWorse(original, undefined)).toBe(false);
  expect(sequenceMessageLifelinesNotWorse(undefined, undefined)).toBe(false);
});

test("任意のDOM計測が例外を返しても描画を中断せず未確認として扱う", () => {
  const fail = () => {
    throw new Error("measurement unavailable");
  };
  const cases = [
    { getCTM: fail },
    { getCTM: () => ({ inverse: fail }) },
    {
      getCTM: () => ({ inverse: () => ({}) }),
      querySelectorAll: (selector: string) =>
        selector === "line.actor-line"
          ? [{ getAttribute: () => "P1", getBBox: fail }]
          : [],
    },
  ];
  for (const svg of cases)
    expect(
      auditSequenceMessageLifelines(svg as unknown as SVGSVGElement),
    ).toBeUndefined();
});
