import { explicitLines } from "./layout/measure";
import {
  sequenceCaptionAuditRows,
  sequenceCaptionBlankSignature,
} from "./native-sequence-readability";

export type NativeLabelReadabilityRole =
  | "node"
  | "group"
  | "edge"
  | "condition";

export interface NativeLabelReadabilityDetail {
  role: NativeLabelReadabilityRole;
  label: string;
  lines: string[];
  wordSplits: number;
  stacked: boolean;
}

/** Counts describe only matched labels. Consumers must require complete and the
 * same signature before comparing candidates or publishing a measured zero. */
export interface NativeLabelReadabilityAudit {
  complete: boolean;
  measuredLabels: number;
  unmeasuredLabels: number;
  wordSplitLabels: number;
  wordSplits: number;
  stackedLabels: number;
  signature: string;
  details: NativeLabelReadabilityDetail[];
  reasons: string[];
}

const maxSource = 16384;
const maxLabels = 128;
const maxLabel = 2048;
const maxRows = 64;
const graphemes = new Intl.Segmenter("ja", { granularity: "grapheme" });
const compact = (value: string) => value.replace(/\s/gu, "");

interface LabelIntent {
  key: string;
  glyphs: string[];
  hard: Set<number>;
  spaces: Set<number>;
  signature: string;
}

function labelIntent(original: string): LabelIntent | undefined {
  if (original.length > maxLabel) return;
  let lines: string[];
  try {
    lines = explicitLines(original);
  } catch {
    return;
  }
  if (lines.length > maxRows) return;
  const glyphs: string[] = [],
    hard = new Set<number>(),
    spaces = new Set<number>();
  for (const [index, line] of lines.entries()) {
    for (const { segment } of graphemes.segment(line)) {
      if (/^\s+$/u.test(segment)) spaces.add(glyphs.length);
      else glyphs.push(segment);
    }
    if (index + 1 < lines.length) hard.add(glyphs.length);
  }
  return {
    key: glyphs.join(""),
    glyphs,
    hard,
    spaces,
    signature: JSON.stringify([glyphs, [...hard], [...spaces]]),
  };
}

const latin = (glyph: string) => /^\p{Script=Latin}\p{M}*$/u.test(glyph);
const digit = (glyph: string) => /^\p{N}$/u.test(glyph);

function insideWord(left: string, right: string, next: string) {
  if (!latin(left) || !latin(right)) return digit(left) && digit(right);
  // CamelCase and acronym boundaries carry an intentional word boundary.
  if (/^\p{Ll}/u.test(left) && /^\p{Lu}/u.test(right)) return false;
  if (/^\p{Lu}/u.test(left) && /^\p{Lu}/u.test(right) && /^\p{Ll}/u.test(next))
    return false;
  return true;
}

function naturalBoundary(intent: LabelIntent, offset: number) {
  if (intent.hard.has(offset) || intent.spaces.has(offset)) return true;
  const left = intent.glyphs[offset - 1] ?? "",
    right = intent.glyphs[offset] ?? "",
    next = intent.glyphs[offset + 1] ?? "";
  if (/^[\p{P}\p{S}]/u.test(left) || /^[\p{P}\p{S}]/u.test(right)) return true;
  if (latin(left) && latin(right)) return !insideWord(left, right, next);
  return (digit(left) && latin(right)) || (latin(left) && digit(right));
}

/** Inspect only lines whose complete text matches the original manuscript.
 * Authored breaks, spaces and identifier boundaries are not word fractures.
 * Three consecutive single-grapheme rows are a stack, unless author-specified. */
export function assessNativeLabelLines(
  original: string,
  lines: string[],
): { wordSplits: number; stacked: boolean } | undefined {
  if (!lines.length || lines.length > maxRows) return;
  const intent = labelIntent(original);
  if (!intent || lines.join("").length > maxLabel) return;
  const rows = lines.map((line) =>
    [...graphemes.segment(line)]
      .map((g) => g.segment)
      .filter((g) => !/^\s+$/u.test(g)),
  );
  if (rows.flat().join("") !== intent.key) return;
  let offset = 0,
    wordSplits = 0,
    run = 0,
    stacked = false;
  for (const [index, row] of rows.entries()) {
    const natural = naturalBoundary(intent, offset);
    run = row.length === 1 ? (natural ? 1 : run + 1) : 0;
    if (run >= 3) stacked = true;
    offset += row.length;
    if (
      row.length &&
      index + 1 < rows.length &&
      !intent.hard.has(offset) &&
      !intent.spaces.has(offset) &&
      insideWord(
        intent.glyphs[offset - 1] ?? "",
        intent.glyphs[offset] ?? "",
        intent.glyphs[offset + 1] ?? "",
      )
    )
      wordSplits++;
  }
  return { wordSplits, stacked };
}

interface SourceLabel {
  role: NativeLabelReadabilityRole;
  label: string;
  intent: LabelIntent;
}

interface StateLabel {
  label: string;
  scope: string;
  role: "node" | "group";
  named: boolean;
}

function manuscriptLabels(source: string, sequence: boolean) {
  const labels: SourceLabel[] = [];
  let complete = source.length <= maxSource;
  const add = (role: NativeLabelReadabilityRole, label: string) => {
    const intent = labelIntent(label);
    if (!intent?.key || labels.length >= maxLabels) complete = false;
    else labels.push({ role, label, intent });
  };
  if (!complete) return { complete, labels };
  const nodes = new Map<string, StateLabel>(),
    shapes = new Set<string>(),
    scopes: string[] = [];
  const identifier = "[\\p{L}\\p{N}_-]+";
  const transition = new RegExp(
    `^(${identifier}|\\[\\*\\])\\s*-->\\s*(${identifier}|\\[\\*\\])(?:\\s*:\\s*(.*))?$`,
    "u",
  );
  const quoted = new RegExp(
    `^state\\s+"([^"\\\\]*)"\\s+as\\s+(${identifier})$`,
    "u",
  );
  const composite = new RegExp(
    `^state\\s+(?:"([^"\\\\]*)"\\s+as\\s+(${identifier})|(${identifier}))\\s*\\{$`,
    "u",
  );
  const described = new RegExp(`^(${identifier})\\s*:\\s*(.+)$`, "u");
  const typed = new RegExp(
    `^state\\s+(${identifier})\\s+<<(?:choice|fork|join)>>$`,
    "u",
  );
  const simple = new RegExp(`^(?:state\\s+)?(${identifier})$`, "u");
  const node = (
    id: string,
    definition?: { label?: string; group?: boolean },
  ) => {
    if (id === "[*]") return;
    const scope = scopes.join("/"),
      prior = nodes.get(id);
    // A state ID must have one unambiguous owner. References to an ancestor
    // group are safe; a repeated local ID in sibling scopes is not.
    if (prior && prior.scope !== scope) {
      if (definition || !scopes.includes(id)) complete = false;
      return;
    }
    if (prior) {
      if (definition?.label !== undefined) {
        if (prior.named && prior.label !== definition.label) complete = false;
        prior.label = definition.label;
      }
      if (definition?.group) {
        if (prior.role === "group" || shapes.has(id)) complete = false;
        prior.role = "group";
      }
      prior.named ||= definition?.label !== undefined;
    } else
      nodes.set(id, {
        label: definition?.label ?? id,
        scope,
        role: definition?.group ? "group" : "node",
        named: definition?.label !== undefined,
      });
  };
  for (const raw of source.split(/\r?\n/u)) {
    const line = raw.trim();
    if (!line || line.startsWith("%%")) continue;
    if (sequence) {
      const condition =
        /^(?:alt|else|opt|loop|par|and|critical|option|break)\s+(.+)$/u.exec(
          line,
        );
      if (condition) add("condition", condition[1]);
      continue;
    }
    if (/^(?:stateDiagram(?:-v2)?|direction\s+(?:LR|RL|TB|BT))$/u.test(line))
      continue;
    if (
      /^(?:classDef|class|style)\s/u.test(line) ||
      /^accTitle\s*:/u.test(line)
    )
      continue;
    if (line === "}") {
      if (!scopes.length) complete = false;
      else scopes.pop();
      continue;
    }
    const group = composite.exec(line);
    if (group) {
      const id = group[2] ?? group[3];
      node(id, {
        ...(group[1] !== undefined ? { label: group[1] } : {}),
        group: true,
      });
      scopes.push(id);
      if (scopes.length > 16) return { complete: false, labels };
      continue;
    }
    const alias = quoted.exec(line),
      edge = transition.exec(line),
      description = described.exec(line),
      shape = typed.exec(line),
      bare = simple.exec(line);
    if (alias) node(alias[2], { label: alias[1] });
    else if (edge && !/[;\\]/u.test(edge[3] ?? "")) {
      node(edge[1]);
      node(edge[2]);
      if (edge[3]?.trim()) add("edge", edge[3]);
    } else if (description && !/[;\\]/u.test(description[2]))
      node(description[1], { label: description[2] });
    else if (shape) {
      node(shape[1]);
      shapes.add(shape[1]);
    } else if (bare) node(bare[1], line.startsWith("state ") ? {} : undefined);
    else complete = false;
  }
  if (scopes.length) complete = false;
  if (!sequence)
    for (const [id, state] of nodes)
      if (!shapes.has(id)) add(state.role, state.label);
  return { complete, labels };
}

/** Read outer SVG rows, not inner word tspans. Flattened HTML has several
 * sibling spans on one baseline, so equal baselines form one visual row. */
function textLines(text: Element): string[] | undefined {
  const content = text.textContent ?? "";
  if (content.length > maxLabel) return;
  const spans = [...text.children];
  if (!spans.length) return [content];
  if (
    spans.some((span) => span.localName !== "tspan") ||
    spans.length > maxRows
  )
    return;
  if (
    [...text.childNodes].some(
      (node) => node.nodeType === 3 && node.textContent?.trim(),
    )
  )
    return;
  if (spans.every((span) => span.classList.contains("row")))
    return spans.map((span) => span.textContent ?? "");
  if (spans.length === 1) {
    if (spans[0].querySelector("tspan")) return;
    return [spans[0].textContent ?? ""];
  }
  const lines: string[] = [];
  let lastY: number | undefined;
  for (const span of spans) {
    if (span.querySelector("tspan")) return;
    const value = span.textContent ?? "";
    if (!value) continue;
    if (!span.isConnected) return;
    let y: number;
    try {
      y = (span as SVGTSpanElement).getStartPositionOfChar(0).y;
    } catch {
      return;
    }
    if (!Number.isFinite(y)) return;
    if (lastY !== undefined && Math.abs(y - lastY) < 0.25)
      lines[lines.length - 1] += value;
    else {
      lines.push(value);
      lastY = y;
    }
  }
  return lines.length ? lines : undefined;
}

/** A bounded fallback for an attached plain foreignObject. Normally the print
 * pipeline has already flattened it into SVG text before this audit runs. */
function htmlLines(fo: Element): string[] | undefined {
  if (!fo.isConnected || (fo.textContent?.length ?? 0) > maxLabel) return;
  const view = fo.ownerDocument.defaultView;
  if (!view || fo.querySelectorAll("*").length > maxLabels) return;
  for (const element of fo.querySelectorAll("*")) {
    if (!["div", "p", "span", "br"].includes(element.localName)) return;
    const style = view.getComputedStyle(element);
    if (style.writingMode !== "horizontal-tb" || style.direction !== "ltr")
      return;
  }
  const walker = fo.ownerDocument.createTreeWalker(fo, 4),
    range = fo.ownerDocument.createRange(),
    lines: string[] = [];
  let current = walker.nextNode(),
    lastY: number | undefined,
    measured = 0;
  while (current) {
    const node = current as Text;
    for (const { segment, index } of graphemes.segment(node.data)) {
      if (++measured > maxLabel) return;
      range.setStart(node, index);
      range.setEnd(node, index + segment.length);
      const rects = [...range.getClientRects()].filter(
        (r) => r.width > 0 && r.height > 0,
      );
      if (!rects.length && /^\s+$/u.test(segment)) continue;
      if (rects.length !== 1) return;
      const y = rects[0].top;
      if (lastY !== undefined && Math.abs(y - lastY) < 0.5)
        lines[lines.length - 1] += segment;
      else {
        lines.push(segment);
        lastY = y;
      }
      if (lines.length > maxRows) return;
    }
    current = walker.nextNode();
  }
  return lines.length ? lines : undefined;
}

interface RenderedLabel {
  role: NativeLabelReadabilityRole;
  lines: string[] | undefined;
  generatedBlank?: boolean[];
}

function renderedLabels(root: Element, sequence: boolean): RenderedLabel[] {
  if (sequence) {
    const labels: RenderedLabel[] = [];
    let pending: string[] = [];
    let generatedBlank: boolean[] = [];
    for (const text of root.querySelectorAll(
      "text.loopText,text.sectionTitle",
    )) {
      const rows = textLines(text);
      const markers = [
        text,
        ...text.querySelectorAll("[data-zg-sequence-blank]"),
      ].filter((node) => node.hasAttribute("data-zg-sequence-blank"));
      if (
        !rows ||
        (markers.length &&
          (rows.length !== 1 ||
            markers.length !== 1 ||
            markers[0].getAttribute("data-zg-sequence-blank") !==
              "normalized" ||
            markers[0].textContent !== "\u200b" ||
            markers[0].childElementCount))
      ) {
        labels.push({ role: "condition", lines: undefined });
        pending = [];
        generatedBlank = [];
        continue;
      }
      if (!pending.length && !rows.join("").trimStart().startsWith("[")) {
        labels.push({ role: "condition", lines: undefined });
        continue;
      }
      pending.push(...rows);
      generatedBlank.push(...rows.map(() => Boolean(markers.length)));
      if (pending.length > maxRows) {
        labels.push({ role: "condition", lines: undefined });
        pending = [];
        generatedBlank = [];
      } else if (pending.join("").trimEnd().endsWith("]")) {
        pending[0] = pending[0].replace(/^(\s*)\[/u, "$1");
        const end = pending.length - 1;
        pending[end] = pending[end].replace(/\](\s*)$/u, "$1");
        while (pending.length && !pending[0].trim()) {
          pending.shift();
          generatedBlank.shift();
        }
        while (pending.length && !pending.at(-1)?.trim()) {
          pending.pop();
          generatedBlank.pop();
        }
        labels.push({ role: "condition", lines: pending, generatedBlank });
        pending = [];
        generatedBlank = [];
      }
      if (labels.length > maxLabels) break;
    }
    if (pending.length) labels.push({ role: "condition", lines: undefined });
    return labels;
  }
  const labels: RenderedLabel[] = [];
  const owners = "g.node,g.edgeLabel,g.cluster,g.statediagram-cluster";
  for (const owner of root.querySelectorAll(owners)) {
    const group = owner.matches("g.cluster,g.statediagram-cluster");
    const elements = [...owner.querySelectorAll("text,foreignObject")].filter(
      (element) =>
        element.textContent?.trim() &&
        element.closest(owners) === owner &&
        (!group ||
          element.closest("g.cluster-label")?.closest(owners) === owner),
    );
    if (!elements.length) continue; // Start/end, choice, fork and join shapes.
    const role = group
      ? "group"
      : owner.classList.contains("edgeLabel")
        ? "edge"
        : "node";
    labels.push({
      role,
      lines:
        elements.length === 1
          ? elements[0].localName === "foreignObject"
            ? htmlLines(elements[0])
            : textLines(elements[0])
          : undefined,
    });
    if (labels.length > maxLabels) break;
  }
  return labels;
}

/** State node/group/edge labels and sequence fragment conditions only. No Mermaid
 * parser changes: match complete visible text to manuscript intent, or report
 * an incomplete audit. Source matching is bounded and linear in label count. */
export function inspectNativeLabelReadability(
  root: Element,
  kind: string,
  source: string,
): NativeLabelReadabilityAudit {
  const result: NativeLabelReadabilityAudit = {
    complete: false,
    measuredLabels: 0,
    unmeasuredLabels: 0,
    wordSplitLabels: 0,
    wordSplits: 0,
    stackedLabels: 0,
    signature: "",
    details: [],
    reasons: [],
  };
  if (!["stateDiagram", "stateDiagram-v2", "sequenceDiagram"].includes(kind)) {
    result.reasons.push("unsupported-diagram");
    return result;
  }
  if (
    source.length > maxSource ||
    root.querySelectorAll("text,foreignObject").length > 512
  ) {
    result.reasons.push("audit-limit");
    return result;
  }
  const sequence = kind === "sequenceDiagram",
    manuscript = manuscriptLabels(source, sequence),
    rendered = renderedLabels(root, sequence),
    byKey = new Map<string, SourceLabel[]>();
  if (!manuscript.complete) result.reasons.push("unsupported-source");
  if (rendered.length > maxLabels) result.reasons.push("audit-limit");
  result.signature = JSON.stringify([
    kind,
    manuscript.labels
      .map((label) => [label.role, label.intent.signature])
      .sort(),
  ]);
  for (const label of manuscript.labels) {
    const key = `${label.role}:${label.intent.key}`;
    const bucket = byKey.get(key) ?? [];
    bucket.push(label);
    byKey.set(key, bucket);
  }
  const issues = new Set<string>();
  for (const label of rendered.slice(0, maxLabels)) {
    if (!label.lines) {
      issues.add("unmeasurable-lines");
      continue;
    }
    const keyLines = label.lines.map((row, index) =>
      label.generatedBlank?.[index] ? "" : row,
    );
    const matches = byKey.get(`${label.role}:${compact(keyLines.join(""))}`);
    if (!matches?.length) {
      issues.add("rendered-label-unmatched");
      continue;
    }
    if (
      matches.some(
        (match) =>
          match.intent.signature !== matches[0].intent.signature ||
          (sequence &&
            sequenceCaptionBlankSignature(match.label) !==
              sequenceCaptionBlankSignature(matches[0].label)),
      )
    ) {
      issues.add("ambiguous-source-label");
      continue;
    }
    const original = matches[0],
      lines = sequence
        ? sequenceCaptionAuditRows(
            original.label,
            label.lines,
            label.generatedBlank ?? label.lines.map(() => false),
          )
        : label.lines,
      measured = lines && assessNativeLabelLines(original.label, lines);
    if (!measured || !lines) {
      issues.add("unmeasurable-lines");
      continue;
    }
    matches.shift();
    result.details.push({
      role: label.role,
      label: original.label,
      lines,
      ...measured,
    });
    result.wordSplits += measured.wordSplits;
    result.wordSplitLabels += Number(measured.wordSplits > 0);
    result.stackedLabels += Number(measured.stacked);
  }
  if ([...byKey.values()].some((labels) => labels.length))
    issues.add("source-label-unmatched");
  result.measuredLabels = result.details.length;
  result.unmeasuredLabels =
    Math.max(manuscript.labels.length, rendered.length) - result.measuredLabels;
  result.reasons.push(...issues);
  result.complete = result.reasons.length === 0;
  return result;
}
