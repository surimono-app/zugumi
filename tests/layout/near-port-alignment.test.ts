import { expect, test } from "bun:test";
import { createHash } from "node:crypto";
import {
  geometryIssues,
  makeMeasuredGraph,
  type OfficialGraph,
  placeGraph,
} from "../../src/layout";
import { routingQuality } from "../../src/layout/bypass-lanes";
import type { Direction, PaperLayoutOptions } from "../../src/layout/types";
import { positions } from "./browser-fixture";
import { options } from "./settings";

const fitPolicy: NonNullable<PaperLayoutOptions["fitPolicy"]> = {
  mode: "auto",
  ptPerPx: 0.75,
  minBodyPt: 8,
  minEdgePt: 7,
  lockPadding: false,
  paginateHeight: false,
};
const automatic: PaperLayoutOptions = {
  ...options,
  fitPolicy,
};

function manuscript(direction: Direction = "TB"): OfficialGraph {
  return {
    direction,
    nodes: Array.from({ length: 9 }, (_, i) => ({
      id: `n${i}`,
      label: `Step ${i}`,
    })),
    edges: [
      [0, 6],
      [0, 7],
      [1, 2],
      [1, 6],
      [2, 4],
      [3, 7],
      [3, 6],
      [4, 5],
      [5, 6],
      [6, 8],
      [7, 8],
    ].map(([start, end]) => ({
      id: `e-${start}-${end}`,
      start: `n${start}`,
      end: `n${end}`,
      arrowTypeEnd: "arrow_point",
    })),
  };
}

for (const direction of ["TB", "BT"] as const)
  for (const glyphRatio of [0.585, 0.6, 0.615])
    test(`${direction}: remove tiny side-jogs after broad alignment is rejected (${glyphRatio} em glyphs)`, () => {
      const raw = manuscript(direction);
      const measured = makeMeasuredGraph(
        raw,
        automatic,
        (text, font) => text.length * font.size * glyphRatio,
      );
      const placed = placeGraph(measured, automatic);
      expect(
        placed.edges.find((item) => item.id === "e-1-2")?.points,
      ).toHaveLength(2);
      expect(geometryIssues(placed)).toEqual([]);
      // The other tiny jog is already involved in a contact. Moving its ports
      // would turn that contact into a crossing, so the fallback leaves it alone.
      expect(
        placed.edges.find((edge) => edge.id === "e-3-7")?.points,
      ).toHaveLength(4);
      expect(routingQuality(placed.edges).contacts).toBeLessThanOrEqual(2);
      expect(routingQuality(placed.edges).crossings).toBe(0);
      expect(
        placed.edges.map(({ id, start, end }) => ({ id, start, end })),
      ).toEqual(
        raw.edges.map(({ id, start, end }) => ({
          id,
          start: start ?? "",
          end: end ?? "",
        })),
      );
    });

const fixedGeometry = {
  TB: "a38385c4423288ea4608074010bedd6c7ec92747c5ed44557b37676a8a9a02eb",
  BT: "dab51566401e81f29d96d93d2005b87347ea4eb75906f74143e774cb33c27378",
  LR: "e6f922a7234677cf9096664eba3a2296f2a841161b8507c04a70bc9581518c5f",
  RL: "063999bb999770e088078550d9e0b82ace5c8003daff260306544cd158949103",
};

for (const [order, expected] of [
  ["first", "7a9e72995a5757955bd299493cfbb3b0518b3b5fa596bfca8c2270b9f0ee6d87"],
  ["last", "70003c48f25da1acc509c3e8e756b29215006c92a43420fa85b44d48766a84ae"],
] as const)
  test(`label-${order} parallel edges retain the complete RC28 routing candidate`, () => {
    const raw = manuscript();
    const labelled = { ...raw.edges[3], id: "parallel", label: "Other" };
    if (order === "first") raw.edges.unshift(labelled);
    else raw.edges.push(labelled);
    const measured = makeMeasuredGraph(
      raw,
      automatic,
      (text, font) => text.length * font.size * 0.6,
    );
    const layout = placeGraph(measured, automatic);
    expect(
      layout.edges.find((edge) => edge.id === "e-1-2")?.points,
    ).toHaveLength(4);
    expect(
      createHash("sha256")
        .update(JSON.stringify(positions(layout)))
        .digest("hex"),
    ).toBe(expected);
  });

for (const direction of ["TB", "BT", "LR", "RL"] as const)
  test(`${direction}: fixed layout retains the complete RC28 geometry`, () => {
    const fixed: PaperLayoutOptions = {
      ...automatic,
      fitPolicy: { ...fitPolicy, mode: "fixed" },
    };
    const measured = makeMeasuredGraph(
      manuscript(direction),
      fixed,
      (text, font) => text.length * font.size * 0.6,
    );
    const layout = placeGraph(measured, fixed);
    expect(
      createHash("sha256")
        .update(JSON.stringify(positions(layout)))
        .digest("hex"),
    ).toBe(fixedGeometry[direction]);
  });
