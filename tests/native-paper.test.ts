import { expect, test } from "bun:test";
import type { NativeLabelReadabilityDetail } from "../src/native-label-readability";
import {
  nativePlacement,
  preferNativeCandidate,
  sequenceCaptionRefinementCanImprove,
} from "../src/native-paper";
import { paperPreset } from "../src/paper";

const clean = {
  overlappingLabels: 0,
  outsideLabels: 0,
  textCount: 12,
  textKey: "abc",
};
test("native placement takes the tightest physical dimension, including the host scale", () => {
  const paper = { widthPt: 180, heightPt: 240, plannedScale: 2 };
  const fitted = nativePlacement([0, 0, 80, 400], 12, paper);
  expect(fitted).toMatchObject({ widthPt: 48, heightPt: 240, scale: 0.8 });
  expect(fitted.smallestTextPt).toBeCloseTo(9.6);
  expect(nativePlacement([0, 0, 200, 40], 10, paper).scale).toBe(1.2);
  expect(nativePlacement([0, 0, 40, 40], 10, paperPreset("A5")).scale).toBe(1);
});

test("a more legible native profile must retain every label and avoid new interference", () => {
  const base = { ...clean, smallestTextPt: 6 };
  const candidate = { ...clean, smallestTextPt: 9 };
  expect(preferNativeCandidate(base, candidate)).toBe(true);
  for (const change of [
    { textKey: "ab" },
    { outsideLabels: 1 },
    { overlappingLabels: 1 },
    { smallestTextPt: 6.01 },
  ]) {
    expect(preferNativeCandidate(base, { ...candidate, ...change })).toBe(
      false,
    );
  }
});

test("文字サイズが同じ候補でもラベルの干渉を解消できれば採用する", () => {
  const crowded = { ...clean, overlappingLabels: 2, smallestTextPt: 9 };
  expect(preferNativeCandidate(crowded, { ...clean, smallestTextPt: 9 })).toBe(
    true,
  );
  expect(preferNativeCandidate(crowded, { ...clean, smallestTextPt: 7 })).toBe(
    false,
  );
});

test("同じ文字寸法を保つER説明では余分な改行を減らす候補を採用する", () => {
  const base = { ...clean, smallestTextPt: 9, extraCommentLines: 18 };
  const candidate = { ...base, extraCommentLines: 6 };
  expect(preferNativeCandidate(base, candidate)).toBe(true);
  expect(
    preferNativeCandidate(base, { ...candidate, smallestTextPt: 8.95 }),
  ).toBe(false);
  expect(
    preferNativeCandidate(base, { ...candidate, overlappingLabels: 1 }),
  ).toBe(false);
  expect(
    preferNativeCandidate(base, { ...candidate, textKey: "missing" }),
  ).toBe(false);
  expect(
    preferNativeCandidate(base, { ...candidate, extraCommentLines: 18 }),
  ).toBe(false);
});

test("C4の文字拡大は枠接触や無関係な箱の横断を増やしてよい理由にならない", () => {
  const c4Audit = {
    captionFrameContacts: 0,
    captionHeadingContacts: 0,
    captionNodeContacts: 0,
    headingNodeContacts: 0,
    relationNodeCrossings: 0,
    complete: true,
  };
  const base = { ...clean, smallestTextPt: 8, c4Audit };
  const candidate = { ...base, smallestTextPt: 9 };
  expect(preferNativeCandidate(base, candidate)).toBe(true);
  for (const field of [
    "captionFrameContacts",
    "captionHeadingContacts",
    "captionNodeContacts",
    "headingNodeContacts",
    "relationNodeCrossings",
  ] as const) {
    expect(
      preferNativeCandidate(base, {
        ...candidate,
        c4Audit: { ...c4Audit, [field]: 1 },
      }),
    ).toBe(false);
  }
  expect(
    preferNativeCandidate(base, {
      ...candidate,
      c4Audit: { ...c4Audit, complete: false },
    }),
  ).toBe(false);
  const crowd = { ...base, c4Audit: { ...c4Audit, captionFrameContacts: 2 } };
  expect(
    preferNativeCandidate(crowd, { ...candidate, smallestTextPt: 8 }),
  ).toBe(true);
});

const readable = {
  complete: true,
  measuredLabels: 2,
  unmeasuredLabels: 0,
  wordSplitLabels: 0,
  wordSplits: 0,
  stackedLabels: 0,
  signature: "same authored labels",
  details: [],
  reasons: [],
};

test("an explicit fit tie-break preserves text size and every existing quality gate", () => {
  const base = { ...clean, smallestTextPt: 9, readability: readable };
  const fit = { baseFits: false, candidateFits: true };
  expect(preferNativeCandidate(base, base)).toBe(false);
  expect(preferNativeCandidate(base, base, fit)).toBe(true);
  for (const limits of [
    { baseFits: true, candidateFits: true },
    { baseFits: false, candidateFits: false },
    { baseFits: true, candidateFits: false },
  ])
    expect(preferNativeCandidate(base, base, limits)).toBe(false);
  for (const change of [
    { textKey: "missing" },
    { textCount: 201 },
    { outsideLabels: 1 },
    { overfullLabels: 1 },
    { overlappingLabels: 1 },
    { overlappingLabels: null },
    { smallestTextPt: 8.99 },
    { smallestTextPt: undefined },
    { smallestTextPt: Number.NaN },
    { readability: { ...readable, wordSplits: 1 } },
    { readability: { ...readable, stackedLabels: 1 } },
    { readability: { ...readable, complete: false } },
    { readability: { ...readable, signature: "different labels" } },
  ])
    expect(preferNativeCandidate(base, { ...base, ...change }, fit)).toBe(
      false,
    );
});

test("同じ文字寸法で不自然な単語分断や縦積みを解消する候補を採用する", () => {
  for (const issue of [{ wordSplits: 1 }, { stackedLabels: 1 }]) {
    const base = {
      ...clean,
      smallestTextPt: 9,
      readability: { ...readable, ...issue },
    };
    const improved = { ...base, readability: readable };
    expect(preferNativeCandidate(base, improved)).toBe(true);
    expect(
      preferNativeCandidate(base, { ...improved, smallestTextPt: 8.8 }),
    ).toBe(false);
  }
});

test("文字を拡大する候補でも既知の単語分断や縦積みを増やさない", () => {
  const base = { ...clean, smallestTextPt: 8, readability: readable };
  for (const issue of [{ wordSplits: 1 }, { stackedLabels: 1 }]) {
    expect(
      preferNativeCandidate(base, {
        ...base,
        smallestTextPt: 9,
        readability: { ...readable, ...issue },
      }),
    ).toBe(false);
  }
  expect(
    preferNativeCandidate(
      { ...base, readability: { ...readable, wordSplits: 2 } },
      {
        ...base,
        smallestTextPt: 9,
        readability: { ...readable, stackedLabels: 1 },
      },
    ),
  ).toBe(false);
});

test("候補間の読みやすさは同じ原稿の同じ計測範囲で比較する", () => {
  const base = { ...clean, smallestTextPt: 8, readability: readable };
  for (const changed of [
    { ...readable, complete: false },
    { ...readable, signature: "another label set" },
    undefined,
  ]) {
    expect(
      preferNativeCandidate(base, {
        ...base,
        smallestTextPt: 9,
        readability: changed,
      }),
    ).toBe(false);
  }
});

test("読みやすさ未計測の図でも既存の幾何検査による改善を続ける", () => {
  const base = {
    ...clean,
    smallestTextPt: 8,
    readability: { ...readable, complete: false },
  };
  expect(preferNativeCandidate(base, { ...base, smallestTextPt: 9 })).toBe(
    true,
  );
  expect(preferNativeCandidate(base, { ...base, readability: readable })).toBe(
    false,
  );
});

const stateAudit = {
  complete: true,
  nodeOverlaps: 0,
  edgeCrossings: 0,
  edgeNodeCrossings: 0,
  signature: "same states and transitions",
};
function japaneseReading(
  lines: string[],
  label = "認証結果を記録",
  role: NativeLabelReadabilityDetail["role"] = "node",
) {
  return {
    ...clean,
    smallestTextPt: 9,
    stateAudit,
    readability: {
      ...readable,
      details: [{ role, label, lines, wordSplits: 0, stacked: false }],
    },
  };
}

test("状態図の短い和文行の連続を、同じ文字寸法と幾何で減らす", () => {
  const before = japaneseReading(["認証", "結果", "を記", "録"]);
  const after = japaneseReading(["認証結果を記録"]);
  expect(preferNativeCandidate(before, after)).toBe(true);
  expect(preferNativeCandidate(after, before)).toBe(false);
  for (const change of [
    { smallestTextPt: 8.99 },
    { overlappingLabels: 1 },
    { outsideLabels: 1 },
    { textKey: "changed" },
    { stateAudit: { ...stateAudit, complete: false } },
    { stateAudit: { ...stateAudit, edgeCrossings: 1 } },
    { stateAudit: { ...stateAudit, signature: "different transitions" } },
    { readability: { ...after.readability, complete: false } },
    { readability: { ...after.readability, wordSplits: 1 } },
  ]) {
    expect(preferNativeCandidate(before, { ...after, ...change })).toBe(false);
  }
});

test("和文の比較は作者改行、通常の二行、条件見出しを変更理由にしない", () => {
  for (const [label, lines, role] of [
    ["認証<br/>結果<br/>を記<br/>録", ["認証", "結果", "を記", "録"], "node"],
    ["認証結果を記録", ["認証結果", "を記録"], "node"],
    ["認証結果を記録", ["認証", "結果", "を記", "録"], "condition"],
    ["AAABBB", ["AA", "AB", "BB"], "node"],
  ] as const) {
    const before = japaneseReading([...lines], label, role);
    const after = japaneseReading([label.replace(/<br\/>/g, "")], label, role);
    expect(preferNativeCandidate(before, after)).toBe(false);
  }
});

test("和文の総計が減っても別の名称に短い行を増やす候補を採用しない", () => {
  const before = japaneseReading(["認証", "結果", "を記", "録"]);
  const after = japaneseReading(["認証結果を記録"]);
  before.readability.details.push({
    role: "node",
    label: "検証処理中",
    lines: ["検証処理中"],
    wordSplits: 0,
    stacked: false,
  });
  after.readability.details.push({
    role: "node",
    label: "検証処理中",
    lines: ["検証", "処理", "中"],
    wordSplits: 0,
    stacked: false,
  });
  expect(preferNativeCandidate(before, after)).toBe(false);
});

test("採用条件に改善余地がない条件見出しだけの追加探索を省く", () => {
  const base = { ...clean, smallestTextPt: 12, readability: readable };
  expect(sequenceCaptionRefinementCanImprove(base, 12)).toBe(false);
  // Merely clearing a frame border is not a scoring axis in the existing
  // comparator. No layout with the same font ceiling can beat this drawing.
  for (const smallestTextPt of [9, 11.9, 12, 12.15])
    expect(preferNativeCandidate(base, { ...base, smallestTextPt })).toBe(
      false,
    );
  expect(sequenceCaptionRefinementCanImprove(base, 12.15)).toBe(false);
  expect(sequenceCaptionRefinementCanImprove(base, 12.151)).toBe(true);
});

test("紙面・文字干渉・読みやすさ・和文の密集に改善余地があれば探索を残す", () => {
  const base = { ...clean, smallestTextPt: 12, readability: readable };
  for (const change of [
    { smallestTextPt: 11.8 },
    { outsideLabels: 1 },
    { overlappingLabels: 1 },
    { overfullLabels: 1 },
    { readability: { ...readable, wordSplits: 1 } },
    { readability: { ...readable, stackedLabels: 1 } },
    { sequenceCaptionsCrowded: true },
  ])
    expect(
      sequenceCaptionRefinementCanImprove({ ...base, ...change }, 12),
    ).toBe(true);
});

test("採用不能と証明できない計測値や別図種の評価軸では探索を省かない", () => {
  const base = { ...clean, smallestTextPt: 12, readability: readable };
  for (const maximum of [undefined, Number.NaN, Infinity, 0])
    expect(sequenceCaptionRefinementCanImprove(base, maximum)).toBe(true);
  for (const change of [
    { smallestTextPt: undefined },
    { smallestTextPt: Number.NaN },
    { outsideLabels: -1 },
    { overlappingLabels: null },
    { readability: undefined },
    { readability: { ...readable, complete: false } },
    { extraCommentLines: 1 },
    { stateAudit },
  ])
    expect(
      sequenceCaptionRefinementCanImprove({ ...base, ...change }, 12),
    ).toBe(true);
});
