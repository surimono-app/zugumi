import { expect, test } from "bun:test";
import {
  erSegmentHitsBox,
  planErStaggeredBranch,
} from "../src/native-er-staggered-branch";

const tables = [
  { width: 356.1904296875, height: 115 },
  { width: 160, height: 115 },
  { width: 160, height: 115 },
];
const edges = [
  {
    leaf: 1,
    startGap: 6.25,
    startY: -0.1355866,
    endGap: 6.25,
    endY: 0,
    forward: 17,
    backward: 36.5,
    captionWidth: 48,
    captionHeight: 22,
  },
  {
    leaf: 2,
    startGap: 6.25,
    startY: 0.1355866,
    endGap: 6.25,
    endY: 0,
    forward: 36.5,
    backward: 17,
    captionWidth: 40,
    captionHeight: 22,
  },
];
const plan = (options = {}) =>
  planErStaggeredBranch({
    tables,
    hub: 0,
    leaves: [1, 2],
    edges,
    availableWidth: 445.98425196850394,
    availableHeight: 680.3149606299213,
    outer: 10,
    leg: 8,
    ...options,
  });

test("a long three-table branch spends free height without splitting the identifier", () => {
  const result = plan();
  expect(result).toBeDefined();
  if (!result) return;
  expect(result.width).toBeLessThan(445.985);
  expect(result.height).toBeLessThan(680.315);
  const [hub, upper, lower] = result.boxes;
  expect(hub.left + hub.right).toBeLessThan(upper.left + upper.right);
  expect(hub.left + hub.right).toBeLessThan(lower.left + lower.right);
  expect(upper.bottom).toBeLessThan(hub.top);
  expect(hub.bottom).toBeLessThan(lower.top);
  expect(upper.left).toBeLessThan(hub.right);
  expect(hub.right - hub.left).toBeCloseTo(tables[0].width, 8);
  for (const route of result.routes) {
    expect(route.points).toHaveLength(6);
    expect(route.points[0].y).toBe(route.points[1].y);
    expect(route.points[0].x).toBeLessThan(route.points[1].x);
    expect(route.points[4].y).toBe(route.points[5].y);
    expect(route.points[4].x).toBeLessThan(route.points[5].x);
  }
});

test("a bounded outer margin can fit the larger body without changing cells or markers", () => {
  const bigger = [{ width: 394.75, height: 125 }, tables[1], tables[2]];
  const largerEdges = edges.map((edge) => ({
    ...edge,
    startGap: 0.625,
    endGap: 0.625,
  }));
  expect(plan({ tables: bigger, edges: largerEdges })).toBeUndefined();
  const result = plan({ tables: bigger, edges: largerEdges, outer: 4, leg: 6 });
  expect(result).toBeDefined();
  if (!result) return;
  expect(result.boxes[0].right - result.boxes[0].left).toBe(394.75);
  expect(result.routes[1].points[1].x - result.routes[1].points[0].x).toBe(
    42.5,
  );
});

test("the policy refuses insufficient height, width and reversed center ordering", () => {
  expect(plan({ availableHeight: 350 })).toBeUndefined();
  expect(plan({ availableWidth: 300 })).toBeUndefined();
  expect(
    plan({ tables: [tables[0], { width: 600, height: 115 }, tables[2]] }),
  ).toBeUndefined();
  expect(
    plan({
      edges: [
        { ...edges[0], startY: 0.2 },
        { ...edges[1], startY: -0.2 },
      ],
    }),
  ).toBeUndefined();
});

test("the pure planner refuses unsupported graph and unmeasured values", () => {
  for (const options of [
    { hub: 1 },
    { leaves: [1, 1] },
    { leaves: [2, 1] },
    { leaves: [0, 1] },
    { tables: tables.slice(0, 2) },
    { edges: edges.slice(0, 1) },
    { edges: [{ ...edges[0], leaf: 2 }, edges[1]] },
    { edges: [{ ...edges[0], startY: 0.5 }, edges[1]] },
    { edges: [{ ...edges[0], startGap: -1 }, edges[1]] },
    { availableWidth: NaN },
    { availableHeight: Infinity },
    { outer: 0 },
    { leg: 0 },
    { outer: Infinity },
  ])
    expect(plan(options)).toBeUndefined();
});

test("exact segment checks detect long crossings and keep a clear outside leg", () => {
  const box = { left: 10, top: 10, right: 30, bottom: 30 };
  expect(erSegmentHitsBox({ x: 0, y: 20 }, { x: 40, y: 20 }, box)).toBe(true);
  expect(erSegmentHitsBox({ x: 20, y: 0 }, { x: 20, y: 40 }, box)).toBe(true);
  expect(erSegmentHitsBox({ x: 0, y: 0 }, { x: 0, y: 40 }, box)).toBe(false);
  expect(erSegmentHitsBox({ x: 0, y: 9 }, { x: 40, y: 9 }, box, 2)).toBe(true);
  expect(erSegmentHitsBox({ x: 40, y: 40 }, { x: 40, y: 0 }, box)).toBe(false);
});

test("the pure planner leaves its inputs unchanged", () => {
  const before = JSON.stringify({ tables, edges });
  expect(plan()).toEqual(plan());
  expect(JSON.stringify({ tables, edges })).toBe(before);
});
