import { expect, test } from "bun:test";
import { generateRoutingCases } from "../../scripts/compare-routing-corpus";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { selfIntersects } from "../../src/layout/geometry";

const selected = new Map([
  [332, "局所RLの子枠を含む正方形の紙面"],
  [813, "上へ読む2グループの分岐"],
  [868, "上へ読む子枠と5本の分岐"],
]);

for (const { input, options, sample } of generateRoutingCases("boundaries")) {
  const description = selected.get(sample);
  if (!description) continue;
  test(`${description}で見出しの下の進入路を残して原寸で収める`, () => {
    const graph = makeMeasuredGraph(
      input,
      options,
      (text, font) => text.length * font.size,
    );
    const result = placeGraph(graph, options);
    expect(result.width).toBeLessThanOrEqual(options.paperWidth);
    expect(result.height).toBeLessThanOrEqual(options.paperHeight);
    expect(result.edges.map((edge) => edge.id)).toEqual(
      input.edges.map((edge) => edge.id),
    );
    expect(geometryIssues(result)).toEqual([]);
    expect(result.edges.some((edge) => selfIntersects(edge.points))).toBe(
      false,
    );
  });
}
