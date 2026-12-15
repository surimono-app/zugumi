import { expect, test } from "bun:test";
import {
  planSequenceSelfMessageShift,
  sequenceInactiveInsetStockPath,
  sequenceMessageSource,
  sequenceSelfMarkerMatches,
  sequenceSelfMessageSource,
} from "../src/native-sequence-self-clearance";

test("自己イベントの矢印種別を既知の矢頭・終了印へ結び付ける", () => {
  expect(sequenceSelfMarkerMatches("->>", "M -1 0 L 10 5 L 0 10 z")).toBe(true);
  expect(sequenceSelfMarkerMatches("--x", "M 1,2 L 6,7 M 6,2 L 1,7")).toBe(
    true,
  );
  expect(sequenceSelfMarkerMatches("-)", "M 18,7 L9,13 L14,7 L9,1 Z")).toBe(
    true,
  );
  expect(sequenceSelfMarkerMatches("->", null)).toBe(true);
  expect(sequenceSelfMarkerMatches("-x", "M -1 0 L 10 5 L 0 10 z")).toBe(false);
  expect(sequenceSelfMarkerMatches("-->>", "M 18,7 L9,13 L14,7 L9,1 Z")).toBe(
    false,
  );
  expect(sequenceSelfMarkerMatches("->>", null)).toBe(false);
  expect(sequenceSelfMarkerMatches("->>", "m -1 0 l 10 5 l 0 10 z")).toBe(
    false,
  );
  expect(sequenceSelfMarkerMatches("unknown", null)).toBe(false);
});

const source = `sequenceDiagram
participant A as 受付
participant B as 処理
participant C as 保存
A->>B: check
activate B
loop Order is active
B->>B: inspect
critical Ready
B-->>B: inspected
option Retry
B-xB: cancel
end
end
deactivate B
B--)A: complete
`;

test("自己イベントを原文の文番号・矢印・活性深さ・条件の枝へ結び付ける", () => {
  const parsed = sequenceSelfMessageSource(source);
  expect(parsed?.participants).toEqual(["A", "B", "C"]);
  expect(parsed?.activations).toBe(1);
  expect(parsed?.activationEvents).toEqual([
    { start: "i1", end: "i10", owner: "B", depth: 0 },
  ]);
  expect(parsed?.messages[1]).toEqual({
    id: "i3",
    from: "B",
    to: "B",
    arrow: "->>",
    text: "inspect",
    active: 1,
    frames: [{ id: "i9", branch: 0 }],
  });
  expect(parsed?.messages[2].frames).toEqual([
    { id: "i9", branch: 0 },
    { id: "i8", branch: 0 },
  ]);
  expect(parsed?.messages[3].frames).toEqual([
    { id: "i9", branch: 0 },
    { id: "i8", branch: 1 },
  ]);
  expect(parsed?.frames).toEqual([
    { id: "i9", kind: "loop", conditions: ["Order is active"] },
    { id: "i8", kind: "critical", conditions: ["Ready", "Retry"] },
  ]);
});

test("shared event parsing accepts straight messages while self clearance remains self-only", () => {
  const straight = source
    .replaceAll("B->>B", "B->>C")
    .replaceAll("B-->>B", "B-->>C")
    .replaceAll("B-xB", "B-xC");
  const parsed = sequenceMessageSource(straight);
  expect(parsed?.messages).toHaveLength(5);
  expect(parsed?.messages[3]).toEqual({
    id: "i7",
    from: "B",
    to: "C",
    arrow: "-x",
    text: "cancel",
    active: 1,
    frames: [
      { id: "i9", branch: 0 },
      { id: "i8", branch: 1 },
    ],
  });
  expect(sequenceSelfMessageSource(straight)).toBeUndefined();
});

test("コメントと空白は文番号を増やさず、同じ本文の別イベントを区別する", () => {
  const parsed = sequenceSelfMessageSource(
    source.replace("B->>B: inspect", "%% comment\n\nB->>B: inspected"),
  );
  expect(parsed?.messages[1].id).toBe("i3");
  expect(parsed?.messages[2].id).toBe("i5");
  expect(parsed?.messages[1].text).toBe("inspected");
  expect(parsed?.messages[2].text).toBe("inspected");
});

test("作者条件の改行と空行を原文のまま保持する", () => {
  const parsed = sequenceSelfMessageSource(
    source.replace("Ready", "Ready<br/><br/>now"),
  );
  expect(parsed?.frames[1].conditions).toEqual(["Ready<br/><br/>now", "Retry"]);
});

test("曖昧な原稿・未対応の活性構文・自己イベントがない原稿を推測しない", () => {
  for (const changed of [
    source.replace("B->>B: inspect", "B->>+B: inspect"),
    source.replace("B->>B: inspect", "B->>B: first<br/>second"),
    source.replace("participant A", "actor A"),
    source.replace("loop Order is active", "autonumber\nloop Order is active"),
    source.replace("B->>B: inspect", "Note over B: inspect"),
    source.replace("deactivate B", "deactivate C"),
    source
      .replaceAll("B->>B", "B->>C")
      .replaceAll("B-->>B", "B-->>C")
      .replaceAll("B-xB", "B-xC"),
  ])
    expect(sequenceSelfMessageSource(changed)).toBeUndefined();
});

const label = { left: 80, right: 120, top: 20, bottom: 36 };
const lane = { origin: 100, right: 170, curveRight: 145 };
const activation = { left: 90, right: 105, top: 0, bottom: 100 };

test("自己曲線側の同じ参加者列内で文字だけを最短距離で右へ離す", () => {
  expect(planSequenceSelfMessageShift(label, lane, [activation])).toBe(27.25);
});

test("文字の中心が自己曲線の範囲から外れる移動は採用しない", () => {
  const obstacle = { left: 105, right: 132, top: 20, bottom: 36 };
  expect(
    planSequenceSelfMessageShift(label, lane, [activation, obstacle]),
  ).toBeUndefined();
});

test("隣の参加者を越える幅不足では原稿と元の配置を保持する", () => {
  expect(
    planSequenceSelfMessageShift(label, { ...lane, right: 140 }, [activation]),
  ).toBeUndefined();
  expect(
    planSequenceSelfMessageShift({ ...label, right: 160 }, lane, [activation]),
  ).toBeUndefined();
});

test("自己曲線や矢頭を含む障害物に文字を重ねない", () => {
  const curve = { left: 100, right: 145, top: 35, bottom: 60 };
  expect(
    planSequenceSelfMessageShift(label, lane, [activation, curve]),
  ).toBeUndefined();
});

test("既に自己曲線側で安全な文字は動かさず、再適用も変化しない", () => {
  const clear = { ...label, left: 107.25, right: 147.25 };
  expect(planSequenceSelfMessageShift(clear, lane, [activation])).toBe(0);
});

test("既存の左向き移動や不正な列境界を候補にしない", () => {
  for (const invalid of [
    { ...lane, origin: NaN },
    { ...lane, right: 90 },
    { ...lane, curveRight: 100 },
    { ...lane, curveRight: Infinity },
  ])
    expect(
      planSequenceSelfMessageShift(label, invalid, [activation]),
    ).toBeUndefined();
  const shifted = { ...label, left: 150, right: 190 };
  expect(planSequenceSelfMessageShift(shifted, lane, [])).toBeUndefined();
});

test("matches only the pinned native inactive self-call inset and cubic", () => {
  const curve = "M 173,203 C 233,193 233,233 173,223";
  expect(sequenceInactiveInsetStockPath(curve, 172)).toBe(true);
  expect(sequenceInactiveInsetStockPath(curve, 173)).toBe(false);
  expect(sequenceInactiveInsetStockPath(curve, 171)).toBe(false);
  expect(
    sequenceInactiveInsetStockPath(curve.replace("233,193", "233,194"), 172),
  ).toBe(false);
  expect(
    sequenceInactiveInsetStockPath(curve.replace("173,223", "174,223"), 172),
  ).toBe(false);
  expect(sequenceInactiveInsetStockPath(`${curve} L 173,226`, 172)).toBe(false);
});

test("known inset caption starts above its own unchanged curve without occupying a neighbouring participant", () => {
  const title = { left: 101, right: 245, top: 462, bottom: 480 };
  const lane = { origin: 173, right: 334, curveRight: 218 };
  const owner = { left: 171, right: 173, top: 38, bottom: 600 };
  expect(planSequenceSelfMessageShift(title, lane, [owner])).toBeUndefined();
  expect(
    planSequenceSelfMessageShift(
      title,
      { ...lane, stockInsetLeadingEdge: true },
      [owner],
    ),
  ).toBe(74.25);
  expect(
    planSequenceSelfMessageShift(
      title,
      { ...lane, stockInsetLeadingEdge: true, right: 315 },
      [owner],
    ),
  ).toBeUndefined();
});
