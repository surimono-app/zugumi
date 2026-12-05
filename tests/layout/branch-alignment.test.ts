import { expect, test } from "bun:test";
import { geometryIssues } from "../../src/layout/geometry";
import { arrangeForPaper } from "../../src/layout/plugin";
import type {
  Direction,
  OfficialGraph,
  PaperLayoutOptions,
} from "../../src/layout/types";
import { options } from "./settings";

const text = (label: string, font: { size: number }) =>
  Array.from(label).reduce(
    (width, c) => width + (c.charCodeAt(0) > 255 ? 1 : 0.6) * font.size,
    0,
  );
const authorNodes = [
  ["one", "HTTP受付"],
  ["service", "注文サービス"],
  ["two", "バッチ受付"],
  ["journal", "注文保存契約"],
  ["payment", "決済契約"],
  ["db", "SQL実装"],
  ["gateway", "決済アダプター"],
];
const links = [
  ["one", "service"],
  ["two", "service"],
  ["service", "journal"],
  ["service", "payment"],
  ["db", "journal"],
  ["gateway", "payment"],
];
function orderGraph(direction: Direction): OfficialGraph {
  return {
    direction,
    nodes: authorNodes.map(([id, label]) => ({ id, label })),
    edges: links.map(([start, end], i) => ({
      id: `link${i}`,
      start,
      end,
      arrowTypeEnd: "arrow_point",
      ...(i >= 4 ? { label: "実装", thickness: "dotted" } : {}),
    })),
  };
}
function layout(
  direction: Direction,
  mode: "auto" | "fixed",
  change: Partial<PaperLayoutOptions> = {},
) {
  return arrangeForPaper(
    orderGraph(direction),
    {
      ...options,
      ...change,
      fitPolicy: {
        ptPerPx: 0.75,
        mode,
        minBodyPt: 8,
        minEdgePt: 7.5,
        lockPadding: false,
        paginateHeight: false,
        ...change.fitPolicy,
      },
    },
    text,
  );
}
for (const dir of ["TB", "BT", "LR", "RL"] as const)
  test(`align branches on ${dir} paper without rewiring, changing arrow semantics, or colliding`, () => {
    const before = layout(dir, "fixed"),
      after = layout(dir, "auto");
    const original = before.printFit,
      result = after.printFit;
    if (!original || !result) throw Error("紙面評価がありません");
    expect(result.fits).toBe(true);
    expect(result.crossings).toBeLessThanOrEqual(original.crossings);
    expect(result.contacts).toBeLessThanOrEqual(original.contacts);
    expect(result.bends).toBeLessThan(original.bends);
    expect(result.detours).toBe(0);
    expect(
      after.edges.map(({ start, end, stroke, arrowEnd, label }) => [
        start,
        end,
        stroke,
        arrowEnd,
        label?.lines,
      ]),
    ).toEqual(
      before.edges.map(({ start, end, stroke, arrowEnd, label }) => [
        start,
        end,
        stroke,
        arrowEnd,
        label?.lines,
      ]),
    );
    expect(geometryIssues(after)).toEqual([]);
    expect(result.trials.filter((t) => t.selected)).toHaveLength(1);
    if (dir === "TB") {
      expect(original.detours).toBeGreaterThan(0);
      expect(result.bodyPt).toBeCloseTo(10.8, 2);
      expect(result.smallestTextPt).toBeCloseTo(9, 2);
      expect(result.bends).toBe(0);
      expect(after.edges.every((e) => e.points.length === 2)).toBe(true);
    }
  });

test("branch alignment preserves locked dimensions and stays within a narrow type area", () => {
  const locked: NonNullable<PaperLayoutOptions["fitPolicy"]> = {
    ptPerPx: 0.75,
    mode: "auto",
    minBodyPt: 8,
    minEdgePt: 7.5,
    lockPadding: true,
    lockedFontSizes: { node: true, edge: true, heading: true },
    paginateHeight: false,
  };
  const fixed = layout("TB", "fixed");
  const adjusted = layout("TB", "auto", { paperWidth: 300, fitPolicy: locked });
  expect(adjusted.printFit?.bodyPt).toBe(9);
  expect(adjusted.printFit?.smallestTextPt).toBe(7.5);
  if (!fixed.printFit) throw Error("固定寸法の紙面評価がありません");
  expect(adjusted.printFit?.bends).toBeLessThan(fixed.printFit.bends);
  expect(adjusted.width).toBeLessThanOrEqual(300);
  expect(geometryIssues(adjusted)).toEqual([]);
});
