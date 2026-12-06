import { expect, test } from "bun:test";
import {
  erCycleReturnRoute,
  erCycleRouteEnds,
  erThreeTableCycle,
} from "../src/native-er-cycle";
import { erClassicRecordShape } from "../src/native-er-record-graph";

test("a lower return has monotone x, one excursion and unchanged horizontal ports", () => {
  const path = erCycleReturnRoute(
    { x: 350, y: 60 },
    { x: 100, y: 70 },
    310,
    140,
    160,
  );
  expect(path).toBeDefined();
  expect(erCycleRouteEnds(path ?? "")).toEqual({
    start: { x: 350, y: 60 },
    end: { x: 100, y: 70 },
    detour: { side: 1, level: 160 },
  });
  const mirrored = erCycleReturnRoute(
    { x: -350, y: 60 },
    { x: -100, y: 70 },
    -310,
    -140,
    160,
  );
  expect(erCycleRouteEnds(mirrored ?? "")?.detour).toEqual({
    side: 1,
    level: 160,
  });
  for (const bad of [
    "m350,60 L300,60 L300,160 L140,160 L140,70 L100,70",
    "M350,60 L300,60 L300,160 L320,160 L140,160 L140,70 L100,70",
    "M350,60 L300,60 L300,30 L200,30 L200,160 L140,160 L140,70 L100,70",
    "M350,60 L300,60 L300,160 L200,140 L180,160 L140,160 L140,70 L100,70",
    "M350,60 L350,160 L140,160 L140,70 L100,70",
  ])
    expect(erCycleRouteEnds(bad)).toBeUndefined();
  for (const turns of [
    [340, 140, 160],
    [310, 300, 160],
    [310, 110, 160],
    [310, 140, 75],
    [310, 140, NaN],
  ])
    expect(
      erCycleReturnRoute(
        { x: 350, y: 60 },
        { x: 100, y: 70 },
        turns[0],
        turns[1],
        turns[2],
      ),
    ).toBeUndefined();
});

test("only one directed three-table cycle retains its original horizontal ranks", () => {
  const boxes = [
    { x: 0, y: 40, width: 80, height: 80 },
    { x: 160, y: 0, width: 80, height: 80 },
    { x: 320, y: 40, width: 80, height: 80 },
  ];
  const edges: Array<[number, number]> = [
    [0, 1],
    [1, 2],
    [2, 0],
  ];
  expect(erThreeTableCycle(boxes, edges, [false, false, true], 1)).toEqual({
    ranks: [0, 1, 2],
    routeIndexes: [0, 1, 2],
    side: 1,
  });
  expect(
    erThreeTableCycle(
      boxes.map((box) => ({ ...box, x: -box.x - box.width })),
      edges,
      [false, false, true],
      -1,
    )?.ranks,
  ).toEqual([0, 1, 2]);
  for (const changed of [
    [
      [0, 1],
      [1, 2],
      [0, 2],
    ],
    [
      [0, 1],
      [0, 1],
      [2, 0],
    ],
    [
      [0, 1],
      [1, 2],
      [2, 3],
    ],
  ] as Array<Array<[number, number]>>)
    expect(
      erThreeTableCycle(boxes, changed, [false, false, true], 1),
    ).toBeUndefined();
  expect(
    erThreeTableCycle(boxes, edges, [true, false, true], 1),
  ).toBeUndefined();
  expect(
    erThreeTableCycle(boxes, edges, [false, true, false], 1),
  ).toBeUndefined();
  expect(
    erThreeTableCycle(
      boxes.map((b, i) => (i === 1 ? { ...b, x: 40 } : b)),
      edges,
      [false, false, true],
      1,
    ),
  ).toBeUndefined();
  expect(
    erThreeTableCycle(
      boxes.map((b) => ({ ...b, y: 0 })),
      edges,
      [false, false, true],
      1,
    ),
  ).toBeUndefined();
});

test("classic record paint is exactly a filled rectangle plus its boundary passes", () => {
  const corners = [
    [-40, -20],
    [40, -20],
    [40, 20],
    [-40, 20],
  ];
  const fill = corners
    .map(([x, y], i) => `${i ? "L" : "M"}${x} ${y}`)
    .join(" ");
  const outline = corners
    .flatMap(([x, y], i) =>
      Array.from({ length: 2 }, () => {
        const [ex, ey] = corners[(i + 1) % 4];
        return `M${x} ${y} C${(x + ex) / 2} ${(y + ey) / 2} ${ex} ${ey} ${ex} ${ey}`;
      }),
    )
    .join(" ");
  expect(erClassicRecordShape(fill, outline)).toBe(true);
  for (const [a, b] of [
    [`${fill} L0 0`, outline],
    [fill, `${outline} M0 0 C1 1 2 2 3 3`],
    [fill, outline.replace("C0 -20", "C0 -15")],
    ["M0 0 L5 5", outline],
  ])
    expect(erClassicRecordShape(a, b)).toBe(false);
});
