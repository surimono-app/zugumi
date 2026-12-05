import { describe, expect, test } from "bun:test";
import { erMonotoneHorizontalEnds } from "../src/native-er-clearance";

describe("known parallel ER routes between table sides", () => {
  test("retains the ends of straight and rounded monotone routes", () => {
    expect(erMonotoneHorizontalEnds("M10,20 L110,20")).toEqual({
      start: { x: 10, y: 20 },
      end: { x: 110, y: 20 },
    });
    expect(
      erMonotoneHorizontalEnds(
        "M10,20 L40,20 Q44,20 44,24 L44,26 Q44,30 48,30 L110,30",
      ),
    ).toEqual({ start: { x: 10, y: 20 }, end: { x: 110, y: 30 } });
  });
  test("the same route may run right to left and bottom to top", () => {
    expect(
      erMonotoneHorizontalEnds(
        "M110,30 L48,30 Q44,30 44,26 L44,24 Q44,20 40,20 L10,20",
      ),
    ).toEqual({ start: { x: 110, y: 30 }, end: { x: 10, y: 20 } });
  });
  test("collinear cubic controls keep their own horizontal end tangents", () => {
    expect(erMonotoneHorizontalEnds("M10,20 C30,20 80,30 110,30")).toEqual({
      start: { x: 10, y: 20 },
      end: { x: 110, y: 30 },
    });
  });
  test("backtracking, overshooting, vertical tangents and unknown syntax stay native", () => {
    for (const path of [
      "M0,0L20,0L10,0",
      "M0,0L10,0L10,8L20,8L20,5L30,5",
      "M0,0L0,5L30,5",
      "M0,0L30,0L30,5",
      "M0,0C10,10 20,-10 30,0",
      "M0,0L0,0",
      "M0,0L0,10",
      "M0,0l30,0",
      "M0,0A4,4 0 0 1 30,0",
      "M0,0H30",
      "M0,0L30,0Z",
      "M0,0L30,0 M40,0L50,0",
      "M0,0L30,0 40,0",
      "M0,0L30,0garbage",
      "M1e999,0L30,0",
    ])
      expect(erMonotoneHorizontalEnds(path)).toBeUndefined();
  });
});
