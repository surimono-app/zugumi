/** Allocate two measured ranks without consuming another rank's minimum. */
export function allocateErPlainBranchWidths(
  minimum: readonly number[],
  available: number,
  preferred = 160,
): number[] | undefined {
  if (
    minimum.length !== 2 ||
    ![...minimum, available, preferred].every(Number.isFinite) ||
    minimum.some((width) => width < 48) ||
    available <= 0 ||
    preferred < 48
  )
    return;
  const required = minimum.reduce((sum, width) => sum + width, 0);
  if (required > available) return;
  const capacities = minimum.map((width) => Math.max(0, preferred - width));
  const total = capacities.reduce((sum, width) => sum + width, 0);
  if (!Number.isFinite(total)) return;
  const surplus = Math.min(available - required, total);
  return minimum.map(
    (width, index) =>
      width +
      (total
        ? Math.min(capacities[index], surplus * (capacities[index] / total))
        : 0),
  );
}
