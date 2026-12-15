import { expect, test } from "bun:test";
import { planCompositeHeadingShift } from "../src/native-state-composite-heading";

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
