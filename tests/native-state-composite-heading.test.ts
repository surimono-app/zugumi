import { expect, test } from "bun:test";
import {
  planCompositeHeadingShift,
  selectProjectedTitleInk,
} from "../src/native-state-composite-heading";

const band = { left: 66.5, top: 12.5, right: 207.5, bottom: 30.5 };
const ink = { left: 107.6, top: 11.86, right: 166.544, bottom: 23.02 };

test("a title crossing the visible upper frame line moves only within its header", () => {
  expect(planCompositeHeadingShift(ink, band, [])).toBeCloseTo(4.06, 5);
});

test("does not re-center a heading that already clears the frame", () => {
  expect(
    planCompositeHeadingShift({ ...ink, top: 14, bottom: 26 }, band, []),
  ).toBeUndefined();
});

test("does not place ink too close to the lower divider or a neighbouring transition", () => {
  expect(
    planCompositeHeadingShift(ink, { ...band, bottom: 24.7 }, []),
  ).toBeUndefined();
  expect(
    planCompositeHeadingShift(ink, band, [
      { left: 145, top: 24, right: 155, bottom: 27 },
    ]),
  ).toBeUndefined();
});

test("invalid or non-local measurements preserve the native provider's drawing", () => {
  expect(
    planCompositeHeadingShift({ ...ink, top: NaN }, band, []),
  ).toBeUndefined();
  expect(
    planCompositeHeadingShift({ ...ink, left: 66.4 }, band, []),
  ).toBeUndefined();
  expect(
    planCompositeHeadingShift({ ...ink, top: 1, bottom: 8 }, band, []),
  ).toBeUndefined();
});

test("the existing header holds verified outlined ink but rejects coarse ink", () => {
  const nativeBand = { left: 66.5, top: 12.5, right: 207.5, bottom: 30.5 };
  const coarse = { left: 106.99, top: 10, right: 166.99, bottom: 24 };
  const outlined = { ...coarse, top: 11.625, bottom: 23.375 };
  expect(planCompositeHeadingShift(coarse, nativeBand, [])).toBeUndefined();
  expect(planCompositeHeadingShift(outlined, nativeBand, [])).toBeCloseTo(4, 8);
});

test("keeps the conservative outline on font fallback or differing measurements", () => {
  const coarse = { width: 60, left: 0, right: 60, ascent: 12, descent: 2 };
  const finer = { width: 60, left: 0, right: 60, ascent: 10.25, descent: 1.25 };
  expect(selectProjectedTitleInk(coarse, finer, finer).ascent).toBe(10.375);
  expect(selectProjectedTitleInk(coarse, undefined, finer)).toBe(coarse);
  expect(
    selectProjectedTitleInk(coarse, { ...finer, width: 60.125 }, finer),
  ).toBe(coarse);
  expect(selectProjectedTitleInk(coarse, finer, { ...finer, width: NaN })).toBe(
    coarse,
  );
  expect(
    selectProjectedTitleInk(coarse, finer, { ...finer, ascent: 10.501 }),
  ).toBe(coarse);
});

test("the three-pixel requirement is not relaxed at the projected fit boundary", () => {
  const at = { ...ink, top: 11.5, bottom: 23.5 };
  expect(planCompositeHeadingShift(at, band, [])).toBe(4);
  expect(
    planCompositeHeadingShift({ ...at, top: 11.4999 }, band, []),
  ).toBeUndefined();
});
