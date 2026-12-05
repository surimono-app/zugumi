import { expect, spyOn, test } from "bun:test";
import { makeMeasuredGraph } from "../../src/layout";
import { geometryIssues } from "../../src/layout/geometry";
import * as orthogonal from "../../src/layout/orthogonal";
import { pack } from "../../src/layout/packing";
import { route } from "../../src/layout/router";
import {
  type PaperLayoutOptions,
  printMarkerSize,
} from "../../src/layout/types";
import { options } from "./settings";

const automatic = {
  ...options,
  fitPolicy: {
    mode: "auto",
    ptPerPx: 0.75,
    minBodyPt: 9,
    minEdgePt: 7.5,
    lockPadding: false,
    paginateHeight: false,
  },
} satisfies PaperLayoutOptions;

for (const direction of ["TB", "BT", "LR", "RL"] as const) {
  test(`${direction}: 自己ループだけの接続点が変わらない図を二重に探索しない`, () => {
    const graph = makeMeasuredGraph(
      {
        direction,
        nodes: [{ id: "a", label: "照合" }],
        edges: Array.from({ length: 16 }, (_, index) => ({
          id: `again-${index}`,
          start: "a",
          end: "a",
          label: `再確認${index}`,
          stroke: index % 2 ? "dotted" : "normal",
          arrowTypeEnd: "arrow_point",
        })),
      },
      options,
      (text, font) => Array.from(text).length * font.size,
    );
    const packed = pack(graph, options);
    const search = spyOn(orthogonal, "possibleRoute");
    try {
      const ordinary = route(graph.edges, packed, options);
      const searches = search.mock.calls.length;
      search.mockClear();
      const current = route(graph.edges, packed, automatic);
      expect(current).toEqual(ordinary);
      expect(current).toHaveLength(16);
      expect(
        geometryIssues({
          ...packed,
          edges: current,
          direction,
          markerSize: printMarkerSize(options.strokeWidth),
        }),
      ).toEqual([]);
      // Both route policies must do the same geometric work when there are
      // no eligible ports to align or return departures to change. Counting
      // actual searches avoids a machine-specific timing threshold.
      expect(searches).toBeGreaterThan(0);
      expect(search.mock.calls.length).toBe(searches);
    } finally {
      search.mockRestore();
    }
  });
}
