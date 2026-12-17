import { erPathTokens } from "./native-er-clearance";

export interface ErRouteEnds {
  start: { x: number; y: number };
  end: { x: number; y: number };
  detour?: { side: 1 | -1; level: number };
}

/** Classic Mermaid records use one filled rectangle and two collinear
 * cubic passes over each of its four sides. Never repaint an extra shape. */
export function erClassicRecordShape(fill: string, outline: string) {
  const a = erPathTokens(fill),
    b = erPathTokens(outline);
  if (!a || !b || a.length !== 12 || b.length !== 80) return false;
  const corners: Array<{ x: number; y: number }> = [];
  for (let i = 0; i < 4; i++) {
    if (a[i * 3] !== (i === 0 ? "M" : "L")) return false;
    const x = Number(a[i * 3 + 1]),
      y = Number(a[i * 3 + 2]);
    if (!Number.isFinite(x) || !Number.isFinite(y)) return false;
    corners.push({ x, y });
  }
  const equal = (x: number, y: number) => Math.abs(x - y) <= 1e-7;
  for (let i = 0; i < 4; i++) {
    const start = corners[i],
      end = corners[(i + 1) % 4],
      opposite = corners[(i + 2) % 4];
    const vertical = equal(start.x, end.x),
      horizontal = equal(start.y, end.y);
    if (
      vertical === horizontal ||
      (vertical ? !equal(end.y, opposite.y) : !equal(end.x, opposite.x))
    )
      return false;
    for (let pass = 0; pass < 2; pass++) {
      const at = (i * 2 + pass) * 10;
      if (b[at] !== "M" || b[at + 3] !== "C") return false;
      const points = [1, 4, 6, 8].map((offset) => ({
        x: Number(b[at + offset]),
        y: Number(b[at + offset + 1]),
      }));
      if (
        points.some(
          (point) => !Number.isFinite(point.x) || !Number.isFinite(point.y),
        ) ||
        !equal(points[0].x, start.x) ||
        !equal(points[0].y, start.y) ||
        !equal(points[3].x, end.x) ||
        !equal(points[3].y, end.y)
      )
        return false;
      if (
        points.some((point) =>
          vertical
            ? !equal(point.x, start.x) ||
              point.y < Math.min(start.y, end.y) - 1e-7 ||
              point.y > Math.max(start.y, end.y) + 1e-7
            : !equal(point.y, start.y) ||
              point.x < Math.min(start.x, end.x) - 1e-7 ||
              point.x > Math.max(start.x, end.x) + 1e-7,
        )
      )
        return false;
    }
  }
  return true;
}

export interface ErRecordRelation {
  from: string;
  to: string;
  start: string;
  end: string;
  dashed: boolean;
  label: string;
}

/** Bind each source relation occurrence to its ordered endpoints and glyphs.
 * Aliases, markup, cardinality prose and unknown declarations stay native. */
export function erRecordRelations(
  source: string,
  expectedCount: 2 | 3,
  expectedDirections: 0 | 1 = 1,
) {
  if (source.length > 8192) return;
  const result: ErRecordRelation[] = [];
  let inside = false,
    declaration = false,
    directions = 0;
  const left: Record<string, string> = {
    "||": "onlyOne",
    "|o": "zeroOrOne",
    "}|": "oneOrMore",
    "}o": "zeroOrMore",
  };
  const right: Record<string, string> = {
    "||": "onlyOne",
    "o|": "zeroOrOne",
    "|{": "oneOrMore",
    "o{": "zeroOrMore",
  };
  for (const line of source.split("\n")) {
    if (!line.trim() || /^\s*%%/u.test(line)) continue;
    if (inside) {
      if (/^\s*\}\s*$/u.test(line)) inside = false;
      continue;
    }
    if (/^\s*erDiagram\s*$/u.test(line)) {
      if (declaration) return;
      declaration = true;
      continue;
    }
    if (/^\s*direction\s+(LR|RL)\s*$/u.test(line)) {
      if (++directions > 1) return;
      continue;
    }
    if (/^\s*[\p{L}_][\p{L}\p{N}_-]*\s*\{\s*$/u.test(line)) {
      inside = true;
      continue;
    }
    if (/^\s*(?:classDef|class|style)\s+/u.test(line)) continue;
    const edge =
      /^\s*([\p{L}_][\p{L}\p{N}_-]*)\s+(\|\||\|o|\}\||\}o)(--|\.\.)(\|\||o\||\|\{|o\{)\s+([\p{L}_][\p{L}\p{N}_-]*)\s*:\s*(?:"([^"<>\\&\r\n]*)"|([^"<>\\&\r\n]*))\s*$/u.exec(
        line,
      );
    if (!edge || result.length >= expectedCount) return;
    result.push({
      from: edge[1],
      to: edge[5],
      start: left[edge[2]],
      end: right[edge[4]],
      dashed: edge[3] === "..",
      label: (edge[6] ?? edge[7]).trim(),
    });
  }
  return declaration &&
    directions === expectedDirections &&
    !inside &&
    result.length === expectedCount
    ? result
    : undefined;
}

export function erThreeRecordRelations(source: string) {
  return erRecordRelations(source, 3);
}
