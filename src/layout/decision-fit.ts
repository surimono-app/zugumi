import { brokenWords, decisionBreaks } from "./measure";
import type { Label } from "./types";

interface RowPlan {
  height: number;
  penalty: number;
  ends: number[];
}

/** A diamond this many times wider than its longest word and padding holds the
 * word in one piece without growing out of proportion to its neighbours. */
export const wholeWordDiamond = 1.5;

/** At half-width w/2 and half-height h/2, the outline is |2x/w| +
 * |2y/h| = 1. A shorter first/last row can sit farther up/down the
 * diamond, while a longer middle row can use its full central chord. */
export function fitDecision(
  ordinary: Label,
  natural: Label,
  available: number,
  insetX: number,
  insetY: number,
  measure: (text: string) => number,
  constrainWidth = false,
  wholeWords = false,
) {
  const standard = {
    label: ordinary,
    width: 2 * (ordinary.width + 2 * insetX),
    height: 2 * (ordinary.height + 2 * insetY),
  };
  const cutsWord =
    wholeWords &&
    natural.lines.length === 1 &&
    brokenWords(natural.lines[0], ordinary.lines) > 0;
  if (
    ordinary.lines.length < 2 ||
    natural.lines.length !== 1 ||
    (natural.width <= 2 * ordinary.font.size &&
      available < 4.5 * ordinary.font.size) ||
    (!cutsWord && standard.width / standard.height >= 1.6)
  )
    return standard;
  const { font, lineHeight } = ordinary;
  const source = natural.lines[0];
  // Use only the width this rank assigned or the ordinary shape already
  // consumed. Several decisions can share one rank on an A5 sheet.
  const width = constrainWidth
    ? available
    : Math.max(available, standard.width);
  if (source.length > 192) return standard;
  const cuts = decisionBreaks(source, wholeWords);
  if (cuts.length < (cutsWord ? 2 : 3)) return standard;
  const last = cuts.length - 1;
  const chord = cutsWord ? width / wholeWordDiamond + 0.001 : width;
  const spans = cuts.map(({ offset }, i) => {
    const rows: { end: number; advance: number }[] = [];
    for (let j = i + 1; j <= last; j++) {
      const advance = measure(source.slice(offset, cuts[j].offset));
      if (advance + 2 * insetX >= chord) break;
      rows.push({ end: j, advance });
    }
    return rows;
  });
  // Try 1–6 rows. For each prefix retain the best continuation with the
  // required clearance to every sloping edge. The search is bounded to short,
  // automatically wrapped questions. Author-supplied line breaks are kept.
  let winner = standard;
  const score = (
    height: number,
    outer: number,
    rows: number,
    penalty: number,
  ) => height + 0.18 * outer + (0.45 * (rows - 1) + penalty) * font.size;
  let best =
    cutsWord || (constrainWidth && standard.width > available + 0.001)
      ? Infinity
      : score(standard.height, standard.width, ordinary.lines.length, 0);
  for (
    let count = 1;
    count <= Math.min(last, ordinary.lines.length, 6);
    count++
  ) {
    let states = new Map<number, RowPlan>([
      [0, { height: 0, penalty: 0, ends: [] }],
    ]);
    for (let row = 0; row < count; row++) {
      const next = new Map<number, RowPlan>();
      const vertical =
        (Math.abs(row - (count - 1) / 2) + 0.5) * lineHeight + insetY;
      for (const [start, prev] of states) {
        for (const { end, advance } of spans[start]) {
          if (
            last - end < count - row - 1 ||
            (row === count - 1 && end !== last)
          )
            continue;
          const height = Math.max(
            prev.height,
            (2 * vertical) / (1 - (advance + 2 * insetX) / width),
          );
          const penalty = prev.penalty + cuts[end].penalty;
          const saved = next.get(end);
          if (
            !saved ||
            height + penalty * font.size <
              saved.height + saved.penalty * font.size
          ) {
            next.set(end, { height, penalty, ends: [...prev.ends, end] });
          }
        }
      }
      states = next;
      if (!states.size) break;
    }
    const hit = states.get(last);
    if (!hit) continue;
    const value = score(hit.height, width, count, hit.penalty);
    if (value >= best) continue;
    const lines = hit.ends.map((end, i) =>
      source.slice(cuts[hit.ends[i - 1] ?? 0].offset, cuts[end].offset),
    );
    winner = {
      label: {
        ...ordinary,
        lines,
        width: Math.max(...lines.map(measure)),
        height: lineHeight * count,
      },
      width,
      height: hit.height,
    };
    best = value;
  }
  return winner;
}
