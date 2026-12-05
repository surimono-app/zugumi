export interface FlatStateLabel {
  /** An authored alias, description or pseudostate shape owns the visible label. */
  named: boolean;
  /** Position of a plain state declaration; references do not count. */
  declaredAt?: number;
}

/** A small display-label inventory, never a replacement for Mermaid's parser.
 * New aliases require one flat scope and one unambiguous authored label per ID.
 * Notes, styles, composite scopes and unfamiliar statements retain native input. */
export function flatStateLabels(source: string) {
  if (source.length > 8192) return;
  const nodes = new Map<string, FlatStateLabel>();
  let header = 0,
    directions = 0,
    edges = 0,
    direction = "TB";
  const remember = (id: string, named = false, declaredAt?: number) => {
    if (id === "[*]") return true;
    const prior = nodes.get(id);
    if (
      (named && prior?.named) ||
      (declaredAt !== undefined && prior?.declaredAt !== undefined)
    )
      return false;
    nodes.set(id, {
      named: named || prior?.named === true,
      ...((declaredAt ?? prior?.declaredAt) !== undefined && {
        declaredAt: declaredAt ?? prior?.declaredAt,
      }),
    });
    return nodes.size <= 12;
  };
  for (const [index, raw] of source.split(/\r?\n/u).entries()) {
    const line = raw.trim();
    if (!line || /^%%/u.test(line)) continue;
    if (line === "stateDiagram-v2") {
      if (++header > 1) return;
      continue;
    }
    const orientation = /^direction\s+(TB|BT|LR|RL)$/u.exec(line);
    if (orientation) {
      if (++directions > 1) return;
      direction = orientation[1];
      continue;
    }
    const alias = /^state\s+"[^"\\]*"\s+as\s+([\p{L}\p{N}_-]+)$/u.exec(line);
    const description = /^([\p{L}\p{N}_-]+)\s*:\s*[^";\\]+$/u.exec(line);
    const typed =
      /^state\s+([\p{L}\p{N}_-]+)\s+<<(?:choice|fork|join)>>$/u.exec(line);
    const named = alias ?? description ?? typed;
    if (named) {
      if (!remember(named[1], true)) return;
      continue;
    }
    const edge =
      /^([\p{L}\p{N}_-]+|\[\*\])\s*-->\s*([\p{L}\p{N}_-]+|\[\*\])(?:\s*:[^;\\]*)?$/u.exec(
        line,
      );
    if (edge) {
      if (++edges > 32 || !remember(edge[1]) || !remember(edge[2])) return;
      continue;
    }
    const declared = /^(?:state\s+)?([\p{L}\p{N}_-]+)$/u.exec(line);
    if (!declared || !remember(declared[1], false, index)) return;
  }
  if (header !== 1) return;
  return { nodes, direction, directions };
}
