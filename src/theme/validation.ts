import { builtinThemes, defaults } from "./presets.ts";
import type {
  AppearanceOptions,
  Diagnostic,
  EdgeFinish,
  ResolvedTheme,
  Result,
} from "./types.ts";

const groupPaths = ["fonts", "sizes", "colors", "minimums"] as const;
function groupKeys(group: (typeof groupPaths)[number]) {
  const keys = Object.keys(defaults[group]);
  return group === "colors" ? [...keys, "nodeFill"] : keys;
}
const supportedLeaves = new Set([
  ...groupPaths.flatMap((group) =>
    groupKeys(group).map((key) => `${group}.${key}`),
  ),
  "groupHeader",
  "edgeFinish",
]);
const rootKeys = [
  "schemaVersion",
  "id",
  "version",
  "groupHeader",
  "edgeFinish",
  "requiredProperties",
  ...groupPaths,
];
const own = Object.hasOwn;

function diagnose(
  diagnostics: Diagnostic[],
  path: string,
  message: string,
  code = "theme.invalid",
) {
  diagnostics.push({ code, path, message });
}

/** Read only JSON data properties. Reading an accessor could run arbitrary host code. */
function record(
  value: unknown,
  path: string,
  keys: readonly string[],
  diagnostics: Diagnostic[],
) {
  const domain = path === "appearance" ? "appearance" : "theme";
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    diagnose(
      diagnostics,
      path,
      "JSONオブジェクトを指定してください。",
      `${domain}.invalid`,
    );
    return;
  }
  const proto = Object.getPrototypeOf(value);
  if (proto !== null && Object.getPrototypeOf(proto) !== null) {
    diagnose(
      diagnostics,
      path,
      "独自のプロトタイプをもつオブジェクトは指定できません。",
      `${domain}.invalid`,
    );
    return;
  }
  const data: Record<string, unknown> = Object.create(null);
  for (const key of Reflect.ownKeys(value)) {
    const field = typeof key === "string" ? key : String(key);
    const at = path === "$" ? field : `${path}.${field}`;
    const descriptor = Object.getOwnPropertyDescriptor(value, key);
    if (!descriptor?.enumerable || !own(descriptor, "value")) {
      diagnose(
        diagnostics,
        at,
        "列挙可能なデータ項目で指定してください。",
        `${domain}.invalid`,
      );
    } else if (typeof key !== "string" || !keys.includes(key)) {
      diagnose(
        diagnostics,
        at,
        "指定できる項目の名前を確認してください。",
        `${domain}.unknown`,
      );
    } else {
      data[key] = descriptor.value;
    }
  }
  return data;
}

function stringList(
  input: unknown,
  path: string,
  valid: (item: string) => boolean,
  diagnostics: Diagnostic[],
  allowEmpty = false,
): string[] {
  const list: string[] = [];
  if (!Array.isArray(input) || (!allowEmpty && !input.length)) {
    diagnose(
      diagnostics,
      path,
      allowEmpty
        ? "文字列の配列を指定してください。"
        : "1件以上の文字列を指定してください。",
    );
    return list;
  }
  // Reflect length without iterating a possibly huge sparse array.
  const keys = Object.keys(input);
  if (
    keys.length !== input.length ||
    Reflect.ownKeys(input).length !== keys.length + 1
  ) {
    diagnose(
      diagnostics,
      path,
      "すべての要素を持つJSON配列を指定してください。",
    );
    return list;
  }
  const seen = new Set<string>();
  for (let index = 0; index < keys.length; ++index) {
    const cell = Object.getOwnPropertyDescriptor(input, index);
    const value = cell && own(cell, "value") ? cell.value : undefined;
    if (typeof value !== "string" || !valid(value) || seen.has(value)) {
      diagnose(
        diagnostics,
        `${path}[${index}]`,
        "既知の重複しない値を指定してください。",
      );
    } else {
      seen.add(value);
      list.push(value);
    }
  }
  return list;
}

export function validFontName(value: string) {
  // One literal local family per entry. CSS quoting happens at the renderer boundary.
  return (
    value.trim() === value &&
    /[\p{L}\p{N}]/u.test(value) &&
    /^[\p{L}\p{M}\p{N} ._-]+$/u.test(value)
  );
}

export function hexColor(value: unknown): string | undefined {
  if (typeof value !== "string" || !/^#(?:[\da-f]{3}|[\da-f]{6})$/i.test(value))
    return;
  const hex = value.slice(1).toLowerCase();
  return `#${hex.length === 3 ? [...hex].map((c) => c + c).join("") : hex}`;
}

const edgeFinish = (value: unknown): EdgeFinish | undefined =>
  value === "native" || value === "round" || value === "bevel"
    ? value
    : undefined;

export function resolveTheme(
  input: unknown = builtinThemes.sumikei,
): Result<ResolvedTheme> {
  return resolveRenderTheme(input);
}

export function resolveRenderTheme(
  input: unknown = builtinThemes.sumikei,
  appearance?: unknown,
): Result<ResolvedTheme> {
  const diagnostics: Diagnostic[] = [];
  if (typeof input === "string") {
    try {
      input = JSON.parse(input);
    } catch {
      return {
        ok: false,
        diagnostics: [
          {
            code: "theme.json",
            path: "$",
            message: "テーマをJSONとして解釈できません。",
          },
        ],
      };
    }
  }
  const data = record(input, "$", rootKeys, diagnostics);
  if (!data) return { ok: false, diagnostics };
  if (data.schemaVersion !== 1)
    diagnose(
      diagnostics,
      "schemaVersion",
      "対応する形式の版は数値の1です。",
      "theme.version",
    );
  for (const key of ["id", "version"] as const) {
    const value = data[key];
    if (
      typeof value !== "string" ||
      !value.trim() ||
      value.trim() !== value ||
      /\p{Cc}/u.test(value)
    ) {
      diagnose(diagnostics, key, "空でない識別用文字列を指定してください。");
    }
  }
  const theme: ResolvedTheme = {
    ...defaults,
    id: typeof data.id === "string" ? data.id : "",
    version: typeof data.version === "string" ? data.version : "",
    fonts: {
      node: [...defaults.fonts.node],
      edge: [...defaults.fonts.edge],
      group: [...defaults.fonts.group],
    },
    colors: { ...defaults.colors },
    sizes: { ...defaults.sizes },
    minimums: { ...defaults.minimums },
    requiredProperties: [],
  };
  if (own(data, "edgeFinish")) {
    const finish = edgeFinish(data.edgeFinish);
    if (finish) theme.edgeFinish = finish;
    else
      diagnose(
        diagnostics,
        "edgeFinish",
        "native・round・bevelのいずれかを指定してください。",
      );
  }
  if (own(data, "groupHeader")) {
    const v = data.groupHeader;
    if (v === "band" || v === "outline" || v === "tab") theme.groupHeader = v;
    else
      diagnose(
        diagnostics,
        "groupHeader",
        "band・outline・tabのいずれかを指定してください。",
      );
  }
  if (own(data, "requiredProperties")) {
    theme.requiredProperties = stringList(
      data.requiredProperties,
      "requiredProperties",
      (x) => supportedLeaves.has(x),
      diagnostics,
      true,
    );
  }
  for (const group of groupPaths) {
    if (!own(data, group)) continue;
    const entries = record(data[group], group, groupKeys(group), diagnostics);
    if (!entries) continue;
    for (const [key, value] of Object.entries(entries)) {
      const path = `${group}.${key}`;
      if (group === "fonts") {
        theme.fonts[key as keyof ResolvedTheme["fonts"]] = stringList(
          value,
          path,
          validFontName,
          diagnostics,
        );
      } else if (group === "colors") {
        const color = hexColor(value);
        if (color) theme.colors[key as keyof ResolvedTheme["colors"]] = color;
        else
          diagnose(
            diagnostics,
            path,
            "不透明な色を #RGB または #RRGGBB で指定してください。",
          );
      } else {
        const padding = key === "paddingPt" || key === "edgePaddingPt";
        if (
          typeof value !== "number" ||
          !Number.isFinite(value) ||
          (padding ? value < 0 : value <= 0)
        ) {
          diagnose(
            diagnostics,
            path,
            padding
              ? "0以上の有限のpt値を指定してください。"
              : "正の有限のpt値を指定してください。",
          );
        } else if (group === "sizes") {
          theme.sizes[key as keyof ResolvedTheme["sizes"]] = value;
        } else {
          theme.minimums[key as keyof ResolvedTheme["minimums"]] = value;
        }
      }
    }
  }
  if (!diagnostics.length && appearance !== undefined)
    applyAppearance(theme, appearance, diagnostics);
  return diagnostics.length
    ? { ok: false, diagnostics }
    : { ok: true, value: theme };
}

/** The theme object has been copied and validated before these overrides run. */
function applyAppearance(
  theme: ResolvedTheme,
  input: unknown,
  diagnostics: Diagnostic[],
) {
  const fields = record(
    input,
    "appearance",
    ["rulePt", "paddingPt", "nodeFill", "edgeFinish"],
    diagnostics,
  );
  if (!fields) return;
  function permits(
    key: keyof AppearanceOptions,
    property: string,
    expected: unknown,
    normalized: unknown,
  ) {
    const path = `appearance.${key}`;
    if (normalized === undefined) {
      diagnose(
        diagnostics,
        path,
        {
          rulePt: "罫の線幅には正の有限なpt値を指定してください。",
          paddingPt: "箱の余白には0以上の有限なpt値を指定してください。",
          nodeFill:
            "箱の面色には不透明な #RGB または #RRGGBB を指定してください。",
          edgeFinish:
            "線の仕上げにはnative・round・bevelのいずれかを指定してください。",
        }[key],
        "appearance.invalid",
      );
      return false;
    }
    if (
      theme.requiredProperties.includes(property) &&
      expected !== normalized
    ) {
      diagnostics.push({
        code: "appearance.theme-conflict",
        path,
        expected,
        actual: fields?.[key],
        message: `テーマで必須の ${property} と指定が異なります。`,
      });
      return false;
    }
    return true;
  }
  for (const key of ["rulePt", "paddingPt"] as const) {
    if (!own(fields, key)) continue;
    const val = fields[key];
    const size =
      typeof val === "number" &&
      Number.isFinite(val) &&
      (key === "rulePt" ? val > 0 : val >= 0)
        ? val
        : undefined;
    if (
      permits(key, `sizes.${key}`, theme.sizes[key], size) &&
      size !== undefined
    )
      theme.sizes[key] = size;
  }
  if (own(fields, "nodeFill")) {
    const fill = hexColor(fields.nodeFill);
    const property = nodeFillProperty(theme);
    if (
      permits(
        "nodeFill",
        property,
        theme.colors.nodeFill ?? theme.colors.paper,
        fill,
      ) &&
      fill &&
      (theme.colors.nodeFill !== undefined || fill !== theme.colors.paper)
    )
      theme.colors.nodeFill = fill;
  }
  if (own(fields, "edgeFinish")) {
    const finish = edgeFinish(fields.edgeFinish);
    if (permits("edgeFinish", "edgeFinish", theme.edgeFinish, finish) && finish)
      theme.edgeFinish = finish;
  }
}

/** Legacy themes can make paper (the original node fill) a brand requirement. */
export function nodeFillProperty(theme: ResolvedTheme) {
  return theme.colors.nodeFill !== undefined ||
    theme.requiredProperties.includes("colors.nodeFill")
    ? "colors.nodeFill"
    : "colors.paper";
}
