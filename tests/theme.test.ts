import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import {
  builtinThemes,
  resolveFonts,
  resolveStyles,
  resolveTheme,
} from "../src/theme/index.ts";

const minimum = { schemaVersion: 1, id: "小波-press", version: "2026.12" };
const installed = ["Noto Sans CJK JP", "Noto Serif CJK JP"];

describe("外部テーマと付属テーマ（ZG-01・10）", () => {
  it("最小JSONとオブジェクトは同じ既定値を得る", () => {
    const json = resolveTheme(JSON.stringify(minimum));
    assert.deepEqual(json, resolveTheme(minimum));
    assert.ok(json.ok);
    assert.equal(json.value.sizes.rulePt, 0.5);
    assert.deepEqual(json.value.minimums, { edgePt: 7.5, rulePt: 0.5 });
    assert.deepEqual(json.value.requiredProperties, []);
  });
  it("全テーマを同じ入口で検証し、値や書体リストを共有しない", () => {
    const external = readFileSync(
      new URL("../fixtures/themes/shiokaze.json", import.meta.url),
      "utf8",
    );
    const themes = [...Object.values(builtinThemes), external].map(
      resolveTheme,
    );
    assert.equal(themes.length, 8);
    assert.deepEqual(
      themes.map((t) => t.ok && t.value.groupHeader),
      ["band", "outline", "tab", "tab", "band", "outline", "band", "band"],
    );
    const [ink, book, form] = themes;
    const sample = themes.at(-1);
    assert.ok(ink.ok && book.ok && form.ok && sample?.ok);
    assert.deepEqual(ink.value.sizes, {
      nodePt: 9,
      edgePt: 7.5,
      groupPt: 9,
      rulePt: 0.5,
      paddingPt: 4.5,
      edgePaddingPt: 2,
    });
    assert.match(book.value.fonts.node[0], /Serif/);
    assert.match(book.value.fonts.group[0], /Sans/);
    assert.equal(form.value.sizes.rulePt, 0.8);
    assert.equal(sample.value.id, "shiokaze");
    ink.value.fonts.node.splice(0, 1);
    const fresh = resolveTheme();
    assert.ok(fresh.ok);
    assert.equal(fresh.value.fonts.node[0], installed[0]);
  });
  it("JSON破損と未対応版を検出し、項目のパスを返す", () => {
    for (const [input, path] of [
      ["{", "$"],
      [null, "$"],
      [[], "$"],
      [{ ...minimum, schemaVersion: 2 }, "schemaVersion"],
      [{ id: "a", version: "1" }, "schemaVersion"],
      [{ schemaVersion: 1 }, "id"],
      [{ ...minimum, sizes: { nodePt: 0 } }, "sizes.nodePt"],
      [{ ...minimum, minimums: { edgePt: -1 } }, "minimums.edgePt"],
      [{ ...minimum, colors: { ink: "url(https://outside)" } }, "colors.ink"],
      [
        { ...minimum, fonts: { node: ["A", "font;fill:red"] } },
        "fonts.node[1]",
      ],
      [
        { ...minimum, requiredProperties: ["fonts.anywhere"] },
        "requiredProperties[0]",
      ],
      [{ ...minimum, shape: "rect" }, "shape"],
      [{ ...minimum, colors: { arrowhead: "none" } }, "colors.arrowhead"],
      [{ ...minimum, groupHeader: null }, "groupHeader"],
      [
        JSON.parse('{"schemaVersion":1,"id":"x","version":"1","__proto__":{}}'),
        "__proto__",
      ],
    ] as const) {
      const result = resolveTheme(input);
      assert.ok(!result.ok, JSON.stringify(input));
      assert.ok(
        result.diagnostics.some((d) => d.path === path),
        JSON.stringify(result),
      );
    }
  });
  it("継承、実行時アクセサ、疎配列をJSON値として扱わない", () => {
    const accessor = {
      ...minimum,
      get colors(): never {
        throw new Error("getter was invoked");
      },
    };
    const hidden = Object.create(minimum);
    for (const input of [
      accessor,
      hidden,
      { ...minimum, fonts: { node: Array(2) } },
    ]) {
      assert.equal(resolveTheme(input).ok, false);
    }
  });
  it("必須書体・許可された置換と実際の書体を区別する", () => {
    const theme = resolveTheme({
      ...minimum,
      fonts: { node: ["潮風明朝", ...installed] },
      requiredProperties: ["fonts.node"],
    });
    assert.ok(theme.ok);
    assert.ok(!resolveFonts(theme.value, installed, "proof", true).ok);
    assert.ok(!resolveFonts(theme.value, installed, "view", false).ok);
    const result = resolveFonts(theme.value, installed, "view", true);
    assert.ok(result.ok);
    assert.equal(result.value.fonts.node, installed[0]);
    assert.equal(result.value.diagnostics[0].path, "fonts.node");
    assert.equal(result.value.diagnostics[0].actual, installed[0]);
    assert.ok(!resolveFonts(theme.value, [], "view", true).ok);
  });
  it("原文の最終有効値と必須の指定が衝突した箇所、期待と実際を返す", () => {
    const theme = resolveTheme({
      ...minimum,
      colors: { paper: "#fff", ink: "#222" },
      requiredProperties: ["colors.paper"],
    });
    assert.ok(theme.ok);
    const override = {
      target: "校正",
      property: "fill",
      value: "#c08",
      location: "style 校正",
    };
    const proof = resolveStyles(theme.value, "proof", [override]);
    assert.ok(!proof.ok);
    assert.equal(proof.diagnostics[0].path, "colors.paper");
    assert.equal(proof.diagnostics[0].location, "style 校正");
    assert.equal(proof.diagnostics[0].expected, "#ffffff");
    assert.equal(proof.diagnostics[0].actual, "#c08");
    const view = resolveStyles(theme.value, "view", [override]);
    assert.ok(view.ok);
    assert.deepEqual(view.value.styles[0], override);
    assert.equal(view.value.diagnostics.length, 1);
    assert.ok(
      resolveStyles(theme.value, "proof", [
        override,
        { ...override, value: "white" },
      ]).ok,
    );
    assert.ok(
      resolveStyles(theme.value, "proof", [
        { target: "A", property: "stroke", value: "red" },
      ]).ok,
    );
  });
  it("見出しの指定はグループにだけ適用し、本文の必須値との誤衝突を避ける", () => {
    const t = resolveTheme({
      ...minimum,
      fonts: { group: ["Noto Serif CJK JP"], node: ["Noto Sans CJK JP"] },
      sizes: { groupPt: 8.5 },
      requiredProperties: ["fonts.group", "sizes.groupPt", "fonts.node"],
    });
    assert.ok(t.ok);
    const group = { target: "g", targetRole: "group" as const };
    const match = {
      ...group,
      property: "font-family",
      value: "Noto Serif CJK JP",
    };
    assert.ok(resolveStyles(t.value, "proof", [match]).ok);
    const conflict = resolveStyles(t.value, "proof", [
      { ...group, property: "font-size", value: "11pt" },
      { ...match, value: "Noto Sans CJK JP" },
    ]);
    assert.ok(!conflict.ok);
    assert.deepEqual(
      conflict.diagnostics.map((d) => d.path),
      ["sizes.groupPt", "fonts.group"],
    );
  });
  it("原文で指定した寸法の仕上がりを、ブランドの必須寸法と比較する", () => {
    const t = resolveTheme({
      ...minimum,
      sizes: { rulePt: 0.8, nodePt: 10 },
      requiredProperties: ["sizes.rulePt", "sizes.nodePt"],
    });
    assert.ok(t.ok);
    const styles = [
      { target: "A", property: "stroke-width", value: "0.8pt" },
      { target: "B", property: "font-size", value: "10pt" },
    ];
    const proof = resolveStyles(t.value, "proof", styles, 0.8);
    assert.ok(!proof.ok);
    assert.deepEqual(
      proof.diagnostics.map((d) => d.path),
      ["sizes.rulePt", "sizes.nodePt"],
    );
    assert.ok(Math.abs((proof.diagnostics[0].effectivePt ?? 0) - 0.64) < 1e-12);
    const view = resolveStyles(t.value, "view", styles, 0.8);
    assert.ok(view.ok);
    assert.deepEqual(view.value.styles, styles);
    assert.equal(view.value.diagnostics.length, 2);
    const compensated = resolveStyles(
      t.value,
      "proof",
      [
        { ...styles[0], value: "1pt" },
        { ...styles[1], value: "12.5pt" },
      ],
      0.8,
    );
    assert.ok(compensated.ok);
  });
  it("白黒化を想定した見出し文字と帯の輝度差を確保する", () => {
    function y(hex: string) {
      const channels = [1, 3, 5].map((i) => {
        const s = Number.parseInt(hex.slice(i, i + 2), 16) / 255;
        return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
      });
      return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
    }
    for (const input of Object.values(builtinThemes)) {
      const result = resolveTheme(input);
      assert.ok(result.ok);
      const { ink, band, paper } = result.value.colors;
      assert.ok((y(band) + 0.05) / (y(ink) + 0.05) > 7);
      assert.ok((y(paper) + 0.05) / (y(ink) + 0.05) > 7);
    }
  });
});
