import { expect, test } from "bun:test";
import { erInnerTableSpace } from "../src/native-er-cell-space";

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
