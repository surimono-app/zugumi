import { center, segmentHits, segments, simplify } from "./geometry";
import type { Term } from "./ports";
import { type SpatialIndex, segmentBox } from "./spatial";
import type { Box, Direction, MeasuredEdge, PlacedNode, Point } from "./types";

/** Lanes closer together than this look like one thick rule. */
export const laneStep = 3.6;

interface Run {
  id: string;
  from: Term;
  to: Term;
  /** Transverse positions of both ends, and distances along the reading axis. */
  a: number;
  b: number;
  start: number;
  end: number;
  sign: number;
}

/** Every edge between two neighbouring rows turns twice at most. Choosing the
 * lanes of a whole gutter at once keeps edges apart that the search for one
 * path after another would let cross: a shaft that stands within the span of
 * another edge has to turn before it. */
export function gutterLanes(
  edges: MeasuredEdge[],
  directions: ReadonlyMap<string, Direction>,
  nodes: ReadonlyMap<string, PlacedNode>,
  terms: { starts: ReadonlyMap<string, Term>; ends: ReadonlyMap<string, Term> },
  skipped: { has(id: string): boolean },
  barriers: SpatialIndex<Box>,
): Map<string, Point[]> {
  const gutters = new Map<string, Run[]>();
  for (const edge of edges) {
    const direction = directions.get(edge.id) ?? "TB";
    const source = nodes.get(edge.start),
      target = nodes.get(edge.end),
      from = terms.starts.get(edge.id),
      to = terms.ends.get(edge.id);
    if (
      edge.label ||
      skipped.has(edge.id) ||
      !source ||
      !target ||
      source.parent !== target.parent ||
      !from ||
      !to ||
      (direction !== "TB" && direction !== "BT")
    )
      continue;
    const sign = direction === "TB" ? 1 : -1;
    const key = [source, target]
      .map((node) => center(node).y.toFixed(1))
      .join("/");
    const runs = gutters.get(key) ?? [];
    runs.push({
      id: edge.id,
      from,
      to,
      a: from.outside.x,
      b: to.outside.x,
      start: from.outside.y * sign,
      end: to.outside.y * sign,
      sign,
    });
    gutters.set(key, runs);
  }
  const result = new Map<string, Point[]>();
  for (const runs of gutters.values()) {
    const turning = runs.filter((run) => Math.abs(run.a - run.b) >= 0.001);
    const levels = laneLevels(turning);
    const count = Math.max(0, ...levels.values()) + 1;
    const first = Math.max(...runs.map((run) => run.start)),
      limit = Math.min(...runs.map((run) => run.end));
    // Any spare room goes before the arrowheads, not between the lanes.
    const spare = limit - first - laneStep * (count - 1);
    const last = limit - Math.max(0, Math.min(laneStep, spare));
    const step = Math.min(
      2 * laneStep,
      (last - first) / Math.max(1, count - 1),
    );
    if (last < first || (count > 1 && step < laneStep)) continue;
    const middle = (first + last - step * (count - 1)) / 2;
    const paths = runs.map(({ id, from, to, a, b, sign }) => {
      const y = sign * (middle + step * (levels.get(id) ?? 0));
      return {
        id,
        from,
        to,
        inner: [from.outside, { x: a, y }, { x: b, y }, to.outside],
      };
    });
    if (
      paths.some(({ inner }) =>
        segments(inner).some(([p, q]) =>
          barriers.near(segmentBox(p, q)).some((box) => segmentHits(p, q, box)),
        ),
      )
    )
      continue;
    for (const { id, from, to, inner } of paths)
      result.set(id, simplify([from.anchor, ...inner, to.anchor]));
  }
  return result;
}

/** How many edges have to turn before each one. An unavoidable crossing would
 * form a circle; it keeps the first order found. */
function laneLevels(runs: Run[]) {
  const within = (x: number, run: Run) =>
    x > Math.min(run.a, run.b) - laneStep &&
    x < Math.max(run.a, run.b) + laneStep;
  const levels = new Map<string, number>();
  const active = new Set<string>();
  const before = (run: Run) =>
    runs.filter(
      (other) =>
        other !== run && (within(other.a, run) || within(run.b, other)),
    );
  function level(run: Run): number {
    const known = levels.get(run.id);
    if (known !== undefined) return known;
    if (active.has(run.id)) return -1;
    active.add(run.id);
    const value = Math.max(-1, ...before(run).map(level)) + 1;
    active.delete(run.id);
    levels.set(run.id, value);
    return value;
  }
  for (const run of runs) level(run);
  return levels;
}
