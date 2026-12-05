import type { FramePlan } from "./serial-ranks";

interface Estimate {
  plan: FramePlan;
  count: number;
  breadth: number;
  longest: number;
}
interface Combination {
  plans: FramePlan[];
  count: number;
  breadth: number;
  longest: number;
  cost: number;
}

/** Exact for small sets. For a long series of frames and a large requested
 * lane count, retain a bounded set of partial allocations per total. Otherwise
 * even a few choices for each frame give exponentially many full diagrams
 * before any route is inspected. Whole-page ink is still checked afterwards. */
export function serialCombinations(
  options: FramePlan[][],
  limit: number,
  exact: boolean,
  along: number,
  across: number,
): FramePlan[][] {
  if (options.some((p) => !p.length)) return [];
  const minima = [0],
    maxima = [0];
  for (const list of options.toReversed()) {
    const counts = list.map((p) => p.rows.length);
    minima.unshift(minima[0] + Math.min(...counts));
    maxima.unshift(maxima[0] + Math.max(...counts));
  }
  if (minima[0] > limit || (exact && maxima[0] < limit)) return [];
  const exhaustive =
    options.reduce((n, p) => Math.min(513, n * p.length), 1) <= 512;
  let states: Combination[] = [
    { plans: [], count: 0, breadth: 0, longest: 0, cost: 0 },
  ];
  for (const [i, list] of options.entries()) {
    const next = new Map<number, Combination[]>();
    const parts: Estimate[] = list.map((plan) => ({
      plan,
      count: plan.rows.length,
      breadth: plan.rows.reduce(
        (sum, r) =>
          sum +
          r.breadth +
          (r.returnBand?.width ?? 0) +
          (r.nearBand?.width ?? 0),
        0,
      ),
      longest: Math.max(...plan.rows.map((r) => r.length)),
    }));
    for (const s of states)
      for (const p of parts) {
        const count = s.count + p.count;
        if (
          count + minima[i + 1] > limit ||
          (exact && count + maxima[i + 1] < limit)
        )
          continue;
        const breadth = s.breadth + p.breadth;
        if (breadth > across) continue;
        const longest = Math.max(s.longest, p.longest);
        const bucket = next.get(count) ?? [];
        const cost = breadth / across + longest / along;
        if (!exhaustive && bucket.length === 8 && cost >= bucket[7].cost)
          continue;
        bucket.push({
          plans: [...s.plans, p.plan],
          count,
          breadth,
          longest,
          cost,
        });
        if (!exhaustive) {
          bucket.sort((a, b) => a.cost - b.cost);
          if (bucket.length > 8) bucket.pop();
        }
        next.set(count, bucket);
      }
    states = [...next.values()].flat();
  }
  return states.filter((s) => s.count >= 2).map((s) => s.plans);
}
