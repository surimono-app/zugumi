import { describe, expect, test } from "bun:test";
import type { MermaidInstance } from "../src/engines/types";
import { renderDiagram, renderStandardDiagram } from "../src/index";

const source = "sequenceDiagram\nA->>B: Provider boundary";

/** Exercise the real adapter up to a provider failure, before SVG measurement. */
function hostDocument() {
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, "document");
  let removed = 0;
  Object.defineProperty(globalThis, "document", {
    configurable: true,
    value: {
      body: { append() {} },
      createElement() {
        return {
          style: { cssText: "" },
          remove() {
            removed += 1;
          },
        };
      },
    },
  });
  return {
    get removed() {
      return removed;
    },
    restore() {
      if (descriptor) Object.defineProperty(globalThis, "document", descriptor);
      else Reflect.deleteProperty(globalThis, "document");
    },
  };
}

describe("Native provider errors preserve the fallback contract", () => {
  test.each(["initialize", "render"] as const)(
    "%s failures are engine errors, not manuscript syntax errors",
    async (stage) => {
      const document = hostDocument();
      const parsed: string[] = [];
      const rendered: string[] = [];
      const api: MermaidInstance = {
        initialize() {
          if (stage === "initialize") throw new Error("Provider unavailable");
        },
        async parse(value) {
          parsed.push(value);
          return true;
        },
        async render(_id, value) {
          rendered.push(value);
          throw new Error("Provider unavailable");
        },
      };
      try {
        expect(await renderStandardDiagram({ source, mermaid: api })).toEqual({
          ok: false,
          diagnostics: [
            {
              code: "engine-error",
              path: "engine",
              message: "Provider unavailable",
            },
          ],
        });
        expect(parsed).toEqual(stage === "render" ? [source] : []);
        expect(rendered).toEqual(stage === "render" ? [source] : []);
        expect(document.removed).toBe(1);
      } finally {
        document.restore();
      }
    },
  );

  test.each(["view", "proof"] as const)(
    "%s mode applies its engine policy after a native provider failure",
    async (mode) => {
      const document = hostDocument();
      let initialized = 0;
      const parsed: string[] = [];
      const api: MermaidInstance = {
        initialize() {
          if (++initialized === 1) throw new Error("Provider unavailable");
        },
        async parse(value) {
          parsed.push(value);
          throw new Error("Fallback parser reached");
        },
        async render() {
          throw new Error("A rejected parse must not render");
        },
      };
      try {
        const result = await renderDiagram({
          source,
          mermaid: api,
          engine: "print",
          fallbacks: ["mermaid"],
          mode,
          availableFonts: ["Noto Sans CJK JP"],
        });
        expect(result.ok).toBe(false);
        expect(result.source).toBe(source);
        expect(
          result.diagnostics.map(({ code, path, engine }) => ({
            code,
            path,
            engine,
          })),
        ).toEqual([
          { code: "engine-error", path: "engine", engine: "print" },
          ...(mode === "view"
            ? [
                {
                  code: "syntax-error",
                  path: "source",
                  engine: "mermaid" as const,
                },
              ]
            : []),
        ]);
        expect(initialized).toBe(mode === "view" ? 2 : 1);
        expect(parsed).toEqual(mode === "view" ? [source] : []);
      } finally {
        document.restore();
      }
    },
  );

  test.each([
    ["false", "syntax-error", "source"],
    ["rejection", "syntax-error", "source"],
    ["limit", "source-edge-limit", "source.edges"],
  ] as const)(
    "a parser %s remains a source error and stops native substitution",
    async (kind, code, path) => {
      const document = hostDocument();
      let initialized = 0;
      let rendered = 0;
      const api: MermaidInstance = {
        initialize() {
          initialized += 1;
        },
        async parse() {
          if (kind === "false") return false;
          throw new Error(
            kind === "limit"
              ? "Edge limit exceeded. 501 edges found, but the limit is 500."
              : "Unexpected source token",
          );
        },
        async render() {
          rendered += 1;
          throw new Error("A rejected parse must not render");
        },
      };
      try {
        const result = await renderDiagram({
          source,
          mermaid: api,
          engine: "print",
          fallbacks: ["mermaid"],
          mode: "view",
          availableFonts: ["Noto Sans CJK JP"],
        });
        expect(result).toMatchObject({
          ok: false,
          source,
          diagnostics: [{ code, path, engine: "print" }],
        });
        expect(result.diagnostics).toHaveLength(1);
        expect(initialized).toBe(1);
        expect(rendered).toBe(0);
      } finally {
        document.restore();
      }
    },
  );

  test("cancellation wins over a simultaneous parser rejection", async () => {
    const document = hostDocument();
    const controller = new AbortController();
    const api: MermaidInstance = {
      initialize() {},
      async parse() {
        controller.abort();
        throw new Error("Parser stopped after cancellation");
      },
      async render() {
        throw new Error("A cancelled parse must not render");
      },
    };
    try {
      expect(
        await renderStandardDiagram({
          source,
          mermaid: api,
          signal: controller.signal,
        }),
      ).toMatchObject({
        ok: false,
        diagnostics: [{ code: "aborted", path: "signal" }],
      });
    } finally {
      document.restore();
    }
  });
});
