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

/** Trade a bounded inner slice of a sibling table for fewer comment rows.
 * Content and painted-route admission belongs to the caller; this helper only
 * preserves the rank, outside edges, positive widths and requested gutter. */
export function erJointTableWidths(
  boxes: Box[],
  index: number,
  minimumGap: number,
  donation: number,
) {
  if (
    boxes.length !== 3 ||
    !Number.isInteger(index) ||
    index < 0 ||
    index >= boxes.length ||
    !Number.isFinite(minimumGap) ||
    minimumGap <= 0 ||
    !Number.isFinite(donation) ||
    donation < 0 ||
    boxes.some(
      (box) =>
        Object.values(box).some(
          (value) => !Number.isFinite(value) || Math.abs(value) > 1e7,
        ) ||
        box.width <= 0 ||
        box.height <= 0,
    )
  )
    return;
  const own = boxes[index];
  const siblings = boxes
    .map((box, i) => ({ box, index: i }))
    .filter(
      (other) =>
        other.index !== index &&
        Math.abs(other.box.y - own.y) < 0.1 &&
        Math.abs(other.box.height - own.height) < 0.1,
    );
  if (siblings.length !== 1) return;
  const sibling = siblings[0];
  const parent = boxes.find((_, i) => i !== index && i !== sibling.index);
  if (
    !parent ||
    !(
      parent.y + parent.height + 16 <= own.y ||
      own.y + own.height + 16 <= parent.y
    ) ||
    sibling.box.width <= donation
  )
    return;
  const side = sibling.box.x > own.x ? 1 : -1;
  const gap =
    side > 0
      ? sibling.box.x - own.x - own.width
      : own.x - sibling.box.x - sibling.box.width;
  // A small rounding allowance does not permit actual overlapping tables or
  // distant unrelated ranks to be pulled into a new relationship layout.
  if (gap < minimumGap - 0.05 || gap - minimumGap > 32) return;
  const extra = Math.max(0, gap - minimumGap) + donation;
  return {
    receiver: {
      index,
      x: own.x - (side < 0 ? extra : 0),
      width: own.width + extra,
    },
    donor: {
      index: sibling.index,
      x: sibling.box.x + (side > 0 ? donation : 0),
      width: sibling.box.width - donation,
    },
  };
}
