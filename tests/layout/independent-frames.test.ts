import { expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { arrangeIndependentFrames } from "../../src/layout/independent-frames";
import type { OfficialGraph, PaperLayoutOptions } from "../../src/layout/types";
import { options } from "./settings";

function source(linked = false): OfficialGraph {
  return {
    direction: "BT",
    nodes: [
      { id: "A", isGroup: true, dir: "LR", label: "音声" },
      { id: "B", isGroup: true, dir: "LR", label: "写真" },
      ...["A", "B"].flatMap((p) =>
        [0, 1, 2].map((i) => ({
          id: p + i,
          parentId: p,
          label: `独立した工程${i}`,
        })),
      ),
    ],
    edges: [
      ...["A", "B"].flatMap((p) =>
        [0, 1].map((i) => ({
          id: p + i,
          start: p + i,
          end: p + (i + 1),
          arrowTypeEnd: "arrow_point",
          label: i === 0 ? "条件" : "",
        })),
      ),
      ...(linked
        ? [{ id: "join", start: "A0", end: "B0", arrowTypeEnd: "arrow_point" }]
        : []),
    ],
  };
}
test("independent frames retain all local path vectors, text and reading directions at a paper wrap", () => {
  const settings: PaperLayoutOptions = {
    ...options,
    paperFold: "auto",
    paperWidth: 400,
    paperHeight: 1200,
  };
  const spec = source();
  const graph = makeMeasuredGraph(
    spec,
    settings,
    (s, f) => [...s].length * f.size * 0.9,
  );
  const original = placeGraph(graph, settings);
  expect(original.width).toBeGreaterThan(settings.paperWidth);
  const packed = arrangeIndependentFrames(original, settings);
  expect(packed.frameArrangement).toEqual({
    axis: "rows",
    frames: 2,
    lanes: 2,
  });
  expect(packed.width).toBeLessThanOrEqual(settings.paperWidth);
  expect(geometryIssues(packed)).toEqual([]);
  for (const [i, old] of original.edges.entries()) {
    const edge = packed.edges[i],
      dx = edge.points[0].x - old.points[0].x,
      dy = edge.points[0].y - old.points[0].y;
    expect(edge.points.length).toBe(old.points.length);
    for (const [j, p] of old.points.entries()) {
      expect(edge.points[j].x - p.x).toBeCloseTo(dx, 7);
      expect(edge.points[j].y - p.y).toBeCloseTo(dy, 7);
    }
    expect(edge.start).toBe(old.start);
    expect(edge.end).toBe(old.end);
    expect(edge.label).toBe(old.label);
  }
  for (const [i, g] of original.groups.entries()) {
    expect(packed.groups[i].direction).toBe(g.direction);
    expect(packed.groups[i].width).toBe(g.width);
  }
  expect(
    arrangeIndependentFrames(original, { ...settings, paperFold: "off" }),
  ).toBe(original);
  expect(
    arrangeIndependentFrames(original, { ...settings, paperFoldLanes: 3 }),
  ).toBe(original);
  expect(
    arrangeIndependentFrames(original, { ...settings, paperWidth: 50 }),
  ).toBe(original);
  expect(
    arrangeIndependentFrames(original, { ...settings, paperWidth: 2000 }),
  ).toBe(original);
  const linked = placeGraph(
    makeMeasuredGraph(
      source(true),
      settings,
      (s, f) => [...s].length * f.size * 0.9,
    ),
    settings,
  );
  expect(arrangeIndependentFrames(linked, settings)).toBe(linked);
});
