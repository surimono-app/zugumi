import { describe, expect, test } from "bun:test";
import { resolveDiagramFonts } from "../src/fonts";
import { renderDiagram, resolveTheme } from "../src/index";

const source = "flowchart TD\nA --> B";
const family = "Noto Sans CJK JP";
const resolved = resolveTheme();
if (!resolved.ok) throw new Error("The default theme must be valid.");
const theme = resolved.value;

describe("ホストが読み込んだ追加書体", () => {
  test("ローカル探索に追加した書体を組版候補にできる", async () => {
    const result = await resolveDiagramFonts(
      { source, additionalFonts: [family, family] },
      theme,
      "proof",
      [],
    );
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.value.fonts.node).toBe(family);
      expect(result.value.inventory).toEqual([family]);
    }
  });
  test("availableFonts を渡した場合はホストの確定リストを優先する", async () => {
    const result = await resolveDiagramFonts(
      { source, additionalFonts: [family], availableFonts: [] },
      theme,
      "proof",
      [],
    );
    expect(result.ok).toBe(false);
  });
  test("追加書体リストの不正を描画前に報告する", async () => {
    for (const value of [null, "single", [false], [""], ["{}"]]) {
      const result = await renderDiagram({
        source,
        additionalFonts: value as string[],
      });
      expect(result.ok).toBe(false);
      expect(result.diagnostics[0]?.path).toBe("additionalFonts");
    }
  });
});
