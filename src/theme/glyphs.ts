import { browserGlyphCoverage, type GlyphCoverage } from "./glyph-probe.ts";
import type {
  Diagnostic,
  FontMap,
  FontRole,
  Mode,
  ResolvedTheme,
  Result,
  SourceStyle,
} from "./types.ts";

export type { GlyphCoverage } from "./glyph-probe.ts";

export interface FontLabel {
  role: FontRole;
  target?: string;
  family: string;
  text: string;
}
export interface GlyphOptions {
  theme: ResolvedTheme;
  fonts: FontMap<string>;
  availableFonts: readonly string[];
  sourceStyles: readonly SourceStyle[];
  mode: Mode;
  allowFallback: boolean;
  checkGlyphs?: GlyphCoverage;
}
export interface FontPlan {
  fonts: FontMap<string>;
  overrides: SourceStyle[];
  diagnostics: Diagnostic[];
  changed: boolean;
}
function location(label: FontLabel): string {
  if (label.target) return `${label.role}s.${label.target}.font-family`;
  return `fonts.${label.role}`;
}

function graphemes(text: string) {
  const split = new Intl.Segmenter("ja", { granularity: "grapheme" });
  return [...new Set(Array.from(split.segment(text), (x) => x.segment))];
}

async function plan(
  labels: readonly FontLabel[],
  options: GlyphOptions,
  verify: GlyphCoverage,
): Promise<Result<FontPlan>> {
  const { theme, mode, allowFallback } = options;
  const result: FontPlan = {
    fonts: { ...options.fonts },
    overrides: [],
    diagnostics: [],
    changed: false,
  };
  const explicit = new Set(
    options.sourceStyles
      .filter((x) => x.property === "font-family")
      .map((x) => x.target),
  );
  const groups = new Map<string, FontLabel[]>();
  const cache = new Map<string, Map<string, boolean>>();
  async function covers(family: string, text: string) {
    let previous = cache.get(family);
    if (!previous) {
      previous = new Map();
      cache.set(family, previous);
    }
    const value = previous.get(text);
    if (value !== undefined) return value;
    const checked = await verify(family, text);
    if (typeof checked !== "boolean")
      throw new Error("字形検査が真偽値を返しませんでした。");
    previous.set(text, checked);
    return checked;
  }
  for (const label of labels) {
    const key =
      label.target && explicit.has(label.target)
        ? `source/${label.role}/${label.target}`
        : `theme/${label.role}`;
    const group = groups.get(key);
    if (group) group.push(label);
    else groups.set(key, [label]);
  }
  const errors: Diagnostic[] = [];
  for (const [key, group] of groups) {
    const deficient: FontLabel[] = [];
    for (const label of group)
      if (!(await covers(label.family, label.text))) deficient.push(label);
    if (!deficient.length) continue;
    const first = group[0];
    const isExplicit = key.startsWith("source/");
    const mandatory =
      isExplicit || theme.requiredProperties.includes(`fonts.${first.role}`);
    const canReplace = allowFallback && (mode === "view" || !mandatory);
    let replacement: string | undefined;
    if (canReplace) {
      const pool =
        mode === "view"
          ? [...theme.fonts[first.role], ...options.availableFonts]
          : theme.fonts[first.role];
      const inventory = new Map(
        options.availableFonts.map((f) => [f.toLowerCase(), f]),
      );
      for (const candidate of new Set(pool)) {
        const actual = inventory.get(candidate.toLowerCase());
        if (!actual) continue;
        let valid = true;
        for (const item of group) {
          if (!(await covers(actual, item.text))) {
            valid = false;
            break;
          }
        }
        if (valid) {
          replacement = actual;
          break;
        }
      }
    }
    for (const item of deficient) {
      const missing: string[] = [];
      for (const g of graphemes(item.text))
        if (!(await covers(item.family, g))) missing.push(g);
      const sample = missing.join("") || item.text;
      const d: Diagnostic = {
        code: replacement ? "font.glyph-substitution" : "font.glyph-missing",
        path: location(item),
        expected: item.family,
        actual: replacement ?? null,
        location: item.text,
        message: replacement
          ? `「${sample}」を描くため「${item.family}」を「${replacement}」に置換します。`
          : `「${item.family}」で「${sample}」の字形を確認できません。`,
      };
      if (replacement) result.diagnostics.push(d);
      else errors.push(d);
    }
    if (!replacement) continue;
    result.changed = true;
    if (isExplicit && first.target && first.role !== "edge")
      result.overrides.push({
        target: first.target,
        targetRole: first.role,
        property: "font-family",
        value: replacement,
      });
    else result.fonts[first.role] = replacement;
  }
  return errors.length
    ? { ok: false, diagnostics: errors }
    : { ok: true, value: result };
}

/** Pure coverage/priority decisions shared by browser rendering and unit tests. */
export async function planFontsForLabels(
  labels: readonly FontLabel[],
  options: GlyphOptions,
): Promise<Result<FontPlan>> {
  try {
    const check = options.checkGlyphs ?? (await browserGlyphCoverage(document));
    return await plan(labels, options, check);
  } catch (error) {
    return {
      ok: false,
      diagnostics: [
        {
          code: "font.coverage-unavailable",
          path: "fonts",
          message:
            error instanceof Error
              ? error.message
              : "字形の検査に失敗しました。",
        },
      ],
    };
  }
}

/** Inspect resolved static SVG text to include inline/class styles and group labels. */
export function planSvgFonts(
  options: GlyphOptions & { svg: string },
): Promise<Result<FontPlan>> {
  const svg = new DOMParser().parseFromString(options.svg, "image/svg+xml");
  const labels: FontLabel[] = [];
  for (const el of svg.querySelectorAll("text[data-zg-role]")) {
    const role = el.getAttribute("data-zg-role");
    if (role !== "node" && role !== "group" && role !== "edge") continue;
    const target =
      role === "node"
        ? el.closest("[data-node]")?.getAttribute("data-node")
        : role === "group"
          ? el.closest("[data-group]")?.getAttribute("data-group")
          : (el
              .closest("[data-edge-label],[data-id]")
              ?.getAttribute("data-edge-label") ??
            el.closest("[data-id]")?.getAttribute("data-id"));
    const walker = svg.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let text = walker.nextNode(); text; text = walker.nextNode()) {
      const value = text.textContent;
      if (!value?.trim()) continue;
      const family =
        text.parentElement
          ?.closest("[font-family]")
          ?.getAttribute("font-family")
          ?.replace(/^["']|["']$/g, "") ?? options.fonts[role];
      labels.push({ role, target: target ?? undefined, family, text: value });
    }
  }
  return planFontsForLabels(labels, options);
}
