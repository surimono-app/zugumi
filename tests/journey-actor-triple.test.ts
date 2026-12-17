import { expect, test } from "bun:test";
import {
  journeyTrioCenters,
  ordinaryJourneySource,
  sweptTrioClears,
} from "../src/engines/journey-actor-triple";

test("keep the native trio as close to its midpoint as the inset permits", () => {
  for (const width of [62, 95]) {
    const centers = journeyTrioCenters(328, width, [342, 352, 362]);
    expect(centers).toEqual([337.5, 354, 370.5]);
    if (!centers) throw new Error("Expected a candidate");
    expect(centers[0] - 7.5 - 328).toBe(2);
    for (const i of [1, 2]) expect(centers[i] - centers[i - 1] - 15).toBe(1.5);
  }
});

test("leave already changed, custom, invalid or untrusted card geometry alone", () => {
  for (const centers of [
    [14, 24],
    [14, 24, 34, 44],
    [14, 34, 24],
    [14, 24, 24],
    [14, 24, 35],
    [9.5, 26, 42.5],
    [14, NaN, 34],
    [Infinity, 24, 34],
  ])
    expect(journeyTrioCenters(0, 62, centers)).toBeUndefined();
  for (const w of [0, 51, 61, 96, Infinity, NaN])
    expect(journeyTrioCenters(0, w, [14, 24, 34])).toBeUndefined();
  expect(journeyTrioCenters(Number.NaN, 95, [14, 24, 34])).toBeUndefined();
});

test("check the entire swept envelope including the outside stroke and a safety margin", () => {
  const old = [342, 352, 362],
    next = [337.5, 354, 370.5];
  const clear = (x: number, y: number, width = 1, height = 1) =>
    sweptTrioClears(old, next, 148, { x, y, width, height });
  expect(clear(330, 148)).toBe(false);
  expect(clear(376, 148)).toBe(false);
  expect(clear(340, 155.75)).toBe(false);
  expect(clear(340, 155.76)).toBe(true);
  expect(clear(380, 148)).toBe(true);
  expect(clear(340, 141, 0, 1)).toBe(false);
  expect(clear(500, 148, -1)).toBe(false);
  expect(clear(500, NaN)).toBe(false);
  expect(clear(340, 150.390625, 42, 52.21875)).toBe(false);
  expect(clear(340, 156.3999, 42, 52.2)).toBe(true);
});

test("scope to complete ordinary scored tasks without relaxing input validation", () => {
  const regular =
    "journey\n  title 当番\n  section 当日\n  引き継ぎ: 2: 朝, 昼, 夜\n  完了: 5: 朝";
  expect(ordinaryJourneySource(regular)).toBe(true);
  for (const bad of [
    ": 10:",
    ": -1:",
    ": 0:",
    ": 2.5:",
    ": 2:  ",
    ": 2: 朝, 朝, 夜",
    ": 2: 朝, , 夜",
  ]) {
    expect(ordinaryJourneySource(regular.replace(": 2: 朝, 昼, 夜", bad))).toBe(
      false,
    );
  }
  expect(ordinaryJourneySource(regular.replace(": 5:", ": 10:"))).toBe(false);
  expect(ordinaryJourneySource(regular.replace("朝, 昼, 夜", "朝, 昼"))).toBe(
    false,
  );
  expect(ordinaryJourneySource(`${regular}\n  style foo fill:red`)).toBe(false);
});
