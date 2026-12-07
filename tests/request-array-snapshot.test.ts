import { expect, test } from "bun:test";
import type { DiagramRequest } from "../src/contract";
import { renderDiagram } from "../src/index";
import { resolveTheme } from "../src/theme";
import { resolveFonts } from "../src/theme/fonts";

const source = "flowchart LR\nA[Request] --> B[Render]";
const arrays = [
  ["fallbacks", "mermaid"],
  ["additionalFonts", "Noto Sans CJK JP"],
  ["allowThemeDifferences", "groupHeader"],
  ["availableFonts", "Noto Sans CJK JP"],
] as const;

test.each(arrays)(
  "%s captures each host array value once before validation and rendering",
  async (key, initial) => {
    let reads = 0;
    const values = [initial];
    Object.defineProperty(values, 0, {
      get() {
        reads += 1;
        return reads === 1 ? initial : Symbol("Changed host value");
      },
    });
    const result = await renderDiagram({
      source,
      availableFonts: ["Noto Sans CJK JP"],
      [key]: values,
    } as DiagramRequest);
    expect(reads).toBe(1);
    expect(result).toMatchObject({
      ok: false,
      source,
      diagnostics: [{ code: "engine-unavailable", path: "mermaid" }],
    });
  },
);

test.each(arrays)(
  "%s snapshots ignore an array's custom copy method",
  async (key, initial) => {
    const values = Object.assign([initial], {
      slice() {
        throw new Error("A host copy method must not run");
      },
    });
    expect(
      await renderDiagram({
        source,
        availableFonts: ["Noto Sans CJK JP"],
        [key]: values,
      } as DiagramRequest),
    ).toMatchObject({
      ok: false,
      diagnostics: [{ code: "engine-unavailable", path: "mermaid" }],
    });
  },
);

test.each(arrays)(
  "an unreadable %s entry returns a diagnostic before provider access",
  async (key, initial) => {
    const values = [initial];
    Object.defineProperty(values, 0, {
      get() {
        throw new Error("Host array value is unavailable");
      },
    });
    let providerReads = 0;
    const mermaid = new Proxy({} as NonNullable<DiagramRequest["mermaid"]>, {
      get() {
        providerReads += 1;
      },
    });
    const result = await renderDiagram({
      source,
      mermaid,
      availableFonts: ["Noto Sans CJK JP"],
      [key]: values,
    } as DiagramRequest);
    expect(result).toMatchObject({
      ok: false,
      source,
      diagnostics: [
        {
          code: key === "availableFonts" ? "font.inventory" : "request.invalid",
          path: key,
        },
      ],
    });
    expect(providerReads).toBe(0);
  },
);

test("direct font resolution uses the captured inventory instead of rereading host accessors", () => {
  const theme = resolveTheme();
  if (!theme.ok) throw new Error("The built-in theme must resolve");
  let reads = 0;
  const values = ["Noto Sans CJK JP"];
  Object.defineProperty(values, 0, {
    get() {
      return ++reads === 1 ? "Noto Sans CJK JP" : undefined;
    },
  });
  expect(resolveFonts(theme.value, values, "proof", false)).toMatchObject({
    ok: true,
    value: {
      fonts: {
        node: "Noto Sans CJK JP",
        edge: "Noto Sans CJK JP",
        group: "Noto Sans CJK JP",
      },
    },
  });
  expect(reads).toBe(1);
});

test("a fallback accessor cannot introduce an undeclared provider attempt", async () => {
  const module = new URL("../src/index.ts", import.meta.url).pathname;
  const script = `
    import { renderDiagram } from ${JSON.stringify(module)};
    let reads = 0, initializations = 0;
    const fallbacks = ["mermaid"];
    Object.defineProperty(fallbacks, 0, {
      get() { return ++reads === 1 ? "mermaid" : undefined; },
    });
    globalThis.document = {
      body: { append() {} },
      createElement() { return { style: {}, remove() {} }; },
    };
    const result = await renderDiagram({
      source: ${JSON.stringify(source)}, mode: "view", fallbacks,
      availableFonts: ["Noto Sans CJK JP"],
      mermaid: {
        initialize() { initializations++; throw new Error("Provider boundary"); },
        async parse() { return true; },
        async render() { throw new Error("Unexpected render"); },
        registerLayoutLoaders() {},
      },
    });
    console.log(JSON.stringify({ reads, initializations,
      engines: result.diagnostics.map(issue => issue.engine) }));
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
  expect(JSON.parse(output)).toEqual({
    reads: 1,
    initializations: 2,
    engines: ["print", "mermaid"],
  });
});
