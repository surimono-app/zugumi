import { expect, test } from "bun:test";
import { makeMeasuredGraph, placeGraph } from "../../src/layout";
import { unavailableFoldReason } from "../../src/layout/fold-blocks";
import type { OfficialNode } from "../../src/layout/types";
import { inspectPlacement, mmToPt, paperPreset } from "../../src/paper";
import { options } from "./settings";

function make(nodes: OfficialNode[], connections: [string, string][]) {
  const measured = makeMeasuredGraph(
    {
      direction: "LR",
      nodes,
      edges: connections.map(([start, end], i) => ({
        id: `edge${i}`,
        start,
        end,
      })),
    },
    options,
    (s, f) => s.length * f.size,
  );
  return placeGraph(measured, options);
}

test("指定段数が実工程数を超えた場合は、外枠の有無より先に確実な上限を伝える", () => {
  const graph = make(
    [
      { id: "one", isGroup: true },
      { id: "two", isGroup: true },
      { id: "a", parentId: "one" },
      { id: "b", parentId: "two" },
    ],
    [["a", "b"]],
  );
  expect(unavailableFoldReason(graph, 8, "branches")).toMatchObject({
    cause: "node-count",
    maximumLanes: 2,
  });
  expect(unavailableFoldReason(graph, 2, "branches")).toMatchObject({
    cause: "frame-candidates",
  });
  expect(unavailableFoldReason(graph, 2, "branches").message).not.toContain(
    "対象外",
  );
});

test("折り目を入れられる区間の上限、一本道の不成立、紙面に合う候補の不足を区別", () => {
  const nodes = ["a", "b", "c", "d", "e", "f"].map((id) => ({ id }));
  const folded = make(nodes, [
    ["a", "b"],
    ["b", "c"],
    ["b", "d"],
    ["c", "e"],
    ["d", "e"],
    ["e", "f"],
  ]);
  expect(unavailableFoldReason(folded, 5, "branches")).toMatchObject({
    cause: "section-count",
    maximumLanes: 3,
  });
  expect(unavailableFoldReason(folded, 2, "linear")).toMatchObject({
    cause: "topology",
  });
  expect(unavailableFoldReason(folded, 2, "branches")).toMatchObject({
    cause: "no-fit",
  });
  const result = inspectPlacement(
    paperPreset("A5"),
    { widthPt: mmToPt(150), heightPt: mmToPt(185) },
    [],
    { edgePt: 1, rulePt: 0.5 },
  );
  expect(result.ok).toBe(false);
  if (!result.ok) {
    expect(result.diagnostics[0].message).toContain("32.0 mm");
    expect(result.diagnostics[1].message).toContain("5.0 mm");
    expect(result.diagnostics[0].actual).toBeCloseTo(mmToPt(150), 10);
  }
});
