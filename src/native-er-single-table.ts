import { wrappingMetrics } from "./layout/measure";

const graphemes = new Intl.Segmenter("ja", { granularity: "grapheme" });

/** Keep a useful wide native comment column. Balancing two short rows before
 * Mermaid measures the table would recreate the preceding narrow width. */
function wideRows(
  text: string,
  budget: number,
  measure: (text: string) => number,
) {
  const rows: string[] = [];
  let remaining = text;
  while (measure(remaining) > budget) {
    const ends = [...graphemes.segment(remaining)].map(
      (part) => part.index + part.segment.length,
    );
    let low = 0,
      high = ends.length - 1;
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if (measure(remaining.slice(0, ends[middle])) <= budget) low = middle;
      else high = middle - 1;
    }
    let cut: number | undefined;
    for (let i = low; i >= 0; i--) {
      const before = remaining.slice(0, ends[i]),
        after = remaining.slice(ends[i]);
      if (
        after &&
        measure(before) <= budget &&
        !wrappingMetrics(remaining, [before, after], true).wordSplits &&
        !/[（［｛〈《「『【〔〖〘〚([{]$/u.test(before) &&
        !/^[、。，．？！：；）］｝〉》」』】〕〗〙〛)\]}]/u.test(after)
      ) {
        cut = ends[i];
        break;
      }
    }
    if (!cut) return;
    rows.push(remaining.slice(0, cut));
    remaining = remaining.slice(cut);
  }
  rows.push(remaining);
  return rows;
}

/** A separate, optional display candidate for one plain unconnected table.
 * Established readable and connected-table candidates keep their old budgets.
 * The caller must still prove the measured SVG's type, fit and cell clearance. */
export function singleErTableCommentCandidate(
  source: string,
  paperWidthPx: number,
  measure: (text: string) => number,
) {
  if (
    source.length > 8192 ||
    !Number.isFinite(paperWidthPx) ||
    paperWidthPx <= 32 ||
    paperWidthPx > 1e6
  )
    return source;
  try {
    const measured = (text: string) => {
      const width = measure(text);
      if (!Number.isFinite(width) || width < 0 || (text && width === 0))
        throw Error("Unknown ER text width");
      return width;
    };
    const lines = source.split("\n");
    const comments: Array<{
      index: number;
      prefix: string;
      text: string;
      suffix: string;
    }> = [];
    let declared = false,
      direction = false,
      entity: string | undefined,
      open = false,
      closed = false,
      rows = 0;
    const columns = [0, 0, 0];
    for (const [index, line] of lines.entries()) {
      if (!line.trim()) continue;
      if (/^\s*%%/u.test(line)) {
        if (/^\s*%%\{/u.test(line)) return source;
        continue;
      }
      if (!declared) {
        if (!/^\s*erDiagram\s*$/u.test(line)) return source;
        declared = true;
        continue;
      }
      if (open) {
        if (/^\s*\}\s*$/u.test(line)) {
          open = false;
          closed = true;
          continue;
        }
        const field =
          /^\s*([\p{L}_][\p{L}\p{N}_[\]-]*)\s+([\p{L}_][\p{L}\p{N}_-]*)(?:\s+((?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))*))?(?:\s+"([^"\r\n]*)")?\s*$/u.exec(
            line,
          );
        if (!field || ++rows > 12) return source;
        const text = field[4];
        if (text !== undefined && (text.length > 512 || /[<>&\\]/u.test(text)))
          return source;
        for (const [i, value] of [field[1], field[2], field[3] ?? ""].entries())
          columns[i] = Math.max(columns[i], measured(value));
        if (text) {
          const quoted = /^(.*")([^"\r\n]*)("\s*)$/u.exec(line);
          if (!quoted || quoted[2] !== text) return source;
          comments.push({ index, prefix: quoted[1], text, suffix: quoted[3] });
        }
        continue;
      }
      if (!entity && /^\s*direction\s+(TB|BT|LR|RL)\s*$/u.test(line)) {
        if (direction) return source;
        direction = true;
        continue;
      }
      const opening = /^\s*([\p{L}_][\p{L}\p{N}_-]*)\s*\{\s*$/u.exec(line);
      if (!opening || entity || closed) return source;
      entity = opening[1];
      open = true;
    }
    if (!declared || !entity || open || !closed || !rows || !comments.length)
      return source;
    // A single table has no route channels or siblings. Reserve the same
    // exterior and fixed-column allowance as the preceding readable profile,
    // but allow its comments to use the remaining physical paper width.
    const nodeBudget = paperWidthPx - 32;
    const budget =
      nodeBudget - columns.reduce((sum, width) => sum + width, 0) - 16;
    if (
      budget <= 180 ||
      measured(entity) + 6 > nodeBudget ||
      budget < measured("説明文")
    )
      return source;
    for (const comment of comments) {
      const wrapped = wideRows(comment.text, budget, measured);
      if (
        !wrapped ||
        wrapped.join("") !== comment.text ||
        wrappingMetrics(comment.text, wrapped).wordSplits > 0 ||
        wrapped.some((line) => measured(line) > budget + 0.01)
      )
        return source;
      lines[comment.index] =
        comment.prefix + wrapped.join("<br/>") + comment.suffix;
    }
    return lines.join("\n");
  } catch {
    return source;
  }
}
