import { expect, test } from "bun:test";
import {
  planSequenceCaptionSpace,
  planSequenceHeight,
  sequenceHeightSelfCurve,
  sequenceHeightSource,
  sequenceHeightY,
} from "../src/native-sequence-height";

test("trim an excessive recovered-caption gap while keeping ordinary event spacing", () => {
  const occupied = [
    { top: 10, bottom: 30 },
    { top: 40, bottom: 90 },
    { top: 290, bottom: 310 },
    { top: 330, bottom: 350 },
  ];
  const plan = planSequenceCaptionSpace(0, 380, occupied, [90], 6);
  expect(plan?.cuts).toEqual([{ start: 90, end: 290, removed: 164 }]);
  expect(plan?.afterHeight).toBe(216);
  if (!plan) throw new Error("Expected caption whitespace plan");
  for (const band of occupied)
    expect(
      sequenceHeightY(plan, band.bottom) - sequenceHeightY(plan, band.top),
    ).toBeCloseTo(band.bottom - band.top, 8);
  expect(sequenceHeightY(plan, 330) - sequenceHeightY(plan, 310)).toBe(20);
  expect(sequenceHeightY(plan, 380) - sequenceHeightY(plan, 350)).toBe(30);
});

test("preserve normal caption gaps and unrelated empty time bands", () => {
  expect(
    planSequenceCaptionSpace(
      0,
      180,
      [
        { top: 10, bottom: 30 },
        { top: 80, bottom: 100 },
      ],
      [30],
      6,
    ),
  ).toBeUndefined();
  expect(
    planSequenceCaptionSpace(
      0,
      380,
      [
        { top: 10, bottom: 30 },
        { top: 290, bottom: 310 },
      ],
      [],
      6,
    ),
  ).toBeUndefined();
  expect(
    planSequenceCaptionSpace(
      0,
      380,
      [
        { top: 10, bottom: 30 },
        { top: 25, bottom: 60 },
        { top: 290, bottom: 310 },
      ],
      [30],
      6,
    ),
  ).toBeUndefined();
});

test("keep authored caption rows inside one protected block and make trimming idempotent", () => {
  const occupied = [
    { top: 10, bottom: 30 },
    { top: 40, bottom: 220 },
    { top: 300, bottom: 320 },
  ];
  const plan = planSequenceCaptionSpace(0, 350, occupied, [220], 6);
  expect(plan?.cuts).toEqual([{ start: 220, end: 300, removed: 44 }]);
  if (!plan) throw new Error("Expected caption whitespace plan");
  const mapped = occupied.map(({ top, bottom }) => ({
    top: sequenceHeightY(plan, top),
    bottom: sequenceHeightY(plan, bottom),
  }));
  expect(mapped[1].bottom - mapped[1].top).toBe(180);
  expect(
    planSequenceCaptionSpace(
      0,
      plan.afterHeight,
      mapped,
      [sequenceHeightY(plan, 220)],
      6,
    ),
  ).toBeUndefined();
});

test("refuse invalid caption endpoints and unbounded whitespace inputs", () => {
  const occupied = [
    { top: 10, bottom: 30 },
    { top: 290, bottom: 310 },
  ];
  for (const ends of [[NaN], [Infinity], [-1], [381], Array(2049).fill(30)])
    expect(planSequenceCaptionSpace(0, 380, occupied, ends, 6)).toBeUndefined();
  for (const gap of [NaN, Infinity, 0, -1])
    expect(
      planSequenceCaptionSpace(0, 380, occupied, [30], gap),
    ).toBeUndefined();
  expect(
    planSequenceCaptionSpace(
      0,
      380,
      [
        { top: 10, bottom: 30 },
        { top: 290, bottom: 390 },
      ],
      [30],
      6,
    ),
  ).toBeUndefined();
});

const bands = [
  { top: 10, bottom: 30 },
  { top: 70, bottom: 90 },
  { top: 140, bottom: 160 },
];
const source = `sequenceDiagram
participant A as 受付
participant B as 決済
A->>B: check
activate B
loop OrderService is ready
B-->>A: result
end
deactivate B
`;

test("文字と矢頭の占有帯に触れず、必要な高さだけを空白から取り除く", () => {
  const plan = planSequenceHeight(0, 180, bands, 130, 8);
  expect(plan).toBeDefined();
  if (!plan) return;
  expect(plan.afterHeight).toBeCloseTo(130, 8);
  expect(plan.cuts.reduce((sum, cut) => sum + cut.removed, 0)).toBeCloseTo(
    50,
    8,
  );
  for (const cut of plan.cuts) {
    expect(cut.end - cut.start - cut.removed).toBeGreaterThanOrEqual(8 - 1e-8);
    expect(
      bands.some((band) => cut.start < band.bottom && cut.end > band.top),
    ).toBe(false);
  }
  for (const band of bands) {
    const top = sequenceHeightY(plan, band.top);
    expect(sequenceHeightY(plan, band.bottom) - top).toBeCloseTo(
      band.bottom - band.top,
      8,
    );
    expect(
      sequenceHeightY(plan, (band.top + band.bottom) / 2) - top,
    ).toBeCloseTo((band.bottom - band.top) / 2, 8);
  }
});

test("時系列と活性・親子枠の端点の順序を厳密に保つ", () => {
  const plan = planSequenceHeight(0, 180, bands, 130, 8);
  if (!plan) throw new Error("plan missing");
  let previous = -Infinity;
  for (let y = -20; y <= 2000; y += 0.5) {
    const next = sequenceHeightY(plan, y);
    expect(next).toBeGreaterThan(previous);
    previous = next;
  }
  expect(sequenceHeightY(plan, -10)).toBe(-10);
  expect(sequenceHeightY(plan, 2000)).toBeCloseTo(1950, 8);
  expect(sequenceHeightY(plan, 180) - sequenceHeightY(plan, 160)).toBeCloseTo(
    20,
    8,
  );
});

test("重なる文字帯を統合し、負座標でも上下の外余白を保持する", () => {
  const plan = planSequenceHeight(
    -20,
    200,
    [
      { top: -10, bottom: 30 },
      { top: 20, bottom: 50 },
      { top: 100, bottom: 160 },
    ],
    180,
    8,
  );
  expect(plan?.cuts).toEqual([{ start: 50, end: 100, removed: 20 }]);
  if (!plan) return;
  expect(sequenceHeightY(plan, -10) - sequenceHeightY(plan, -20)).toBe(10);
  expect(sequenceHeightY(plan, 180) - sequenceHeightY(plan, 160)).toBe(20);
});

test("既に収まる図と、空白が足りない図は変更しない", () => {
  expect(planSequenceHeight(0, 180, bands, 180, 8)).toBeUndefined();
  expect(planSequenceHeight(0, 180, bands, 181, 8)).toBeUndefined();
  expect(planSequenceHeight(0, 180, bands, 100, 8)).toBeUndefined();
  expect(
    planSequenceHeight(0, 180, [{ top: 10, bottom: 160 }], 150, 8),
  ).toBeUndefined();
});

test("部分削減を明示した場合だけ安全容量を使い、目標未達を区別する", () => {
  const plan = planSequenceHeight(0, 180, bands, 100, 8, true);
  expect(plan?.afterHeight).toBe(106);
  expect(plan?.requestedHeight).toBe(100);
  expect(plan?.limited).toBe(true);
  if (!plan) return;
  expect(plan.cuts.reduce((sum, cut) => sum + cut.removed, 0)).toBe(74);
  for (const cut of plan.cuts)
    expect(cut.end - cut.start - cut.removed).toBeCloseTo(8, 8);
});

test("無効な測定値・画面外の剛体・無制限の要素数を拒否する", () => {
  for (const invalid of [
    Number.NaN,
    Number.POSITIVE_INFINITY,
    Number.NEGATIVE_INFINITY,
  ]) {
    expect(planSequenceHeight(invalid, 180, bands, 130, 8)).toBeUndefined();
    expect(planSequenceHeight(0, invalid, bands, 130, 8)).toBeUndefined();
    expect(
      planSequenceHeight(0, 180, [{ top: 0, bottom: invalid }], 130, 8),
    ).toBeUndefined();
    expect(planSequenceHeight(0, 180, bands, invalid, 8)).toBeUndefined();
  }
  expect(planSequenceHeight(0, 180, bands, 130, 0)).toBeUndefined();
  expect(
    planSequenceHeight(0, 180, [{ top: 50, bottom: 40 }], 130, 8),
  ).toBeUndefined();
  expect(
    planSequenceHeight(0, 180, [{ top: -2, bottom: 40 }], 130, 8),
  ).toBeUndefined();
  expect(
    planSequenceHeight(0, 180, Array(2049).fill({ top: 1, bottom: 2 }), 130, 8),
  ).toBeUndefined();
});

test("既知の参加者・メッセージ・条件枠・活性だけを一意に読む", () => {
  const parsed = sequenceHeightSource(source);
  expect(parsed).toEqual({
    participants: ["A", "B"],
    messages: [
      { from: "A", to: "B" },
      { from: "B", to: "A" },
    ],
    frames: 1,
    activations: 1,
  });
});

test("未対応のメッセージ改行・未知の構文・片端不明は全体を保持する", () => {
  for (const changed of [
    source.replace("check", "check<br/>next"),
    source.replace("check", "check<br/><br/>next"),
    source.replace("check", "check &amp; next"),
    source.replace("check", "check; next"),
    source.replace("A->>B", "A->>C"),
    source.replace("participant A", "actor A"),
    source.replace("activate B", "activate C"),
    source.replace("deactivate B", ""),
    source.replace("\nend\n", "\noption fallback\nend\n"),
    source.replace("\nend\n", "\nend\nend\n"),
    source.replace("A->>B: check", "Note over A,B: check"),
    source.replace("sequenceDiagram", "%%{init: {}}%%\nsequenceDiagram"),
  ])
    expect(sequenceHeightSource(changed)).toBeUndefined();
});

test("条件の作者改行・空行を全条件の順序と行構成に対応させる", () => {
  const authored = source
    .replace(
      "loop OrderService is ready",
      "critical OrderService<br/><br/>is ready",
    )
    .replace("\nend\n", "\noption retry<br />later\nA-->>B: retry\nend\n");
  expect(sequenceHeightSource(authored)?.conditions).toEqual([
    ["[OrderService", "", "is ready]"],
    ["[retry", "later]"],
  ]);
  expect(
    sequenceHeightSource(
      source.replace("participant A as 受付", "participant A as 受<br/>付"),
    ),
  ).toBeUndefined();
  expect(
    sequenceHeightSource(
      source.replace(
        "loop OrderService is ready",
        "loop OrderService<br class=x/>is ready",
      ),
    ),
  ).toBeUndefined();
});

test("自己メッセージを端点同一のイベントとして保持する", () => {
  expect(
    sequenceHeightSource(source.replace("A->>B", "A->>A"))?.messages[0],
  ).toEqual({ from: "A", to: "A" });
});

test("一つの既知の自己返信曲線だけを剛体として認識する", () => {
  expect(sequenceHeightSelfCurve("M 151,227 C 211,217 211,257 151,247")).toBe(
    true,
  );
  expect(sequenceHeightSelfCurve("M -1,-2 C 59,-12 59,28 -1,18")).toBe(true);
  for (const path of [
    "M 151,227 C 211,217 211,257 151,247 L 160,260",
    "M 151,227 C 211,217 211,257 152,247",
    "M 151,227 C 211,217 212,257 151,247",
    "M 151,227 C 211,217 211,257 151,227",
    "M 151,227 C NaN,217 211,257 151,247",
    "M 151,,227 C 211,217 211,257 151,247",
    "M 151,227 C 1e309,217 1e309,257 151,247",
    "M 151,227 L 211,217 211,257 151,247",
    "M 151,227 c 60,-10 60,30 0,20",
  ])
    expect(sequenceHeightSelfCurve(path)).toBe(false);
});

test("既知の分岐を読むが、意味のない原稿の空白行は削らない", () => {
  const parsed = sequenceHeightSource(
    source
      .replace(
        "loop OrderService is ready",
        "critical OrderService is ready\n\n%% layout comment",
      )
      .replace("\nend\n", "\noption fallback\nA-->>B: repair\nend\n"),
  );
  expect(parsed?.messages.length).toBe(3);
  expect(parsed?.frames).toBe(1);
});
