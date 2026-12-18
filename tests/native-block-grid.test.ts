import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import {
  type BlockBox,
  parseBlockGrid,
  planBlockGrid,
  sameBlockTextSize,
} from "../src/native-block-grid";

const paper = { width: 446, height: 680 };
const queue = readFileSync(
  new URL("../fixtures/development-formats/queue-blocks.mmd", import.meta.url),
  "utf8",
);
const fan = readFileSync(
  new URL("../fixtures/quality-cases/block-batch-fanout.mmd", import.meta.url),
  "utf8",
);

function rect(
  id: string,
  cx: number,
  cy: number,
  width = 40,
  height = 24,
): BlockBox {
  return { id, cx, cy, width, height, kind: "rect" };
}
function cylinder(
  id: string,
  cx: number,
  cy: number,
  width: number,
  height: number,
  ry: number,
): BlockBox {
  return { ...rect(id, cx, cy, width, height), kind: "cylinder", ry };
}
function plan(source: string, boxes: BlockBox[], limits = paper) {
  const grid = parseBlockGrid(source);
  if (!grid) throw Error("Expected grid");
  return planBlockGrid(grid, boxes, limits);
}
function candidate(source: string, boxes: BlockBox[], limits = paper) {
  const result = plan(source, boxes, limits);
  if (result.status !== "candidate") throw Error(JSON.stringify(result));
  return result;
}
// Measurements from the archived Chromium and WebKit SVGs (both A4 and A5).
for (const [engine, unit, rectHeight, qHeight, qRy, fHeight, fRy] of [
  [
    "Chromium",
    0.015625,
    44.53175735473633,
    54.27177806569621,
    9.75725935523207,
    65.15274712510163,
    13.384249041700546,
  ],
  [
    "WebKit",
    0.03125,
    44.55250930786133,
    54.29088791723822,
    9.758420972412742,
    65.17241942508711,
    13.385598141695704,
  ],
] as const) {
  test(`${engine} measured queue connects every authored pair`, () => {
    const w = 80 + unit,
      y = (rectHeight + 8) / 2,
      x = w / 2,
      step = w + 8;
    const boxes = [
      rect("api", x, -y, w, rectHeight),
      rect("q", x + step, -y, w, rectHeight),
      rect("run", x + 2 * step, -y, w, rectHeight),
      rect("batch", x, y, w, rectHeight),
      cylinder("store", x + 2 * step, y, w, qHeight, qRy),
    ];
    const result = candidate(queue, boxes);
    expect(result.edges.map((e) => [e.source, e.target])).toEqual([
      ["api", "q"],
      ["batch", "q"],
      ["q", "run"],
      ["run", "store"],
    ]);
    for (const e of result.edges) {
      expect(Math.hypot(e.end.x - e.tip.x, e.end.y - e.tip.y)).toBeCloseTo(
        0.25,
        8,
      );
      expect(
        Math.hypot(e.tip.x - e.shaftEnd.x, e.tip.y - e.shaftEnd.y),
      ).toBeCloseTo(4, 8);
      expect(e.mid).toEqual({
        x: (e.start.x + e.end.x) / 2,
        y: (e.start.y + e.end.y) / 2,
      });
    }
    const { width, height } = result.viewBox;
    expect(plan(queue, boxes, { width, height }).status).toBe("candidate");
    expect(plan(queue, boxes, { width: width - 0.01, height }).status).toBe(
      "unsupported",
    );
  });
  test(`${engine} measured fan-out clears the cylinder's real top`, () => {
    const w = 68 + unit,
      x = w / 2,
      dx = w + 8,
      dy = rectHeight + 8;
    const boxes = [
      rect("intake", x, -dy, w, rectHeight),
      rect("queue", x + dx, -dy, w, rectHeight),
      rect("workerA", x + dx, 0, w, rectHeight),
      rect("workerB", x + 2 * dx, 0, w, rectHeight),
      cylinder("store", x + 1.5 * dx, dy, 2 * w + 8, fHeight, fRy),
    ];
    const result = candidate(fan, boxes);
    expect(result.edges).toHaveLength(5);
    const [, , left, right, store] = result.boxes;
    expect(store.width).toBe(2 * w + 8);
    expect(store.cx).toBeCloseTo((left.cx + right.cx) / 2, 8);
    expect(
      store.cy - left.cy - (store.height + left.height) / 2,
    ).toBeGreaterThanOrEqual(21.999999);
    for (const e of result.edges.slice(3)) {
      expect(e.tip.y).toBeGreaterThan(e.start.y);
      expect(e.end.y).toBeLessThan(store.cy);
      const nx = (e.end.x - store.cx) / (store.width / 2);
      const ny = (e.end.y - store.cy + store.height / 2 - fRy) / fRy;
      expect(nx * nx + ny * ny).toBeCloseTo(1, 8);
    }
  });
}

const single = 'block-beta\ncolumns 2\na["A"] b["B"]\na --> b';
test("refuses unknown or ambiguous syntax", () => {
  for (const source of [
    `${single};`,
    `${single}\nb --> a`,
    `${single}\na --> b`,
    single.replace("a --> b", "a --> a"),
    single.replace("a --> b", "a --> c"),
    single.replace('a["A"]', 'x-y["A"]'),
    single.replace('a["A"]', 'style["A"]'),
    single.replace('a["A"]', 'space["A"]'),
    single.replace('a["A"]', 'a["<br>"]'),
    single.replace('b["B"]', 'a["B"]'),
    single.replace("2", "3"),
    single.replace("2", "1"),
    single.replace("a --> b", "a -- text --> b"),
    `${single}\nclass a red`,
  ])
    expect(parseBlockGrid(source)).toBeNull();
});
test("existing generous straight line with a space stays unchanged", () => {
  expect(
    plan(
      single
        .replace("columns 2", "columns 3")
        .replace(' b["B"]', ' space b["B"]'),
      [rect("a", 0, 0), rect("b", 96, 0)],
    ).status,
  ).toBe("unchanged");
});
test("rejects incomplete, swapped, degenerate or duplicate measurements", () => {
  const a = rect("a", 0, 0),
    b = rect("b", 48, 0);
  for (const boxes of [
    [a],
    [a, a],
    [a, { ...b, cx: -48 }],
    [a, { ...b, cy: 3 }],
    [a, { ...b, width: NaN }],
    [a, { ...b, kind: "cylinder" as const, ry: 3 }],
  ])
    expect(plan(single, boxes).status).toBe("unsupported");
});
test("reverse arrow leaves a cylinder at its left wall", () => {
  const r = candidate(
    single.replace('b["B"]', 'b[("B")]').replace("a --> b", "b --> a"),
    [rect("a", 0, 0), cylinder("b", 48, 0, 40, 32, 5)],
  );
  const e = r.edges[0];
  expect(e.start.x).toBeCloseTo(r.boxes[1].cx - 20);
  expect(e.end.x).toBeCloseTo(r.boxes[0].cx + 20);
  expect(e.tip.x).toBeLessThan(e.shaftEnd.x);
});
test("rejects a third block in the line of travel", () => {
  expect(
    plan('block-beta\ncolumns 3\na["A"] c["C"] b["B"]\na --> b', [
      rect("a", 0, 0),
      rect("c", 48, 0),
      rect("b", 96, 0),
    ]).status,
  ).toBe("unsupported");
});
test("rejects crossing diagonals", () => {
  expect(
    plan(
      'block-beta\ncolumns 2\na["A"] b["B"]\nc["C"] d["D"]\na --> d\nb --> c',
      [rect("a", 0, 0), rect("b", 48, 0), rect("c", 0, 32), rect("d", 48, 32)],
    ).status,
  ).toBe("unsupported");
});
test("rejects shallow entry into a wide rectangle's top side", () => {
  const s =
    'block-beta\ncolumns 2\na["A"] c["C"]\nspace b["B"]\na --> b\na --> c';
  expect(
    plan(
      s,
      [
        rect("a", 0, 0, 400, 22),
        rect("c", 408, 0, 400, 22),
        rect("b", 408, 30, 400, 22),
      ],
      { width: 1200, height: 400 },
    ).status,
  ).toBe("unsupported");
});

test("upward route leaves the top of a cylinder on a single-column grid", () => {
  const grid = 'block-beta\ncolumns 1\na["Upper"]\nb[("Lower")]\nb --> a';
  const result = candidate(grid, [
    cylinder("b", 10, 34, 40, 42, 6),
    rect("a", 10, 0),
  ]);
  const edge = result.edges[0];
  expect(edge.start.y).toBeCloseTo(result.boxes[1].cy - 21);
  expect(edge.end.y).toBeCloseTo(result.boxes[0].cy + 12);
  expect(edge.shaftEnd.y - edge.tip.y).toBeCloseTo(4);
});
test("four-column row preserves a two-cell space", () => {
  const grid = 'block-beta\ncolumns 4\na["Left"] space:2 b["Right"]\na --> b';
  expect(plan(grid, [rect("a", 0, 0), rect("b", 144, 0)]).status).toBe(
    "unchanged",
  );
});
test("shallow entry is rejected even without other ink near the edge", () => {
  const grid = 'block-beta\ncolumns 2\na["A"] space\nspace b["B"]\na --> b';
  expect(
    plan(grid, [rect("a", 0, 0, 400, 22), rect("b", 408, 30, 400, 22)], {
      width: 1200,
      height: 400,
    }).status,
  ).toBe("unsupported");
});
test("near-parallel routes may not share the narrow output port", () => {
  const grid =
    'block-beta\ncolumns 2\nspace b["B"]\na["A"] space\nspace c["C"]\na --> b\na --> c';
  expect(
    plan(
      grid,
      [rect("a", 0, 1, 2, 2), rect("b", 800, 0, 2, 2), rect("c", 800, 2, 2, 2)],
      { width: 1200, height: 400 },
    ).status,
  ).toBe("unsupported");
});

test("rejects reserved identifiers, collapsed labels, and all-space rows", () => {
  for (const id of [
    "interpolate",
    "accTitle",
    "accDescr",
    "auto",
    "space",
    "columns",
    "block",
    "end",
    "class",
    "style",
    "classDef",
    "linkStyle",
    "click",
    "default",
    "direction",
    "subgraph",
  ]) {
    expect(
      parseBlockGrid(
        single.replace('a["A"]', `${id}["A"]`).replace("a -->", `${id} -->`),
      ),
    ).toBeNull();
  }
  for (const source of [
    single.replace('b["B"]', 'b["A"]'),
    single.replace('"A"', '"two  words"'),
    single.replace("a --> b", "space:2\na --> b"),
  ])
    expect(parseBlockGrid(source)).toBeNull();
});
test("two-column rectangle keeps both its measured width and its grid center", () => {
  const grid = 'block-beta\ncolumns 2\na["A"] b["B"]\nc["Wide"]:2\na --> b';
  const r = candidate(grid, [
    rect("a", 0, 0),
    rect("b", 48, 0),
    rect("c", 24, 32, 88),
  ]);
  expect(r.boxes[2].width).toBe(88);
  expect(r.boxes[2].cx).toBe((r.boxes[0].cx + r.boxes[1].cx) / 2);
});
test("seven visible shaft pixels are required after the source stroke and marker", () => {
  const status = (gap: number) =>
    plan(single, [rect("a", 0, 0), rect("b", 40 + gap, 0)]).status;
  expect(status(15.749)).toBe("candidate");
  expect(status(15.75)).toBe("unchanged");
  expect(status(15.751)).toBe("unchanged");
});
test("clipped rear marker corner must clear the target's half-pixel stroke", () => {
  const grid = 'block-beta\ncolumns 2\na["A"] space\nspace b["B"]\na --> b';
  const distance = Math.hypot(7.1055 + 0.25, 4);
  const angle = Math.atan2(4, 7.1055 + 0.25) + Math.asin(0.5 / distance);
  const withOffset = (delta: number) =>
    plan(grid, [
      rect("a", 0, 0, 100, 40),
      rect("b", 200, 200 * Math.tan(angle + delta), 100, 40),
    ]);
  expect(withOffset(-0.0001)).toEqual({
    status: "unsupported",
    reason: "Arrowhead contacts its target outline",
  });
  expect(withOffset(0.0001).status).toBe("unchanged");
});
test("distinguishes third-node intersections from route crossings", () => {
  const three = 'block-beta\ncolumns 3\na["A"] c["C"] b["B"]\na --> b';
  expect(
    plan(three, [rect("a", 0, 0), rect("c", 48, 0), rect("b", 96, 0)]),
  ).toEqual({
    status: "unsupported",
    reason: "Connector contacts a third block",
  });
  const cross =
    'block-beta\ncolumns 2\na["A"] b["B"]\nc["C"] d["D"]\na --> d\nb --> c';
  expect(
    plan(cross, [
      rect("a", 0, 0),
      rect("b", 48, 0),
      rect("c", 0, 32),
      rect("d", 48, 32),
    ]),
  ).toEqual({
    status: "unsupported",
    reason: "Connectors intersect or lack clearance",
  });
});

// At DPR 1, WebKit gives the A5 batch fanout two adjacent representations
// of nine points when the viewBox grows to make room for the arrow shafts.
test("the WebKit block trial keeps a measured nine-point label", () => {
  expect(sameBlockTextSize(9, 9.000000000000002)).toBe(true);
  expect(sameBlockTextSize(9, 8.999999999999998)).toBe(true);
  expect(sameBlockTextSize(9, 9)).toBe(true);
});

test("the block trial rejects a different or unmeasured type size", () => {
  for (const trial of [
    9.000000000000004,
    8.999999999999996,
    8.999,
    10,
    0,
    -9,
    Number.NaN,
    Infinity,
    undefined,
  ])
    expect(sameBlockTextSize(9, trial)).toBe(false);
  expect(sameBlockTextSize(Infinity, Infinity)).toBe(false);
  expect(sameBlockTextSize(0, 0)).toBe(false);
});
