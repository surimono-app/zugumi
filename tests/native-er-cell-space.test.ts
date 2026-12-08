import { expect, test } from "bun:test";
import {
  erInnerTableSpace,
  erJointTableWidths,
} from "../src/native-er-cell-space";

const boxes = [
  { x: 64, y: 10, width: 336, height: 80 },
  { x: 8, y: 190, width: 216, height: 97 },
  { x: 260, y: 190, width: 179, height: 97 },
];

test("a lower ER table can borrow only its unused inner sibling gap", () => {
  expect(erInnerTableSpace(boxes, 1, 16)).toEqual({ side: 1, maximum: 20 });
  expect(erInnerTableSpace(boxes, 2, 16)).toEqual({ side: -1, maximum: 20 });
  expect(erInnerTableSpace(boxes, 0, 16)).toBeUndefined();
});

test("table expansion keeps the outer diagram envelope and existing reading order", () => {
  const room = erInnerTableSpace(boxes, 2, 16);
  expect(room).toBeDefined();
  const moved = { ...boxes[2], x: boxes[2].x - 12, width: boxes[2].width + 12 };
  expect(moved.x + moved.width).toBe(boxes[2].x + boxes[2].width);
  expect(moved.x - boxes[1].x - boxes[1].width).toBeGreaterThanOrEqual(16);
  expect(erInnerTableSpace([boxes[0], boxes[1], moved], 1, 16)?.maximum).toBe(
    8,
  );
});

test("unknown, overlapping, horizontal and crowded ER arrangements keep their widths", () => {
  for (const changed of [
    boxes.slice(1),
    [...boxes, { x: 500, y: 190, width: 100, height: 100 }],
    boxes.map((box, i) => (i === 2 ? { ...box, x: 230 } : box)),
    boxes.map((box, i) => (i === 0 ? { ...box, y: 180 } : box)),
    boxes.map((box) => ({
      x: box.y,
      y: box.x,
      width: box.height,
      height: box.width,
    })),
    boxes.map((box, i) => (i === 1 ? { ...box, width: NaN } : box)),
  ])
    expect(erInnerTableSpace(changed, 1, 16)).toBeUndefined();
  for (const index of [-1, 3, 0.5, NaN])
    expect(erInnerTableSpace(boxes, index, 16)).toBeUndefined();
  for (const gap of [0, -1, Infinity, NaN])
    expect(erInnerTableSpace(boxes, 1, gap)).toBeUndefined();
});

test("joint ER width allocation keeps outside edges and an explicit sibling gutter", () => {
  const plan = erJointTableWidths(boxes, 1, 16, 6);
  expect(plan).toEqual({
    receiver: { index: 1, x: 8, width: 242 },
    donor: { index: 2, x: 266, width: 173 },
  });
  expect(plan?.receiver.x).toBe(boxes[1].x);
  expect((plan?.donor.x ?? 0) + (plan?.donor.width ?? 0)).toBe(
    boxes[2].x + boxes[2].width,
  );
  const mirrored = erJointTableWidths(boxes, 2, 16, 6);
  expect(mirrored).toEqual({
    receiver: { index: 2, x: 234, width: 205 },
    donor: { index: 1, x: 8, width: 210 },
  });
  expect(boxes[1].width).toBe(216);
});

test("joint ER allocation refuses unknown ranks, lost donor widths and occupied gaps", () => {
  for (const donation of [-1, NaN, Infinity, 216])
    expect(erJointTableWidths(boxes, 2, 16, donation)).toBeUndefined();
  for (const changed of [
    boxes.slice(1),
    boxes.map((box, i) => (i === 2 ? { ...box, x: 230 } : box)),
    boxes.map((box, i) => (i === 2 ? { ...box, height: 108 } : box)),
    boxes.map((box, i) => (i === 0 ? { ...box, y: 180 } : box)),
    boxes.map((box, i) => (i === 1 ? { ...box, x: NaN } : box)),
  ])
    expect(erJointTableWidths(changed, 1, 16, 6)).toBeUndefined();
  expect(erJointTableWidths(boxes, 0, 16, 6)).toBeUndefined();
  expect(erJointTableWidths(boxes, 1, 0, 6)).toBeUndefined();
  expect(erJointTableWidths(boxes, 1.5, 16, 6)).toBeUndefined();
});
