import { expect, test } from "bun:test";
import { measureRoutes } from "../../scripts/check-font-width-routes";

test("字幅の小差があっても分岐・枠・端点・実寸を保ち、配線の交差が増えない", () => {
  const rows = measureRoutes();
  expect(rows).toHaveLength(60);
  const reference = rows.filter(
    (row) =>
      row.paper === "A5" && row.direction === "LR" && row.paddingPt === 5,
  );
  expect(
    reference.reduce((total, row) => total + row.crossings, 0),
  ).toBeLessThanOrEqual(11);
  for (const row of reference.filter((row) => row.advancePx === 12)) {
    expect(row.crossings).toBeLessThanOrEqual(1);
    expect(row.bends).toBeLessThanOrEqual(12);
  }
  for (const row of rows) {
    expect(row.fullSize).toBe(true);
    expect(row.contentPreserved).toBe(true);
    expect(row.safetyIssues).toBe(0);
    expect(row.shortArrowApproaches).toBeLessThanOrEqual(1);
    const narrowLeftToRight = row.paper === "A5" && row.direction === "LR";
    // Improvements may remove crossings or bends; an exact route is not a requirement.
    const maximumCrossings = narrowLeftToRight
      ? row.paddingPt === 5
        ? 3
        : 0
      : 1;
    expect(row.crossings).toBeLessThanOrEqual(maximumCrossings);
    expect(row.bends).toBeLessThanOrEqual(narrowLeftToRight ? 14 : 10);
    if (narrowLeftToRight && row.paddingPt === 5) {
      expect(row.longestLabelLines).toBe(1);
      expect(row.textRefit).toBe(false);
    }
  }
});
