import type { Box, Point } from "./types";
export function segmentBox(a: Point, b: Point): Box {
  return {
    x: Math.min(a.x, b.x),
    y: Math.min(a.y, b.y),
    width: Math.abs(a.x - b.x),
    height: Math.abs(a.y - b.y),
  };
}
const cellSize = 64;
interface Entry<T> {
  box: Box;
  value: T;
}
function range(box: Box) {
  const l = Math.floor(box.x / cellSize),
    r = Math.floor((box.x + box.width) / cellSize);
  const t = Math.floor(box.y / cellSize),
    b = Math.floor((box.y + box.height) / cellSize);
  return {
    l,
    r,
    t,
    b,
    count: [l, r, t, b].every(Number.isSafeInteger)
      ? (r - l + 1) * (b - t + 1)
      : Infinity,
  };
}
function touches(a: Box, b: Box) {
  return (
    a.x <= b.x + b.width &&
    b.x <= a.x + a.width &&
    a.y <= b.y + b.height &&
    b.y <= a.y + a.height
  );
}
/** Sparse page-space buckets. An unusually long line or unbounded-looking
 * label is indexed once rather than allocating cells over its full extent. */
export class SpatialIndex<T> {
  private readonly entries: Entry<T>[] = [];
  private readonly cells = new Map<string, Entry<T>[]>();
  private readonly wide: Entry<T>[] = [];
  add(box: Box, value: T) {
    const entry = { box, value };
    this.entries.push(entry);
    const { l, r, t, b, count } = range(box);
    if (!Number.isSafeInteger(count) || count > 96) {
      this.wide.push(entry);
      return;
    }
    for (let x = l; x <= r; x++)
      for (let y = t; y <= b; y++) {
        const key = `${x},${y}`;
        const cell = this.cells.get(key);
        if (cell) cell.push(entry);
        else this.cells.set(key, [entry]);
      }
  }
  near(box: Box): T[] {
    const { l, r, t, b, count } = range(box);
    if (this.entries.length < 24 || !Number.isSafeInteger(count) || count > 96)
      return this.entries
        .filter((e) => touches(box, e.box))
        .map((e) => e.value);
    if (count === 1 && this.wide.length === 0)
      return (this.cells.get(`${l},${t}`) ?? [])
        .filter((e) => touches(box, e.box))
        .map((e) => e.value);
    const found = new Set<Entry<T>>(this.wide);
    for (let x = l; x <= r; x++)
      for (let y = t; y <= b; y++)
        for (const e of this.cells.get(`${x},${y}`) ?? []) found.add(e);
    return Array.from(found)
      .filter((e) => touches(box, e.box))
      .map((e) => e.value);
  }
}
