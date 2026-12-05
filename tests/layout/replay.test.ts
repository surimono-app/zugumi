import { expect, test } from "bun:test";
import { createHash } from "node:crypto";
import { geometryIssues, placeGraph } from "../../src/layout";
import type { MeasuredGraph, PaperLayoutOptions } from "../../src/layout/types";
import { positions } from "./browser-fixture";

interface Saved {
  sourceSha256: string;
  environment: { chromium: string };
  measured: MeasuredGraph;
  options: PaperLayoutOptions;
  positions: ReturnType<typeof positions>;
}
const data: Saved = await Bun.file(
  new URL("../../fixtures/layout/field-notes-a5.json", import.meta.url),
).json();
test("Chromiumの実測値だけから14ノード・14辺・2見出し・全折点が再現する", async () => {
  const source = await Bun.file(
    new URL("../../fixtures/field-notes.mmd", import.meta.url),
  ).text();
  expect(createHash("sha256").update(source).digest("hex")).toBe(
    data.sourceSha256,
  );
  const chart = placeGraph(data.measured, data.options);
  expect(positions(chart)).toEqual(data.positions);
  expect([chart.nodes.length, chart.edges.length, chart.groups.length]).toEqual(
    [14, 14, 2],
  );
  expect(chart.nodes.find((n) => n.id === "outline")?.label.lines).toEqual([
    "特集の構成を",
    "決める",
  ]);
  expect(chart.nodes.find((n) => n.id === "subject")?.shape).toBe("diamond");
  const incoming = chart.edges.filter((e) => e.end === "outline");
  expect(incoming.map((e) => e.start).sort()).toEqual([
    "coast",
    "excerpt",
    "woods",
  ]);
  expect(incoming.find((e) => e.start === "excerpt")?.stroke).toBe("dotted");
  expect(
    new Set(incoming.map((e) => JSON.stringify(e.points.at(-1)))).size,
  ).toBe(3);
  expect(geometryIssues(chart)).toEqual([]);
});

test("グループを出る海辺ルートは境界線と長く並走せず、外枠から判別できる", () => {
  const chart = placeGraph(data.measured, data.options);
  const group = chart.groups.find((g) => g.id === "gather"),
    coast = chart.edges.find((e) => e.start === "coast" && e.end === "outline");
  if (!group || !coast) throw new Error("グループ間の代表辺がありません。");
  const bottom = group.y + group.height;
  for (let i = 1; i < coast.points.length; i++) {
    const a = coast.points[i - 1],
      b = coast.points[i];
    if (a.y === b.y && Math.abs(a.x - b.x) > 12)
      expect(Math.abs(a.y - bottom)).toBeGreaterThanOrEqual(4);
  }
});
