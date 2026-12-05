import { expect, test } from "bun:test";
import { createHash } from "node:crypto";
import {
  geometryIssues,
  makeMeasuredGraph,
  type OfficialGraph,
  placeGraph,
} from "../../src/layout";
import { positions } from "./browser-fixture";
import { options } from "./settings";

test("160個の固定DAGで、迂回する長い辺・複数ラベル・分岐・合流の全接続を保つ", () => {
  const geometry = createHash("sha256");
  let seed = 0x185bd24;
  const random = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 2 ** 32;
  };
  for (let k = 0; k < 160; k++) {
    const count = 6 + (k % 12);
    const source: OfficialGraph = {
      nodes: Array.from({ length: count }, (_, i) => ({
        id: `n${i}`,
        label: `工程${i}`,
        shape: random() < 0.1 ? "diamond" : "squareRect",
      })),
      edges: [],
    };
    for (let i = 0; i < count - 1; i++) {
      const targets = [i + 1 + Math.floor(random() * (count - i - 1))];
      if (random() < 0.4)
        targets.push(i + 1 + Math.floor(random() * (count - i - 1)));
      for (const j of new Set(targets)) {
        source.edges.push({
          id: `e-${i}-${j}`,
          start: `n${i}`,
          end: `n${j}`,
          arrowTypeEnd: "arrow_point",
          label: random() < 0.28 ? "確認" : "",
        });
      }
    }
    const measured = makeMeasuredGraph(
      source,
      options,
      (text, font) => text.length * font.size,
    );
    const chart = placeGraph(measured, options);
    geometry.update(`${JSON.stringify(positions(chart))}\n`);
    expect(geometryIssues(chart)).toEqual([]);
    expect(
      chart.nodes.map((n) => [n.id, n.shape, n.label.lines]).sort(),
    ).toEqual(measured.nodes.map((n) => [n.id, n.shape, n.label.lines]).sort());
    expect(
      chart.edges.map((e) => [
        e.id,
        e.start,
        e.end,
        e.label?.lines.join("") ?? "",
      ]),
    ).toEqual(
      source.edges.map((e) => [
        e.id,
        e.start ?? "",
        e.end ?? "",
        e.label ?? "",
      ]),
    );
  }
  // Fingerprint all 160 RC9 layouts: page extents, nodes, group headings,
  // every bend and every caption rectangle, in declaration order.
  expect(geometry.digest("hex")).toBe(
    "a821ef742c11a8f661fff9f30a10d378f20cb4b76c2fe4a58b8f994836c24828",
  );
}, 15000);
