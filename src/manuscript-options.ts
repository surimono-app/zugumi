import type { DiagramRequest } from "./contract";
import { mmToPt, type PaperInput } from "./paper";
import { builtinThemes } from "./theme/presets";
import type { AppearanceOptions, Diagnostic, Result } from "./theme/types";

/** Print hints are ordinary Mermaid comments. Their narrow schema excludes
 * executable Mermaid configuration, network resources and host permissions. */
export interface ManuscriptOptions {
  theme?: keyof typeof builtinThemes;
  paperFold?: DiagramRequest["paperFold"];
  paperFoldStyle?: DiagramRequest["paperFoldStyle"];
  paperFoldWhen?: DiagramRequest["paperFoldWhen"];
  paperFoldLanes?: number;
  paperFit?: DiagramRequest["paperFit"];
  nativeOrientation?: DiagramRequest["nativeOrientation"];
  minFontSizePt?: number;
  appearance?: AppearanceOptions;
}

export interface ManuscriptRule {
  dimension: "width" | "height";
  maximumMm: number;
  options: ManuscriptOptions;
}
export interface ManuscriptInput {
  /** Mermaid text with only recognized preamble lines emptied, preserving locations. */
  source: string;
  options: ManuscriptOptions;
  /** Paper-specific overrides in declaration order. Omitted for plain manuscripts. */
  rules?: ManuscriptRule[];
}

function oneOf<T extends string>(value: string, ...choices: T[]): value is T {
  return choices.some((choice) => choice === value);
}

function applyPair(options: ManuscriptOptions, key: string, value: string) {
  switch (key) {
    case "orientation":
      if (!oneOf(value, "auto", "preserve")) return false;
      options.nativeOrientation = value;
      return true;
    case "fit":
      if (!oneOf(value, "auto", "fixed")) return false;
      options.paperFit = value;
      return true;
    case "minFontPt": {
      const pt = Number(value);
      if (!/^\d+(?:\.\d+)?$/u.test(value) || !(pt >= 7 && pt <= 12))
        return false;
      options.minFontSizePt = pt;
      return true;
    }
    case "fold":
      if (!oneOf(value, "off", "auto", "linear", "branches")) return false;
      options.paperFold = value;
      return true;
    case "style":
      if (!oneOf(value, "auto", "snake", "return")) return false;
      options.paperFoldStyle = value;
      return true;
    case "when":
      if (!oneOf(value, "overflow", "elongated")) return false;
      options.paperFoldWhen = value;
      return true;
    case "lanes": {
      const count = Number(value);
      if (
        !/^[1-9]\d*$/u.test(value) ||
        !Number.isSafeInteger(count) ||
        count < 2
      )
        return false;
      options.paperFoldLanes = count;
      return true;
    }
    case "theme":
      if (!Object.hasOwn(builtinThemes, value)) return false;
      options.theme = value as keyof typeof builtinThemes;
      return true;
    case "rulePt":
    case "paddingPt": {
      const pt = Number(value);
      if (
        !/^\d+(?:\.\d+)?$/u.test(value) ||
        !Number.isFinite(pt) ||
        (key === "rulePt" ? !(pt > 0 && pt <= 12) : pt > 144)
      )
        return false;
      options.appearance ??= {};
      options.appearance[key] = pt;
      return true;
    }
    case "nodeFill":
      if (!/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/iu.test(value)) return false;
      options.appearance ??= {};
      options.appearance.nodeFill = value;
      return true;
    case "edgeFinish":
      if (!oneOf(value, "native", "round", "bevel")) return false;
      options.appearance ??= {};
      options.appearance.edgeFinish = value;
      return true;
    default:
      return false;
  }
}

function scopedOptions(
  input: ManuscriptInput,
  paper: Pick<PaperInput, "widthPt" | "heightPt">,
): ManuscriptOptions {
  let options = input.options;
  for (const rule of input.rules ?? []) {
    const value = paper[rule.dimension === "width" ? "widthPt" : "heightPt"];
    if (value > mmToPt(rule.maximumMm) + 1e-8) continue;
    const scoped = rule.options;
    options = { ...options };
    if (scoped.paperFold !== undefined || scoped.paperFoldLanes !== undefined) {
      delete options.paperFoldLanes;
      if (scoped.paperFold === "off") {
        delete options.paperFoldStyle;
        delete options.paperFoldWhen;
      }
    }
    Object.assign(options, scoped);
    if (scoped.paperFoldLanes !== undefined && scoped.paperFold === undefined)
      options.paperFold = "branches";
    else if (
      (scoped.paperFoldWhen || scoped.paperFoldStyle) &&
      (!options.paperFold || options.paperFold === "off")
    )
      options.paperFold = "auto";
  }
  return options;
}

export function parseManuscriptOptions(
  source: string,
  enabled: boolean,
  paper?: Pick<PaperInput, "widthPt" | "heightPt">,
): Result<ManuscriptInput> {
  const options: ManuscriptOptions = {};
  if (!source.includes("zugumi:"))
    return { ok: true, value: { source, options } };
  // Stop at the first body statement. A large graph with a marker inside a label
  // should not allocate an array for every line of the graph.
  const lines = /([^\r\n]*)(?:\r\n|[\r\n]|$)/guy;
  const kept: string[] = [];
  let cursor = 0,
    line = 0,
    first = true,
    frontmatter = false,
    directive = false;
  const diagnostics: Diagnostic[] = [];
  const seen = new Map<string, number>();
  const rules: ManuscriptRule[] = [];
  let header = false;
  function invalid(line: number, key: string, message: string) {
    diagnostics.push({
      code: "manuscript-option.invalid",
      path: key ? `manuscriptOptions.${key}` : "manuscriptOptions",
      location: `source.line[${line}]`,
      message: `${line}行目の組版指定　${message}`,
    });
  }
  for (
    let item = lines.exec(source);
    item?.[0].length;
    item = lines.exec(source)
  ) {
    line++;
    const raw = item[1],
      text = raw.trim();
    if (!text) continue;
    if (frontmatter) {
      if (text === "---") frontmatter = false;
      continue;
    }
    if (directive) {
      if (text.endsWith("}%%")) directive = false;
      continue;
    }
    if (first && text === "---") {
      first = false;
      frontmatter = true;
      continue;
    }
    first = false;
    if (!text.startsWith("%%")) {
      // A one-line diagram declaration may precede metadata. Once the body
      // starts we never mistake a line inside a multiline label for an option.
      if (header || !/^[\w-]+(?:[ \t]+(?:TB|TD|BT|RL|LR))?;?$/iu.test(text))
        break;
      header = true;
      continue;
    }
    if (text.startsWith("%%{")) {
      directive = !text.endsWith("}%%");
      continue;
    }
    const match = /^%%[ \t]+zugumi:(.*)$/u.exec(text);
    if (!match) continue;
    kept.push(
      source.slice(cursor, item.index + (raw.startsWith("\uFEFF") ? 1 : 0)),
    );
    cursor = item.index + raw.length;
    if (!enabled) continue;
    let pairs = match[1].trim();
    let target = options;
    let keys = seen;
    if (pairs.startsWith("[")) {
      const selector = /^\[(width|height)<=(\d+(?:\.\d+)?)mm\](?:\s+|$)/u.exec(
        pairs,
      );
      const maximumMm = Number(selector?.[2]);
      if (!selector || !Number.isFinite(maximumMm) || maximumMm <= 0) {
        invalid(
          line,
          "condition",
          "[width<=125mm] または [height<=80mm] の形で本文の上限を指定してください。",
        );
        continue;
      }
      target = {};
      keys = new Map<string, number>();
      rules.push({
        dimension: selector[1] as "width" | "height",
        maximumMm,
        options: target,
      });
      pairs = pairs.slice(selector[0].length).trim();
    }
    if (!pairs) invalid(line, "", "key=value を指定してください。");
    else
      for (const token of pairs.split(/[ \t]+/u)) {
        const equal = token.indexOf("=");
        const key = equal < 0 ? token : token.slice(0, equal);
        if (keys.has(key))
          invalid(
            line,
            key,
            `「${key}」は既に${keys.get(key)}行目で指定しています。`,
          );
        else if (
          equal < 1 ||
          (target !== options &&
            ![
              "fold",
              "lanes",
              "when",
              "style",
              "fit",
              "minFontPt",
              "orientation",
            ].includes(key)) ||
          !applyPair(target, key, token.slice(equal + 1))
        )
          invalid(
            line,
            key,
            `「${token}」を使用できません。対応する項目名と値を確認してください。`,
          );
        keys.set(key, line);
      }
    if (
      target !== options &&
      target.paperFold === "off" &&
      (keys.has("lanes") || keys.has("style") || keys.has("when"))
    )
      invalid(line, "fold", "fold=off と段数・読み順・条件は併用できません。");
  }
  const foldHint = ["lanes", "style", "when"].find((key) => seen.has(key));
  if (foldHint && options.paperFold === "off")
    invalid(
      seen.get(foldHint) as number,
      foldHint,
      `fold=off と ${foldHint} は併用できません。`,
    );
  else if (foldHint && !options.paperFold)
    options.paperFold = options.paperFoldLanes ? "branches" : "auto";
  if (diagnostics.length) return { ok: false, diagnostics };
  const input: ManuscriptInput = {
    source: kept.length ? kept.join("") + source.slice(cursor) : source,
    options,
    ...(rules.length && { rules }),
  };
  return {
    ok: true,
    value:
      paper && rules.length
        ? { ...input, options: scopedOptions(input, paper) }
        : input,
  };
}

export function readManuscriptOptions(
  source: string,
  paper?: Pick<PaperInput, "widthPt" | "heightPt">,
): Result<ManuscriptInput> {
  return parseManuscriptOptions(source, true, paper);
}

/** Explicit request values override each authored setting individually. */
export function applyManuscriptOptions(
  request: DiagramRequest,
  input: ManuscriptInput,
): DiagramRequest {
  const value = input.options;
  if (request.source === input.source && !Object.keys(value).length)
    return request;
  const appearance =
    value.appearance &&
    (request.appearance === undefined ||
      (request.appearance !== null &&
        typeof request.appearance === "object" &&
        !Array.isArray(request.appearance)))
      ? { ...value.appearance, ...request.appearance }
      : request.appearance;
  return {
    ...request,
    source: input.source,
    theme:
      request.theme === undefined && value.theme
        ? builtinThemes[value.theme]
        : request.theme,
    paperFit: request.paperFit ?? value.paperFit,
    nativeOrientation: request.nativeOrientation ?? value.nativeOrientation,
    minFontSizePt: request.minFontSizePt ?? value.minFontSizePt,
    paperFold: request.paperFold ?? value.paperFold,
    paperFoldWhen: request.paperFoldWhen ?? value.paperFoldWhen,
    paperFoldStyle: request.paperFoldStyle ?? value.paperFoldStyle,
    paperFoldLanes: request.paperFoldLanes ?? value.paperFoldLanes,
    appearance,
  };
}

/** A host preference fills in only what neither the request nor the manuscript
 * decided. Call after applyManuscriptOptions, and for flowcharts alone: other
 * families take any folding option as a reason to keep their stock layout. */
export function applyDefaultFold(request: DiagramRequest): DiagramRequest {
  const { defaultPaperFold, paperFold, paperFit } = request;
  return defaultPaperFold && paperFold === undefined && paperFit !== "fixed"
    ? { ...request, paperFold: defaultPaperFold }
    : request;
}
