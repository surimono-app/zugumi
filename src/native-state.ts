import { breakLabel, wrappingMetrics } from "./layout/measure";
import { flatStateLabels } from "./native-state-labels";

/** A Latin identifier may wrap at its visible word boundaries in the final
 * flat-state alternative. Keep a long indivisible word wider than the requested
 * budget; character-level squeezing would recreate the readability defect. */
function identifierLines(
  label: string,
  width: number,
  measure: (text: string) => number,
): string[] | undefined {
  if (label.length > 512 || !/^[A-Za-z][A-Za-z0-9_-]*$/u.test(label)) return;
  const tokens = label.split(
    /(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[_-])|(?<=[A-Za-z])(?=[0-9])|(?<=[0-9])(?=[A-Za-z])/u,
  );
  if (tokens.length < 2 || tokens.length > 32) return;
  const lines: string[] = [];
  for (const token of tokens) {
    const last = lines.at(-1);
    const measured = measure((last ?? "") + token);
    if (!Number.isFinite(measured) || measured < 0) return;
    if (last !== undefined && measured <= width)
      lines[lines.length - 1] += token;
    else lines.push(token);
  }
  return lines.length > 1 && lines.length <= 8 ? lines : undefined;
}

/** A display-only alternative using public state label line breaks. State IDs,
 * transitions, notes and nested direction declarations remain in Mermaid's
 * control. Unknown or explicitly formatted labels retain their exact spelling. */
export function stateLabelCandidate(
  source: string,
  paperWidthPx: number,
  measure: (text: string) => number,
  layout?: "dagre",
) {
  if (
    source.length > 8192 ||
    !Number.isFinite(paperWidthPx) ||
    paperWidthPx <= 0
  )
    return source;
  const spare = flatStateLabelBudget(source, paperWidthPx, layout);
  const nodeWidth = Math.max(48, Math.min(96, paperWidthPx / 10), spare ?? 0);
  const edgeWidth = Math.max(36, Math.min(84, paperWidthPx / 12), spare ?? 0);
  const labels =
    layout === "dagre" ? flatStateLabels(source)?.nodes : undefined;
  let inNote = false;
  const candidate = source
    .split("\n")
    .map((line) => {
      if (/^\s*note\b/iu.test(line)) {
        inNote = !line.includes(":");
        return line;
      }
      if (/^\s*end note\s*$/iu.test(line)) {
        inNote = false;
        return line;
      }
      if (
        inNote ||
        /^\s*%%/u.test(line) ||
        /[;\\]|<\/?[a-z][^>]*>/iu.test(line)
      )
        return line;
      const state =
        /^(\s*state\s+")([^"\r\n]+)("\s+as\s+[\p{L}\p{N}_-]+\s*(?:\{\s*)?)$/u.exec(
          line,
        );
      const edge =
        /^(\s*(?:[\p{L}\p{N}_-]+|\[\*\])\s*-->\s*(?:[\p{L}\p{N}_-]+|\[\*\])\s*:\s*)([^"\r\n]+)$/u.exec(
          line,
        );
      const description = labels
        ? /^(\s*[\p{L}\p{N}_-]+\s*:[ \t]*)([^"\r\n]+?)([ \t]*\r?)$/u.exec(line)
        : undefined;
      const match = state ?? description ?? edge;
      if (!match || match[2].length > 512) return line;
      const label = match[2];
      const width = state || description ? nodeWidth : edgeWidth;
      const identifier =
        layout === "dagre" ? identifierLines(label, width, measure) : undefined;
      const lines = identifier ?? breakLabel(label, width, measure, true);
      if (
        lines.length < 2 ||
        (!identifier && wrappingMetrics(label, lines).wordSplits)
      )
        return line;
      return (
        match[1] + lines.join("<br/>") + (state || description ? match[3] : "")
      );
    })
    .join("\n");
  // Append aliases after every existing statement. Replacing a plain `state ID`
  // in place makes Mermaid register that node earlier than its first edge and
  // changes DOM ordering, invalidating the established topology signature.
  const aliases: string[] = [];
  for (const [id, definition] of labels ?? []) {
    if (definition.named) continue;
    const rows = identifierLines(id, nodeWidth, measure);
    if (rows) aliases.push(`state "${rows.join("<br/>")}" as ${id}`);
  }
  if (!aliases.length) return candidate;
  const newline = source.includes("\r\n") ? "\r\n" : "\n";
  return `${candidate}${candidate.endsWith("\n") ? "" : newline}${aliases.join(newline)}${source.endsWith("\n") ? newline : ""}`;
}

/** Alternate native layout is intentionally limited to flat diagrams. Notes,
 * composite states and large inputs retain their established rendering. */
export function stateLayoutAlternativeEligible(source: string) {
  if (source.length > 8192) return false;
  const code = source.split(/\r?\n/u).filter((line) => !/^\s*%%/u.test(line));
  return (
    !code.some((line) => /[{}]|^\s*note\b/iu.test(line)) &&
    code.filter((line) => line.includes("-->")).length <= 32
  );
}

/** A conservative width hint, not a parser or a replacement for actual layout.
 * A flat vertical drawing with at most three named states has room for normal
 * Japanese labels. Horizontal Dagre keeps its smaller rank budget. Unknown
 * statements, notes, composites and denser vertical graphs retain prior widths. */
function flatStateLabelBudget(
  source: string,
  paperWidthPx: number,
  layout?: "dagre",
) {
  const structure = flatStateLabels(source);
  if (!structure) return;
  const { nodes, direction, directions } = structure;
  if (directions > 1 || nodes.size < 2 || nodes.size > 12) return;
  if (direction === "TB" || direction === "BT")
    return nodes.size <= 3 ? Math.min(110, paperWidthPx / 3 - 32) : undefined;
  if (layout !== "dagre" || directions !== 1) return;
  return Math.max(
    0,
    Math.min(
      72,
      (paperWidthPx - (nodes.size + 1) * 20 - 44) / (nodes.size * 2 - 1),
    ),
  );
}

/** Prevent the native renderer's own wrapping from splitting a visible Latin
 * identifier after our display copy has deliberately kept that word intact. */
export function stateIdentifierWidth(
  source: string,
  measure: (text: string) => number,
) {
  let width = 110;
  if (source.length > 8192) return width;
  const labels = new Map<string, string>();
  const referenced = new Set<string>();
  const transitions: string[] = [];
  let inNote = false;
  for (const line of source.split(/\r?\n/u)) {
    if (/^\s*note\b/iu.test(line)) {
      inNote = !line.includes(":");
      continue;
    }
    if (/^\s*end note\s*$/iu.test(line)) {
      inNote = false;
      continue;
    }
    if (inNote || /^\s*%%/u.test(line) || /;/u.test(line)) continue;
    const alias =
      /^\s*state\s+"([^"\n]+)"\s+as\s+([\p{L}\p{N}_-]+)\s*(?:\{\s*)?$/u.exec(
        line,
      );
    const description = /^\s*([\p{L}\p{N}_-]+)\s*:\s*([^"\n]+)$/u.exec(line);
    const typed =
      /^\s*state\s+([\p{L}\p{N}_-]+)\s+<<(?:choice|fork|join)>>\s*$/u.exec(
        line,
      );
    const declared = /^\s*state\s+([\p{L}\p{N}_-]+)\s*(?:\{\s*)?$/u.exec(line);
    const edge =
      /^\s*([\p{L}\p{N}_-]+|\[\*\])\s*-->\s*([\p{L}\p{N}_-]+|\[\*\])(?:\s*:\s*([^"\n]+))?\s*$/u.exec(
        line,
      );
    if (alias) labels.set(alias[2], alias[1]);
    else if (description) {
      // Multiple description lines are separate visible rows, not one token.
      const previous = labels.get(description[1]);
      labels.set(
        description[1],
        previous ? `${previous}\n${description[2]}` : description[2],
      );
    } else if (typed) labels.set(typed[1], "");
    else if (declared) referenced.add(declared[1]);
    else if (edge) {
      for (const id of edge.slice(1, 3)) if (id !== "[*]") referenced.add(id);
      if (edge[3]) transitions.push(edge[3]);
    }
  }
  for (const id of referenced) if (!labels.has(id)) labels.set(id, id);
  for (const label of [...labels.values(), ...transitions]) {
    if (!label || label.length > 512) continue;
    const plain = label.replace(/<br\s*\/?\s*>/giu, "\n");
    if (/[<>&\\]/u.test(plain)) continue;
    for (const [token] of plain.matchAll(/[A-Za-z_][A-Za-z0-9_.:/-]*/gu)) {
      const measured = measure(token);
      if (Number.isFinite(measured)) width = Math.max(width, measured + 1);
    }
  }
  return width;
}
