import { expect, test } from "bun:test";
import { erBranchHub } from "../src/native-er-branch";

const boxes = [
  { x: 0, y: 100, width: 100, height: 160 },
  { x: 200, y: 0, width: 100, height: 80 },
  { x: 220, y: 150, width: 80, height: 80 },
  { x: 210, y: 300, width: 90, height: 120 },
];
const edges: Array<[number, number]> = [
  [0, 1],
  [2, 0],
  [0, 3],
];

test("three-leaf comment branches require explicit bounded admission", () => {
  expect(erBranchHub(boxes, edges)).toBeUndefined();
  expect(erBranchHub(boxes, edges, 3)).toEqual({
    hub: 0,
    leaves: [1, 2, 3],
    side: 1,
  });
  const mirrored = boxes.map((box) => ({ ...box, x: -box.x - box.width }));
  expect(erBranchHub(mirrored, edges, 3)).toEqual({
    hub: 0,
    leaves: [1, 2, 3],
    side: -1,
  });
  expect(
    erBranchHub(
      [boxes[3], boxes[0], boxes[2], boxes[1]],
      [
        [1, 3],
        [2, 1],
        [1, 0],
      ],
      3,
    ),
  ).toEqual({ hub: 1, leaves: [3, 2, 0], side: 1 });
});

test("three-leaf admission rejects every overlapping adjacent leaf pair", () => {
  for (const [index, y] of [
    [2, 60],
    [3, 200],
  ]) {
    const changed = boxes.map((box, at) =>
      at === index ? { ...box, y } : box,
    );
    expect(erBranchHub(changed, edges, 3)).toBeUndefined();
  }
});

test("three-leaf admission rejects hidden ranks and ambiguous relations", () => {
  for (const changed of [
    [
      [0, 1],
      [1, 2],
      [2, 3],
    ],
    [
      [0, 1],
      [0, 2],
      [1, 2],
    ],
    [
      [0, 1],
      [0, 1],
      [0, 3],
    ],
    [
      [0, 1],
      [0, 2],
      [0, 4],
    ],
    [
      [0, 1],
      [0, 2],
      [0, 0],
    ],
    [
      [0, 1],
      [0, 2],
    ],
  ] as Array<Array<[number, number]>>)
    expect(erBranchHub(boxes, changed, 3)).toBeUndefined();
  expect(
    erBranchHub(
      boxes.map((box, index) => (index === 2 ? { ...box, x: -100 } : box)),
      edges,
      3,
    ),
  ).toBeUndefined();
  expect(
    erBranchHub(
      boxes.map((box, index) =>
        index === 2 ? { ...box, height: Number.NaN } : box,
      ),
      edges,
      3,
    ),
  ).toBeUndefined();
});
