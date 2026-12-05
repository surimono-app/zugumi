import type { DiagramRequest } from "./contract";
import {
  type Diagnostic,
  type FontMap,
  type Mode,
  type ResolvedTheme,
  type Result,
  resolveFonts,
  type SourceStyle,
} from "./theme";

// Some WebKit environments report a successful FontFace load even for an
// invented family. Test that behavior once per document. When it occurs,
// accept a family only if local glyph measurements differ from that fallback.
const probeBehavior = new WeakMap<Document, Promise<boolean>>();
const missingFamily = `Zugumi-local-probe-${Math.random().toString(36).slice(2)}`;
const samples = ["Wmi 0123456789", "観察日誌、。「漢字」", "あア（）—…"];
async function canLoad(family: string) {
  try {
    await new FontFace(
      "ZugumiLocalProbe",
      `local("${family.replaceAll("\\", "\\\\").replaceAll('"', '\\"')}")`,
    ).load();
    return true;
  } catch {
    return false;
  }
}
function signature(context: CanvasRenderingContext2D, family: string): string {
  context.font = `48px "${family}"`;
  return samples
    .map((s) => {
      const m = context.measureText(s);
      return [
        m.width,
        m.actualBoundingBoxLeft,
        m.actualBoundingBoxRight,
        m.actualBoundingBoxAscent,
        m.actualBoundingBoxDescent,
      ].join(",");
    })
    .join("/");
}
/** The host can pass known installed font families to resolve metric-identical aliases. */
export async function localFontNames(
  candidates: readonly string[],
): Promise<string[]> {
  if (typeof FontFace === "undefined" || typeof document === "undefined")
    return [];
  const unique = [...new Set(candidates)];
  let probe = probeBehavior.get(document);
  if (!probe) {
    probe = canLoad(missingFamily);
    probeBehavior.set(document, probe);
  }
  const ambiguous = await probe;
  const context = ambiguous
    ? document.createElement("canvas").getContext("2d")
    : null;
  if (ambiguous && !context) return [];
  const fallback = context ? signature(context, missingFamily) : "";
  const found = await Promise.all(
    unique.map(async (family) => {
      if (!(await canLoad(family))) return null;
      if (context && signature(context, family) === fallback) return null;
      return family;
    }),
  );
  return found.filter((name): name is string => name !== null);
}

export async function resolveDiagramFonts(
  options: DiagramRequest,
  theme: ResolvedTheme,
  mode: Mode,
  styles: SourceStyle[],
): Promise<
  Result<{
    fonts: FontMap<string>;
    inventory: readonly string[];
    source: string;
    diagnostics: Diagnostic[];
  }>
> {
  const sourceFonts = styles.filter(
    (style) => style.property === "font-family",
  );
  const inventory = options.availableFonts ?? [
    ...new Set([
      ...(await localFontNames([
        ...Object.values(theme.fonts).flat(),
        ...sourceFonts.map((style) => style.value),
      ])),
      ...(options.additionalFonts ?? []),
    ]),
  ];
  const fonts = resolveFonts(
    theme,
    inventory,
    mode,
    options.allowFontFallback === true,
  );
  if (!fonts.ok) return fonts;
  const available = new Set(inventory.map((name) => name.toLowerCase()));
  const fontDiagnostics: Diagnostic[] = [];
  const substitutions: string[] = [];
  for (const style of sourceFonts) {
    if (available.has(style.value.toLowerCase())) continue;
    const canSubstitute = mode === "view" && options.allowFontFallback === true;
    const role = style.targetRole === "group" ? "group" : "node";
    const replacement = fonts.value.fonts[role];
    fontDiagnostics.push({
      code: canSubstitute
        ? "font.source-substitution"
        : "font.source-unavailable",
      path: `${role}s.${style.target}.font-family`,
      location: style.location,
      expected: style.value,
      actual: canSubstitute ? replacement : null,
      message: canSubstitute
        ? `原文の「${style.value}」を「${replacement}」で表示します。`
        : `原文の書体「${style.value}」を使用できません。`,
    });
    if (!canSubstitute) return { ok: false, diagnostics: fontDiagnostics };
    // A last explicit style wins over class and earlier node declarations.
    // Only validated target IDs and a resolved local family reach this line.
    substitutions.push(`style ${style.target} font-family:${replacement}`);
  }

  return {
    ok: true,
    value: {
      fonts: fonts.value.fonts,
      inventory,
      source: substitutions.length
        ? [options.source, ...substitutions].join("\n")
        : options.source,
      diagnostics: [...fonts.value.diagnostics, ...fontDiagnostics],
    },
  };
}
