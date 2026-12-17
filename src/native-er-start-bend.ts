import { erAbsoluteControlPoints, erPathTokens } from "./native-er-clearance";
import { plainErCellRecords } from "./native-er-comments";
import { erRecordRelations } from "./native-er-record-graph";

export function erStartBranch(source: string) {
  if (/^\s*(?:%%|direction\b|classDef\b|class\b|style\b)|[<>]/imu.test(source))
    return;
  const records = plainErCellRecords(source);
  const relations = erRecordRelations(source, 2, 0);
  if (
    !relations ||
    records?.size !== 3 ||
    relations.some(
      (r) => r.dashed || !r.label || !records.has(r.from) || !records.has(r.to),
    )
  )
    return;
  const target = relations.find(
    (r) => r.start === "zeroOrMore" && r.end === "onlyOne",
  );
  const sibling = relations.find(
    (r) => r.start === "onlyOne" && r.end === "oneOrMore",
  );
  if (
    !target ||
    !sibling ||
    target.from !== sibling.from ||
    new Set([target.from, target.to, sibling.to]).size !== 3 ||
    target.label === sibling.label
  )
    return;
  return { target, sibling };
}

export function erBendPoints(path: string, direction: 1 | -1) {
  if (
    erPathTokens(path)
      ?.filter((t) => /^[a-z]$/iu.test(t))
      .join("") !== "MLQLQL"
  )
    return;
  const p = erAbsoluteControlPoints(path);
  if (p?.length !== 8) return;
  const [a, b, c, d, e, f, g, h] = p;
  if (
    !(
      a.x === b.x &&
      b.x === c.x &&
      c.y === d.y &&
      d.y === e.y &&
      e.y === f.y &&
      f.x === g.x &&
      g.x === h.x &&
      a.y < b.y &&
      b.y < c.y &&
      f.y < g.y &&
      g.y < h.y &&
      (d.x - c.x) * direction > 0 &&
      (e.x - d.x) * direction > 0 &&
      (f.x - e.x) * direction > 0
    )
  )
    return;
  return p;
}

export function movedErBend(points: { x: number; y: number }[], dy: number) {
  const p = points.map(
    ({ x, y }, i) => `${x},${y + (i > 0 && i < 7 ? dy : 0)}`,
  );
  return `M${p[0]} L${p[1]} Q${p[2]} ${p[3]} L${p[4]} Q${p[5]} ${p[6]} L${p[7]}`;
}
interface BendInput {
  first: number;
  last: number;
  startFar: number;
  endNear: number;
  top: number;
  bottom: number;
  half: number;
  scale: number;
}
export function planErStartBend(input: BendInput) {
  const { first, last, startFar, endNear, top, bottom, half, scale } = input;
  if (
    !Object.values(input).every(Number.isFinite) ||
    !(scale > 0 && half > 0 && last > first && bottom > top)
  )
    return;
  if ((first - half - startFar) * scale >= 3) return;
  // Leave a quarter CSS pixel for final viewport and glyph rounding.
  const gap = 3.25 / scale;
  const bend = startFar + half + gap - first;
  const lower = Math.max(0, last + bend + half + gap - top);
  const upper = endNear - gap - bottom;
  if (lower > upper) return;
  return { bend, caption: lower };
}
