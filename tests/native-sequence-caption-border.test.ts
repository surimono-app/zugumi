import { expect, test } from "bun:test";
import { planSequenceCaptionBorderShift } from "../src/native-sequence-caption-border";

const frame = { left: 125, right: 327, top: 80, bottom: 732 };
const tab = { left: 125, right: 175, top: 80, bottom: 100 };
const caption = { left: 211.7, right: 290.3, top: 78.5, bottom: 95.5 };

test("a native heading beside its tab clears its own top border without changing its horizontal lane", () => {
  expect(planSequenceCaptionBorderShift(caption, frame, tab, 118)).toBe(4.5);
});

test("an already clear heading retains its original position", () => {
  expect(
    planSequenceCaptionBorderShift(
      { ...caption, top: 83, bottom: 100 },
      frame,
      tab,
      118,
    ),
  ).toBeUndefined();
});

test("a heading above its frame or outside its horizontal bounds is not reassigned", () => {
  expect(
    planSequenceCaptionBorderShift(
      { ...caption, top: 45, bottom: 62 },
      frame,
      tab,
      118,
    ),
  ).toBeUndefined();
  expect(
    planSequenceCaptionBorderShift({ ...caption, right: 330 }, frame, tab, 118),
  ).toBeUndefined();
  expect(
    planSequenceCaptionBorderShift({ ...caption, left: 126 }, frame, tab, 118),
  ).toBeUndefined();
});

test("the next ink and the tab remain meaningful obstacles", () => {
  expect(
    planSequenceCaptionBorderShift(caption, frame, tab, 99),
  ).toBeUndefined();
  expect(
    planSequenceCaptionBorderShift({ ...caption, left: 174 }, frame, tab, 118),
  ).toBeUndefined();
  expect(
    planSequenceCaptionBorderShift({ ...caption, left: 177 }, frame, tab, 118),
  ).toBeUndefined();
});

test("the border repair does not cross the next branch or move farther than one existing row", () => {
  expect(
    planSequenceCaptionBorderShift(caption, { ...frame, bottom: 98 }, tab, 118),
  ).toBeUndefined();
  expect(
    planSequenceCaptionBorderShift(
      { ...caption, top: 76, bottom: 81 },
      frame,
      tab,
      118,
    ),
  ).toBeUndefined();
});

test("unmeasured or degenerate geometry does not authorize a change", () => {
  for (const value of [Number.NaN, Number.POSITIVE_INFINITY]) {
    expect(
      planSequenceCaptionBorderShift(
        { ...caption, left: value },
        frame,
        tab,
        118,
      ),
    ).toBeUndefined();
    expect(
      planSequenceCaptionBorderShift(caption, frame, tab, value),
    ).toBeUndefined();
  }
  expect(
    planSequenceCaptionBorderShift(
      { ...caption, bottom: caption.top },
      frame,
      tab,
      118,
    ),
  ).toBeUndefined();
  expect(
    planSequenceCaptionBorderShift(caption, { ...frame, right: 125 }, tab, 118),
  ).toBeUndefined();
  expect(
    planSequenceCaptionBorderShift(caption, frame, tab, 118, 0),
  ).toBeUndefined();
});
