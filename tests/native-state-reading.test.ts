import { expect, test } from "bun:test";
import type { NativeLabelReadabilityAudit } from "../src/native-label-readability";
import {
  lessNarrowStateLabels,
  stateLabelsNeedRoom,
} from "../src/native-state-reading";

const audit: NativeLabelReadabilityAudit = {
  complete: true,
  measuredLabels: 1,
  unmeasuredLabels: 0,
  wordSplitLabels: 0,
  wordSplits: 0,
  stackedLabels: 0,
  signature: "same manuscript",
  reasons: [],
  details: [
    {
      role: "node",
      label: "認証結果を記録",
      lines: ["認証", "結果", "を記", "録"],
      wordSplits: 0,
      stacked: false,
    },
  ],
};

test("紙面内でも短い和文列と単語分断が残れば状態配置を比較する", () => {
  expect(stateLabelsNeedRoom(audit)).toBe(true);
  expect(stateLabelsNeedRoom({ ...audit, details: [], wordSplits: 1 })).toBe(
    true,
  );
  expect(stateLabelsNeedRoom({ ...audit, details: [], stackedLabels: 1 })).toBe(
    true,
  );
});

test("未計測と作者指定の改行は別配置の比較理由にしない", () => {
  expect(stateLabelsNeedRoom(undefined)).toBe(false);
  expect(stateLabelsNeedRoom({ ...audit, complete: false })).toBe(false);
  expect(stateLabelsNeedRoom({ ...audit, details: [] })).toBe(false);
  expect(
    stateLabelsNeedRoom({
      ...audit,
      details: [
        { ...audit.details[0], label: "認証<br/>結果<br/>を記<br/>録" },
      ],
    }),
  ).toBe(false);
  expect(
    stateLabelsNeedRoom({
      ...audit,
      details: [{ ...audit.details[0], lines: ["認証結果", "を記録"] }],
    }),
  ).toBe(false);
});

test("同文の状態を個別に識別できないとき、一方の改善で他方の悪化を相殺しない", () => {
  const entry = (lines: string[]) => ({
    role: "node" as const,
    label: "認証結果を記録する",
    lines,
    wordSplits: 0,
    stacked: false,
  });
  const before = {
    ...audit,
    measuredLabels: 2,
    details: [
      entry(["認証", "結果", "を記", "録す", "る"]),
      entry(["認証結果を記録する"]),
    ],
  };
  const after = {
    ...before,
    details: [
      entry(["認証結果を記録する"]),
      entry(["認証結果", "を記", "録す", "る"]),
    ],
  };
  expect(lessNarrowStateLabels(before, after)).toBe(false);
  const both = {
    ...before,
    details: [entry(["認証結果を記録する"]), entry(["認証結果を記録する"])],
  };
  expect(lessNarrowStateLabels(before, both)).toBe(true);
});
