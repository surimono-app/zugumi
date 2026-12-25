import { expect, test } from "bun:test";
import { planFontsForLabels } from "../src/theme/glyphs";
import { builtinThemes, resolveTheme } from "../src/theme/index";

// Coverage of the faces that macOS installs, reduced to the scripts in use.
const covers: Record<string, RegExp> = {
  "Hiragino Sans": /^[\p{Script=Latin}\p{Script=Hiragana}校正の検査]+$/u,
  "Hiragino Mincho ProN": /^[\p{Script=Latin}\p{Script=Hiragana}校正の検査]+$/u,
  "Apple SD Gothic Neo": /^[\p{Script=Latin}\p{Script=Hangul}]+$/u,
  AppleMyungjo: /^[\p{Script=Latin}\p{Script=Hangul}]+$/u,
  "PingFang SC": /^[\p{Script=Latin}\p{Script=Han}]+$/u,
  "Songti SC": /^[\p{Script=Latin}\p{Script=Han}]+$/u,
};

test.each(["sumikei", "shoseki"])(
  "%s の書体の並びで、韓国語と簡体字の図も校正を通る",
  async (name) => {
    const resolved = resolveTheme(
      name === "shoseki" ? builtinThemes.shoseki : builtinThemes.sumikei,
    );
    if (!resolved.ok) throw Error(name);
    const theme = resolved.value;
    const pick = async (text: string) => {
      const first = theme.fonts.node.find((family) => family in covers) ?? "";
      const plan = await planFontsForLabels(
        [{ role: "node", target: "A", family: first, text }],
        {
          theme,
          fonts: { node: first, edge: first, group: first },
          availableFonts: Object.keys(covers),
          sourceStyles: [],
          mode: "proof",
          allowFallback: true,
          checkGlyphs: (family, sample) => covers[family].test(sample),
        },
      );
      return plan.ok ? plan.value.fonts.node : plan.diagnostics[0].code;
    };
    expect(["Hiragino Sans", "Hiragino Mincho ProN"]).toContain(
      await pick("校正の検査"),
    );
    expect(["Apple SD Gothic Neo", "AppleMyungjo"]).toContain(
      await pick("맞춤법검사"),
    );
    expect(["PingFang SC", "Songti SC"]).toContain(await pick("质量检验"));
  },
);
