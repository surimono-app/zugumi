import type { ErBranchBox } from "./native-er-branch";

/** Recognize one two-leaf branch whose first or second leaf continues once.
 * Keep three left-to-right ranks and the existing order of the middle pair. */
export function erFourTableBranch(
  boxes: ErBranchBox[],
  ends: Array<[number, number]>,
  side: 1 | -1,
) {
  if (
    boxes.length !== 4 ||
    ends.length !== 3 ||
    boxes.some(
      (box) =>
        Object.values(box).some((v) => !Number.isFinite(v)) ||
        box.width <= 0 ||
        box.height <= 0,
    )
  )
    return;
  const adjacent: number[][] = boxes.map(() => []);
  for (const [a, b] of ends) {
    if (
      ![a, b].every((id) => Number.isInteger(id) && id >= 0 && id < 4) ||
      a === b ||
      adjacent[a].includes(b)
    )
      return;
    adjacent[a].push(b);
    adjacent[b].push(a);
  }
  if (
    adjacent
      .map((ids) => ids.length)
      .sort()
      .join() !== "1,1,2,2"
  )
    return;
  const forward = (a: number, b: number) =>
    side > 0
      ? boxes[a].x + boxes[a].width + 1 <= boxes[b].x
      : boxes[b].x + boxes[b].width + 1 <= boxes[a].x;
  const hubs = adjacent
    .map((ids, i) =>
      ids.length === 2 && ids.every((id) => forward(i, id)) ? i : -1,
    )
    .filter((id) => id >= 0);
  if (hubs.length !== 1) return;
  const hub = hubs[0],
    branches = [...adjacent[hub]].sort((a, b) => boxes[a].y - boxes[b].y);
  if (
    boxes[branches[0]].y + boxes[branches[0]].height + 1 >
    boxes[branches[1]].y
  )
    return;
  const through = branches.find((id) => adjacent[id].length === 2);
  if (through === undefined) return;
  const end = adjacent[through].find((id) => id !== hub);
  if (
    end === undefined ||
    adjacent[end].length !== 1 ||
    branches.includes(end) ||
    !forward(through, end)
  )
    return;
  // The continuation may be raised/lowered by upstream routing, but it must
  // remain beyond both middle boxes, never a side connection within a rank.
  if (!branches.every((id) => forward(id, end))) return;
  return { hub, branches, through, end, side };
}

export { erThreeRecordRelations as erFourTableRelations } from "./native-er-record-graph";
