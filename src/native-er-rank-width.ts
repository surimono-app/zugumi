/** Share unused rank width without shrinking any measured record minimum.
 * A long indivisible word retains its full width. Short ranks may grow toward
 * their ordinary preferred width, but never consume another rank's minimum. */
export function allocateErRankWidths(
  minimum: readonly number[],
  available: number,
  preferred = 160,
): number[] | undefined {
  if (
    minimum.length !== 3 ||
    ![...minimum, available, preferred].every(Number.isFinite) ||
    minimum.some((width) => width < 48) ||
    available <= 0 ||
    preferred < 48
  )
    return;
  const required = minimum.reduce((sum, width) => sum + width, 0);
  if (required > available) return;
  const capacity = minimum.map((width) => Math.max(0, preferred - width));
  const total = capacity.reduce((sum, width) => sum + width, 0);
  if (!Number.isFinite(total)) return;
  const surplus = Math.min(available - required, total);
  // Normalize before multiplying so finite budgets stay finite. Clamp each
  // share to its capacity when rounding reaches the preferred-width boundary.
  return minimum.map(
    (width, index) =>
      width +
      (total
        ? Math.min(capacity[index], surplus * (capacity[index] / total))
        : 0),
  );
}
