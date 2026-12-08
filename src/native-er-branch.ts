export interface ErBranchBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** A bounded fan-out has no hidden rank or route to rearrange.
 * Existing callers admit two leaves; comment records explicitly admit three. */
export function erBranchHub(
  boxes: ErBranchBox[],
  ends: Array<[number, number]>,
  leafCount: 2 | 3 = 2,
) {
  if (
    (leafCount !== 2 && leafCount !== 3) ||
    boxes.length !== leafCount + 1 ||
    ends.length !== leafCount ||
    boxes.some((box) =>
      Object.values(box).some((value) => !Number.isFinite(value)),
    ) ||
    boxes.some((box) => box.width <= 0 || box.height <= 0)
  )
    return;
  const degrees = boxes.map(() => 0);
  const pairs = new Set<string>();
  for (const [a, b] of ends) {
    if (
      !Number.isInteger(a) ||
      !Number.isInteger(b) ||
      a < 0 ||
      b < 0 ||
      a >= boxes.length ||
      b >= boxes.length ||
      a === b
    )
      return;
    const key = [a, b].sort().join(":");
    if (pairs.has(key)) return;
    pairs.add(key);
    degrees[a]++;
    degrees[b]++;
  }
  const hub = degrees.indexOf(leafCount);
  if (hub < 0 || degrees.some((degree, i) => i !== hub && degree !== 1)) return;
  const leaves = boxes.map((_, i) => i).filter((i) => i !== hub);
  const root = boxes[hub];
  const side = leaves.every((i) => boxes[i].x >= root.x + root.width + 1)
    ? 1
    : leaves.every((i) => boxes[i].x + boxes[i].width <= root.x - 1)
      ? -1
      : 0;
  if (!side) return;
  leaves.sort((a, b) => boxes[a].y - boxes[b].y);
  if (
    leaves
      .slice(1)
      .some(
        (id, index) =>
          boxes[leaves[index]].y + boxes[leaves[index]].height + 1 >
          boxes[id].y,
      )
  )
    return;
  return { hub, leaves, side };
}

/** Keep horizontal marker tangents and use one clear turn between table sides. */
export function erBranchRoute(
  start: { x: number; y: number },
  end: { x: number; y: number },
) {
  const dx = end.x - start.x;
  const dy = end.y - start.y;
  if (
    [start.x, start.y, end.x, end.y].some((value) => !Number.isFinite(value)) ||
    Math.abs(dx) < 24
  )
    return;
  if (dy === 0) return `M${start.x},${start.y} L${end.x},${end.y}`;
  const x = (start.x + end.x) / 2;
  const radius = Math.min(6, Math.abs(dx) / 6, Math.abs(dy) / 2);
  const rx = radius * Math.sign(dx);
  const ry = radius * Math.sign(dy);
  return `M${start.x},${start.y} L${x - rx},${start.y} Q${x},${start.y} ${x},${start.y + ry} L${x},${end.y - ry} Q${x},${end.y} ${x + rx},${end.y} L${end.x},${end.y}`;
}
