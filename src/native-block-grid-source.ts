export type BlockKind = "rect" | "cylinder";
export type BlockEdge = { source: string; target: string };

export interface BlockGridNode {
  id: string;
  label: string;
  kind: BlockKind;
  row: number;
  column: number;
  span: number;
}

export interface BlockGrid {
  columns: number;
  rows: number;
  nodes: BlockGridNode[];
  edges: BlockEdge[];
}

const reserved = new Set([
  "space",
  "columns",
  "block",
  "end",
  "class",
  "style",
  "classdef",
  "linkstyle",
  "click",
  "default",
  "direction",
  "subgraph",
  "interpolate",
  "acctitle",
  "accdescr",
  "auto",
]);
const token =
  /([A-Za-z][A-Za-z0-9]{0,31})\[(\(?)"([A-Za-z0-9\p{Script_Extensions=Hiragana}\p{Script_Extensions=Katakana}\p{Script=Han} ]{1,80})"(\)?)\](?::([12]))?|space(?::([12]))?/uy;

export function parseBlockGrid(source: string): BlockGrid | null {
  if (source.length > 16384) return null;
  const lines = source
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  const header = /^columns[ \t]+([1-8])$/.exec(lines[1] ?? "");
  if (lines[0] !== "block-beta" || !header) return null;
  const columns = Number(header[1]),
    nodes: BlockGridNode[] = [],
    edges: BlockEdge[] = [];
  const ids = new Map<string, BlockGridNode>(),
    pairs = new Set<string>();
  const labels = new Set<string>();
  let rows = 0;
  for (const line of lines.slice(2)) {
    const edge =
      /^([A-Za-z][A-Za-z0-9]*)[ \t]+-->[ \t]+([A-Za-z][A-Za-z0-9]*)$/.exec(
        line,
      );
    if (edge) {
      const [, source, target] = edge,
        key = [source, target].sort().join("|");
      if (
        !ids.has(source) ||
        !ids.has(target) ||
        source === target ||
        pairs.has(key) ||
        edges.length >= 32
      )
        return null;
      pairs.add(key);
      edges.push({ source, target });
      continue;
    }
    if (edges.length || rows >= 8) return null;
    let index = 0,
      column = 0,
      occupied = false;
    while (index < line.length) {
      token.lastIndex = index;
      const match = token.exec(line);
      if (!match) return null;
      const [, id, open, label, close, nodeSpan, spaceSpan] = match;
      const span = Number(nodeSpan ?? spaceSpan ?? 1);
      if (id) {
        if (
          reserved.has(id.toLowerCase()) ||
          ids.has(id) ||
          !!open !== !!close ||
          labels.has(label) ||
          label.includes("  ") ||
          label.trim() !== label
        )
          return null;
        const node: BlockGridNode = {
          id,
          kind: open ? "cylinder" : "rect",
          label,
          row: rows,
          column,
          span,
        };
        ids.set(id, node);
        labels.add(label);
        nodes.push(node);
        occupied = true;
      }
      column += span;
      index = token.lastIndex;
      if (index < line.length && !/[ \t]/.test(line[index])) return null;
      while (index < line.length && /[ \t]/.test(line[index])) index++;
    }
    if (column !== columns || !occupied) return null;
    rows++;
  }
  return edges.length ? { columns, rows, nodes, edges } : null;
}
