import { expect, test } from "bun:test";
import type { DiagramRequest } from "../src/contract";
import { renderDiagram, renderStandardDiagram } from "../src/index";
import { snapshotRequest } from "../src/request";
import type { StandardDiagramRequest } from "../src/standard-diagram";

const source =
  "erDiagram\ndirection LR\nA ||--o{ B : owns\nA {\n string id PK\n}\nB {\n string id FK\n}";

test.each([null, false, 1, "auto", "compact", [], {}])(
  "invalid ER rank policies fail before provider access: %j",
  async (erRankPolicy) => {
    for (const render of [renderDiagram, renderStandardDiagram]) {
      const result = await render({
        source,
        erRankPolicy,
      } as unknown as DiagramRequest & StandardDiagramRequest);
      expect(result).toMatchObject({
        ok: false,
        diagnostics: [{ code: "request.invalid", path: "erRankPolicy" }],
      });
    }
  },
);

test("the ER policy is captured once before asynchronous rendering", () => {
  let reads = 0;
  const request = {
    source,
    get erRankPolicy() {
      reads++;
      return reads === 1 ? "separate" : "staggered";
    },
  } as DiagramRequest;
  const captured = snapshotRequest(request, source);
  expect(reads).toBe(1);
  expect(captured).toHaveProperty("erRankPolicy", "separate");
});

test("explicit separate policy preserves the direct renderer provider boundary", async () => {
  let reads = 0;
  const result = await renderStandardDiagram({
    source,
    get erRankPolicy() {
      reads++;
      return reads === 1 ? "separate" : "staggered";
    },
  } as StandardDiagramRequest);
  expect(reads).toBe(1);
  expect(result).toMatchObject({
    ok: false,
    diagnostics: [{ code: "engine-unavailable", path: "mermaid" }],
  });
});

test.each([
  { source: "flowchart LR\nA-->B" },
  { source: "sequenceDiagram\nA->>B: Work" },
  { source, engine: "mermaid" },
  { source, engine: "beautiful" },
])(
  "staggered ER policy is rejected outside the print ER adapter: %j",
  async (extra) => {
    const result = await renderDiagram({
      ...extra,
      erRankPolicy: "staggered",
      availableFonts: ["Noto Sans CJK JP"],
    } as DiagramRequest);
    expect(result).toMatchObject({
      ok: false,
      diagnostics: [
        { code: "er-rank-policy-unsupported", path: "erRankPolicy" },
      ],
    });
  },
);

test("staggered ranks cannot silently combine with automatic direction changes", async () => {
  const result = await renderDiagram({
    source,
    erRankPolicy: "staggered",
    nativeOrientation: "auto",
    availableFonts: ["Noto Sans CJK JP"],
  } as DiagramRequest);
  expect(result).toMatchObject({
    ok: false,
    diagnostics: [{ code: "request.invalid", path: "erRankPolicy" }],
  });
});

test("the direct reference renderer rejects the print-only staggered policy", async () => {
  const result = await renderStandardDiagram({
    source,
    erRankPolicy: "staggered",
  } as StandardDiagramRequest);
  expect(result).toMatchObject({
    ok: false,
    diagnostics: [{ code: "er-rank-policy-unsupported", path: "erRankPolicy" }],
  });
});

for (const erRankPolicy of ["staggered", "staggered-continuation"] as const) {
  test(`${erRankPolicy} preserves the print ER and direction boundaries`, async () => {
    for (const extra of [
      { source: "flowchart LR\nA-->B" },
      { source: "sequenceDiagram\nA->>B: Work" },
      { source, engine: "mermaid" },
      { source, engine: "beautiful" },
    ]) {
      expect(
        await renderDiagram({ ...extra, erRankPolicy } as DiagramRequest),
      ).toMatchObject({
        ok: false,
        diagnostics: [
          { code: "er-rank-policy-unsupported", path: "erRankPolicy" },
        ],
      });
    }
    expect(
      await renderDiagram({ source, erRankPolicy, nativeOrientation: "auto" }),
    ).toMatchObject({
      ok: false,
      diagnostics: [{ code: "request.invalid", path: "erRankPolicy" }],
    });
    expect(await renderStandardDiagram({ source, erRankPolicy })).toMatchObject(
      {
        ok: false,
        diagnostics: [
          { code: "er-rank-policy-unsupported", path: "erRankPolicy" },
        ],
      },
    );
  });
}

test("the continuation request is snapshotted before asynchronous work", () => {
  let reads = 0;
  const captured = snapshotRequest(
    {
      source,
      get erRankPolicy() {
        reads++;
        return reads === 1 ? "staggered-continuation" : "separate";
      },
    },
    source,
  );
  expect(reads).toBe(1);
  expect(captured.erRankPolicy).toBe("staggered-continuation");
});
