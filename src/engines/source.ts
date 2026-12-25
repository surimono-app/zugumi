import { type MermaidGraph, parseMermaid } from "beautiful-mermaid";
import { sourceColor, sourceFont, sourcePt } from "../theme/styles";
import { EngineError } from "./types";

// These exact tokens fail as standalone node identifiers in the pinned
// official flowchart parser. Identical words remain valid inside a label.
const reservedIds = new Set(
  "call end subgraph style class classDef href linkStyle graph flowchart interpolate _self _blank".split(
    " ",
  ),
);
const idPattern = /^[A-Za-z_](?:[A-Za-z0-9_]|-(?=[A-Za-z0-9_]))*/;
const idsPattern = /^[A-Za-z_][\w-]*(?:,[A-Za-z_][\w-]*)*$/;
const closeFor: Record<string, string> = { "[": "]", "(": ")", "{": "}" };

interface Statement {
  text: string;
  line: number;
}
export interface ExtractedStyle {
  targetRole?: "node" | "group";
  target: string;
  property: string;
  value: string;
  location: string;
}

function failSource(line: number, message: string): never {
  throw new EngineError("source-unsupported", `source.line[${line}]`, message);
}

// Mermaid statements may contain separators inside quoted labels, shapes or edge labels.
function statements(source: string): Statement[] {
  const result: Statement[] = [];
  const ends: string[] = [];
  let quoted = false;
  let pipe = false;
  let buffer = "";
  let hasContent = false;
  let line = 1;
  let first = 1;
  function finish() {
    const text = buffer.trim();
    if (text && !text.startsWith("%%")) result.push({ text, line: first });
    buffer = "";
    hasContent = false;
  }
  const normalized = source.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n");
  for (let i = 0; i < normalized.length; i++) {
    const char = normalized[i];
    if (!hasContent && !/\s/.test(char)) {
      first = line;
      hasContent = true;
    }
    if (!quoted && !pipe && !ends.length && normalized.startsWith("%%", i)) {
      const end = normalized.indexOf("\n", i);
      if (end < 0) break;
      i = end - 1;
      continue;
    }
    if (char === '"') quoted = !quoted;
    if (!quoted) {
      if (char === "|" && !ends.length) pipe = !pipe;
      else if (!pipe && Object.hasOwn(closeFor, char))
        ends.push(closeFor[char]);
      else if (!pipe && ends.at(-1) === char) ends.pop();
    }
    if ((char === ";" || char === "\n") && !quoted && !pipe && !ends.length)
      finish();
    else buffer += char;
    if (char === "\n") line++;
  }
  finish();
  return result;
}

function maskLabels(text: string) {
  // Keep ::: following a shape or ID, but remove all literal label text.
  let out = "";
  let quoted = false;
  let pipe = false;
  const ends: string[] = [];
  for (const char of text) {
    if (char === '"') quoted = !quoted;
    if (!quoted) {
      if (char === "|" && !ends.length) pipe = !pipe;
      else if (!pipe && Object.hasOwn(closeFor, char))
        ends.push(closeFor[char]);
      else if (!pipe && ends.at(-1) === char) {
        ends.pop();
        continue;
      }
    }
    if (!ends.length && !pipe && !quoted && char !== '"' && char !== "|")
      out += char;
  }
  return out;
}

function styleValue(property: string, value: string, line: number): string {
  if (["fill", "stroke", "color"].includes(property) && sourceColor(value))
    return value;
  if (
    (property === "stroke-width" || property === "font-size") &&
    sourcePt(value) !== undefined
  )
    return value.replace(/\s+(px|pt)$/i, "$1").toLowerCase();
  if (property === "font-family") {
    const family = sourceFont(value);
    if (family) return family;
  }
  failSource(
    line,
    `このスタイルは静的な図で再現できません（${property}: ${value}）。`,
  );
}

function readDeclarations(
  raw: string,
  line: number,
): Omit<ExtractedStyle, "target">[] {
  return raw.split(",").map((declaration) => {
    const colon = declaration.indexOf(":");
    if (colon < 1) failSource(line, "スタイルにはプロパティと値が必要です。");
    const property = declaration.slice(0, colon).trim().toLowerCase();
    const value = styleValue(
      property,
      declaration.slice(colon + 1).trim(),
      line,
    );
    return { property, value, location: `source.line[${line}]` };
  });
}

export function extractSourceStyles(source: string): ExtractedStyle[] {
  return stylesFromStatements(statements(source));
}

function stylesFromStatements(parsed: readonly Statement[]): ExtractedStyle[] {
  const classes = new Map<string, Omit<ExtractedStyle, "target">[]>();
  const assignments: { target: string; name: string; line: number }[] = [];
  const explicit: ExtractedStyle[] = [];
  const groups = new Set<string>();
  for (const { text, line } of parsed) {
    const group = /^subgraph\s+([A-Za-z_][\w-]*)(?=\s|\[|$)/.exec(text);
    if (group) groups.add(group[1]);
    const style = /^(style|classDef)\s+(\S+)\s+(.+)$/i.exec(text);
    if (style) {
      const [, kind, targets, raw] = style;
      if (!idsPattern.test(targets) || targets === "default")
        failSource(line, "クラス・ノードは個別の名前で指定してください。");
      if (kind.toLowerCase() === "style" && targets.includes(","))
        failSource(
          line,
          "style はノードまたはグループごとに一行ずつ指定してください。複数の対象には class を利用できます。",
        );
      const declarations = readDeclarations(raw, line);
      for (const target of targets.split(",")) {
        if (kind.toLowerCase() === "classdef") {
          classes.set(target, [
            ...(classes.get(target) ?? []),
            ...declarations,
          ]);
        } else {
          for (const item of declarations) explicit.push({ ...item, target });
        }
      }
    } else if (/^class\s/.test(text)) {
      const match = /^class\s+(\S+)\s+([\w-]+)$/.exec(text);
      if (!match || !idsPattern.test(match[1]))
        failSource(line, "クラス割当を解釈できません。");
      for (const target of match[1].split(","))
        assignments.push({ target, name: match[2], line });
    } else if (/^(?:style|classDef|class)\b/i.test(text)) {
      failSource(line, "原文のスタイル指定を読み取れません。");
    } else if (text.includes(":::")) {
      const bare = maskLabels(text);
      for (const match of bare.matchAll(
        /([A-Za-z_][\w-]*):::([A-Za-z_][\w-]*)/g,
      )) {
        assignments.push({ target: match[1], name: match[2], line });
      }
    }
  }
  const result: ExtractedStyle[] = [];
  for (const { target, name, line } of assignments) {
    const values = classes.get(name);
    if (!values) failSource(line, `クラス「${name}」の定義がありません。`);
    for (const value of values) result.push({ ...value, target });
  }
  return [...result, ...explicit].map((style) =>
    groups.has(style.target) ? { ...style, targetRole: "group" } : style,
  );
}

/** The one node attribute that the print layout draws: a hexagon by any of its
 * Mermaid names. A label in the same braces would be Markdown. Without a space
 * after the colon Mermaid reads no shape at all. */
const hexagonShape =
  /@\{(?:[ \t]*|[ \n]*)shape[ \t]*:[ \t]+(?:hexagon|hex|prepare)[ \t\n]*\}/g;
const directive = /\b(?:click|href|linkStyle|link|accDescr)\b/i;

/** The statements below can miss what follows "%%", a bar or a bracket in an
 * edge label. The attribute is admitted only where nothing could be missed:
 * no "%%" after other text on a line, and no word of an unsupported directive,
 * not even in a label. Mermaid draws the refused ones. */
function admitsHexagons(source: string) {
  return source
    .split(/[\r\n]/)
    .every(
      (line) =>
        /^\s*%%/.test(line) || !(line.includes("%%") || directive.test(line)),
    );
}

export function validateSource(source: string) {
  if (typeof source !== "string" || !source.trim())
    failSource(1, "フローチャート原文を指定してください。");
  if (/%%\s*\{/.test(source))
    failSource(1, "図内の初期化設定は利用できません。");
  const parsed = statements(source);
  if (!/^(?:flowchart|graph)(?:\s|$)/.test(parsed[0]?.text ?? ""))
    failSource(
      1,
      "この配置方式には flowchart または graph の原稿を指定してください。",
    );
  const hexagons = admitsHexagons(source);
  for (const { text, line } of parsed) {
    const available = (
      hexagons ? text.replace(hexagonShape, "") : text
    ).replace(/<br\s*\/?\s*>/gi, "");
    if (
      /<\/?[a-z!][\w:-]*(?:\s|\/?\s*>)/i.test(available) ||
      /@\s*\{/.test(available) ||
      /\$\$|\x60/.test(available)
    )
      failSource(
        line,
        "HTML・数式・拡張ラベルの静的な再現には対応していません。改行には <br/> を使用できます。",
      );
    if (/^(?:click|href|linkStyle|link|accDescr\s*\{)\b/i.test(text))
      failSource(line, "この命令は静的フローチャートで再現できません。");
  }
  return { statements: parsed, styles: stylesFromStatements(parsed) };
}

function incompatible(line: number, message: string): never {
  throw new EngineError(
    "beautiful-incompatible",
    `source.line[${line}]`,
    message,
  );
}

type ExpectedEdge = Pick<
  MermaidGraph["edges"][number],
  "source" | "target" | "label" | "style" | "hasArrowStart" | "hasArrowEnd"
>;

interface CandidateNode {
  id: string;
  label?: string;
  shape?: string;
  rest: string;
}
function candidateNode(input: string, line: number): CandidateNode {
  const id = idPattern.exec(input)?.[0];
  if (!id) incompatible(line, "Beautiful Mermaidでノードを照合できません。");
  if (reservedIds.has(id))
    incompatible(
      line,
      `「${id}」は公式Mermaid 12.2.0が予約しているノードIDです。`,
    );
  let rest = input.slice(id.length).trimStart();
  let label: string | undefined, shape: string | undefined;
  if (Object.hasOwn(closeFor, rest[0])) {
    const open = rest[0],
      end = closeFor[open];
    // The supported subset intentionally excludes nested shapes and Markdown.
    const quoted = rest.startsWith(`${open}"`);
    const k = quoted ? rest.indexOf(`"${end}`, 2) : rest.indexOf(end, 1);
    if (k < 0) incompatible(line, "ラベルの閉じ記号がありません。");
    label = rest.slice(quoted ? 2 : 1, k).replace(/<br\s*\/?\s*>/gi, "\n");
    if (!quoted && /[[\](){}]/.test(label))
      incompatible(line, "複合形状の照合には対応していません。");
    shape = { "[": "rectangle", "(": "rounded", "{": "diamond" }[open];
    rest = rest.slice(k + (quoted ? 2 : 1)).trimStart();
  }
  rest = rest.replace(/^:::[A-Za-z_][\w-]*/, "").trimStart();
  return { id, label, shape, rest };
}

// Build an independent record of a deliberately small source grammar. In
// particular, splitting ";" here exposes statements the 1.1.3 parser omits.
export function inspectBeautiful(
  source: string,
  parsed: readonly Statement[] = validateSource(source).statements,
): MermaidGraph {
  const [header, ...body] = parsed;
  const direction = /^(?:graph|flowchart)\s+(TD|TB|BT|LR|RL)$/.exec(
    header.text,
  )?.[1];
  if (!direction) incompatible(header.line, "配置方向を照合できません。");
  const nodes = new Map<string, { label: string; shape: string }>();
  const groups = new Map<string, { label: string; nodes: Set<string> }>();
  const edges: ExpectedEdge[] = [];
  let group: string | undefined;
  function remember(node: CandidateNode) {
    if (!nodes.has(node.id) || node.label !== undefined)
      nodes.set(node.id, {
        label: node.label ?? node.id,
        shape: node.shape ?? "rectangle",
      });
    if (group) groups.get(group)?.nodes.add(node.id);
  }
  for (const { text, line } of body) {
    if (/^(?:classDef|style|class)\s/.test(text)) {
      if (/(?:\s|,)font-family\s*:\s*"/i.test(text))
        incompatible(
          line,
          "公式フローチャートのスタイル宣言は二重引用符付きの書体名を解析できません。",
        );
      continue;
    }
    if (text === "end") {
      if (!group) incompatible(line, "グループの閉じ位置を照合できません。");
      group = undefined;
      continue;
    }
    if (/^subgraph\b/.test(text)) {
      const m = /^subgraph\s+([A-Za-z_][\w-]*)\s*(?:\[([^\]]+)\])?$/.exec(text);
      if (!m || group || groups.has(m[1]))
        incompatible(line, "入れ子やこの見出し形式のグループは未対応です。");
      group = m[1];
      groups.set(group, { label: m[2] ?? group, nodes: new Set() });
      continue;
    }
    let node = candidateNode(text, line);
    remember(node);
    while (node.rest) {
      const arrow =
        /^(<-->|<--|-->|---|-\.->|-\.-|==>|===)\s*(?:\|([^|]+)\|\s*)?/.exec(
          node.rest,
        );
      if (!arrow)
        incompatible(line, "この接続・端点または文の後半を照合できません。");
      const next = candidateNode(node.rest.slice(arrow[0].length), line);
      remember(next);
      edges.push({
        source: node.id,
        target: next.id,
        style: arrow[1].includes(".")
          ? "dotted"
          : arrow[1].includes("=")
            ? "thick"
            : "solid",
        label: arrow[2]?.replace(/<br\s*\/?\s*>/gi, "\n"),
        hasArrowStart: arrow[1].startsWith("<"),
        hasArrowEnd: arrow[1].endsWith(">"),
      });
      node = next;
    }
  }
  if (group) incompatible(header.line, "グループを閉じてください。");
  let actual: MermaidGraph;
  try {
    actual = parseMermaid(source);
  } catch {
    incompatible(header.line, "Beautiful Mermaidで構文を解析できません。");
  }
  if (
    actual.direction !== direction ||
    actual.nodes.size !== nodes.size ||
    actual.edges.length !== edges.length ||
    actual.subgraphs.length !== groups.size
  )
    incompatible(
      header.line,
      "原文とBeautiful Mermaidのノード・辺・グループ数または方向が一致しません。",
    );
  for (const [id, expected] of nodes) {
    const raw = actual.nodes.get(id);
    if (!raw || raw.label !== expected.label || raw.shape !== expected.shape)
      incompatible(
        header.line,
        `ノード「${id}」の文字、改行または形状が一致しません。`,
      );
  }
  for (const [index, edge] of edges.entries()) {
    const raw = actual.edges[index];
    if (
      Object.keys(edge).some(
        (key) =>
          raw[key as keyof ExpectedEdge] !== edge[key as keyof ExpectedEdge],
      )
    )
      incompatible(
        header.line,
        `辺「${edge.source}→${edge.target}」の接続・端点・線種・ラベルが一致しません。`,
      );
  }
  for (const raw of actual.subgraphs) {
    const expected = groups.get(raw.id);
    if (
      !expected ||
      expected.label !== raw.label ||
      raw.children.length ||
      expected.nodes.size !== raw.nodeIds.length ||
      raw.nodeIds.some((id) => !expected.nodes.has(id))
    )
      incompatible(
        header.line,
        `グループ「${raw.id}」の見出しまたは所属が一致しません。`,
      );
  }
  return actual;
}
