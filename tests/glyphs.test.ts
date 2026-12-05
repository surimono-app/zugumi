import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { type FontLabel, planFontsForLabels } from "../src/theme/glyphs.ts";
import { resolveTheme } from "../src/theme/index.ts";

const input = {
  schemaVersion: 1,
  id: "faces",
  version: "1",
  fonts: {
    node: ["Latin", "Japanese"],
    edge: ["Japanese"],
    group: ["Japanese"],
  },
  requiredProperties: ["fonts.node"],
};
const resolved = resolveTheme(input);
if (!resolved.ok) throw new Error("fixture");
const base = {
  theme: resolved.value,
  fonts: { node: "Latin", edge: "Japanese", group: "Japanese" },
  availableFonts: ["Latin", "Japanese"],
  sourceStyles: [],
  mode: "proof" as const,
  allowFallback: false,
  checkGlyphs: (family: string, text: string) =>
    family === "Japanese" || !/[^\x20-\x7e]/u.test(text),
};
const node: FontLabel = {
  role: "node",
  target: "A",
  family: "Latin",
  text: "A日",
};
const second: FontLabel = {
  role: "node",
  target: "B",
  family: "Latin",
  text: "OK",
};

describe("実際のラベルのグリフ被覆", () => {
  it("利用可能な欧文書体を必須とし、未収録の日本語を校正に通さない", async () => {
    const r = await planFontsForLabels([node, second], base);
    assert.ok(!r.ok);
    assert.equal(r.diagnostics[0].code, "font.glyph-missing");
    assert.equal(r.diagnostics[0].path, "nodes.A.font-family");
    assert.equal(r.diagnostics[0].expected, "Latin");
    assert.match(r.diagnostics[0].message, /日/);
  });
  it("明示的に許可された閲覧で実グリフを持つ書体に役割全体を置換する", async () => {
    const view = { ...base, mode: "view" as const, allowFallback: true };
    const r = await planFontsForLabels([node, second], view);
    assert.ok(r.ok && r.value.changed);
    assert.equal(r.value.fonts.node, "Japanese");
    assert.deepEqual(r.value.overrides, []);
    assert.equal(r.value.diagnostics[0].actual, "Japanese");
    const repeated = await planFontsForLabels(
      [
        { ...node, family: "Japanese" },
        { ...second, family: "Japanese" },
      ],
      { ...view, fonts: r.value.fonts },
    );
    assert.ok(repeated.ok && !repeated.value.changed);
    assert.ok(
      !(
        await planFontsForLabels([node], { ...view, availableFonts: ["Latin"] })
      ).ok,
    );
  });
  it("原文で指定した書体の欠落は該当ノードだけを置換する", async () => {
    const o = {
      ...base,
      fonts: { ...base.fonts, node: "Japanese" },
      mode: "view" as const,
      allowFallback: true,
      sourceStyles: [{ target: "A", property: "font-family", value: "Latin" }],
    };
    const r = await planFontsForLabels(
      [node, { ...second, family: "Japanese" }],
      o,
    );
    assert.ok(r.ok);
    assert.deepEqual(r.value.overrides, [
      {
        target: "A",
        targetRole: "node",
        property: "font-family",
        value: "Japanese",
      },
    ]);
    assert.equal(r.value.fonts.node, "Japanese");
  });
  it("文字全体に対応する候補を選び、1箇所だけの検査では置き換えない", async () => {
    const r = await planFontsForLabels([node, { ...second, text: "Ω" }], {
      ...base,
      mode: "view",
      allowFallback: true,
      checkGlyphs: (face, text) =>
        face === "Latin" ? !text.includes("日") : !text.includes("Ω"),
    });
    assert.ok(!r.ok);
  });
  it("ホストの字形照合が失敗した場合は未確認を診断", async () => {
    const r = await planFontsForLabels([node], {
      ...base,
      checkGlyphs: () => {
        throw new Error("font service offline");
      },
    });
    assert.ok(!r.ok);
    assert.equal(r.diagnostics[0].code, "font.coverage-unavailable");
  });
});
