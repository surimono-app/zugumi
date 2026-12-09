import { expect, test } from "bun:test";
import { allocateErRankWidths } from "../src/native-er-rank-width";

test("a long ER rank borrows only unused preferred width", () => {
  const widths = allocateErRankWidths([305, 74, 70], 523);
  expect(widths).toBeDefined();
  if (!widths) return;
  expect(widths[0]).toBe(305);
  expect(widths[1]).toBeGreaterThan(74);
  expect(widths[2]).toBeGreaterThan(70);
  expect(widths.reduce((sum, width) => sum + width, 0)).toBeCloseTo(523, 8);
  expect(widths[1]).toBeLessThan(160);
  expect(widths[2]).toBeLessThan(160);
});

test("measured minima remain exact when no spare width exists", () => {
  expect(allocateErRankWidths([305, 74, 70], 449)).toEqual([305, 74, 70]);
  expect(allocateErRankWidths([305, 74, 70], 448.999)).toBeUndefined();
});

test("spare width does not make a short rank wider than its preference", () => {
  expect(allocateErRankWidths([305, 74, 70], 900)).toEqual([305, 160, 160]);
  expect(allocateErRankWidths([305, 220, 190], 900)).toEqual([305, 220, 190]);
});

test("rank allocation declines unsupported or unmeasured inputs", () => {
  for (const values of [
    [],
    [50, 50],
    [50, 50, 50, 50],
    [47, 70, 70],
    [50, NaN, 50],
  ])
    expect(allocateErRankWidths(values, 500)).toBeUndefined();
  for (const width of [0, -10, NaN, Infinity])
    expect(allocateErRankWidths([50, 50, 50], width)).toBeUndefined();
  expect(allocateErRankWidths([50, 50, 50], 300, 47)).toBeUndefined();
  expect(allocateErRankWidths([50, 50, 50], 1e308, 1e308)).toBeUndefined();
});

test("rank allocation preserves the caller's input and has deterministic limits", () => {
  const input = Object.freeze([305.4420471191406, 74.125, 70.5]);
  const first = allocateErRankWidths(input, 523.6893769812397);
  expect(allocateErRankWidths(input, 523.6893769812397)).toEqual(first);
  expect(input).toEqual([305.4420471191406, 74.125, 70.5]);
});

test("finite rank budgets cannot overflow the proportional allocation", () => {
  const widths = allocateErRankWidths([50, 75, 100], 1e308, 1e307);
  expect(widths).toBeDefined();
  if (!widths) return;
  expect(widths.every(Number.isFinite)).toBe(true);
  expect(widths.every((width) => width <= 1e307)).toBe(true);
  expect(widths.reduce((sum, width) => sum + width, 0)).toBeLessThanOrEqual(
    1e308,
  );
});
