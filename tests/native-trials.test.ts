import { expect, test } from "bun:test";
import { describeNativeTrial } from "../src/native-trials";

test("原寸の寸法と紙面に縮めた仮の文字寸法を区別して記録する", () => {
  const trial = describeNativeTrial(
    "wrapped",
    [0, 0, 400, 200],
    {
      smallestTextPt: 6,
      outsideLabels: 0,
      overlappingLabels: 0,
      overfullLabels: 0,
    },
    { widthPt: 180, heightPt: 240, plannedScale: 1 },
  );
  expect(trial).toMatchObject({
    strategy: "wrapped",
    rendered: true,
    selected: false,
    widthPt: 300,
    heightPt: 150,
    fitsAtPlannedScale: false,
    fitSmallestTextPt: 6,
    overlappingLabels: 0,
    outsideLabels: 0,
    overfullLabels: 0,
  });
  expect(trial.contacts).toBeUndefined();
});

test("予定倍率と縦方向の制限を使い、配置だけから収容を断定しない", () => {
  const tall = describeNativeTrial(
    "standard",
    [0, 0, 100, 400],
    {
      smallestTextPt: 7.5,
      outsideLabels: 0,
      overlappingLabels: null,
      overfullLabels: 0,
    },
    { widthPt: 200, heightPt: 200, plannedScale: 1 },
  );
  expect(tall.fitsAtPlannedScale).toBe(false);
  expect(tall.overlappingLabels).toBeNull();
  expect(
    describeNativeTrial(
      "standard",
      [0, 0, 100, 400],
      {
        smallestTextPt: 7.5,
        outsideLabels: 0,
        overlappingLabels: 0,
        overfullLabels: 0,
      },
      { widthPt: 200, heightPt: 200, plannedScale: 0.5 },
    ).fitsAtPlannedScale,
  ).toBe(true);
});

test("計測が省略された接触数をゼロと表示しない", () => {
  const trial = describeNativeTrial(
    "compact",
    [0, 0, 100, 100],
    {
      smallestTextPt: 9,
      outsideLabels: 0,
      overlappingLabels: 0,
      overfullLabels: 0,
      c4Audit: {
        captionFrameContacts: 0,
        captionHeadingContacts: 0,
        captionNodeContacts: 2,
        headingNodeContacts: 0,
        relationNodeCrossings: 0,
        complete: false,
      },
    },
    { widthPt: 180, heightPt: 240, plannedScale: 1 },
  );
  expect(trial.contacts).toBeUndefined();
});

test("状態図の実測した交差と図形接触を公開し、省略された監査を未計測にする", () => {
  const measurement = {
    outsideLabels: 0,
    overlappingLabels: 0,
    overfullLabels: 0,
    stateAudit: {
      complete: true,
      nodeOverlaps: 1,
      edgeCrossings: 3,
      edgeNodeCrossings: 2,
      signature: "stable",
    },
  };
  const area = { widthPt: 180, heightPt: 240, plannedScale: 1 };
  const trial = describeNativeTrial(
    "state-layout",
    [0, 0, 100, 100],
    measurement,
    area,
  );
  expect(trial.crossings).toBe(3);
  expect(trial.contacts).toBe(3);
  measurement.stateAudit.complete = false;
  const unmeasured = describeNativeTrial(
    "state-layout",
    [0, 0, 100, 100],
    measurement,
    area,
  );
  expect(unmeasured.crossings).toBeUndefined();
  expect(unmeasured.contacts).toBeUndefined();
});

test("原稿と照合できた読みやすさだけを候補の実測値として公開する", () => {
  const readability = {
    complete: true,
    measuredLabels: 4,
    unmeasuredLabels: 0,
    wordSplitLabels: 1,
    wordSplits: 2,
    stackedLabels: 1,
    signature: "same source",
    details: [],
    reasons: [],
  };
  const measurement = { outsideLabels: 0, overlappingLabels: 0, readability };
  const area = { widthPt: 180, heightPt: 240, plannedScale: 1 };
  const trial = describeNativeTrial(
    "wrapped",
    [0, 0, 100, 100],
    measurement,
    area,
  );
  expect(trial.wordSplits).toBe(2);
  expect(trial.stackedLabels).toBe(1);
  readability.complete = false;
  const partial = describeNativeTrial(
    "wrapped",
    [0, 0, 100, 100],
    measurement,
    area,
  );
  expect(partial.wordSplits).toBeUndefined();
  expect(partial.stackedLabels).toBeUndefined();
  const unknown = describeNativeTrial(
    "standard",
    [0, 0, 100, 100],
    {
      outsideLabels: 0,
      overlappingLabels: 0,
    },
    area,
  );
  expect(unknown.wordSplits).toBeUndefined();
  expect(unknown.stackedLabels).toBeUndefined();
});
