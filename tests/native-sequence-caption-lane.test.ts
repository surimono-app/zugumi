import { expect, test } from "bun:test";
import { sequenceCaptionLanePlan } from "../src/native-sequence-caption-lane";

const measure = (text: string) => text.length * 6;
const source = "ReservationService is ready";
const previous = ["[ReservationSe", "rvice is ready]"];
const frame = { left: 131, right: 255 };
const available = { left: 46, right: 337 };

test("活性区間の右側へ条件を寄せ、元の枠と参加者を保持する", () => {
  const plan = sequenceCaptionLanePlan(
    source,
    previous,
    frame,
    available,
    [{ left: 138.5, right: 153.5 }],
    measure,
  );
  expect(plan).toBeDefined();
  expect(plan?.left).toBe(frame.left);
  expect(plan?.right).toBeGreaterThan(frame.right);
  expect(plan?.right).toBeLessThan(available.right);
  expect(plan?.rows).toHaveLength(2);
  expect(plan?.rows[0]).toBe("[ReservationService");
  expect(
    (plan?.center ?? 0) - measure(plan?.rows[0] ?? "") / 2,
  ).toBeGreaterThan(153.5);
});

test("右側の活性区間には左側の帯を使う", () => {
  const plan = sequenceCaptionLanePlan(
    source,
    previous,
    frame,
    available,
    [{ left: 236.5, right: 251.5 }],
    measure,
  );
  expect(plan?.left).toBeLessThan(frame.left);
  expect(plan?.right).toBe(frame.right);
  expect((plan?.center ?? 0) + measure(plan?.rows[0] ?? "") / 2).toBeLessThan(
    236.5,
  );
});

test("両側が活性中でも語境界で中央へ収め、狭い帯には侵入しない", () => {
  const plan = sequenceCaptionLanePlan(
    source,
    previous,
    frame,
    available,
    [
      { left: 138.5, right: 153.5 },
      { left: 236.5, right: 251.5 },
    ],
    measure,
  );
  expect(plan?.left).toBe(frame.left);
  expect(plan?.right).toBe(frame.right);
  expect(plan?.rows).toEqual(["[Reservation", "Service is ", "ready]"]);
  const half = Math.max(...(plan?.rows ?? []).map(measure)) / 2;
  expect((plan?.center ?? 0) - half).toBeGreaterThan(153.5);
  expect((plan?.center ?? 0) + half).toBeLessThan(236.5);
  expect(
    sequenceCaptionLanePlan(
      source,
      previous,
      frame,
      { left: 126, right: 260 },
      [
        { left: 138.5, right: 168.5 },
        { left: 225.5, right: 251.5 },
      ],
      measure,
    ),
  ).toBeUndefined();
});

test("作者の行と空行を保持し、長い指定行は利用可能な幅で照合する", () => {
  const plan = sequenceCaptionLanePlan(
    "Reservation<br/><br/>Service is ready",
    ["[Reservation", "\u200b", "Service is ready]"],
    frame,
    available,
    [{ left: 138.5, right: 153.5 }],
    measure,
  );
  expect(plan?.rows).toEqual(["[Reservation", "", "Service is ready]"]);
});

test("不明な原文・無限計測・上限超過・活性区間なしには適用しない", () => {
  expect(
    sequenceCaptionLanePlan(source, previous, frame, available, [], measure),
  ).toBeUndefined();
  expect(
    sequenceCaptionLanePlan(
      source,
      previous,
      frame,
      available,
      [{ left: 138, right: 153 }],
      () => Infinity,
    ),
  ).toBeUndefined();
  expect(
    sequenceCaptionLanePlan(
      "<b>Reservation</b>",
      previous,
      frame,
      available,
      [{ left: 138, right: 153 }],
      measure,
    ),
  ).toBeUndefined();
  expect(
    sequenceCaptionLanePlan(
      source,
      previous,
      frame,
      available,
      [{ left: NaN, right: 153 }],
      measure,
    ),
  ).toBeUndefined();
});

test("日本語条件の接触は禁則と文字を保ったまま空いている帯へ置く", () => {
  const source = "予約処理を実行できる場合";
  const previous = ["[予約処理を実行", "できる場合]"];
  const plan = sequenceCaptionLanePlan(
    source,
    previous,
    frame,
    frame,
    [
      { left: 138.5, right: 153.5 },
      { left: 236.5, right: 251.5 },
    ],
    measure,
    true,
  );
  expect(plan).toBeDefined();
  expect(plan?.rows.join("")).toBe(`[${source}]`);
  expect(plan?.rows.length).toBeLessThanOrEqual(previous.length + 1);
  const half = Math.max(...(plan?.rows ?? []).map(measure)) / 2;
  expect((plan?.center ?? 0) - half).toBeGreaterThan(153.5);
  expect((plan?.center ?? 0) + half).toBeLessThan(236.5);
  expect(plan?.identifier).toBe(true);
});

test("一行の並行条件も語を分断せず空き帯へ二行で配置できる", () => {
  const source = "HTTPRequestReady is valid";
  const plan = sequenceCaptionLanePlan(
    source,
    [`[${source}]`],
    { left: 130, right: 400 },
    { left: 130, right: 400 },
    [{ left: 180, right: 200 }],
    measure,
    true,
  );
  expect(plan).toBeDefined();
  expect(plan?.rows.join("")).toBe(`[${source}]`);
  expect(plan?.rows).toHaveLength(2);
  expect(plan?.rows[0]).toContain("HTTPRequestReady");
  const half = Math.max(...(plan?.rows ?? []).map(measure)) / 2;
  expect((plan?.center ?? 0) - half).toBeGreaterThan(200);
});

test("接触修復のためにも作者行を追加分割せず、未知の文字装飾は拒否する", () => {
  expect(
    sequenceCaptionLanePlan(
      "予約処理を実行<br/><br/>できる場合",
      ["[予約処理を実行", "\u200b", "できる場合]"],
      { left: 130, right: 200 },
      { left: 130, right: 200 },
      [{ left: 140, right: 160 }],
      measure,
      true,
    ),
  ).toBeUndefined();
  expect(
    sequenceCaptionLanePlan(
      "予約<b>処理</b>",
      ["[予約処理]"],
      frame,
      available,
      [{ left: 138, right: 153 }],
      measure,
      true,
    ),
  ).toBeUndefined();
});
