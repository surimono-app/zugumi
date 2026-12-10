import { describe, expect, test } from "bun:test";
import {
  planCriticalFrameBevelShift,
  planCriticalFrameHeaderShift,
  planCriticalFrameLeftShift,
} from "../src/native-sequence-critical-activation";

describe("critical frame activation clearance", () => {
  const tab = { left: 114.5, right: 183.6, top: 105.5, bottom: 138.1 };
  const activation = { left: 124.5, right: 135.5, top: 80, bottom: 550 };
  test("moves only through a sufficient existing participant gap", () => {
    const shift = planCriticalFrameLeftShift(tab, activation, 114, 43, -14);
    expect(shift).toBeCloseTo(-61.35, 8);
    expect(tab.right + (shift ?? 0)).toBeCloseTo(activation.left - 2.25, 8);
  });
  test("retains the neighbouring lifeline and viewport", () => {
    expect(
      planCriticalFrameLeftShift(tab, activation, 114, 50, -14),
    ).toBeUndefined();
    expect(
      planCriticalFrameLeftShift(tab, activation, 114, 43, 53),
    ).toBeUndefined();
  });
  test("does not move an already clear tab or repair invalid geometry", () => {
    expect(
      planCriticalFrameLeftShift(
        { ...tab, right: 120 },
        activation,
        114,
        43,
        -14,
      ),
    ).toBeUndefined();
    expect(
      planCriticalFrameLeftShift(
        { ...tab, right: NaN },
        activation,
        114,
        43,
        -14,
      ),
    ).toBeUndefined();
    expect(
      planCriticalFrameLeftShift(
        tab,
        { ...activation, bottom: 75 },
        114,
        43,
        -14,
      ),
    ).toBeUndefined();
  });
});

describe("critical frame compact header clearance", () => {
  const tab = { left: 18, right: 74.734, top: 92, bottom: 122 };
  const marker = { left: 67.584, right: 82.584, top: 83, bottom: 97 };
  test("uses the measured marker bottom without moving the first condition", () => {
    expect(
      planCriticalFrameHeaderShift(tab, marker, 183.25, 95, 123),
    ).toBeCloseTo(7.25, 8);
  });
  test("refuses crossing an event label or consuming the condition's top gutter", () => {
    expect(
      planCriticalFrameHeaderShift(tab, marker, 130, 95, 123),
    ).toBeUndefined();
    expect(
      planCriticalFrameHeaderShift(tab, marker, 183.25, 95, 104),
    ).toBeUndefined();
    expect(
      planCriticalFrameHeaderShift(tab, marker, NaN, 95, 123),
    ).toBeUndefined();
  });
  test("does not move an already clear header or use nonfinite ink", () => {
    expect(
      planCriticalFrameHeaderShift(
        { ...tab, top: 100 },
        marker,
        183.25,
        95,
        123,
      ),
    ).toBeUndefined();
    expect(
      planCriticalFrameHeaderShift(
        tab,
        { ...marker, bottom: Infinity },
        183.25,
        95,
        123,
      ),
    ).toBeUndefined();
  });
});

describe("critical frame compact bevel clearance", () => {
  const tab = { left: 71.484, right: 130.9, top: 92, bottom: 122 };
  const word = { left: 77.984, right: 116, top: 98.5, bottom: 115.5 };
  const activation = { left: 76.984, right: 87.984, top: 91.5, bottom: 374.5 };
  const plan = (bevel = 8.4, minimum = 2.4, preceding = 15) =>
    planCriticalFrameBevelShift(
      tab,
      word,
      activation,
      72.484,
      preceding,
      -8,
      bevel,
      minimum,
    );
  test("uses only the unused bevel when translation alone cannot fit", () => {
    expect(
      planCriticalFrameLeftShift(tab, activation, 72.484, 15, -8),
    ).toBeUndefined();
    const result = plan();
    expect(result).toBeDefined();
    expect(result?.shift).toBeCloseTo(-53.484, 8);
    expect(result?.trim).toBeCloseTo(2.682, 8);
    expect(72.484 + (result?.shift ?? 0)).toBeCloseTo(19, 8);
    expect(tab.right + (result?.shift ?? 0) - (result?.trim ?? 0)).toBeCloseTo(
      activation.left - 2.25,
      8,
    );
    expect(8.4 - (result?.trim ?? 0)).toBeGreaterThanOrEqual(2.4);
  });
  test("refuses a narrow bevel, an occupied participant gap or invalid measurements", () => {
    expect(plan(4)).toBeUndefined();
    expect(plan(8.4, 2.4, 30)).toBeUndefined();
    expect(plan(NaN)).toBeUndefined();
    expect(plan(8.4, 0)).toBeUndefined();
    expect(
      planCriticalFrameBevelShift(
        tab,
        { ...word, right: 132 },
        activation,
        72.484,
        15,
        -8,
        8.4,
        2.4,
      ),
    ).toBeUndefined();
    expect(
      planCriticalFrameBevelShift(
        tab,
        word,
        { ...activation, bottom: 91 },
        72.484,
        15,
        -8,
        8.4,
        2.4,
      ),
    ).toBeUndefined();
  });
  test("retains a tab that can already clear by translation or is already clear", () => {
    expect(plan(8.4, 2.4, 10)).toBeUndefined();
    expect(
      planCriticalFrameBevelShift(
        { ...tab, right: 70 },
        word,
        activation,
        72.484,
        15,
        -8,
        8.4,
        2.4,
      ),
    ).toBeUndefined();
  });
});
