import { expect, test } from "bun:test";
import {
  renderStandardDiagram,
  standardDiagramType,
} from "../src/standard-diagram";

test("the independent standard renderer recognizes original Mermaid headers after author comments", () => {
  expect(
    standardDiagramType("%% zugumi: fold=auto\nsequenceDiagram\n A->>B: ok"),
  ).toBe("sequenceDiagram");
  expect(standardDiagramType("graph RL\n a-->b")).toBe("flowchart");
  expect(
    standardDiagramType("%% comment\nstateDiagram-v2\n [*] --> Ready"),
  ).toBe("stateDiagram-v2");
  expect(standardDiagramType("flowchartish TB")).toBeUndefined();
});

test("rejects an unavailable diagram type before looking up a host instance", async () => {
  expect(
    await renderStandardDiagram({ source: "unknownDiagram\n Test" }),
  ).toMatchObject({
    ok: false,
    diagnostics: [{ code: "unsupported-diagram-type" }],
  });
  expect(
    await renderStandardDiagram({ source: "sequenceDiagram\n A->>B: ok" }),
  ).toMatchObject({ ok: false, diagnostics: [{ code: "engine-unavailable" }] });
});

test("公開チャートの宣言と公式の別名は同じ印刷プロファイルを使う", () => {
  for (const family of ["xychart", "sankey", "packet", "treemap"] as const) {
    expect(standardDiagramType(`${family}\n`)).toBe(`${family}-beta`);
    expect(standardDiagramType(`${family}-beta\n`)).toBe(`${family}-beta`);
  }
  expect(standardDiagramType("kanban\n")).toBe("kanban");
  expect(standardDiagramType("radar-beta\n")).toBe("radar-beta");
  expect(standardDiagramType("radar\n")).toBeUndefined();
});

test("cancellation and unreasonable inputs are explicit", async () => {
  expect(
    await renderStandardDiagram({
      source: "classDiagram",
      signal: AbortSignal.abort(),
    }),
  ).toMatchObject({ ok: false, diagnostics: [{ code: "aborted" }] });
  expect(
    await renderStandardDiagram({ source: "x".repeat(20000) }),
  ).toMatchObject({ ok: false, diagnostics: [{ code: "source-length" }] });
});
