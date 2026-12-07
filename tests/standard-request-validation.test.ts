import { expect, test } from "bun:test";
import type { MermaidInstance } from "../src/engines/types";
import {
  renderStandardDiagram,
  type StandardDiagramRequest,
} from "../src/standard-diagram";

const source = "sequenceDiagram\nA->>B: Request validation";

test.each([null, true, "cancel", {}, { aborted: false }])(
  "the direct renderer rejects a malformed signal before accessing its provider: %j",
  async (signal) => {
    let providerAccesses = 0;
    const mermaid = new Proxy({} as MermaidInstance, {
      get() {
        providerAccesses += 1;
        return undefined;
      },
    });
    const result = await renderStandardDiagram({
      source,
      mermaid,
      signal: signal as unknown as AbortSignal,
    });
    expect(result).toMatchObject({
      ok: false,
      diagnostics: [{ code: "request.invalid", path: "signal" }],
    });
    expect(providerAccesses).toBe(0);
  },
);

test.each([NaN, Infinity, -Infinity, 0, 6.99, 12.01, "8", null])(
  "the direct renderer rejects an invalid body-size floor before provider access: %j",
  async (minFontSizePt) => {
    const result = await renderStandardDiagram({
      source,
      minFontSizePt: minFontSizePt as number,
    });
    expect(result).toMatchObject({
      ok: false,
      diagnostics: [{ code: "request.invalid", path: "minFontSizePt" }],
    });
  },
);

test.each([undefined, 7, 8.25, 12])(
  "a valid direct-renderer floor reaches the provider boundary: %s",
  async (minFontSizePt) => {
    const request: StandardDiagramRequest = {
      source,
      signal: new AbortController().signal,
      minFontSizePt,
    };
    expect(await renderStandardDiagram(request)).toMatchObject({
      ok: false,
      diagnostics: [{ code: "engine-unavailable", path: "mermaid" }],
    });
  },
);

test("a malformed direct-renderer signal cannot start queued provider work", async () => {
  // The earlier implementation returned an engine error from abortable while
  // leaving an already-enqueued provider transaction running in the background.
  // Isolate the host document and provider to observe that external side effect.
  const module = new URL("../src/standard-diagram.ts", import.meta.url)
    .pathname;
  const script = `
    import { renderStandardDiagram } from ${JSON.stringify(module)};
    const calls = [];
    let holders = 0;
    globalThis.document = {
      body: { append() { holders++; } },
      createElement() { return { style: {}, remove() { holders--; } }; },
    };
    const mermaid = {
      initialize() { calls.push("initialize"); },
      async parse() { calls.push("parse"); throw new Error("Provider boundary"); },
      async render() { calls.push("render"); throw new Error("Unexpected render"); },
    };
    const result = await renderStandardDiagram({
      source: ${JSON.stringify(source)}, mermaid, signal: { aborted: false },
    });
    await new Promise((done) => setTimeout(done, 10));
    console.log(JSON.stringify({ result, calls, holders }));
  `;
  const child = Bun.spawn([process.execPath, "-e", script], {
    stdout: "pipe",
    stderr: "pipe",
  });
  const [status, output, errors] = await Promise.all([
    child.exited,
    new Response(child.stdout).text(),
    new Response(child.stderr).text(),
  ]);
  expect(status).toBe(0);
  expect(errors).toBe("");
  expect(JSON.parse(output)).toMatchObject({
    result: {
      ok: false,
      diagnostics: [{ code: "request.invalid", path: "signal" }],
    },
    calls: [],
    holders: 0,
  });
});
