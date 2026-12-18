import type { DiagramRequest } from "./contract";
import { canUseStockPrintPaper } from "./native-stock-a5-paint";
import type { PaperInput } from "./paper";
import type { ResolvedTheme } from "./theme/types";

export type RequirementFields = ReadonlyMap<string, readonly string[]>;

// Recover only the plain declarations whose body text and ownership we can
// account for completely. No source text is passed back to the renderer.
function stockRows(source: string): RequirementFields | null {
  const lines = source
    .split(/\r?\n/u)
    .map((line) => line.trimStart())
    .filter(Boolean);
  if (lines[0] !== "requirementDiagram") return null;
  const nodes = new Map<string, string[]>();
  const edges: string[] = [];
  for (let i = 1; i < lines.length; i++) {
    const link =
      /^([a-zA-Z]\w*) - (?:verifies|derives) -> ([a-zA-Z]\w*)$/u.exec(lines[i]);
    if (link) {
      edges.push(link[1], link[2]);
      continue;
    }
    const header = /^(requirement|element) ([a-zA-Z]\w*) \{$/u.exec(lines[i]);
    if (!header || nodes.has(header[2])) return null;
    const name = header[2];
    if (header[1] === "requirement") {
      const id = /^id: ([a-zA-Z]\w*)$/u.exec(lines[++i] ?? "");
      const text = /^text: ([a-zA-Z]\w*(?: [a-zA-Z]\w*)*)$/u.exec(
        lines[++i] ?? "",
      );
      const risk = /^risk: (low|medium|high)$/u.exec(lines[++i] ?? "");
      if (!id || !text || !risk || lines[++i] !== "verifymethod: test")
        return null;
      nodes.set(name, [
        "<<Requirement>>",
        `ID: ${id[1]}`,
        `Text: ${text[1]}`,
        `Risk: ${risk[1][0].toUpperCase()}${risk[1].slice(1)}`,
        "Verification: Test",
      ]);
    } else {
      const description = /^type: ([a-zA-Z]\w*(?: [a-zA-Z]\w*)*)$/u.exec(
        lines[++i] ?? "",
      );
      if (!description) return null;
      nodes.set(name, ["<<Element>>", `Type: ${description[1]}`]);
    }
    if (lines[++i] !== "}") return null;
  }
  return edges.length && edges.every((n) => nodes.has(n)) ? nodes : null;
}

export function stockRequirementFields(
  options: DiagramRequest,
  originalSource: string,
  paper: PaperInput,
  theme: ResolvedTheme,
  automaticProof: boolean,
  engine: NonNullable<DiagramRequest["engine"]> = options.engine ?? "print",
): RequirementFields | null {
  if (
    !automaticProof ||
    options.source !== originalSource ||
    !originalSource.trimStart().startsWith("requirementDiagram") ||
    options.paperFit === "fixed" ||
    options.nativeOrientation !== undefined ||
    options.erRankPolicy !== undefined ||
    options.allowVerticalPagination !== undefined ||
    options.fillPaperHeight !== undefined ||
    options.paperFold !== undefined ||
    options.paperFoldStyle !== undefined ||
    options.paperFoldLanes !== undefined ||
    options.paperFoldWhen !== undefined ||
    options.additionalFonts !== undefined ||
    options.availableFonts !== undefined ||
    options.checkGlyphs !== undefined ||
    options.allowOverflow ||
    options.fallbacks !== undefined ||
    !canUseStockPrintPaper(
      {
        type: "requirementDiagram",
        engine,
        paper,
        theme,
        source: originalSource,
        automatic: automaticProof,
        explicitAppearance:
          options.appearance !== undefined ||
          options.minFontSizePt !== undefined,
      },
      /^requirementDiagram$/u,
      ["A4", "A5"],
    )
  )
    return null;
  return stockRows(originalSource);
}
