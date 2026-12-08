interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Borrow only the inner gap of two ER tables in one vertical rank. Neither
 * outer edge moves, so the drawing's existing width budget remains intact. */
export function erInnerTableSpace(
  boxes: Box[],
  index: number,
  minimumGap: number,
): { side: 1 | -1; maximum: number } | undefined {
  if (
    boxes.length !== 3 ||
    !Number.isInteger(index) ||
    index < 0 ||
    index >= boxes.length ||
    !Number.isFinite(minimumGap) ||
    minimumGap <= 0 ||
    boxes.some(
      (box) =>
        Object.values(box).some((value) => !Number.isFinite(value)) ||
        box.width <= 0 ||
        box.height <= 0,
    )
  )
    return;
  const own = boxes[index];
  const others = boxes.filter((_, i) => i !== index);
  const siblings = others.filter(
    (box) =>
      Math.abs(box.y - own.y) < 0.1 && Math.abs(box.height - own.height) < 0.1,
  );
  if (siblings.length !== 1) return;
  const sibling = siblings[0];
  const parent = others.find((box) => box !== sibling);
  if (
    !parent ||
    !(
      parent.y + parent.height + 16 <= own.y ||
      own.y + own.height + 16 <= parent.y
    )
  )
    return;
  const side = sibling.x > own.x ? 1 : -1;
  const gap =
    side > 0
      ? sibling.x - own.x - own.width
      : own.x - sibling.x - sibling.width;
  const maximum = Math.min(32, gap - minimumGap);
  return maximum > 0.1 ? { side, maximum } : undefined;
}
