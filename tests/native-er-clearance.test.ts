import { describe, expect, test } from "bun:test";
import {
  erCaptionShift,
  erHorizontalEnds,
  erRouteNeedsClearance,
} from "../src/native-er-clearance";

const label = { left: 20, top: 42, right: 80, bottom: 62 };
const markers = [
  { left: 0, top: 42, right: 35, bottom: 58 },
  { left: 65, top: 42, right: 100, bottom: 58 },
];
const viewport = { left: 0, top: 0, right: 100, bottom: 100 };

describe("ER cardinality clearance without widening paper", () => {
  test("moves a caption above its own marker band", () => {
    expect(erCaptionShift(label, markers, [], viewport)).toBe(-22);
  });
  test("uses the lower free space when the upper space belongs to another item", () => {
    expect(
      erCaptionShift(
        label,
        markers,
        [{ left: 19, top: 0, right: 81, bottom: 42 }],
        viewport,
      ),
    ).toBe(18);
  });
  test("refuses to erase another relationship or leave the existing viewport", () => {
    expect(
      erCaptionShift(
        label,
        markers,
        [{ left: 19, top: 0, right: 81, bottom: 100 }],
        viewport,
      ),
    ).toBeUndefined();
    expect(
      erCaptionShift(label, markers, [], { ...viewport, top: 42, bottom: 62 }),
    ).toBeUndefined();
    expect(
      erCaptionShift({ ...label, left: -1 }, markers, [], viewport),
    ).toBeUndefined();
  });
  test("does not move an already clear caption, so repeated application is stable", () => {
    expect(
      erCaptionShift({ ...label, top: 20, bottom: 40 }, markers, [], viewport),
    ).toBeUndefined();
  });
  test("a foreign marker remains protected even when the owner band is already clear", () => {
    const clearOwner = [{ left: 0, top: 5, right: 35, bottom: 15 }];
    const foreign = { left: 30, top: 45, right: 50, bottom: 55 };
    expect(erCaptionShift(label, clearOwner, [], viewport)).toBeUndefined();
    expect(erCaptionShift(label, [...clearOwner, foreign], [], viewport)).toBe(
      15,
    );
  });
  test("the lower parallel relationship uses only the lower caption side", () => {
    expect(erCaptionShift(label, markers, [], viewport, 2, "below")).toBe(18);
  });
  test("a parallel caption never crosses to the other relationship side", () => {
    expect(
      erCaptionShift(
        label,
        markers,
        [{ left: 19, top: 0, right: 81, bottom: 42 }],
        viewport,
        2,
        "above",
      ),
    ).toBeUndefined();
    expect(
      erCaptionShift(
        label,
        markers,
        [{ left: 19, top: 58, right: 81, bottom: 100 }],
        viewport,
        2,
        "below",
      ),
    ).toBeUndefined();
  });
  test("a clear but misplaced parallel caption still moves to its own side", () => {
    expect(
      erCaptionShift(
        { ...label, top: 20, bottom: 40 },
        markers,
        [],
        viewport,
        2,
        "below",
      ),
    ).toBe(40);
    expect(
      erCaptionShift(
        { ...label, top: 60, bottom: 80 },
        markers,
        [],
        viewport,
        2,
        "below",
      ),
    ).toBeUndefined();
  });
  test("unknown, nonfinite or inverted bounds fail closed", () => {
    expect(
      erCaptionShift({ ...label, top: NaN }, markers, [], viewport),
    ).toBeUndefined();
    expect(
      erCaptionShift(label, [{ ...markers[0], right: -1 }], [], viewport),
    ).toBeUndefined();
    expect(erCaptionShift(label, markers, [], viewport, -1)).toBeUndefined();
    expect(erCaptionShift(label, [], [], viewport)).toBeUndefined();
  });
});

describe("known horizontal ER routes", () => {
  test("recognizes absolute straight paths in either direction", () => {
    expect(erHorizontalEnds("M10,20 L110,20")).toEqual({
      start: { x: 10, y: 20 },
      end: { x: 110, y: 20 },
    });
    expect(erHorizontalEnds("M110,20 L10,20")).toEqual({
      start: { x: 110, y: 20 },
      end: { x: 10, y: 20 },
    });
  });
  test("accepts collinear bounded controls without approximating a tangent", () => {
    expect(
      erHorizontalEnds("M10,20 L30,20 C40,20 60,20 70,20 Q80,20 90,20 L110,20"),
    ).toEqual({ start: { x: 10, y: 20 }, end: { x: 110, y: 20 } });
  });
  test("rejects relative, curved, reversed, unknown, extra and degenerate segments", () => {
    for (const path of [
      "M0,0 l10,0",
      "M0,0 C10,1 20,0 30,0",
      "M0,0L20,0L10,0",
      "M0,0A4,4 0 0 1 10,0",
      "M0,0L10,0Z",
      "M0,0L10,0 M20,0L30,0",
      "M0,0L0,0",
      "M0,0 H10",
      "M0,0L10,0junk",
      "M0,0L10,0 20,0",
    ])
      expect(erHorizontalEnds(path)).toBeUndefined();
  });
});

describe("ER text and its own relation background", () => {
  const text = { left: 10, top: 0, right: 110, bottom: 20 };
  const route = { left: 0, top: 9, right: 120, bottom: 11 };
  test("a background narrower than the text cannot cover the exposed route ends", () => {
    expect(
      erRouteNeedsClearance(text, route, {
        left: 20,
        top: 0,
        right: 100,
        bottom: 20,
      }),
    ).toBe(true);
  });
  test("only the crossed text region has to be covered", () => {
    expect(
      erRouteNeedsClearance(text, route, {
        left: 10,
        top: 8,
        right: 110,
        bottom: 12,
      }),
    ).toBe(false);
  });
  test("an unproven opaque background does not cover text on the route", () => {
    expect(erRouteNeedsClearance(text, route)).toBe(true);
  });
  test("a clear route and unknown geometry do not trigger a speculative move", () => {
    expect(erRouteNeedsClearance(text, { ...route, top: 25, bottom: 27 })).toBe(
      false,
    );
    expect(erRouteNeedsClearance({ ...text, left: NaN }, route)).toBe(false);
  });
});
