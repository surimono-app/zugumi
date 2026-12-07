import { expect, test } from "bun:test";
import {
  paperPreset,
  renderDiagram,
  renderStandardDiagram,
} from "../src/index";
import type { StandardDiagramRequest } from "../src/standard-diagram";

const source =
  "sequenceDiagram\nparticipant A\nparticipant B\nA->>B: Captured source";

test.each([renderDiagram, renderStandardDiagram])(
  "the public renderer reads its original manuscript once: %s",
  async (render) => {
    let reads = 0;
    const result = await render({
      get source() {
        if (++reads > 1) throw new Error("The manuscript was read again");
        return source;
      },
      availableFonts: ["Noto Sans CJK JP"],
    });
    expect(reads).toBe(1);
    expect(result).toMatchObject({
      ok: false,
      diagnostics: [{ code: "engine-unavailable", path: "mermaid" }],
    });
    if (render === renderDiagram)
      expect(result).toHaveProperty("source", source);
  },
);

test("an unreadable manuscript returns a structured source diagnostic", async () => {
  expect(
    await renderDiagram({
      get source(): string {
        throw new Error("Host manuscript is unavailable");
      },
    }),
  ).toMatchObject({
    ok: false,
    source: "",
    diagnostics: [{ code: "request.invalid", path: "source" }],
  });
});

test.each([
  ["signal", new AbortController().signal, null],
  ["fontFamily", "Noto Sans CJK JP", Symbol("changed family")],
  ["paper", paperPreset("A5"), null],
  ["paperFit", "auto", "changed fit"],
  ["minFontSizePt", 8, Infinity],
  ["nativeOrientation", "preserve", "changed orientation"],
] as const)(
  "the direct renderer validates and queues the same captured %s value",
  async (key, initial, changed) => {
    let reads = 0;
    const request = { source };
    Object.defineProperty(request, key, {
      get() {
        return ++reads === 1 ? initial : changed;
      },
    });
    const result = await renderStandardDiagram(
      request as StandardDiagramRequest,
    );
    expect(reads).toBe(1);
    expect(result).toMatchObject({
      ok: false,
      diagnostics: [{ code: "engine-unavailable", path: "mermaid" }],
    });
  },
);
