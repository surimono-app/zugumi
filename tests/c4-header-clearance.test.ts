import { expect, test } from "bun:test";
import {
  type C4HeaderInput,
  canClearC4Header,
  planC4HeaderPocket,
} from "../src/c4-header-clearance";
import { paperPreset } from "../src/paper";

const input: C4HeaderInput = {
  start: { x: 116, y: 427.8280029296875 },
  end: { x: 116, y: 282.8280029296875 },
  leader: { x: 116, y: 355.3280029296875 },
  frame: { left: 36, top: 373.8269, right: 196, bottom: 724.2187 },
  headings: [
    { left: 78, top: 372.5709, right: 154, bottom: 386.8 },
    { left: 74, top: 400.7, right: 157.573, bottom: 415.2 },
  ],
  obstacles: [
    { left: -16, top: 327, right: 58, bottom: 364 },
    { left: 47, top: 427.828, right: 185, bottom: 521 },
    { left: 186.9, top: 294.8, right: 189.1, bottom: 560.65 },
  ],
  strokeWidth: 1,
};

test("both headings get a bounded pocket without moving ports, tangents or leader", () => {
  const points = planC4HeaderPocket(input);
  expect(points?.length).toBe(6);
  if (!points) throw Error("Missing the monitoring header pocket");
  expect(points[0]).toBe(input.start);
  expect(points[5]).toBe(input.end);
  expect(points[0].x).toBe(points[1].x);
  expect(points[4].x).toBe(points[5].x);
  expect(points[1].y).toBeLessThan(input.start.y);
  expect(points[4].y).toBeGreaterThan(input.leader.y + 3);
  expect(points[2].x).toBeGreaterThan(157.573);
  expect(points[2].x).toBeLessThan(186.9);
  expect(points[2].x).toBe(points[3].x);
});

test("no path is guessed with an off-axis association, no clear return or a flat line", () => {
  for (const patch of [
    { leader: { ...input.leader, x: 115 } },
    { leader: { ...input.leader, y: 371 } },
    { end: { x: 134, y: input.start.y } },
  ])
    expect(planC4HeaderPocket({ ...input, ...patch })).toBeUndefined();
});

test("a second shaft, caption or marker in both pockets blocks replacement", () => {
  expect(
    planC4HeaderPocket({
      ...input,
      obstacles: [
        ...input.obstacles,
        { left: 151, right: 194, top: 380, bottom: 415 },
        { left: 39, right: 79, top: 380, bottom: 415 },
      ],
    }),
  ).toBeUndefined();
});

test("does not move an already clear original or touch only one heading", () => {
  expect(
    planC4HeaderPocket({
      ...input,
      headings: [{ ...input.headings[0], left: 125 }, input.headings[1]],
    }),
  ).toBeUndefined();
});

test("does not consume the marker approach or the space for an unchanged leader", () => {
  expect(planC4HeaderPocket({ ...input, strokeWidth: 8 })).toBeUndefined();
  expect(
    planC4HeaderPocket({ ...input, end: { ...input.end, y: 355 } }),
  ).toBeUndefined();
  expect(
    planC4HeaderPocket({ ...input, leader: { x: 116, y: 371.2 } }),
  ).toBeUndefined();
});

test("scope is measured small portrait paper and no author layout or paint", () => {
  const stock = 'C4Container\nContainer(a,"UpdateRelStyle(x,y)")';
  const paper = paperPreset("A5");
  expect(canClearC4Header(stock, paper)).toBe(true);
  expect(canClearC4Header(stock, paperPreset("A4"))).toBe(false);
  expect(
    canClearC4Header(stock, { ...paper, widthPt: 357, heightPt: 340 }),
  ).toBe(false);
  for (const suffix of [
    '\nUpdateRelStyle(a,b,$offsetY="-24")',
    '\nUpdateLayoutConfig($c4ShapeInRow="1")',
    '\nAddElementTag("a",$bgColor="#44f")',
    '\n%%{init: {"theme":"default"}}%%',
  ]) {
    expect(canClearC4Header(stock + suffix, paper)).toBe(false);
  }
  expect(canClearC4Header(`---\ntitle: author\n---\n${stock}`, paper)).toBe(
    false,
  );
});
