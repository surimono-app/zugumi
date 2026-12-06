import { expect, test } from "bun:test";
import { planC4OccurrencePorts } from "../src/c4-occurrence-routes";

const from = { left: 0, top: 0, right: 120, bottom: 60 };
const to = { left: 0, top: 140, right: 120, bottom: 200 };
const a = { x: 60, y: 60 },
  b = { x: 60, y: 140 };

test("parallel dynamic calls use distinct ports on their original faces", () => {
  const planned = planC4OccurrencePorts(a, b, from, to, 2);
  expect(planned).toEqual([
    [
      { x: 48, y: 60 },
      { x: 48, y: 140 },
    ],
    [
      { x: 72, y: 60 },
      { x: 72, y: 140 },
    ],
  ]);
});

test("upward and horizontal calls retain direction and endpoint ownership", () => {
  const up = planC4OccurrencePorts(b, a, to, from, 2);
  expect(up?.map(([start, end]) => start.y > end.y)).toEqual([true, true]);
  const right = planC4OccurrencePorts(
    { x: 120, y: 30 },
    { x: 200, y: 30 },
    from,
    { left: 200, top: 0, right: 320, bottom: 60 },
    2,
  );
  expect(right).toEqual([
    [
      { x: 120, y: 18 },
      { x: 200, y: 18 },
    ],
    [
      { x: 120, y: 42 },
      { x: 200, y: 42 },
    ],
  ]);
});

test("three occurrences leave the native central port available", () => {
  const planned = planC4OccurrencePorts(a, b, from, to, 3);
  expect(planned).toHaveLength(3);
  expect(new Set(planned?.map(([start]) => start.x)).size).toBe(3);
  expect(planned?.some(([start]) => start.x === a.x)).toBe(false);
});

test("unknown or cramped ports cannot silently detach a relation", () => {
  for (const [start, end, fromBox, toBox, count] of [
    [{ x: 60, y: 58 }, b, from, to, 2],
    [a, { x: 90, y: 140 }, from, to, 2],
    [a, b, { ...from, left: 45, right: 75 }, to, 2],
    [a, b, from, to, 4],
    [a, b, from, to, 1],
    [a, b, from, to, 2.5],
    [{ x: NaN, y: 60 }, b, from, to, 2],
    [a, { x: 60, y: 78 }, from, { ...to, top: 78 }, 2],
  ] as const)
    expect(
      planC4OccurrencePorts(start, end, fromBox, toBox, count),
    ).toBeUndefined();
});
