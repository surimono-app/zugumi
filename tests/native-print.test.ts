import { expect, test } from "bun:test";
import * as Zugumi from "../src";
import { retainEstablishedErMidpointLayout } from "../src/native-print";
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

test("a printable previous ER layout is retained only for an applied source midpoint", async () => {
  const candidate = {
    id: "four-table vertical",
    ok: true,
    fits: true,
    diagnostics: [],
  };
  const previous = { ...candidate, id: "already printable horizontal" };
  let attempts = 0;
  const readPrevious = async () => {
    attempts++;
    return previous;
  };
  expect(
    await retainEstablishedErMidpointLayout(candidate, false, readPrevious),
  ).toBe(candidate);
  expect(attempts).toBe(0);
  expect(
    await retainEstablishedErMidpointLayout(candidate, true, readPrevious),
  ).toBe(previous);
  expect(attempts).toBe(1);
  const overflowCandidate = { ...candidate, fits: false };
  expect(
    await retainEstablishedErMidpointLayout(
      overflowCandidate,
      true,
      readPrevious,
    ),
  ).toBe(overflowCandidate);
  expect(attempts).toBe(1);
});

test("a failed, overflowing or illegible previous ER result cannot block a proved midpoint rescue", async () => {
  const candidate = {
    id: "rescued",
    ok: true,
    fits: true,
    diagnostics: [] as { code: string }[],
  };
  for (const previous of [
    { ...candidate, id: "unavailable", ok: false },
    { ...candidate, id: "too tall after fit", fits: false },
    {
      ...candidate,
      id: "too small after fit",
      diagnostics: [{ code: "paper.below-minimum" }],
    },
    {
      ...candidate,
      id: "clipped text",
      diagnostics: [{ code: "native-label-overflow" }],
    },
    {
      ...candidate,
      id: "contact",
      diagnostics: [{ code: "native-label-geometry" }],
    },
  ])
    expect(
      await retainEstablishedErMidpointLayout(
        candidate,
        true,
        async () => previous,
      ),
    ).toBe(candidate);
  const aborted = {
    ...candidate,
    ok: false,
    diagnostics: [{ code: "aborted" }],
  };
  expect(
    await retainEstablishedErMidpointLayout(
      candidate,
      true,
      async () => aborted,
    ),
  ).toBe(aborted);
});
