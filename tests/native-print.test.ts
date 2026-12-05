import { expect, test } from "bun:test";
import * as Zugumi from "../src";
import { standardDiagramType } from "../src/standard-diagram";

test("UML の class 宣言はフロー用のスタイル宣言として解釈しない", async () => {
  const source = "classDiagram\nclass Booking {\n  +confirm()\n}\n";
  for (const engine of ["print", "mermaid"] as const) {
    const result = await Zugumi.renderDiagram({
      source,
      engine,
      availableFonts: ["Noto Sans CJK JP"],
    });
    expect(result).toMatchObject({
      ok: false,
      source,
      diagnostics: [{ code: "engine-unavailable", path: "mermaid" }],
    });
  }
});

test("見本の認識とSDKの図種選択は同じ原稿宣言を使う", () => {
  const source = "%% zugumi: fit=auto\r\nstateDiagram-v2\n[*] --> Ready";
  expect(Zugumi.printDiagramType(source)).toBe("stateDiagram-v2");
  expect(Zugumi.printDiagramType("graph LR\n A-->B")).toBe("flowchart");
  expect(standardDiagramType("classDiagram-v2\nclass Price")).toBe(
    "classDiagram",
  );
  expect(standardDiagramType("gantt\n title 移行作業")).toBe("gantt");
  expect(standardDiagramType("unknown\n A-->B")).toBeUndefined();
});

test("非工程図は閲覧で許可された後続エンジンを試し、校正は指定方式に留まる", async () => {
  const source = "classDiagram\nclass Price";
  const request = {
    source,
    engine: "beautiful",
    fallbacks: ["print"],
    availableFonts: ["Noto Sans CJK JP"],
  } as const;
  const view = await Zugumi.renderDiagram({ ...request, mode: "view" });
  expect(view.diagnostics.map(({ code, engine }) => [code, engine])).toEqual([
    ["engine-diagram-unsupported", "beautiful"],
    ["engine-unavailable", "print"],
  ]);
  const proof = await Zugumi.renderDiagram({ ...request, mode: "proof" });
  expect(proof.diagnostics.map((d) => d.engine)).toEqual(["beautiful"]);
});
