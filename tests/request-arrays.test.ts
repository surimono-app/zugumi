import { expect, test } from "bun:test";
import type { DiagramRequest } from "../src/contract";
import { renderDiagram } from "../src/index";
import { resolveTheme } from "../src/theme";
import { resolveFonts } from "../src/theme/fonts";

const source = "flowchart LR\nA[Request] --> B[Render]";

test.each(["additionalFonts", "fallbacks", "allowThemeDifferences"] as const)(
  "a missing %s entry receives its request diagnostic",
  async (key) => {
    const result = await renderDiagram({
      source,
      availableFonts: ["Noto Sans CJK JP"],
      [key]: Array(1),
    });
    expect(result).toMatchObject({
      ok: false,
      source,
      diagnostics: [{ code: "request.invalid", path: key }],
    });
  },
);

test("a sparse host font inventory is diagnosed without a Map construction failure", async () => {
  expect(
    await renderDiagram({ source, availableFonts: Array(1) }),
  ).toMatchObject({
    ok: false,
    source,
    diagnostics: [{ code: "font.inventory", path: "availableFonts" }],
  });
  const theme = resolveTheme();
  if (!theme.ok) throw new Error("The built-in theme must resolve");
  expect(resolveFonts(theme.value, Array(1), "proof", false)).toMatchObject({
    ok: false,
    diagnostics: [{ code: "font.inventory", path: "availableFonts" }],
  });
});

test("a sparse fallback policy cannot invoke an undeclared engine", async () => {
  const module = new URL("../src/index.ts", import.meta.url).pathname;
  const script = `
    import { renderDiagram } from ${JSON.stringify(module)};
    let initializations = 0;
    globalThis.document = {
      body: { append() {} },
      createElement() { return { style: {}, remove() {} }; },
    };
    const result = await renderDiagram({
      source: ${JSON.stringify(source)}, mode: "view", fallbacks: Array(1),
      availableFonts: ["Noto Sans CJK JP"],
      mermaid: {
        initialize() { initializations++; throw new Error("Provider unavailable"); },
        async parse() { return true; },
        async render() { throw new Error("Unexpected render"); },
        registerLayoutLoaders() {},
      },
    });
    console.log(JSON.stringify({ result, initializations }));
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
      diagnostics: [{ code: "request.invalid", path: "fallbacks" }],
    },
    initializations: 0,
  });
});

test("unrelated array properties cannot hide a missing policy entry", async () => {
  const fallbacks = Object.assign(Array(2), {
    0: "mermaid",
    description: "This property is not a fallback engine",
  });
  expect(await renderDiagram({ source, fallbacks })).toMatchObject({
    ok: false,
    diagnostics: [{ code: "request.invalid", path: "fallbacks" }],
  });
});

test("a large sparse policy is rejected without traversing its declared length", async () => {
  expect(
    await renderDiagram({ source, fallbacks: Array(1_000_000_000) }),
  ).toMatchObject({
    ok: false,
    diagnostics: [{ code: "request.invalid", path: "fallbacks" }],
  });
});

test("fully specified arrays retain the normal font and provider decisions", async () => {
  const request: DiagramRequest = {
    source,
    availableFonts: ["Noto Sans CJK JP"],
    additionalFonts: [],
    fallbacks: ["mermaid"],
    allowThemeDifferences: [],
  };
  expect(await renderDiagram(request)).toMatchObject({
    ok: false,
    diagnostics: [{ code: "engine-unavailable", path: "mermaid" }],
  });
});
