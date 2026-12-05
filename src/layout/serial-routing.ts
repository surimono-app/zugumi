import { crossesMarker } from "./connected-frames";
import { inspectLayoutRoutes, routePenalty } from "./fold-policy";
import { center, geometryIssues, simplify } from "./geometry";
import { diagramPorts, terminalPoints } from "./ports";
import { terminalApproach } from "./rhythm";
import { route } from "./router";
import type { Packed } from "./serial-pack";
import { extent } from "./serial-ranks";
import type {
  Direction,
  MeasuredEdge,
  MeasuredGraph,
  PaperLayoutOptions,
  PlacedEdge,
  PlacedGroup,
  PrintLayout,
} from "./types";

/** A shortcut from the first run to the last has an uninterrupted outer
 * corridor. Enter from the outside of both rows instead of cutting through
 * every intermediate return rail. The original caption stays on its shaft. */
function outsideRoutes(
  edge: MeasuredEdge,
  packed: Packed,
  last: number,
  flat: boolean,
  paper: PaperLayoutOptions,
  container?: PlacedGroup,
): PlacedEdge[] {
  const back = packed.placement.get(edge.start)?.lane === last;
  const direction: Direction = flat ? (back ? "TB" : "BT") : back ? "LR" : "RL";
  const byId = new Map(packed.nodes.map((n) => [n.id, n]));
  const { starts, ends } = terminalPoints(
    diagramPorts([edge], new Map([[edge.id, direction]]), new Set()),
    byId,
    terminalApproach(paper.strokeWidth),
    new Map(),
    paper.strokeWidth,
  );
  const from = starts.get(edge.id),
    to = ends.get(edge.id);
  if (!from || !to) return [];
  const along = flat ? "x" : "y",
    cross = flat ? "y" : "x";
  const at = (a: number, c: number) => (flat ? { x: a, y: c } : { x: c, y: a });
  const dim = flat ? "width" : "height",
    side = flat ? "height" : "width";
  const first = packed.nodes.filter(
      (n) => packed.placement.get(n.id)?.lane === 0,
    ),
    final = packed.nodes.filter(
      (n) => packed.placement.get(n.id)?.lane === last,
    );
  const above =
    Math.min(...first.map((n) => center(n)[cross] - extent(n, !flat) / 2)) -
    terminalApproach(paper.strokeWidth);
  const below =
    Math.max(...final.map((n) => center(n)[cross] + extent(n, !flat) / 2)) +
    terminalApproach(paper.strokeWidth);
  const departure = back ? below : above,
    arrival = back ? above : below;
  const firstTip = from.anchor,
    lastTip = to.anchor;
  const gutter = 1.25 * paper.strokeWidth + 0.1;
  const choices: PlacedEdge[] = [];
  // If the handoff links departments in one system, use that system's
  // inside border as the perimeter. Its connectors must not exit and
  // re-enter the shared enclosing group to reach a sibling.
  const rails = container
    ? [
        container[along] + container.paint.strokeWidth / 2 + gutter,
        container[along] +
          container[dim] -
          container.paint.strokeWidth / 2 -
          gutter,
      ]
    : [gutter, packed[dim] - gutter];
  for (const rail of rails) {
    const points = simplify([
      firstTip,
      at(firstTip[along], departure),
      at(rail, departure),
      at(rail, arrival),
      at(lastTip[along], arrival),
      lastTip,
    ]);
    const base = {
      ...edge,
      points,
      ...(from.markerInset ? { startMarkerInset: from.markerInset } : {}),
      ...(to.markerInset ? { endMarkerInset: to.markerInset } : {}),
    };
    if (!edge.label) {
      choices.push(base);
      continue;
    }
    const padding = 2 * (paper.edgePadding ?? 2);
    const width = edge.label.width + padding,
      height = edge.label.height + padding;
    const halfAlong = (flat ? width : height) / 2,
      halfCross = (flat ? height : width) / 2;
    if (!flat && !container && rail > packed.height / 2) {
      const bottom = Math.max(
        ...(packed.groups.length ? packed.groups : packed.nodes).map(
          (g) => g.y + g.height,
        ),
      );
      const baseline = (bottom + packed.height) / 2;
      if (
        baseline - height / 2 > bottom + 1 &&
        baseline + height / 2 < packed.height - 1 &&
        below - above > width + 6
      ) {
        const leg = simplify([
          firstTip,
          at(firstTip[along], departure),
          at(baseline, departure),
          at(baseline, arrival),
          at(lastTip[along], arrival),
          lastTip,
        ]);
        choices.push({
          ...base,
          points: leg,
          labelBox: {
            width,
            height,
            x: (above + below - width) / 2,
            y: baseline - height / 2,
          },
        });
      }
    }
    for (const [tip, level, nodeId] of [
      [firstTip, departure, edge.start],
      [lastTip, arrival, edge.end],
    ] as const) {
      const frame = packed.groups.find(
        (g) => g.id === byId.get(nodeId)?.parent,
      ) ?? { x: 0, y: 0, width: packed.width, height: packed.height };
      const low = Math.max(
        frame[along] + halfAlong + 3,
        Math.min(tip[along], rail) + halfAlong + 3,
      );
      const high = Math.min(
        frame[along] + frame[dim] - halfAlong - 3,
        Math.max(tip[along], rail) - halfAlong - 3,
      );
      if (
        high < low ||
        level - halfCross < frame[cross] + 1 ||
        level + halfCross > frame[cross] + frame[side] - 1
      )
        continue;
      const m = at((low + high) / 2, level);
      choices.push({
        ...base,
        labelBox: { width, height, x: m.x - width / 2, y: m.y - height / 2 },
      });
    }
  }
  return choices;
}

export function routedLayout(
  chart: PrintLayout,
  graph: MeasuredGraph,
  packed: Packed,
  paper: PaperLayoutOptions,
  fold: NonNullable<PrintLayout["fold"]>,
) {
  const { nodes, groups, width, height } = packed;
  const base = { ...chart, nodes, groups, width, height, fold };
  const frames = new Map(groups.map((g) => [g.id, g]));
  const ancestry = new Map(
    nodes.map((n) => {
      const path: PlacedGroup[] = [];
      let group = n.parent && frames.get(n.parent);
      while (group) {
        path.push(group);
        group = group.parent && frames.get(group.parent);
      }
      return [n.id, path];
    }),
  );
  const owners = new Map(
    graph.edges.map((e) => [
      e.id,
      ancestry.get(e.start)?.find((g) => ancestry.get(e.end)?.includes(g)),
    ]),
  );

  function valid(edges: PlacedEdge[]) {
    const layout = { ...base, edges };
    for (const edge of edges) {
      const frame = owners.get(edge.id);
      if (!frame) continue;
      const inset =
        frame.paint.strokeWidth / 2 +
        paper.strokeWidth * (edge.stroke === "thick" ? 1 : 0.5);
      const inside = (x: number, y: number) =>
        x >= frame.x + inset &&
        x <= frame.x + frame.width - inset &&
        y >= frame.y + inset &&
        y <= frame.y + frame.height - inset;
      if (edge.points.some((p) => !inside(p.x, p.y))) return;
      const caption = edge.labelBox;
      if (
        caption &&
        (!inside(caption.x, caption.y) ||
          !inside(caption.x + caption.width, caption.y + caption.height))
      )
        return;
    }
    if (
      geometryIssues(layout).length ||
      crossesMarker(layout, paper.strokeWidth)
    )
      return;
    const ink = inspectLayoutRoutes(layout);
    return {
      layout,
      penalty: routePenalty(ink, edges.length, paper.node.size),
    };
  }
  const last = fold.lanes - 1;
  const skips =
    last > 1
      ? graph.edges.filter(
          (e) =>
            Math.abs(
              (packed.placement.get(e.start)?.lane ?? -1) -
                (packed.placement.get(e.end)?.lane ?? -1),
            ) === last,
        )
      : [];
  if (skips.length === 1) {
    const fixed = skips[0];
    const index = graph.edges.indexOf(fixed);
    const inner = route(
      graph.edges.filter((e) => e !== fixed),
      packed,
      paper,
    );
    let best: ReturnType<typeof valid>;
    for (const outer of outsideRoutes(
      fixed,
      packed,
      last,
      fold.axis === "rows",
      paper,
      owners.get(fixed.id),
    )) {
      const edges = [...inner];
      edges.splice(index, 0, outer);
      const candidate = valid(edges);
      if (candidate && (!best || candidate.penalty < best.penalty))
        best = candidate;
    }
    if (best) return best;
  }
  return valid(route(graph.edges, packed, paper));
}
