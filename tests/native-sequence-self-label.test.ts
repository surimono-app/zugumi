import { expect, test } from "bun:test";
import { sequenceSelfCurveForLabel } from "../src/native-sequence-self-label";

test("a whole long label gets a wider self loop without moving either event endpoint", () => {
  const path = "M 151,251 C 211,241 211,281 151,271";
  const planned = sequenceSelfCurveForLabel(path, 205.78125);
  expect(planned).toBeDefined();
  const values = planned?.match(/[-+]?(?:\d+(?:\.\d*)?|\.\d+)/gu)?.map(Number);
  expect(values?.filter((_, index) => index % 2 === 1)).toEqual([
    251, 241, 281, 271,
  ]);
  expect(values?.[0]).toBe(151);
  expect(values?.[6]).toBe(151);
  expect(((values?.[2] ?? 0) - 151) * 0.75).toBeGreaterThan(
    205.78125 / 2 + 2.25,
  );
});

test("an already wide loop keeps its exact original path", () => {
  const path = "M 151,251 C 211,241 211,281 151,271";
  expect(sequenceSelfCurveForLabel(path, 50)).toBe(path);
});

test("unknown curves and non-finite or excessive label widths are declined", () => {
  for (const path of [
    "M 0 0 L 10 10",
    "M 0 0 C 10 -10 20 30 0 20",
    "M 0 0 C -10 -10 -10 30 0 20",
  ])
    expect(sequenceSelfCurveForLabel(path, 100)).toBeUndefined();
  for (const width of [0, -1, NaN, Infinity, 10000])
    expect(
      sequenceSelfCurveForLabel("M 0 0 C 60 -10 60 30 0 20", width),
    ).toBeUndefined();
});
