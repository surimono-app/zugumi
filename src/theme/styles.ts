import type {
  Diagnostic,
  Mode,
  ResolvedTheme,
  Result,
  SourceStyle,
} from "./types.ts";
import { hexColor, nodeFillProperty, validFontName } from "./validation.ts";

/** Round caps consume one line width per gap. Three widths keep a dotted
 * edge legible at a heavy stroke while a fine stroke retains a 2px rhythm. */
export function dottedPattern(strokeWidthPx: number) {
  const segment = Math.max(2, strokeWidthPx * 3);
  return `${segment} ${segment}`;
}

const basicColors: Record<string, string> = {
  black: "#000000",
  white: "#ffffff",
  silver: "#c0c0c0",
  gray: "#808080",
  grey: "#808080",
  red: "#ff0000",
  maroon: "#800000",
  yellow: "#ffff00",
  olive: "#808000",
  lime: "#00ff00",
  green: "#008000",
  aqua: "#00ffff",
  cyan: "#00ffff",
  teal: "#008080",
  blue: "#0000ff",
  navy: "#000080",
  fuchsia: "#ff00ff",
  magenta: "#ff00ff",
  purple: "#800080",
  orange: "#ffa500",
};

export function sourceColor(raw: string): string | undefined {
  const value = raw.trim().toLowerCase();
  if (Object.hasOwn(basicColors, value)) return basicColors[value];
  return hexColor(value);
}

export function sourcePt(value: string): number | undefined {
  const match = /^(\d+(?:\.\d+)?|\.\d+)\s*(px|pt)?$/i.exec(value.trim());
  if (!match) return;
  const pt = Number(match[1]) * (match[2]?.toLowerCase() === "pt" ? 1 : 0.75);
  return Number.isFinite(pt) && pt > 0 ? pt : undefined;
}

export function sourceFont(value: string) {
  const v = value.trim().replace(/^(["'])(.*)\1$/u, "$2");
  return validFontName(v) ? v : undefined;
}

function authorProperty(theme: ResolvedTheme, decl: SourceStyle) {
  if (decl.property === "fill") {
    const group = decl.targetRole === "group";
    return {
      path: group ? "colors.paper" : nodeFillProperty(theme),
      author: sourceColor(decl.value),
      expected: group
        ? theme.colors.paper
        : (theme.colors.nodeFill ?? theme.colors.paper),
    };
  }
  const colors = { stroke: "rule", color: "ink" } as const;
  if (Object.hasOwn(colors, decl.property)) {
    const key = colors[decl.property as keyof typeof colors];
    return {
      path: `colors.${key}`,
      author: sourceColor(decl.value),
      expected: theme.colors[key],
    };
  }
  if (decl.property === "stroke-width" || decl.property === "font-size") {
    const targetSize = decl.targetRole === "group" ? "groupPt" : "nodePt";
    const key = decl.property === "stroke-width" ? "rulePt" : targetSize;
    return {
      path: `sizes.${key}`,
      author: sourcePt(decl.value),
      expected: theme.sizes[key],
    };
  }
  if (decl.property === "font-family") {
    const font = sourceFont(decl.value);
    const role = decl.targetRole ?? "node";
    return {
      path: `fonts.${role}`,
      author: font?.toLowerCase(),
      expected: theme.fonts[role][0].toLowerCase(),
    };
  }
}

/** Input order is class defaults, matching classes, then inline styles, as resolved by Mermaid. */
export function resolveStyles(
  theme: ResolvedTheme,
  mode: Mode,
  overrides: readonly SourceStyle[],
  plannedScale = 1,
): Result<{ styles: SourceStyle[]; diagnostics: Diagnostic[] }> {
  const effective = new Map<string, Map<string, SourceStyle>>();
  for (const item of overrides) {
    let target = effective.get(item.target);
    if (!target) {
      target = new Map();
      effective.set(item.target, target);
    }
    target.set(item.property, item);
  }

  const styles: SourceStyle[] = [];
  const diagnostics: Diagnostic[] = [];
  const errors: Diagnostic[] = [];
  for (const declarations of effective.values()) {
    for (const decl of declarations.values()) {
      const value = authorProperty(theme, decl);
      const location = decl.location ?? decl.target;
      if (!value || value.author === undefined) {
        errors.push({
          code: "source.style.unsupported",
          path: `style.${decl.target}.${decl.property}`,
          actual: decl.value,
          location,
          message: "この原文のスタイルを静的な図に反映できません。",
        });
        continue;
      }
      styles.push({ ...decl });
      if (!theme.requiredProperties.includes(value.path)) continue;
      // Author CSS lengths are intrinsic, while sizes in the theme are finished pt.
      const effectivePt =
        typeof value.author === "number"
          ? value.author * plannedScale
          : undefined;
      const matches =
        effectivePt !== undefined && typeof value.expected === "number"
          ? Math.abs(effectivePt - value.expected) <=
            Number.EPSILON * 8 * value.expected
          : value.author === value.expected;
      if (!matches) {
        const d: Diagnostic = {
          code: "theme.source-conflict",
          path: value.path,
          location,
          actual: decl.value,
          expected: value.expected,
          message:
            effectivePt === undefined
              ? `「${location}」の ${decl.property} がテーマの必須指定と衝突しています。`
              : `「${location}」の ${decl.property} を倍率 ${plannedScale} で配置した ${effectivePt.toFixed(4)} pt が、テーマの必須寸法 ${value.expected} pt と一致しません。`,
        };
        if (effectivePt !== undefined) d.effectivePt = effectivePt;
        if (mode === "proof") errors.push(d);
        else diagnostics.push(d);
      }
    }
  }
  return errors.length
    ? { ok: false, diagnostics: errors }
    : { ok: true, value: { styles, diagnostics } };
}
