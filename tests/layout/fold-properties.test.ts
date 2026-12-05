import { expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { routingQuality } from "../../src/layout/bypass-lanes";
import { foldMeasuredGraph } from "../../src/layout/folding";
import type { Direction, OfficialGraph } from "../../src/layout/types";
import { options } from "./settings";

/** A deterministic family of mixed-size, painted manuscripts. Each seed is
 * rebuilt in all directions, on a custom sheet and on an elongated strip. */
function manuscript(seed: number, direction: Direction): OfficialGraph {
  let state = seed;
  function pick(count: number) {
    state = (Math.imul(1664525, state) + 1013904223) >>> 0;
    return Math.floor((state * count) / 4294967296);
  }
  const chart: OfficialGraph = { direction, nodes: [], edges: [] };
  const node = (id: string) =>
    chart.nodes.push({
      id,
      label: ["確認", "12pt", "編集部", "送信", "A", "保存", "採取した版面"][
        pick(7)
      ],
      shape: ["rect", "rounded", "rect", "stadium", "diam", "circle"][pick(6)],
      cssStyles: pick(5) === 0 ? [`stroke-width:${1 + pick(8)}px`] : [],
    });
  const edge = (from: string, to: string) =>
    chart.edges.push({
      id: `e${chart.edges.length}`,
      start: from,
      end: to,
      label:
        pick(5) === 0
          ? ["海", "続ける", "済", "再点検 A5"][pick(4)]
          : undefined,
      arrowTypeStart: [
        "arrow_point",
        "none",
        "none",
        "arrow_circle",
        "arrow_cross",
        "none",
      ][pick(6)],
      arrowTypeEnd: [
        "arrow_point",
        "arrow_point",
        "arrow_cross",
        "arrow_circle",
        "none",
      ][pick(5)],
      stroke: ["thick", "dotted", "normal", "normal"][pick(4)],
      minlen: pick(8) === 0 ? 2 : 1,
    });
  const length = 16 + pick(8);
  for (let i = 0; i < length; i++) {
    node(`N${i}`);
    if (i) edge(`N${i - 1}`, `N${i}`);
  }
  if (seed % 2) {
    const stages = 2 + pick(3);
    for (let i = 0; i < stages; i++) {
      node(`alt${i}`);
      edge(i === 0 ? "N5" : `alt${i - 1}`, `alt${i}`);
    }
    edge(`alt${stages - 1}`, `N${7 + pick(3)}`);
  }
  if (seed % 3 === 1) edge("N10", "N11"); // Parallel connector, independently marked.
  if (seed % 4 === 0) {
    for (const n of chart.nodes) n.parentId = "frame";
    chart.nodes.push({
      id: "frame",
      isGroup: true,
      label: "図校正",
      dir: direction,
    });
  }
  return chart;
}

for (const direction of ["TB", "BT", "LR", "RL"] as const) {
  test(`${direction} mixed-size labels, rules and branches fit without new crossings or source edits`, () => {
    let folded = 0;
    for (let seed = 1; seed <= 6; seed++) {
      const input = manuscript(seed, direction);
      for (const [width, height] of [
        [390, 620],
        [580, 780],
        [160, 1160],
      ]) {
        const paper = { ...options, paperWidth: width, paperHeight: height };
        const measured = makeMeasuredGraph(
          input,
          paper,
          (s, f) => [...s].length * f.size * 0.78,
        );
        const original = placeGraph(measured, paper);
        const untouched = JSON.stringify(original);
        for (const policy of [
          { paperFold: "branches", paperFoldWhen: "overflow" },
          { paperFold: "branches", paperFoldWhen: "elongated" },
          { paperFold: "auto", paperFoldStyle: "auto" },
          { paperFold: "auto", paperFoldStyle: "return" },
          {
            paperFold: "branches",
            paperFoldStyle: "return",
            paperFoldLanes: 3,
          },
          { paperFold: "branches", paperFoldStyle: "snake", paperFoldLanes: 3 },
        ] as const) {
          const result = foldMeasuredGraph(original, measured, {
            ...paper,
            ...policy,
          });
          expect(JSON.stringify(original)).toBe(untouched);
          if (!result.fold) {
            expect(result).toBe(original);
            continue;
          }
          folded++;
          if (policy.paperFoldLanes !== undefined)
            expect(result.fold.lanes).toBe(policy.paperFoldLanes);
          if (
            policy.paperFoldStyle !== undefined &&
            policy.paperFoldStyle !== "auto"
          )
            expect(result.fold.style).toBe(policy.paperFoldStyle);
          expect(result.width).toBeLessThanOrEqual(width);
          expect(result.height).toBeLessThanOrEqual(height);
          const before = routingQuality(original.edges),
            after = routingQuality(result.edges);
          expect(after.crossings).toBeLessThanOrEqual(before.crossings);
          expect(after.contacts).toBeLessThanOrEqual(before.contacts);
          expect(geometryIssues(result)).toEqual([]);
          expect(
            result.nodes.map(
              ({ id, parent, shape, label, paint, width, height }) => [
                id,
                parent,
                shape,
                label,
                paint,
                width,
                height,
              ],
            ),
          ).toEqual(
            original.nodes.map(
              ({ id, parent, shape, label, paint, width, height }) => [
                id,
                parent,
                shape,
                label,
                paint,
                width,
                height,
              ],
            ),
          );
          expect(
            result.edges.map(
              ({
                id,
                start,
                end,
                arrowStart,
                arrowEnd,
                label,
                stroke,
                minLength,
              }) => [
                id,
                start,
                end,
                arrowStart,
                arrowEnd,
                label,
                stroke,
                minLength,
              ],
            ),
          ).toEqual(
            original.edges.map(
              ({
                id,
                start,
                end,
                arrowStart,
                arrowEnd,
                label,
                stroke,
                minLength,
              }) => [
                id,
                start,
                end,
                arrowStart,
                arrowEnd,
                label,
                stroke,
                minLength,
              ],
            ),
          );
        }
      }
    }
    expect(folded).toBeGreaterThan(0);
  }, 30_000);
}

test("a 250-stage manuscript with revision cycles gains no endpoint contacts after return rails are translated", () => {
  const nodes = Array.from({ length: 250 }, (_, i) => ({
    id: `N${i}`,
    label: i % 9 ? `N${i}` : `Longer step ${i}`,
  }));
  const edges: OfficialGraph["edges"] = nodes.slice(1).map((n, offset) => {
    const i = offset + 1;
    return {
      id: `E${i}`,
      start: nodes[offset].id,
      end: n.id,
      arrowTypeStart: i % 6 ? "none" : "arrow_circle",
      arrowTypeEnd: i % 9 ? "arrow_point" : "arrow_cross",
    };
  });
  for (let i = 5; i < nodes.length - 2; i += 18)
    edges.push({
      id: `review${i}`,
      start: nodes[i].id,
      end: nodes[i - 2].id,
      label: "再校",
      stroke: "dotted",
      arrowTypeEnd: "arrow_point",
    });
  const paper = {
    ...options,
    paperWidth: 1500,
    paperHeight: 3500,
    paperFold: "auto" as const,
  };
  const measured = makeMeasuredGraph(
    { direction: "LR", nodes, edges },
    paper,
    (s, f) => [...s].length * f.size * 0.7,
  );
  const baseline = placeGraph(measured, paper),
    result = foldMeasuredGraph(baseline, measured, paper);
  expect(result.fold?.cycleBlocks).toBe(14);
  expect(result.edges).toHaveLength(edges.length);
  const after = routingQuality(result.edges),
    before = routingQuality(baseline.edges);
  expect(after.contacts).toBeLessThanOrEqual(before.contacts);
  expect(after.crossings).toBeLessThanOrEqual(before.crossings);
  expect(geometryIssues(result)).toEqual([]);
});
