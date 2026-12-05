import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { makeMeasuredGraph } from "../src/layout/graph";
import {
  builtinThemes,
  resolveStyles,
  resolveTheme,
} from "../src/theme/index.ts";
import { resolveRenderTheme } from "../src/theme/validation.ts";
import { options as layout } from "./layout/settings";

const theme = { schemaVersion: 1, id: "proof", version: "1" };
const override = {
  nodeFill: "#fda",
  edgeFinish: "round",
  rulePt: 1.1,
  paddingPt: 7,
};

describe("RC3の線・箱と出版テーマ", () => {
  it("公式12.2.0の太線はpattern・thicknessの両方がthickでも読み取れる", () => {
    const graph = {
      nodes: [
        { id: "a", shape: "squareRect" },
        { id: "b", shape: "squareRect" },
      ],
      edges: [
        {
          id: "heavy",
          start: "a",
          end: "b",
          pattern: "thick",
          thickness: "thick",
          arrowTypeEnd: "arrow_point",
        },
      ],
    };
    const measured = makeMeasuredGraph(
      graph,
      layout,
      (text, font) => text.length * font.size,
    );
    assert.equal(measured.edges[0].stroke, "thick");
    assert.equal(measured.edges[0].arrowEnd, "arrow_point");
  });
  it("印刷に使う4つの新テーマが識別可能な意匠を持つ", () => {
    const ids = ["aizuri", "wakaba", "benigara", "senmei"] as const;
    for (const id of ids) {
      const result = resolveTheme(builtinThemes[id]);
      assert.ok(result.ok);
      assert.equal(result.value.id, id);
      assert.ok(result.value.sizes.rulePt >= result.value.minimums.rulePt);
      assert.ok(result.value.sizes.edgePt >= result.value.minimums.edgePt);
    }
  });
  it("要求ごとに外部テーマへ4項目だけを重ね、入力オブジェクトを変更しない", () => {
    const original = {
      ...theme,
      colors: { paper: "#fefefd", nodeFill: "#dae" },
    };
    const result = resolveRenderTheme(original, override);
    assert.ok(result.ok);
    assert.equal(result.value.colors.paper, "#fefefd");
    assert.equal(result.value.colors.nodeFill, "#ffddaa");
    assert.equal(result.value.sizes.rulePt, 1.1);
    assert.equal(result.value.sizes.paddingPt, 7);
    assert.equal(result.value.edgeFinish, "round");
    assert.equal(original.colors.nodeFill, "#dae");
    assert.deepEqual(resolveRenderTheme(original, {}), resolveTheme(original));
    assert.deepEqual(
      resolveRenderTheme(JSON.stringify(original), override),
      result,
    );
  });
  it("不明な値、アクセサ、非JSONの値を該当する項目で拒否する", () => {
    for (const [input, path] of [
      [null, "appearance"],
      [[], "appearance"],
      [{ edgeFinish: "curve" }, "appearance.edgeFinish"],
      [{ nodeFill: "transparent" }, "appearance.nodeFill"],
      [{ paddingPt: -1 }, "appearance.paddingPt"],
      [{ rulePt: 0 }, "appearance.rulePt"],
      [{ rulePt: Infinity }, "appearance.rulePt"],
      [{ arrow: "none" }, "appearance.arrow"],
      [
        {
          get rulePt() {
            throw new Error("accessor executed");
          },
        },
        "appearance.rulePt",
      ],
    ] as const) {
      const result = resolveRenderTheme(theme, input);
      assert.ok(
        !result.ok && result.diagnostics.some((d) => d.path === path),
        path,
      );
    }
    const bad = resolveTheme({ ...theme, edgeFinish: "curve" });
    assert.ok(!bad.ok && bad.diagnostics[0].path === "edgeFinish");
  });
  it("ブランドの必須項目を維持し、同値の重ね合わせを許可する", () => {
    const locked = {
      ...theme,
      colors: { nodeFill: "#fed" },
      edgeFinish: "bevel",
      requiredProperties: ["colors.nodeFill", "edgeFinish", "sizes.rulePt"],
    };
    const different = resolveRenderTheme(locked, override);
    assert.ok(!different.ok);
    assert.deepEqual(different.diagnostics.map((d) => d.path).sort(), [
      "appearance.edgeFinish",
      "appearance.nodeFill",
      "appearance.rulePt",
    ]);
    assert.ok(
      resolveRenderTheme(locked, {
        nodeFill: "#ffeedd",
        rulePt: 0.5,
        edgeFinish: "bevel",
      }).ok,
    );
    const legacy = {
      ...theme,
      colors: { paper: "#eee" },
      requiredProperties: ["colors.paper"],
    };
    assert.ok(!resolveRenderTheme(legacy, { nodeFill: "#abc" }).ok);
    const same = resolveRenderTheme(legacy, { nodeFill: "#eeeeee" });
    assert.ok(same.ok);
    assert.ok(
      !resolveStyles(same.value, "proof", [
        { target: "n", property: "fill", value: "#abc" },
      ]).ok,
    );
  });
  it("グループの面は紙色を継承し、独立した箱色の必須指定はノードだけで比較する", () => {
    const t = resolveTheme({
      ...theme,
      colors: { paper: "#fff", nodeFill: "#def" },
      requiredProperties: ["colors.nodeFill", "colors.paper"],
    });
    assert.ok(t.ok);
    const input = [
      { target: "n", property: "fill", value: "#fee" },
      {
        target: "g",
        targetRole: "group" as const,
        property: "fill",
        value: "#fee",
      },
    ];
    const proof = resolveStyles(t.value, "proof", input);
    assert.ok(!proof.ok);
    assert.deepEqual(
      proof.diagnostics.map((d) => [d.path, d.expected]),
      [
        ["colors.nodeFill", "#ddeeff"],
        ["colors.paper", "#ffffff"],
      ],
    );
    const view = resolveStyles(t.value, "view", input);
    assert.ok(view.ok);
    assert.deepEqual(view.value.styles, input);
  });
});
