import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import vm from "node:vm";

test("CSSで同じ大文字小文字の書体名は収録表・埋込・単独SVGで同じ書体になる", async () => {
  const canonical = "Noto Sans CJK JP";
  const authored = "noto sans cjk jp";
  const page = vm.createContext({
    document: { fonts: { add() {} } },
    FontFace: class {
      async load() {
        return this;
      }
    },
    Node: { TEXT_NODE: 3 },
    atob,
    Zugumi: {
      async localFontNames() {
        return [];
      },
    },
    ZugumiPreviewFontData: {
      faces: [{ family: canonical, woff: "AA==" }],
      codepoints: ["観".codePointAt(0)],
      license: "Test font",
    },
  });
  const source = new URL("../comparison/fonts.js", import.meta.url);
  vm.runInContext(readFileSync(source, "utf8"), page);
  const fonts = page.ZugumiPreviewFonts;
  await fonts.ready;
  const text = {
    childNodes: [{ nodeType: 3, textContent: "観" }],
    closest() {
      return {
        getAttribute: (key: string) =>
          key === "font-family" ? authored : "node",
      };
    },
  };
  const root = { querySelectorAll: () => [text] };
  const inventory = fonts.exportFonts(root, { node: canonical });
  expect(inventory.embedded).toEqual([canonical]);
  expect(inventory.local).toEqual([]);
  expect(await fonts.checkGlyphs(authored, "観")).toBe(true);
  expect(await fonts.checkGlyphs(authored, "𠮷")).toBe(false);
  const svg = `<svg><text font-family="${authored}">観</text></svg>`;
  expect(fonts.standalone(svg, { node: canonical }, root, inventory)).toContain(
    `@font-face{font-family:"${canonical}"`,
  );
});

test("local()で同名の書体が見つかっても字形が欠ければ同梱版を使用する", async () => {
  const family = "Noto Serif CJK JP";
  const loaded: string[] = [];
  const page = vm.createContext({
    document: {
      fonts: {
        add(face: { family: string }) {
          loaded.push(face.family);
        },
      },
    },
    FontFace: class {
      constructor(public family: string) {}
      async load() {
        return this;
      }
    },
    atob,
    Zugumi: {
      async localFontNames() {
        return [family];
      },
      async browserGlyphCoverage() {
        return (_name: string, text: string) => !text.includes("春");
      },
    },
    ZugumiPreviewFontData: {
      faces: [{ family, woff: "AA==" }],
      codepoints: Array.from("春号の企画", (c) => c.codePointAt(0)),
      license: "Test",
    },
  });
  vm.runInContext(
    readFileSync(new URL("../comparison/fonts.js", import.meta.url), "utf8"),
    page,
  );
  await page.ZugumiPreviewFonts.ready;
  expect(loaded).toEqual([family]);
  expect(await page.ZugumiPreviewFonts.checkGlyphs(family, "春号の企画")).toBe(
    true,
  );
  expect(await page.ZugumiPreviewFonts.checkGlyphs(family, "𠮷")).toBe(false);
});

test("WOFF2が改名されていても展開可能な環境ではファイル内の正しい書体名を選ぶ", async () => {
  const { brotliDecompressSync } = await import("node:zlib");
  // Use the runtime's actual Brotli implementation for browsers exposing the
  // same transform stream; browser checks also cover the explicit-name path.
  class BrotliStream extends TransformStream<Uint8Array, Uint8Array> {
    constructor(method: string) {
      expect(method).toBe("brotli");
      const chunks: Uint8Array[] = [];
      super({
        transform(bytes) {
          chunks.push(bytes);
        },
        flush(control) {
          control.enqueue(brotliDecompressSync(Buffer.concat(chunks)));
        },
      });
    }
  }
  const page = vm.createContext({
    document: {},
    FontFace: class {},
    Blob,
    TextDecoder,
    DecompressionStream: BrotliStream,
    atob,
    Zugumi: {
      async localFontNames() {
        return [];
      },
      async registerDiagramFont({ family }: { family: string }) {
        return { family, dispose() {} };
      },
    },
    ZugumiPreviewFontData: { faces: [], codepoints: [], license: "" },
  });
  vm.runInContext(
    readFileSync(new URL("../comparison/fonts.js", import.meta.url), "utf8"),
    page,
  );
  const path = new URL(
    "../evidence/rc8/fonts/surimono-font-demo.woff2",
    import.meta.url,
  );
  const result = await page.ZugumiPreviewFonts.openFile({
    name: "unrelated.woff2",
    arrayBuffer: () => Bun.file(path).arrayBuffer(),
  });
  expect(result.family).toBe("Noto Sans Mono CJK JP");
  await page.ZugumiPreviewFonts.ready;
});

test("設定を切り替えた後に古いファイルが読み終わっても直前の書体を保つ", async () => {
  const removed: string[] = [];
  let resume!: () => void;
  let notify!: () => void;
  const started = new Promise<void>((resolve) => {
    notify = resolve;
  });
  const gate = new Promise<void>((resolve) => {
    resume = resolve;
  });
  const page = vm.createContext({
    document: {},
    FontFace: class {},
    atob,
    Zugumi: {
      async localFontNames() {
        return [];
      },
      async registerDiagramFont({ family }: { family: string }) {
        if (family.endsWith(" 2")) {
          notify();
          await gate;
        }
        return {
          family,
          dispose() {
            removed.push(family);
          },
        };
      },
    },
    ZugumiPreviewFontData: { faces: [], codepoints: [], license: "" },
  });
  vm.runInContext(
    readFileSync(new URL("../comparison/fonts.js", import.meta.url), "utf8"),
    page,
  );
  const api = page.ZugumiPreviewFonts;
  const file = {
    arrayBuffer: async () => Uint8Array.of(119, 79, 70, 70).buffer,
  };
  await api.openFile(file, "元の書体");
  const reading = api.openFile(file, "変更前に選んだ書体");
  await started;
  api.cancelFileLoad();
  resume();
  await expect(reading).rejects.toThrow("あとから選んだ書体");
  expect(api.fileFamily).toBe("元の書体");
  expect(removed).toEqual(["Zugumi User Face 2"]);
});
