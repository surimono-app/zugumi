import { expect, test } from "bun:test";
import { allocateErPlainBranchWidths } from "../src/native-er-plain-branch";

test("a long plain hub retains its full width and leaves donate unused space", () => {
  expect(allocateErPlainBranchWidths([356, 76], 516)).toEqual([356, 160]);
  expect(allocateErPlainBranchWidths([394, 84], 538)).toEqual([394, 144]);
});
test("an insufficient two-rank budget is refused without shrinking names", () => {
  expect(allocateErPlainBranchWidths([356, 76], 432)).toEqual([356, 76]);
  expect(allocateErPlainBranchWidths([356, 76], 431.999)).toBeUndefined();
});
test("only two finite measured ranks are eligible", () => {
  for (const value of [
    [],
    [50],
    [50, 50, 50],
    [47, 50],
    [50, NaN],
    [Infinity, 50],
  ])
    expect(allocateErPlainBranchWidths(value, 500)).toBeUndefined();
  for (const available of [0, -1, NaN, Infinity])
    expect(allocateErPlainBranchWidths([50, 50], available)).toBeUndefined();
});
test("large finite rank budgets do not overflow their proportional shares", () => {
  const widths = allocateErPlainBranchWidths([50, 100], 1e308, 1e307);
  expect(widths).toBeDefined();
  expect(
    widths?.every((width) => Number.isFinite(width) && width <= 1e307),
  ).toBe(true);
});
test("rank measurement inputs remain unchanged across repeated allocation", () => {
  const input = Object.freeze([356.19, 75.98]);
  expect(allocateErPlainBranchWidths(input, 510.01)).toEqual(
    allocateErPlainBranchWidths(input, 510.01),
  );
  expect(input).toEqual([356.19, 75.98]);
});
