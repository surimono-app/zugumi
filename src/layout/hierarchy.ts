import {
  type Direction,
  directionOf,
  horizontal,
  PaperLayoutError,
} from "./types";

interface Item {
  id: string;
  parent?: string;
  isGroup: boolean;
  direction?: string | null;
}
export interface Link {
  start: string;
  end: string;
  id: string;
  minLength: number;
  ranksOnly?: true;
}
export interface Section {
  id?: string;
  direction: Direction;
  rows: string[][];
  links: Link[];
  returns: Set<string>;
}

/** Each edge constrains the first distinct children of its lowest common parent.
 * This keeps groups contiguous even when only some of their vertices are connected. */
export function sections(
  items: Item[],
  edges: Link[],
  global: Direction,
  foldRankBounds?: Link[],
): Map<string | undefined, Section> {
  const byId = new Map<string, Item>();
  for (const item of items) {
    if (byId.has(item.id))
      throw new PaperLayoutError(
        "duplicate-id",
        item.id,
        "ノードまたはグループの識別子が重複しています。",
      );
    byId.set(item.id, item);
  }
  const paths = new Map<string, string[]>();
  function chain(id: string): string[] {
    const found = paths.get(id);
    if (found) return found;
    const result: string[] = [];
    let current = byId.get(id);
    while (current) {
      if (result.includes(current.id))
        throw new PaperLayoutError(
          "group-cycle",
          id,
          "グループの親子関係に循環があります。",
        );
      result.push(current.id);
      if (!current.parent) break;
      const parent = byId.get(current.parent);
      if (!parent?.isGroup)
        throw new PaperLayoutError(
          "invalid-parent",
          current.id,
          "所属グループを特定できません。",
        );
      current = parent;
    }
    result.reverse();
    paths.set(id, result);
    return result;
  }
  const result = new Map<string | undefined, Section>();
  result.set(undefined, {
    direction: global,
    rows: [],
    links: [],
    returns: new Set(),
  });
  for (const item of items) {
    const lineage = chain(item.id);
    if (item.isGroup)
      result.set(item.id, {
        id: item.id,
        direction: directionOf(
          lineage
            .toReversed()
            .map((id) => byId.get(id)?.direction)
            .find(Boolean) ?? global,
        ),
        rows: [],
        links: [],
        returns: new Set(),
      });
  }
  for (const edge of edges) {
    if (!byId.has(edge.start) || !byId.has(edge.end))
      throw new PaperLayoutError(
        "unknown-endpoint",
        edge.id,
        "辺の端点を特定できません。",
      );
    const a = chain(edge.start),
      b = chain(edge.end);
    if (edge.start === edge.end && !byId.get(edge.start)?.isGroup) {
      result.get(byId.get(edge.start)?.parent)?.links.push(edge);
      continue;
    }
    let i = 0;
    while (i < a.length && i < b.length && a[i] === b[i]) i++;
    if (
      i === a.length ||
      i === b.length ||
      byId.get(edge.start)?.isGroup ||
      byId.get(edge.end)?.isGroup
    )
      throw new PaperLayoutError(
        "unsupported-edge",
        edge.id,
        "グループを端点にする辺を印刷向け方式で扱えません。",
      );
    result.get(a[i - 1])?.links.push({ ...edge, start: a[i], end: b[i] });
  }
  const children = new Map<string | undefined, string[]>();
  for (const item of items) {
    const siblings = children.get(item.parent) ?? [];
    siblings.push(item.id);
    children.set(item.parent, siblings);
  }
  for (const [parent, section] of result) {
    section.returns = feedbackEdges(section.links);
    const forward = section.returns.size
      ? section.links.flatMap((link) => {
          if (!section.returns.has(link.id)) return [link];
          // The DFS tree already orders this ancestor before its descendant.
          // Only a longer explicit return can require additional empty ranks.
          if (link.start !== link.end && link.minLength > 1)
            return [{ ...link, start: link.end, end: link.start }];
          return [];
        })
      : section.links;
    const bounds = foldRankBounds?.filter(
      (e) => byId.get(e.start)?.parent === parent,
    );
    section.rows = rankRows(
      children.get(parent) ?? [],
      bounds?.length ? [...forward, ...bounds] : forward,
    );
  }
  return result;
}

/** Only ancestors on the current DFS path close a directed cycle. Keeping all
 * other edges as rank constraints preserves the order between components.
 * Traversal follows the original edge order, including edges between groups. */
export function feedbackEdges(links: Link[]): Set<string> {
  const outgoing = new Map<string, Link[]>();
  for (const edge of links) {
    const list = outgoing.get(edge.start) ?? [];
    list.push(edge);
    outgoing.set(edge.start, list);
  }
  const returns = new Set<string>();
  const visited = new Set<string>();
  const active = new Set<string>();
  function visit(id: string) {
    visited.add(id);
    active.add(id);
    for (const edge of outgoing.get(id) ?? []) {
      if (active.has(edge.end)) returns.add(edge.id);
      else if (!visited.has(edge.end)) visit(edge.end);
    }
    active.delete(id);
  }
  for (const id of outgoing.keys()) if (!visited.has(id)) visit(id);
  return returns;
}
function rankRows(ids: string[], links: Link[]): string[][] {
  if (!ids.length) return [];
  const parents = new Map(ids.map((id) => [id, [] as Link[]]));
  const children = new Map(ids.map((id) => [id, 0]));
  for (const link of links) {
    parents.get(link.end)?.push(link);
    children.set(link.start, (children.get(link.start) ?? 0) + 1);
  }
  const queue = ids.filter((id) => children.get(id) === 0);
  const distance = new Map(ids.map((id) => [id, 0]));
  for (let i = 0; i < queue.length; i++) {
    const id = queue[i];
    for (const edge of parents.get(id) ?? []) {
      distance.set(
        edge.start,
        Math.max(
          distance.get(edge.start) ?? 0,
          (distance.get(id) ?? 0) + edge.minLength,
        ),
      );
      const remaining = (children.get(edge.start) ?? 0) - 1;
      children.set(edge.start, remaining);
      if (remaining === 0) queue.push(edge.start);
    }
  }
  const maximum = Math.max(...distance.values());
  const rows: string[][] = Array.from({ length: maximum + 1 }, () => []);
  for (const id of ids) rows[maximum - (distance.get(id) ?? 0)].push(id);
  // On the next rank, prefer the average transverse position of incoming
  // neighbors. A stable sort keeps declaration order for equal scores.
  const coordinate = new Map<string, number>();
  for (const row of rows) {
    const order = row
      .map((id, i) => {
        const incoming = (parents.get(id) ?? []).flatMap((e) => {
          if (e.ranksOnly) return [];
          const x = coordinate.get(e.start);
          return x === undefined ? [] : [x];
        });
        const score = incoming.length
          ? incoming.reduce((sum, x) => sum + x, 0) / incoming.length
          : (i + 0.5) / row.length;
        return { id, score };
      })
      .sort((a, b) => a.score - b.score);
    order.forEach(({ id }, i) => {
      row[i] = id;
      coordinate.set(id, (i + 0.5) / row.length);
    });
  }
  return rows;
}
export const margin = 7;
/** getBBox() returns a DOMRect backed by single-precision SVG coordinates.
 * A physical paper limit must never be rounded upwards by that conversion. */
export function svgBudget(value: number): number {
  const rounded = Math.fround(value);
  return rounded <= value
    ? rounded
    : Math.fround(value - Math.abs(value) * 2 ** -23);
}

export function peerGap(size: number) {
  return Math.max(8, size * 1.12);
}
function columnsKeptForWords(
  row: readonly string[],
  available: number,
  preferred: ReadonlyMap<string, number>,
  wholeWords: ReadonlyMap<string, number>,
) {
  const kept = new Set<string>();
  const floor = (id: string) => wholeWords.get(id) ?? 0;
  if (row.reduce((sum, id) => sum + floor(id), 0) > available) return kept;
  for (;;) {
    let remaining =
      available - [...kept].reduce((sum, id) => sum + floor(id), 0);
    const others = row.filter((id) => !kept.has(id));
    const cut: string[] = [];
    for (const [index, id] of others.entries()) {
      const share = Math.min(
        preferred.get(id) ?? Infinity,
        remaining / (others.length - index),
      );
      if (share < floor(id)) cut.push(id);
      remaining -= share;
    }
    if (!cut.length) return kept;
    for (const id of cut) kept.add(id);
  }
}
export function distributeWidth(
  sectionsById: Map<string | undefined, Section>,
  width: number,
  size: number,
  preferred: ReadonlyMap<string, number> = new Map(),
  reserved: ReadonlyMap<string | undefined, number> = new Map(),
  /** The narrowest box around each label's longest word. */
  wholeWords: ReadonlyMap<string, number> = new Map(),
): Map<string, number> {
  const widths = new Map<string, number>();
  function visit(key: string | undefined, available: number) {
    const section = sectionsById.get(key);
    if (!section) return;
    if (!horizontal(section.direction)) available -= reserved.get(key) ?? 0;
    for (const row of section.rows) {
      let remaining = available - peerGap(size) * Math.max(0, row.length - 1);
      // Saturate short nodes at their unwrapped widths. The remaining columns
      // share the spare width, so a long caption does not wrap beside empty space.
      const ordered = [...row].sort(
        (a, b) =>
          (preferred.get(a) ?? Infinity) - (preferred.get(b) ?? Infinity),
      );
      // Where the row has room for every whole word, a column whose word is
      // wider than an equal share takes that width before the others share.
      const kept = horizontal(section.direction)
        ? new Set<string>()
        : columnsKeptForWords(ordered, remaining, preferred, wholeWords);
      for (const id of kept) remaining -= wholeWords.get(id) ?? 0;
      let sharing = ordered.length - kept.size;
      for (const id of ordered) {
        const fair = horizontal(section.direction)
          ? available
          : remaining / sharing;
        const assigned = kept.has(id)
          ? (wholeWords.get(id) ?? fair)
          : Math.max(4, Math.min(preferred.get(id) ?? Infinity, fair));
        if (!kept.has(id)) {
          remaining -= assigned;
          sharing--;
        }
        widths.set(id, assigned);
        if (sectionsById.has(id)) visit(id, assigned - margin * 2);
      }
    }
  }
  visit(undefined, svgBudget(width) - margin * 2);
  return widths;
}
