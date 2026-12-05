import { describe, expect, test } from "bun:test";
import { withMermaidInstance } from "../src/engines/official";
import type { DiagramRequest, MermaidInstance } from "../src/index";
import {
  builtinThemes,
  renderDiagram,
  renderStandardDiagram,
} from "../src/index";

function deferred() {
  let resolve!: () => void;
  const promise = new Promise<void>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

/** Stop at the real adapter's parser boundary; no SVG measurements are mocked. */
function provider(failAtInitialization = false) {
  const sources: string[] = [];
  const configurations: Record<string, unknown>[] = [];
  const api: MermaidInstance = {
    initialize(config) {
      configurations.push(config as Record<string, unknown>);
      if (failAtInitialization) throw new Error("Provider unavailable");
    },
    async parse(source) {
      sources.push(source);
      throw new Error("Parser boundary reached");
    },
    async render() {
      throw new Error("A rejected parse must not render");
    },
    registerLayoutLoaders() {},
  };
  return { api, sources, configurations };
}

function delayedFonts(localFontsAvailable = true) {
  const loaded = deferred();
  const waiting = deferred();
  const descriptors = new Map(
    ["document", "FontFace"].map((key) => [
      key,
      Object.getOwnPropertyDescriptor(globalThis, key),
    ]),
  );
  class Face {
    constructor(
      readonly family: string,
      readonly source: string,
    ) {}
    async load() {
      if (this.source.includes("Zugumi-local-probe-"))
        throw new Error("Invented local font");
      waiting.resolve();
      await loaded.promise;
      if (!localFontsAvailable) throw new Error("No local font installed");
      return this;
    }
  }
  const doc = {
    body: { append() {} },
    createElement() {
      return { style: { cssText: "" }, remove() {} };
    },
  };
  for (const [key, value] of [
    ["document", doc],
    ["FontFace", Face],
  ] as const)
    Object.defineProperty(globalThis, key, {
      configurable: true,
      writable: true,
      value,
    });
  return {
    waiting: waiting.promise,
    release: loaded.resolve,
    restore() {
      loaded.resolve();
      for (const [key, descriptor] of descriptors) {
        if (descriptor) Object.defineProperty(globalThis, key, descriptor);
        else Reflect.deleteProperty(globalThis, key);
      }
    },
  };
}

const manuscript = "flowchart LR\nA[First manuscript] --> B[Print]";
const replacement = "flowchart LR\nX[Next manuscript] --> Y[Review]";
const theme = () => ({
  ...structuredClone(builtinThemes.sumikei),
  colors: { ink: "#202326" },
  fonts: {
    node: ["Host Alpha"],
    edge: ["Host Alpha"],
    group: ["Host Alpha"],
  },
});

describe("Request values belong to the call that submitted them", () => {
  test.each([manuscript, "sequenceDiagram\nA->>B: First manuscript"])(
    "source, provider and resolved theme survive later edits: %s",
    async (source) => {
      const fonts = delayedFonts();
      try {
        const first = provider();
        const second = provider();
        const selectedTheme = theme();
        const request: DiagramRequest = {
          source,
          mermaid: first.api,
          engine: "mermaid",
          theme: selectedTheme,
        };
        const pending = renderDiagram(request);
        await fonts.waiting;
        request.source = replacement;
        request.mermaid = second.api;
        selectedTheme.fonts.node[0] = "Host Beta";
        selectedTheme.colors.ink = "#ff0000";
        fonts.release();
        const result = await pending;
        expect(first.sources).toEqual([source]);
        expect(second.sources).toEqual([]);
        expect(first.configurations[0].fontFamily).toBe('"Host Alpha"');
        expect(first.configurations[0].themeVariables).toMatchObject({
          primaryTextColor: "#202326",
        });
        expect(result.source).toBe(source);
        expect(result.diagnostics[0].code).toBe("syntax-error");
        expect(request.source).toBe(replacement);
        expect(selectedTheme.fonts.node).toEqual(["Host Beta"]);
      } finally {
        fonts.restore();
      }
    },
  );

  test("a fallback array cannot change an already submitted engine policy", async () => {
    const fonts = delayedFonts();
    try {
      const renderer = provider(true);
      const fallbacks: NonNullable<DiagramRequest["fallbacks"]>[number][] = [
        "print",
      ];
      const pending = renderDiagram({
        source: manuscript,
        mermaid: renderer.api,
        engine: "mermaid",
        mode: "view",
        theme: theme(),
        fallbacks,
      });
      await fonts.waiting;
      fallbacks.splice(0, 1, "mermaid");
      fonts.release();
      const result = await pending;
      expect(result.ok).toBe(false);
      expect(result.diagnostics.map((issue) => issue.engine)).toEqual([
        "mermaid",
        "print",
      ]);
    } finally {
      fonts.restore();
    }
  });

  test("a loaded-font inventory is captured before local discovery finishes", async () => {
    const fonts = delayedFonts(false);
    try {
      const renderer = provider();
      const inventory = ["Host Alpha"];
      const pending = renderDiagram({
        source: manuscript,
        mermaid: renderer.api,
        engine: "mermaid",
        theme: theme(),
        additionalFonts: inventory,
      });
      await fonts.waiting;
      inventory.splice(0, 1, "Host Beta");
      fonts.release();
      const result = await pending;
      expect(renderer.sources).toEqual([manuscript]);
      expect(result.diagnostics[0].code).toBe("syntax-error");
      expect(inventory).toEqual(["Host Beta"]);
    } finally {
      fonts.restore();
    }
  });

  test("a replacement signal cannot cancel the original call", async () => {
    const fonts = delayedFonts();
    try {
      const renderer = provider();
      const original = new AbortController();
      const replacementSignal = new AbortController();
      const request: DiagramRequest = {
        source: manuscript,
        mermaid: renderer.api,
        engine: "mermaid",
        theme: theme(),
        signal: original.signal,
      };
      const pending = renderDiagram(request);
      await fonts.waiting;
      request.signal = replacementSignal.signal;
      replacementSignal.abort();
      fonts.release();
      const result = await pending;
      expect(renderer.sources).toEqual([manuscript]);
      expect(result.diagnostics[0].code).toBe("syntax-error");
    } finally {
      fonts.restore();
    }
  });

  test("the original signal remains live after a request snapshot", async () => {
    const fonts = delayedFonts();
    try {
      const renderer = provider();
      const original = new AbortController();
      const request: DiagramRequest = {
        source: manuscript,
        mermaid: renderer.api,
        engine: "mermaid",
        theme: theme(),
        signal: original.signal,
      };
      const pending = renderDiagram(request);
      await fonts.waiting;
      request.signal = new AbortController().signal;
      original.abort();
      const result = await pending;
      expect(renderer.sources).toEqual([]);
      expect(result.source).toBe(manuscript);
      expect(result.diagnostics[0].code).toBe("aborted");
    } finally {
      fonts.restore();
    }
  });

  test("the direct native API preserves its queued font and signal", async () => {
    const fonts = delayedFonts();
    const queue = deferred();
    try {
      const renderer = provider();
      const previous = withMermaidInstance(renderer.api, () => queue.promise);
      const replacementSignal = new AbortController();
      const request = {
        source: "sequenceDiagram\nA->>B: Queued manuscript",
        mermaid: renderer.api,
        fontFamily: "Host Alpha",
        signal: new AbortController().signal,
      };
      const pending = renderStandardDiagram(request);
      request.source = replacement;
      request.fontFamily = "Host Beta";
      request.signal = replacementSignal.signal;
      replacementSignal.abort();
      queue.resolve();
      await previous;
      const result = await pending;
      expect(renderer.sources).toEqual([
        "sequenceDiagram\nA->>B: Queued manuscript",
      ]);
      expect(renderer.configurations[0].fontFamily).toBe("Host Alpha");
      if (result.ok) throw new Error("The test provider must reject its parse");
      expect(result.diagnostics[0].code).toBe("syntax-error");
    } finally {
      queue.resolve();
      fonts.restore();
    }
  });
});
