import { expect, test } from "bun:test";
import { hasSingleClassWordGap } from "../src/engines/class-labels";

test("receives a single existing ASCII word break", () => {
  expect(hasSingleClassWordGap("depends", " on")).toBe(true);
  expect(hasSingleClassWordGap("行", " 先")).toBe(true);
  expect(hasSingleClassWordGap("action)", " :")).toBe(true);
  expect(hasSingleClassWordGap(":", " bool")).toBe(true);
  expect(hasSingleClassWordGap(":", " bool opts")).toBe(true);
});

test("does not invent a gap or preserve extra spacing", () => {
  for (const [previous, current] of [
    ["depends", "on"],
    ["depends", "  on"],
    ["depends", "\ton"],
    ["depends", " \non"],
    ["depends", " in  advance"],
    ["depends", " on "],
    ["depends", " on\u00a0time"],
    ["depends ", " on"],
    ["depends\t", " on"],
    ["depends\u00a0", " on"],
    ["", " on"],
  ]) {
    expect(hasSingleClassWordGap(previous, current)).toBe(false);
  }
});
