import { expect, test } from "bun:test";
import { planSequenceHeaderShift } from "../src/native-sequence-header-clearance";

const caption = { left: 185, right: 239, top: 288, bottom: 314 };
const tab = { left: 127, right: 199, top: 284, bottom: 321 };
const header = { left: 128, right: 250, top: 285, bottom: 406 };

test("the whole condition and its existing patch can use the clear header below a tab", () => {
  expect(planSequenceHeaderShift(caption, tab, header, [tab])).toBe(35.25);
  const namedHeader = { ...header, owner: "i7" };
  expect(planSequenceHeaderShift(caption, tab, namedHeader, [tab])).toBe(35.25);
  const twoRows = { left: 171, right: 319, top: 108, bottom: 156 };
  expect(
    planSequenceHeaderShift(
      twoRows,
      { left: 113, right: 185, top: 104, bottom: 141 },
      { left: 114, right: 333, top: 105, bottom: 246 },
      [],
    ),
  ).toBe(35.25);
});

test("a condition cannot jump beyond its first event or a nested frame", () => {
  for (const bottom of [314, 348, 350])
    expect(
      planSequenceHeaderShift(caption, tab, { ...header, bottom }, []),
    ).toBeUndefined();
  expect(
    planSequenceHeaderShift(caption, tab, { ...header, bottom: 353 }, []),
  ).toBe(35.25);
});

test("all newly occupied ink must clear messages, markers, activations and other captions", () => {
  for (const obstacle of [
    { left: 190, right: 210, top: 325, bottom: 330 },
    { left: 186, right: 192, top: 347, bottom: 365 },
    { left: 240, right: 242, top: 330, bottom: 340 },
  ])
    expect(
      planSequenceHeaderShift(caption, tab, header, [obstacle]),
    ).toBeUndefined();
  expect(
    planSequenceHeaderShift(caption, tab, header, [
      { left: 244, right: 246, top: 330, bottom: 340 },
    ]),
  ).toBe(35.25);
});

test("already clear headings and horizontal overflows remain unchanged", () => {
  expect(
    planSequenceHeaderShift(
      { ...caption, left: 205, right: 240 },
      tab,
      header,
      [],
    ),
  ).toBeUndefined();
  expect(
    planSequenceHeaderShift({ ...caption, left: 128 }, tab, header, []),
  ).toBeUndefined();
  expect(
    planSequenceHeaderShift({ ...caption, right: 249 }, tab, header, []),
  ).toBeUndefined();
  expect(
    planSequenceHeaderShift(
      { ...caption, top: 325, bottom: 350 },
      tab,
      header,
      [],
    ),
  ).toBeUndefined();
});

test("unknown, unbounded and nonfinite geometry cannot authorize a shift", () => {
  for (const value of [NaN, Infinity, -Infinity]) {
    expect(
      planSequenceHeaderShift({ ...caption, top: value }, tab, header, []),
    ).toBeUndefined();
    expect(
      planSequenceHeaderShift(caption, { ...tab, bottom: value }, header, []),
    ).toBeUndefined();
    expect(
      planSequenceHeaderShift(caption, tab, { ...header, right: value }, []),
    ).toBeUndefined();
    expect(
      planSequenceHeaderShift(caption, tab, header, [{ ...tab, right: value }]),
    ).toBeUndefined();
    expect(
      planSequenceHeaderShift(caption, tab, header, [], value),
    ).toBeUndefined();
  }
  for (const clearance of [-1, 0, 1.99])
    expect(
      planSequenceHeaderShift(caption, tab, header, [], clearance),
    ).toBeUndefined();
  expect(
    planSequenceHeaderShift(
      caption,
      tab,
      header,
      Array.from({ length: 2049 }, () => tab),
    ),
  ).toBeUndefined();
  expect(
    planSequenceHeaderShift(
      { ...caption, right: caption.left },
      tab,
      header,
      [],
    ),
  ).toBeUndefined();
});

test("the measured 2px floor preserves tight side gutters and rejects less", () => {
  const rows = { left: 102.6875, right: 275.447815, top: 235, bottom: 283 };
  const keyword = { left: 97.437828, right: 151.437836, top: 211, bottom: 248 };
  const band = { left: 98.437828, right: 279.562164, top: 212, bottom: 429.25 };
  const sides = [
    { left: 98.437828, right: 100.437828, top: 212, bottom: 499 },
    { left: 277.562164, right: 279.562164, top: 212, bottom: 499 },
  ];
  expect(planSequenceHeaderShift(rows, keyword, band, sides)).toBeUndefined();
  expect(planSequenceHeaderShift(rows, keyword, band, sides, 2)).toBe(15);
  expect(
    planSequenceHeaderShift(
      { ...rows, left: rows.left - 0.5 },
      keyword,
      band,
      sides,
      2,
    ),
  ).toBeUndefined();
  expect(
    planSequenceHeaderShift(rows, keyword, { ...band, bottom: 299 }, sides, 2),
  ).toBeUndefined();
});
