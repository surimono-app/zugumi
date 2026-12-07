import { captureDenseArray } from "../array-validation";
import {
  type Diagnostic,
  type FontMap,
  fontRoles,
  type Mode,
  type ResolvedTheme,
  type Result,
} from "./types.ts";
import { validFontName } from "./validation.ts";

export interface FontResolution {
  fonts: FontMap<string>;
  diagnostics: Diagnostic[];
}

/** availableFonts contains actual local families resolved by the host, in its fallback order. */
export function resolveFonts(
  theme: ResolvedTheme,
  availableFonts: readonly string[],
  mode: Mode,
  allowFallback: boolean,
): Result<FontResolution> {
  const captured = captureDenseArray(
    availableFonts,
    (item) => typeof item === "string" && validFontName(item),
  );
  if (!captured) {
    return {
      ok: false,
      diagnostics: [
        {
          code: "font.inventory",
          path: "availableFonts",
          message: "利用できるローカル書体名を配列で指定してください。",
        },
      ],
    };
  }
  const names = captured as string[];
  const inventory = new Map(names.map((f) => [f.toLowerCase(), f]));
  const diagnostics: Diagnostic[] = [];
  const errors: Diagnostic[] = [];
  const fonts: FontMap<string> = { node: "", edge: "", group: "" };
  for (const role of fontRoles) {
    const path = `fonts.${role}`;
    const [preferred] = theme.fonts[role];
    const installed = theme.fonts[role]
      .map((name) => inventory.get(name.toLowerCase()))
      .find((name) => name !== undefined);
    // Unlisted families are replacements and are only eligible in viewing mode.
    const actual =
      installed ?? (mode === "view" && allowFallback ? names[0] : undefined);
    const matches = actual?.toLowerCase() === preferred.toLowerCase();
    const required = theme.requiredProperties.includes(path);
    if (
      !actual ||
      (!matches && (!allowFallback || (mode === "proof" && required)))
    ) {
      errors.push({
        code: "font.unavailable",
        path,
        expected: preferred,
        actual: installed ?? null,
        message: `指定書体「${preferred}」をこの条件で使用できません。`,
      });
    } else {
      fonts[role] = actual;
      if (!matches) {
        diagnostics.push({
          code: "font.substitution",
          path,
          expected: preferred,
          actual,
          message: `指定書体「${preferred}」を「${actual}」で表示します。`,
        });
      }
    }
  }
  return errors.length
    ? { ok: false, diagnostics: errors }
    : { ok: true, value: { fonts, diagnostics } };
}
