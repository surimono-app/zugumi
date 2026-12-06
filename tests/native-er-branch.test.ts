import { expect, test } from "bun:test";
import { erBranchHub, erBranchRoute } from "../src/native-er-branch";
import { erMonotoneHorizontalEnds } from "../src/native-er-clearance";

const boxes = [
  { x: 0, y: 50, width: 100, height: 100 },
  { x: 200, y: 0, width: 100, height: 80 },
  { x: 210, y: 140, width: 80, height: 120 },
];

test("a two-leaf ER branch preserves its hub and vertical leaf order", () => {
  expect(
    erBranchHub(boxes, [
      [0, 1],
      [2, 0],
    ]),
  ).toEqual({
    hub: 0,
    leaves: [1, 2],
    side: 1,
  });
  const mirrored = boxes.map((b) => ({ ...b, x: -b.x - b.width }));
  expect(
    erBranchHub(mirrored, [
      [1, 0],
      [0, 2],
    ]),
  ).toEqual({
    hub: 0,
    leaves: [1, 2],
    side: -1,
  });
  expect(
    erBranchHub(
      [boxes[2], boxes[0], boxes[1]],
      [
        [1, 0],
        [2, 1],
      ],
    ),
  ).toEqual({ hub: 1, leaves: [2, 0], side: 1 });
});

test("cycles, chains, repeated edges and unknown boxes stay native", () => {
  for (const edges of [
    [
      [0, 1],
      [1, 2],
    ],
    [
      [0, 1],
      [0, 1],
    ],
    [
      [0, 1],
      [0, 0],
    ],
    [
      [0, 1],
      [0, 3],
    ],
    [
      [0, 1],
      [0, -1],
    ],
    [
      [0, 1],
      [0, 1.5],
    ],
    [[0, 1]],
    [
      [0, 1],
      [0, 2],
      [1, 2],
    ],
  ] as Array<Array<[number, number]>>)
    expect(erBranchHub(boxes, edges)).toBeUndefined();
  for (const changed of [
    boxes.slice(0, 2),
    [...boxes, boxes[0]],
    boxes.map((b, i) => (i === 2 ? { ...b, x: -200 } : b)),
    boxes.map((b, i) => (i === 2 ? { ...b, y: 70 } : b)),
    boxes.map((b, i) => (i === 0 ? { ...b, width: 0 } : b)),
    boxes.map((b, i) => (i === 0 ? { ...b, x: Number.NaN } : b)),
  ])
    expect(
      erBranchHub(changed, [
        [0, 1],
        [0, 2],
      ]),
    ).toBeUndefined();
});

test("branch routes retain cardinality tangents in either direction and level", () => {
  for (const end of [
    { x: 180, y: 30 },
    { x: 180, y: 100 },
    { x: 180, y: 170 },
    { x: -80, y: 30 },
    { x: -80, y: 100 },
    { x: -80, y: 170 },
    { x: 180, y: 100.02 },
    { x: 180, y: 100.005 },
    { x: -80, y: 99.995 },
  ]) {
    const start = { x: 50, y: 100 };
    const route = erBranchRoute(start, end);
    expect(route).toBeDefined();
    expect(erMonotoneHorizontalEnds(route ?? "")).toEqual({ start, end });
  }
  expect(erBranchRoute({ x: 0, y: 0 }, { x: 20, y: 20 })).toBeUndefined();
  expect(
    erBranchRoute({ x: 0, y: 0 }, { x: Number.NaN, y: 20 }),
  ).toBeUndefined();
});
