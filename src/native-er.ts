import { breakLabel, wrappingMetrics } from "./layout/measure";
import { singleErTableCommentCandidate } from "./native-er-single-table";

const entityStart =
  /^\s*([\p{L}_][\p{L}\p{N}_-]*)(?:\s*\[([^\]\r\n]+)\])?\s*\{\s*$/u;
const attribute =
  /^\s*(\S+)\s+(\S+)(?:\s+((?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))*))?(?:\s+"([^"\r\n]*)")?\s*$/u;
const relation =
  /^\s*([\p{L}_][\p{L}\p{N}_-]*)\s+[|o}{]{1,2}(?:--|\.\.)[|o}{]{1,2}\s+([\p{L}_][\p{L}\p{N}_-]*)\s*:\s*(?:"[^"\r\n]*"|[^"\r\n]*)$/u;

interface EntityColumns {
  type: number;
  name: number;
  keys: number;
}

/** Budget simple public ER declarations, without becoming an ER parser. Unknown
 * syntax, cycles and dense input keep the established compact alternative.
 * Mermaid still lays out the entities and owns all relationship semantics. */
function readableWidths(
  source: string,
  paperWidthPx: number,
  measure: (text: string) => number,
  minimum: number,
) {
  if (source.length > 8192 || !Number.isFinite(paperWidthPx)) return;
  const entities = new Map<string, EntityColumns>();
  const edges: Array<[string, string]> = [];
  let current: EntityColumns | undefined,
    direction = "TB",
    directions = 0,
    attributes = 0;
  for (const line of source.split("\n")) {
    if (!line.trim() || /^\s*%%/u.test(line)) continue;
    if (current) {
      if (/^\s*\}\s*$/u.test(line)) {
        current = undefined;
        continue;
      }
      const field = attribute.exec(line);
      if (!field || ++attributes > 96) return;
      const values = [field[1], field[2], field[3] ?? ""].map(measure);
      if (values.some((value) => !Number.isFinite(value) || value < 0)) return;
      current.type = Math.max(current.type, values[0]);
      current.name = Math.max(current.name, values[1]);
      current.keys = Math.max(current.keys, values[2]);
      continue;
    }
    if (/^\s*erDiagram\s*$/u.test(line)) continue;
    const orientation = /^\s*direction\s+(TB|BT|LR|RL)\s*$/u.exec(line);
    if (orientation) {
      if (++directions > 1) return;
      direction = orientation[1];
      continue;
    }
    const entity = entityStart.exec(line);
    if (entity) {
      if (entities.has(entity[1]) || entities.size === 12) return;
      current = { type: 0, name: 0, keys: 0 };
      entities.set(entity[1], current);
      continue;
    }
    const edge = relation.exec(line);
    if (!edge || edges.length === 24) return;
    edges.push([edge[1], edge[2]]);
  }
  if (current || !entities.size) return;
  // Relationship-only entities have no comment to reflow, but still occupy a
  // layout rank. Do not infer their unknown box width for this alternative.
  if (edges.some(([a, b]) => !entities.has(a) || !entities.has(b))) return;
  const indegree = new Map([...entities.keys()].map((name) => [name, 0]));
  const successors = new Map(
    [...entities.keys()].map((name) => [name, new Set<string>()]),
  );
  for (const [from, to] of edges) {
    if (from === to) return;
    const next = successors.get(from);
    if (!next || next.has(to)) continue;
    next.add(to);
    indegree.set(to, (indegree.get(to) ?? 0) + 1);
  }
  const queue = [...indegree]
    .filter(([, count]) => !count)
    .map(([name]) => name);
  const ranks = new Map(queue.map((name) => [name, 0]));
  for (let i = 0; i < queue.length; i++) {
    const name = queue[i];
    for (const next of successors.get(name) ?? []) {
      ranks.set(
        next,
        Math.max(ranks.get(next) ?? 0, (ranks.get(name) ?? 0) + 1),
      );
      const remaining = (indegree.get(next) ?? 0) - 1;
      indegree.set(next, remaining);
      if (!remaining) queue.push(next);
    }
  }
  if (queue.length !== entities.size) return;
  const horizontal = direction === "LR" || direction === "RL";
  const rankCount = Math.max(...ranks.values()) + 1;
  const siblings = new Map<number, number>();
  for (const rank of ranks.values())
    siblings.set(rank, (siblings.get(rank) ?? 0) + 1);
  const widths = new Map<string, number>();
  for (const [name, columns] of entities) {
    const across = horizontal
      ? rankCount
      : (siblings.get(ranks.get(name) ?? 0) ?? 1);
    // Leave room for the exterior frame and relation channels. This is only a
    // plan: the measured candidate must still pass the paper and text gates.
    const nodeBudget = (paperWidthPx - 32 - (across - 1) * 48) / across;
    const occupied = columns.type + columns.name + columns.keys + 16;
    widths.set(name, Math.max(minimum, Math.min(180, nodeBudget - occupied)));
  }
  return widths;
}

/** ER comments have a public line-break syntax. Attribute identifiers and types
 * do not: only simple quoted comments inside an entity become an alternative.
 * Mermaid still owns the table, keys, relationship ends and declared direction. */
export function erCommentCandidate(
  source: string,
  paperWidthPx: number,
  measure: (text: string) => number,
  profile: "compact" | "readable" | "single-table" = "compact",
) {
  if (profile === "single-table")
    return singleErTableCommentCandidate(source, paperWidthPx, measure);
  // Identifier/type/key columns retain their natural width. Reserve a narrow
  // but readable comment column, never less than three Japanese characters at
  // the current type size; the candidate audit still rejects excessive height.
  const width = Math.max(
    36,
    measure("説明文"),
    Math.min(76, paperWidthPx * 0.09),
  );
  const widths =
    profile === "readable"
      ? readableWidths(source, paperWidthPx, measure, width)
      : undefined;
  let entity: string | undefined;
  return source
    .split("\n")
    .map((line) => {
      const opening = entityStart.exec(line);
      if (opening) {
        entity = opening[1];
        return line;
      }
      if (/^\s*\}\s*$/u.test(line)) entity = undefined;
      if (!entity) return line;
      const comment =
        /^(\s*\S+\s+\S+(?:\s+(?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))*)?\s+")([^"\n]+)("\s*)$/u.exec(
          line,
        );
      if (!comment || /[<>&\\]/u.test(comment[2])) return line;
      const lines = breakLabel(
        comment[2],
        widths?.get(entity) ?? width,
        measure,
      );
      return lines.length > 1
        ? comment[1] + lines.join("<br/>") + comment[3]
        : line;
    })
    .join("\n");
}

/** Read only the explicit rows of ER attribute comments. A smaller number of
 * continuation rows can break a geometry/font-size tie between safe candidates. */
export function erCommentReadability(svg: SVGSVGElement) {
  let extraLines = 0,
    commentCount = 0;
  for (const label of svg.querySelectorAll<SVGGElement>(
    "g.label.attribute-comment",
  )) {
    const text = label.querySelector<SVGTextElement>("text");
    if (!text?.textContent?.trim()) continue;
    commentCount++;
    const rows = text.querySelectorAll(":scope > tspan.row");
    extraLines += Math.max(0, rows.length - 1);
  }
  return { extraLines, commentCount };
}

/** Reflow only a simple relationship caption in a display copy. Attribute
 * declarations, cardinalities and authored formatting remain untouched. */
export function erRelationCandidate(
  source: string,
  paperWidthPx: number,
  measure: (text: string) => number,
) {
  if (
    source.length > 8192 ||
    !Number.isFinite(paperWidthPx) ||
    paperWidthPx <= 0
  )
    return source;
  const floor = measure("関連名");
  if (!Number.isFinite(floor) || floor <= 0) return source;
  const width = Math.max(floor, Math.min(100, paperWidthPx / 7));
  const lines = source.split("\n");
  if (lines.filter((line) => relation.test(line.trimEnd())).length > 24)
    return source;
  return lines
    .map((line) => {
      if (!relation.test(line.trimEnd()) || /[;<&>\\]/u.test(line)) return line;
      const caption =
        /^(\s*[\p{L}_][\p{L}\p{N}_-]*\s+[|o}{]{1,2}(?:--|\.\.)[|o}{]{1,2}\s+[\p{L}_][\p{L}\p{N}_-]*\s*:\s*)("?)([^"\r\n]*?)(\2\s*)$/u.exec(
          line,
        );
      if (!caption || caption[3].length > 512) return line;
      const rows = breakLabel(caption[3], width, measure, true);
      if (rows.length < 2 || wrappingMetrics(caption[3], rows, true).wordSplits)
        return line;
      return caption[1] + caption[2] + rows.join("<br/>") + caption[4];
    })
    .join("\n");
}
