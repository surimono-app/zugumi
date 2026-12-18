import { expect, test } from "bun:test";
import type { DiagramRequest } from "../src/contract";
import { stockRequirementFields } from "../src/native-requirement-fields";
import { paperPreset } from "../src/paper";
import { defaults } from "../src/theme/presets";

const source = await Bun.file(
  new URL(
    "../fixtures/development-formats/recovery-requirements.mmd",
    import.meta.url,
  ),
).text();
const trace = await Bun.file(
  new URL(
    "../fixtures/quality-cases/requirements-audit-trace.mmd",
    import.meta.url,
  ),
).text();
const check = (
  change: Partial<DiagramRequest> = {},
  original = source,
  proof = true,
  theme = defaults,
) =>
  stockRequirementFields(
    { source, ...change },
    original,
    paperPreset("A5"),
    theme,
    proof,
  );

test("match stock requirement body rows by name and role on either paper", () => {
  for (const p of ["A4", "A5"] as const) {
    const fields = stockRequirementFields(
      { source },
      source,
      paperPreset(p),
      defaults,
      true,
    );
    expect(fields?.get("Restore")).toEqual([
      "<<Requirement>>",
      "ID: R1",
      "Text: Restore the audit log",
      "Risk: High",
      "Verification: Test",
    ]);
    expect(fields?.get("RestoreTest")).toEqual([
      "<<Element>>",
      "Type: integration test",
    ]);
    expect(
      stockRequirementFields(
        { source: trace },
        trace,
        paperPreset(p),
        defaults,
        true,
      )?.size,
    ).toBe(4);
  }
  const changed = source.replace(
    "Restore the audit log",
    "Export the packed ledger",
  );
  expect(check({ source: changed }, changed)?.get("Restore")?.[2]).toBe(
    "Text: Export the packed ledger",
  );
});

test("leave supplied paper, layout, font and appearance choices alone", () => {
  for (const change of [
    { appearance: {} },
    { allowOverflow: true },
    { allowVerticalPagination: false },
    { availableFonts: [] },
    { additionalFonts: ["Local"] },
    { fillPaperHeight: false },
    { paperFoldLanes: 2 },
    { paperFold: "off" },
    { paperFoldWhen: "elongated" },
    { paperFoldStyle: "auto" },
    { checkGlyphs: () => true },
    { engine: "mermaid" },
    { fallbacks: ["mermaid"] },
    { paperFit: "fixed" },
    { nativeOrientation: "preserve" },
    { minFontSizePt: 8 },
    { erRankPolicy: "separate" },
  ] satisfies Partial<DiagramRequest>[])
    expect(check(change)).toBeNull();
  expect(check({}, source, false)).toBeNull();
  expect(check({}, `prefix\n${source}`)).toBeNull();
  expect(
    check({}, source, true, {
      ...defaults,
      colors: { ...defaults.colors, band: "#ffff00" },
    }),
  ).toBeNull();
  expect(
    stockRequirementFields(
      { source },
      source,
      { ...paperPreset("A4"), plannedScale: 0.9 },
      defaults,
      true,
    ),
  ).toBeNull();
});

test("stock catalogue fallback permissions do not style the printed runs", () => {
  expect(
    check({ allowThemeDifferences: ["colors.band"], allowFontFallback: true })
      ?.size,
  ).toBe(2);
});

test("skip unrecognized relationships, fields, markup, wraps, duplicated nodes and spelling", () => {
  for (const other of [
    source.replace("Restore the", "Restore  the"),
    source.replace("audit log", "audit log "),
    source.replace("Restore the", "Restore\nthe"),
    `${source}\nstyle Restore fill:red`,
    `${source}\nRestore:::emphasized`,
    source.replace("integration test", "<b>unit</b> test"),
    `${source}\nclick Restore`,
    `${source}\n%%{init: {}}%%`,
    source.replace("RestoreTest - verifies", "Unknown - verifies"),
    source.replace("risk: high", "risk: unknown"),
    source.replace("element RestoreTest", "element Restore"),
    source.replace("requirement Restore", "requirement Restore Now"),
    source.replace("integration test", "test\n docref: extra"),
    source.replace("requirementDiagram", "classDiagram"),
    source.replace("R1", "R1\tX"),
    source.replace("Restore the", "Restore\u00a0the"),
  ])
    expect(check({ source: other }, other)).toBeNull();
});
