import { expect, test } from "bun:test";
import {
  erContinuationClipPreserved,
  erContinuationEndpoint,
  erContinuationSourceEndpoint,
  inspectErUpperContinuation,
  planErStaggeredContinuation,
} from "../src/native-er-staggered-continuation";

test("endpoint evidence is bound to its own Float32 write and rejects shifted observations", () => {
  const local = { x: 374.6370849609376, y: 211.38428401947021 };
  const translation = { e: 0.125, f: -0.25 };
  const observed = {
    x: Math.fround(local.x) + translation.e,
    y: Math.fround(local.y) + translation.f,
  };
  const result = erContinuationEndpoint(local, translation, observed);
  expect(result).toBeDefined();
  if (!result) return;
  expect(result.rounding.x).toBeLessThan(1e-8);
  expect(result.rounding.y).toBeLessThan(0.000016);
  expect(
    erContinuationEndpoint(local, translation, {
      ...observed,
      x: observed.x + 0.01,
    }),
  ).toBeUndefined();
  expect(
    erContinuationEndpoint(local, translation, {
      ...observed,
      y: observed.y + 0.01,
    }),
  ).toBeUndefined();
  expect(
    erContinuationEndpoint({ x: Number.NaN, y: 0 }, translation, observed),
  ).toBeUndefined();
  expect(
    erContinuationEndpoint(
      { x: 1e9 + 0.25, y: 0 },
      { e: 0, f: 0 },
      { x: 1e9, y: 0 },
    ),
  ).toBeUndefined();
});

test("the original SVG parser may select either exact Float32 at a true midpoint", () => {
  const low = 493.968017578125;
  const high = low + 2 ** -15;
  const tie = 493.96803283691406;
  const source = { x: tie, y: 45 };
  expect(Math.fround(tie)).toBe(low);
  expect(erContinuationSourceEndpoint(source, { x: low, y: 45 })).toBe(true);
  expect(erContinuationSourceEndpoint(source, { x: high, y: 45 })).toBe(true);
  expect(
    erContinuationEndpoint(source, { e: 0, f: 0 }, { x: high, y: 45 }),
  ).toBeUndefined();

  // A neighboring representable value cannot pass without an exact tie.
  expect(
    erContinuationSourceEndpoint({ x: tie - 1e-12, y: 45 }, { x: high, y: 45 }),
  ).toBe(false);
  expect(erContinuationSourceEndpoint(source, { x: high + 1e-12, y: 45 })).toBe(
    false,
  );
  expect(erContinuationSourceEndpoint(source, { x: high, y: 45.00001 })).toBe(
    false,
  );
  expect(erContinuationSourceEndpoint(source, { x: Number.NaN, y: 45 })).toBe(
    false,
  );
  expect(
    erContinuationSourceEndpoint(
      { x: 4096 + 1 / 4096, y: 45 },
      { x: 4096 + 1 / 2048, y: 45 },
    ),
  ).toBe(false);
});

test("continuous marker clipping permits only the endpoint-specific rounding band", () => {
  const part = { left: -20, right: 20, top: -11, bottom: 11 };
  const previous = {
    owner: { left: 100, right: 260, top: 0, bottom: 100 },
    point: { x: 99.375, y: 50 },
  };
  const rounding = { x: 1 / 65536, y: 1e-12 };
  const current = {
    owner: { left: 400, right: 560, top: 200, bottom: 300 },
    point: { x: 399.375 + rounding.x, y: 250 },
    rounding,
  };
  expect(erContinuationClipPreserved(part, previous, current)).toBe(true);
  expect(
    erContinuationClipPreserved(part, previous, {
      ...current,
      point: { ...current.point, x: 399.385 },
    }),
  ).toBe(false);
  expect(
    erContinuationClipPreserved(part, previous, {
      ...current,
      rounding: { x: 0, y: 0 },
    }),
  ).toBe(false);
  expect(
    erContinuationClipPreserved(part, previous, {
      ...current,
      owner: { ...current.owner, bottom: 251 },
    }),
  ).toBe(false);
  expect(
    erContinuationClipPreserved(part, previous, {
      ...current,
      rounding: { x: 0.02, y: 0.02 },
    }),
  ).toBe(false);
  expect(
    erContinuationClipPreserved(part, previous, {
      ...current,
      point: { x: Number.NaN, y: 250 },
    }),
  ).toBe(false);
});

const boxes = [
  { x: 0, y: 100, width: 338, height: 126 },
  { x: 500, y: 0, width: 160, height: 126 },
  { x: 500, y: 250, width: 160, height: 77 },
  { x: 800, y: 0, width: 160, height: 77 },
];
const ends: Array<[number, number]> = [
  [0, 1],
  [0, 2],
  [1, 3],
];
const tables = boxes.map(({ width, height }) => ({ width, height }));
const edges = ends.map(([from, to], index) => ({
  from,
  to,
  startGap: 0.625,
  endGap: 0.625,
  startY: index === 0 ? -0.12 : index === 1 ? 0.12 : 0,
  endY: 0,
  forward: index === 2 ? 36.5 : 17,
  backward: index === 2 ? 17 : 36.5,
  captionWidth: 55,
  captionHeight: 23,
}));
const plan = (overrides = {}) =>
  planErStaggeredContinuation({
    tables,
    hub: 0,
    upper: 1,
    lower: 2,
    terminal: 3,
    edges,
    availableWidth: 334.48818897637796 / 0.75,
    availableHeight: 510.23622047244095 / 0.75,
    outer: 10,
    leg: 8,
    ...overrides,
  });

test("classify only a directed continuation through the original upper child", () => {
  const branch = inspectErUpperContinuation(boxes, ends);
  expect(branch).toMatchObject({
    hub: 0,
    branches: [1, 2],
    through: 1,
    end: 3,
    side: 1,
  });
  expect(
    inspectErUpperContinuation(boxes, [
      [0, 1],
      [0, 2],
      [2, 3],
    ]),
  ).toBeUndefined();
  expect(
    inspectErUpperContinuation(boxes, [
      [1, 0],
      [0, 2],
      [1, 3],
    ]),
  ).toBeUndefined();
  expect(
    inspectErUpperContinuation(boxes, [
      [0, 1],
      [0, 2],
      [3, 1],
    ]),
  ).toBeUndefined();
  expect(
    inspectErUpperContinuation(boxes, [
      [0, 1],
      [0, 1],
      [1, 3],
    ]),
  ).toBeUndefined();
});

test("reject tied, overlapping, ambiguous and nonfinite original child positions", () => {
  for (const y of [0, 100, Number.NaN, Number.POSITIVE_INFINITY]) {
    const changed = boxes.map((box, index) =>
      index === 2 ? { ...box, y } : box,
    );
    expect(inspectErUpperContinuation(changed, ends)).toBeUndefined();
  }
  expect(inspectErUpperContinuation(boxes.slice(0, 3), ends)).toBeUndefined();
  expect(inspectErUpperContinuation(boxes, [...ends, [2, 3]])).toBeUndefined();
  expect(
    inspectErUpperContinuation(
      boxes.map((box, index) => (index === 3 ? { ...box, x: 550 } : box)),
      ends,
    ),
  ).toBeUndefined();
});

test("fit four complete record bands at the nominated A5 ten-point dimensions", () => {
  const result = plan();
  expect(result).toBeDefined();
  if (!result) return;
  expect(result.order).toEqual([3, 1, 0, 2]);
  expect(result.width * 0.75).toBeLessThan(334.4882);
  expect(result.height * 0.75).toBeLessThan(510.2363);
  for (const id of [1, 2]) {
    expect(result.positions[id].x).toBeGreaterThan(result.positions[0].x);
    expect(result.positions[3].x).toBeGreaterThan(result.positions[id].x);
  }
  for (const [index, id] of result.order.entries()) {
    expect(result.boxes[id].right - result.boxes[id].left).toBe(
      tables[id].width,
    );
    expect(result.boxes[id].bottom - result.boxes[id].top).toBe(
      tables[id].height,
    );
    if (index > 0)
      expect(result.boxes[result.order[index - 1]].bottom).toBeLessThan(
        result.boxes[id].top,
      );
  }
  for (const [index, route] of result.routes.entries()) {
    const edge = edges[index],
      points = route.points;
    expect(points).toHaveLength(6);
    expect(points[0].x - result.boxes[edge.from].right).toBeCloseTo(
      edge.startGap,
      8,
    );
    expect(result.boxes[edge.to].left - points[5].x).toBeCloseTo(
      edge.endGap,
      8,
    );
    expect(points[0].y).toBe(points[1].y);
    expect(points[4].y).toBe(points[5].y);
    expect(points[1].x).toBeGreaterThan(points[0].x);
    expect(points[5].x).toBeGreaterThan(points[4].x);
  }
});

test("refuse an infeasible page, changed source roles and reversed port order", () => {
  for (const overrides of [
    { availableWidth: 300 },
    { availableHeight: 400 },
    { availableWidth: Number.NaN },
    { availableHeight: Number.POSITIVE_INFINITY },
    { upper: 0 },
    { terminal: 1 },
    { lower: -1 },
    { upper: 1.5 },
    { tables: tables.slice(0, 3) },
    { tables: [...tables, tables[0]] },
    { edges: edges.slice(0, 2) },
    { edges: [edges[0], edges[1], { ...edges[2], from: 2 }] },
    { edges: [edges[0], edges[0], edges[2]] },
    { edges: [{ ...edges[0], startY: 0.2 }, edges[1], edges[2]] },
    { edges: [{ ...edges[0], endGap: -0.1 }, edges[1], edges[2]] },
    { edges: [{ ...edges[0], startY: 0.5 }, edges[1], edges[2]] },
    { edges: [{ ...edges[0], captionWidth: 0 }, edges[1], edges[2]] },
    { edges: [{ ...edges[0], backward: Number.NaN }, edges[1], edges[2]] },
    { tables: [tables[0], { ...tables[1], width: 800 }, tables[2], tables[3]] },
    { outer: 0 },
    { leg: -1 },
  ])
    expect(plan(overrides)).toBeUndefined();
});

test("planning and classification are deterministic and do not mutate inputs", () => {
  const before = JSON.stringify({ boxes, tables, ends, edges });
  expect(inspectErUpperContinuation(boxes, ends)).toEqual(
    inspectErUpperContinuation(boxes, ends),
  );
  expect(plan()).toEqual(plan());
  expect(JSON.stringify({ boxes, tables, ends, edges })).toBe(before);
});
