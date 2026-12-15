import { describe, expect, test } from "bun:test";
import {
  canUseC4PrintPalette,
  hasAuthoredC4Paint,
} from "../src/c4-print-palette";
import { builtinThemes, resolveTheme } from "../src/theme";

const diagram = `C4Deployment
  Container(collector, "Worker", "Swift", "Receipt collector")
  ContainerDb(records, "Database", "SQL", "Read-only audit")
  Rel(collector, records, "Record transaction")
`;

function resolved(input?: unknown) {
  const value = resolveTheme(input);
  if (!value.ok) throw new Error("invalid test theme");
  return value.value;
}

const defaults = () => ({
  type: "C4Deployment",
  source: diagram,
  theme: resolved(),
  engine: "print",
  mode: "proof",
  automatic: true,
  explicitAppearance: false,
});

describe("default C4 print palette gate", () => {
  test("uses the exact resolved default Sumikei theme for automatic proof", () => {
    expect(canUseC4PrintPalette(defaults())).toBe(true);
    expect(canUseC4PrintPalette({ ...defaults(), type: "C4Container" })).toBe(
      true,
    );
  });

  test("a source using author paint never borrows the palette, even when matching stock blue", () => {
    for (const command of [
      'UpdateElementStyle(records, $bgColor="#438dd5")',
      'UpdateRelStyle(collector, records, $textColor="#223344")',
      'AddElementTag("stock-looking", $bgColor="#438dd5")',
      'Container(blue, "Blue", "Writer", "Styled", $tags="stock-looking")',
      'Container(blue, "Blue", "Writer", "Styled", "", "stock-looking")',
    ]) {
      const source = `${diagram}${command}\n`;
      expect(hasAuthoredC4Paint(source)).toBe(true);
      expect(canUseC4PrintPalette({ ...defaults(), source })).toBe(false);
    }
  });

  test("quoted style-like words and comments do not invent paint ownership", () => {
    const source =
      diagram +
      'Container(reader, "UpdateElementStyle(foo)", "Preview", "Words are literal")\n' +
      '%% UpdateElementStyle(records, $bgColor="#438dd5")\n';
    expect(canUseC4PrintPalette({ ...defaults(), source })).toBe(true);
  });

  test("white, night, and different Sumikei themes are not the default", () => {
    for (const theme of [
      resolved(builtinThemes.senmei),
      resolved({
        ...builtinThemes.sumikei,
        colors: { paper: "#121920", ink: "#eef4fa", nodeFill: "#263441" },
      }),
      resolved({ ...builtinThemes.sumikei, sizes: { nodePt: 10 } }),
      resolved({ ...builtinThemes.sumikei, colors: { nodeFill: "#fff" } }),
      resolved({
        ...builtinThemes.sumikei,
        requiredProperties: ["sizes.nodePt"],
      }),
    ]) {
      expect(canUseC4PrintPalette({ ...defaults(), theme })).toBe(false);
    }
  });

  test("view, fixed paper, explicit appearance and other engines or C4 families retain their paint", () => {
    for (const change of [
      { mode: "view" },
      { automatic: false },
      { explicitAppearance: true },
      { engine: "mermaid" },
      { type: "C4Dynamic" },
    ]) {
      expect(canUseC4PrintPalette({ ...defaults(), ...change })).toBe(false);
    }
  });
});
