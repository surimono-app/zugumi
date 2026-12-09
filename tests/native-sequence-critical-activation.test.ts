import { describe, expect, test } from "bun:test";
import { planCriticalFrameLeftShift } from "../src/native-sequence-critical-activation";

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
