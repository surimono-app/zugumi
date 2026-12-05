import { describe, expect, test } from "bun:test";
import {
  polygonTouchesBox,
  stateArrowEnd,
  stateArrowPaint,
} from "../src/native-marker-ink";

const point = (x: number, y: number) => ({
  left: x,
  top: y,
  right: x,
  bottom: y,
});
const touches = (x: number, y: number, width = 1, join = "miter", limit = 4) =>
  stateArrowPaint(width, join, limit)?.some((p) =>
    polygonTouchesBox(p, point(x, y), 0),
  );

describe("closed state marker paint", () => {
  test("uses the exact final straight segment and refuses an approximate curved tangent", () => {
    expect(stateArrowEnd("M0,0C1,2,3,4,5,6L8,6")).toEqual({
      x: 8,
      y: 6,
      angle: 0,
    });
    expect(stateArrowEnd("M0,0L1e1,2L1e1,3")).toEqual({
      x: 10,
      y: 3,
      angle: 90,
    });
    expect(stateArrowEnd("M0,0C1,2,3,4,5,6")).toBeUndefined();
    expect(stateArrowEnd("M0,0l3,4")).toBeUndefined();
    expect(stateArrowEnd("M10,20 c0,0 10,10 30,4 L60,90")).toBeUndefined();
    expect(stateArrowEnd("M0,0L0,0")).toBeUndefined();
  });
  test("keeps the concave notch free while retaining the arrow body", () => {
    expect(touches(10, 7)).toBe(false);
    expect(touches(16, 7)).toBe(true);
    expect(touches(9, 13)).toBe(true);
  });
  test("includes the sharp miter beyond the original path box", () => {
    expect(touches(19.8, 7)).toBe(true);
    expect(touches(19.8, 7, 1, "bevel")).toBe(false);
    expect(touches(19.8, 7, 1, "miter", 1)).toBe(false);
    expect(touches(22, 7, 4)).toBe(true);
  });
  test("touching paint is unsafe, while empty corners are not", () => {
    const concave = [
      { x: 0, y: 0 },
      { x: 6, y: 0 },
      { x: 2, y: 2 },
      { x: 0, y: 6 },
    ];
    expect(
      polygonTouchesBox(concave, { left: 0.5, top: 0.5, right: 1, bottom: 1 }),
    ).toBe(true);
    expect(
      polygonTouchesBox(concave, { left: 4, top: 4, right: 5, bottom: 5 }),
    ).toBe(false);
    expect(
      polygonTouchesBox(concave, { left: 6, top: 0, right: 7, bottom: 1 }),
    ).toBe(true);
    expect(
      polygonTouchesBox(concave, {
        left: 5.98,
        top: -1,
        right: 7,
        bottom: -0.02,
      }),
    ).toBe(true);
  });
  test("unknown or unbounded stroke geometry fails closed", () => {
    for (const args of [
      [NaN, "miter", 4],
      [-1, "miter", 4],
      [33, "miter", 4],
      [1, "round", 4],
      [1, "miter", 0],
      [1, "miter", Infinity],
    ] as const)
      expect(stateArrowPaint(args[0], args[1], args[2])).toBeUndefined();
    expect(
      polygonTouchesBox(
        [
          { x: NaN, y: 0 },
          { x: 1, y: 1 },
          { x: 1, y: 0 },
        ],
        point(4, 4),
      ),
    ).toBe(true);
  });
});
