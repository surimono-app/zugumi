import { expect, test } from "bun:test";
import { renderDiagram, renderStandardDiagram } from "../src/index";
import {
  erLowerRescueEligible,
  inspectErContinuation,
  inspectErUpperContinuation,
  planErStaggeredContinuation,
} from "../src/native-er-staggered-continuation";

const policy = "staggered-lower-continuation";
const source = await Bun.file(
  new URL(
    "../fixtures/rc41-er-cases/lower-continuation-control.mmd",
    import.meta.url,
  ),
).text();
const boxes = [
  { x: 2, y: 88, width: 338, height: 126 },
  { x: 500, y: 5, width: 151, height: 77 },
  { x: 500, y: 226, width: 160, height: 126 },
  { x: 800, y: 215, width: 163, height: 78 },
];
const ends: Array<[number, number]> = [
  [0, 1],
  [0, 2],
  [2, 3],
];
const edges = ends.map(([from, to], i) => ({
  from,
  to,
  startGap: 0.625,
  endGap: 0.625,
  startY: [-0.15, 0.14, -0.08][i],
  endY: [0.12, -0.04, 0.068][i],
  forward: i === 2 ? 36.5 : 17,
  backward: i === 2 ? 17 : 36.5,
  captionWidth: 55 + i * 5,
  captionHeight: 21 + i,
}));
const request = {
  tables: boxes.map(({ width, height }) => ({ width, height })),
  hub: 0,
  upper: 1,
  lower: 2,
  terminal: 3,
  edges,
  availableWidth: 334.48818897637796 / 0.75,
  availableHeight: 510.23622047244095 / 0.75,
  outer: 10,
  leg: 8,
};
const plan = (override = {}) =>
  planErStaggeredContinuation({
    ...request,
    continuation: "lower",
    ...override,
  });

test("lower continuation requires a separate opt-in and the original directed lower branch", () => {
  expect(inspectErUpperContinuation(boxes, ends)).toBeUndefined();
  expect(planErStaggeredContinuation(request)).toBeUndefined();
  expect(inspectErContinuation(boxes, ends, "lower")).toMatchObject({
    hub: 0,
    branches: [1, 2],
    through: 2,
    end: 3,
    side: 1,
  });
  expect(
    inspectErContinuation(boxes, [...ends].reverse(), "lower"),
  ).toBeDefined();
  for (const edge of [
    [1, 3],
    [3, 2],
    [0, 1],
    [3, 3],
  ] as Array<[number, number]>)
    expect(
      inspectErContinuation(boxes, [ends[0], ends[1], edge], "lower"),
    ).toBeUndefined();
  for (const y of [5, 57, Number.NaN, Number.POSITIVE_INFINITY])
    expect(
      inspectErContinuation(
        boxes.map((box, i) => (i === 2 ? { ...box, y } : box)),
        ends,
        "lower",
      ),
    ).toBeUndefined();
});

test("preserve the lower child, LR ranks and each source-relative port without swapping edges", () => {
  const input = JSON.stringify(request);
  const result = plan();
  expect(result).toBeDefined();
  if (!result) return;
  expect(result.order).toEqual([1, 0, 2, 3]);
  for (const id of [1, 2]) {
    expect(result.positions[0].x).toBeLessThan(result.positions[id].x);
    expect(result.positions[id].x).toBeLessThan(result.positions[3].x);
  }
  for (const [i, id] of result.order.entries()) {
    const box = result.boxes[id];
    expect(box.right - box.left).toBe(boxes[id].width);
    expect(box.bottom - box.top).toBe(boxes[id].height);
    if (i)
      expect(result.boxes[result.order[i - 1]].bottom).toBeLessThan(box.top);
  }
  for (const [i, route] of result.routes.entries()) {
    const edge = edges[i];
    const [a, b, c, d, e, f] = route.points;
    const from = result.boxes[edge.from],
      to = result.boxes[edge.to];
    expect([route.from, route.to]).toEqual(ends[i]);
    expect(a.x - from.right).toBeCloseTo(edge.startGap, 9);
    expect(to.left - f.x).toBeCloseTo(edge.endGap, 9);
    expect(a.y).toBeCloseTo(
      result.positions[edge.from].y + edge.startY * boxes[edge.from].height,
      9,
    );
    expect(f.y).toBeCloseTo(
      result.positions[edge.to].y + edge.endY * boxes[edge.to].height,
      9,
    );
    expect([a.y, b.x, c.y, d.x, e.y]).toEqual([b.y, c.x, d.y, e.x, f.y]);
    expect(a.x).toBeLessThan(b.x);
    expect(e.x).toBeLessThan(f.x);
    if (i === 0) {
      expect(route.captionBox.top).toBeGreaterThan(to.bottom);
      expect(route.captionBox.bottom).toBeLessThan(c.y);
    } else {
      expect(route.captionBox.top).toBeGreaterThan(c.y);
      expect(route.captionBox.bottom).toBeLessThan(to.top);
    }
  }
  expect(plan()).toEqual(result);
  expect(JSON.stringify(request)).toBe(input);
});

test("reflect only the abstract bands: asymmetric heights and ports agree with the upper oracle", () => {
  for (const scale of [0.91, 1, 1.025]) {
    const tables = request.tables.map(({ width, height }) => ({
      width,
      height: height * scale,
    }));
    const lower = plan({ tables });
    const upper = planErStaggeredContinuation({
      ...request,
      tables,
      upper: 2,
      lower: 1,
      edges: edges.map((edge) => ({
        ...edge,
        startY: -edge.startY,
        endY: -edge.endY,
      })),
    });
    expect(lower).toBeDefined();
    expect(upper).toBeDefined();
    if (!lower || !upper) return;
    expect(lower.width).toBeCloseTo(upper.width, 9);
    expect(lower.height).toBeCloseTo(upper.height, 9);
    const axis = upper.top + lower.top + upper.height;
    for (const [i, route] of lower.routes.entries()) {
      const other = upper.routes[i];
      for (const [k, p] of [...route.points, route.caption].entries()) {
        const q = [...other.points, other.caption][k];
        expect(p.x).toBeCloseTo(q.x, 9);
        expect(p.y + q.y).toBeCloseTo(axis, 9);
      }
    }
  }
});

test("retain on short paper, reversed ports, wrong direction, bad metadata or an upper continuation", () => {
  for (const override of [
    { availableWidth: 300 },
    { availableHeight: 400 },
    { availableWidth: Number.NaN },
    { continuation: "unexpected" },
    { continuation: null },
    { upper: 2 },
    { edges: [{ ...edges[0], startY: edges[1].startY }, edges[1], edges[2]] },
    { edges: [{ ...edges[0], startY: 0.18 }, edges[1], edges[2]] },
    { edges: [edges[0], edges[1], { ...edges[2], from: 1 }] },
    { edges: [edges[0], edges[1], { ...edges[2], from: 3, to: 2 }] },
    { edges: [edges[0], edges[1], { ...edges[2], endY: 0.49 }] },
  ])
    expect(plan(override)).toBeUndefined();
});

test("lower policy retains print, ER, and authored-direction request boundaries", async () => {
  for (const extra of [
    { source: "flowchart LR\nA-->B" },
    { source, engine: "mermaid" as const },
    { source, engine: "beautiful" as const },
  ])
    expect(
      await renderDiagram({ ...extra, erRankPolicy: policy }),
    ).toMatchObject({
      ok: false,
      diagnostics: [
        { code: "er-rank-policy-unsupported", path: "erRankPolicy" },
      ],
    });
  expect(
    await renderDiagram({
      source,
      erRankPolicy: policy,
      nativeOrientation: "auto",
    }),
  ).toMatchObject({
    ok: false,
    diagnostics: [{ code: "request.invalid", path: "erRankPolicy" }],
  });
  expect(
    await renderStandardDiagram({ source, erRankPolicy: policy }),
  ).toMatchObject({
    ok: false,
    diagnostics: [{ code: "er-rank-policy-unsupported", path: "erRankPolicy" }],
  });
});
test("rescue requires three conventional width failures with legible, matching source text", () => {
  const ordinary = ["standard", "compact", "wrapped"].map((strategy) => ({
    strategy,
    textKey: "same source text",
    widthPt: 765,
    bodyPt: 10.00005,
    clean: true,
  }));
  const eligible = (last = {}, floor = 10) =>
    erLowerRescueEligible(
      [...ordinary.slice(0, 2), { ...ordinary[2], ...last }],
      334.48,
      floor,
    );
  expect(eligible()).toBe(true);
  for (const row of [
    { strategy: "compact" },
    { textKey: "different source" },
    { clean: false },
    { widthPt: 334 },
    { widthPt: 450, bodyPt: 14 },
    { widthPt: Number.NaN },
    { widthPt: Infinity },
    { bodyPt: 9.5 },
    { bodyPt: Number.NaN },
    { bodyPt: Infinity },
  ])
    expect(eligible(row)).toBe(false);
  expect(erLowerRescueEligible(ordinary.slice(1), 334.48, 10)).toBe(false);
  expect(
    erLowerRescueEligible(
      [{ ...ordinary[0], widthPt: 320 }, ...ordinary.slice(1)],
      334.48,
      10,
    ),
  ).toBe(false);
  expect(
    erLowerRescueEligible(
      [ordinary[0], { ...ordinary[1], widthPt: 360, bodyPt: 11 }, ordinary[2]],
      334.48,
      10,
    ),
  ).toBe(false);
  expect(eligible({}, Number.NaN)).toBe(false);
});
