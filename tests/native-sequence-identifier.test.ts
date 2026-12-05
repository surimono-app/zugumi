import { expect, test } from "bun:test";
import { sequenceCaptionRows } from "../src/native-sequence-caption";
import { sequenceIdentifierRows } from "../src/native-sequence-identifier";

const measure = (text: string) => [...text].length * 6;

test("条件の識別子を単語境界で折り、同じ行数でも途中分断を直す", () => {
  const rows = sequenceIdentifierRows(
    "ReservationService is ready",
    ["[ReservationSer", "vice is ready]"],
    95,
    measure,
  );
  expect(rows).toEqual(["[Reservation", "Service is ", "ready]"]);
});

test("略語の末尾と単語の先頭を区別し、全ての文字を保持する", () => {
  const original = "HTTPRequestReady is true";
  const rows = sequenceIdentifierRows(
    original,
    ["[HTTPRequestRea", "dy is true]"],
    95,
    measure,
  );
  expect(rows?.join("")).toBe(`[${original}]`);
  expect(rows?.some((row) => row.includes("HTTP"))).toBe(true);
  expect(rows?.every((row) => measure(row) <= 95)).toBe(true);
});

test("作者の改行と空行を保持し、その中だけで識別子を折る", () => {
  const rows = sequenceIdentifierRows(
    "ReservationService<br/><br/>is ready",
    ["[ReservationSer", "vice", "\u200b", "is ready]"],
    95,
    measure,
  );
  expect(rows).toEqual(["[Reservation", "Service", "", "is ready]"]);
});

test("自然な境界がない長い単語、既に良い改行、文字不一致は変えない", () => {
  expect(
    sequenceIdentifierRows(
      "RESERVATIONSERVICE is ready",
      ["[RESERVATIONSE", "RVICE is ready]"],
      95,
      measure,
    ),
  ).toBeUndefined();
  expect(
    sequenceIdentifierRows(
      "reservationservice is ready",
      ["[reservationse", "rvice is ready]"],
      95,
      measure,
    ),
  ).toBeUndefined();
  expect(
    sequenceIdentifierRows(
      "ReservationService is ready",
      ["[Reservation", "Service is ", "ready]"],
      95,
      measure,
    ),
  ).toBeUndefined();
  expect(
    sequenceIdentifierRows(
      "ReservationService is ready",
      ["[OtherService", "is ready]"],
      95,
      measure,
    ),
  ).toBeUndefined();
});

test("必要な語が枠に収まらない場合と計測できない条件を拒否する", () => {
  expect(
    sequenceIdentifierRows(
      "ReservationService is ready",
      ["[ReservationSer", "vice is ready]"],
      50,
      measure,
    ),
  ).toBeUndefined();
  expect(
    sequenceIdentifierRows(
      "ReservationService is ready",
      ["[ReservationSer", "vice is ready]"],
      95,
      () => Infinity,
    ),
  ).toBeUndefined();
  expect(
    sequenceIdentifierRows(
      "ReservationService is ready",
      ["[ReservationSer", "vice is ready]"],
      Number.NaN,
      measure,
    ),
  ).toBeUndefined();
  expect(
    sequenceIdentifierRows(
      "<b>ReservationService</b>",
      ["[ReservationSer", "vice]"],
      95,
      measure,
    ),
  ).toBeUndefined();
});

test("既に自然な識別子の改行を行数削減のために再び分断しない", () => {
  expect(
    sequenceCaptionRows(
      "ReservationService is ready",
      ["[Reservation", "Service is ", "ready]"],
      95,
      measure,
    ),
  ).toBeUndefined();
});

test("実測した活性区間との接触は、既に自然な改行でも狭い語境界へ退避できる", () => {
  expect(
    sequenceIdentifierRows(
      "XMLParserReady is valid",
      ["[XMLParserReady", " is valid]"],
      65,
      measure,
      true,
    ),
  ).toEqual(["[XMLParser", "Ready is ", "valid]"]);
});
