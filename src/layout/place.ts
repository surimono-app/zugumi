import { bypassLanes, type LaneSide, routingQuality } from "./bypass-lanes";
import { separateElbows } from "./elbow-clearance";
import { geometryIssues, markerBox } from "./geometry";
import { margin, svgBudget } from "./hierarchy";
import { pack } from "./packing";
import { nodeStrokeExtents } from "./rhythm";
import { route } from "./router";
import { spreadSelfLoops } from "./self-loop-layout";
import {
  type Box,
  horizontal,
  type MeasuredGraph,
  PaperLayoutError,
  type PaperLayoutOptions,
  type Point,
  type PrintLayout,
  printMarkerSize,
} from "./types";

type Packed = ReturnType<typeof pack>;
function fitPacked(
  assemble: (spacing: number) => Packed,
  preference: number,
  width: number,
  height: number,
) {
  const natural = assemble(preference);
  if (natural.width <= width && natural.height <= height)
    return { first: natural, spacing: preference };
  // Rank gaps interpolate linearly. Other reservations (headings, loop
  // lanes) have fixed minima; their maxima make this estimate conservative.
  const compact = assemble(0);
  const ratio = (full: number, small: number, limit: number) =>
    full <= limit ? 1 : small >= limit ? 0 : (limit - small) / (full - small);
  const spacing = Math.max(
    0,
    preference *
      Math.min(
        ratio(natural.width, compact.width, width),
        ratio(natural.height, compact.height, height),
      ) -
      1e-6,
  );
  return { first: spacing === 0 ? compact : assemble(spacing), spacing };
}
function preferredSpacing(graph: MeasuredGraph) {
  return graph.groups.length && graph.nodes.length >= 5 ? 1.8 : 1;
}
function holdReadingAxis(packed: Packed, previous: PrintLayout) {
  const flat = horizontal(previous.direction);
  const axis = flat ? "x" : "y",
    size = flat ? "width" : "height";
  const nodes = new Map(previous.nodes.map((n) => [n.id, n]));
  const frames = new Map(previous.groups.map((g) => [g.id, g]));
  packed[size] = previous[size];
  for (const n of packed.nodes) {
    const original = nodes.get(n.id);
    if (original) n[axis] = original[axis];
  }
  for (const g of packed.groups) {
    const original = frames.get(g.id);
    if (!original) continue;
    g[axis] = original[axis];
    g[size] = original[size];
    g.headingBox[axis] = original.headingBox[axis];
  }
}
/** No browser calls and no font lookup. JSON round-tripping the measured input
 * reproduces the same coordinates, routes and line breaks as the renderer. */
export function placeGraph(
  graph: MeasuredGraph,
  options: PaperLayoutOptions,
): PrintLayout {
  const original = separateElbows(placeWithLanes(graph, options), options);
  return spreadSelfLoops(graph, options, original, (lanes) => {
    const assemble = (spacing: number) =>
      pack(graph, options, spacing, true, spacing, margin, 0, 1, {
        lanes,
        loopsInside: true,
      });
    const { first } = fitPacked(
      assemble,
      options.balanceBranches ? 1.85 : preferredSpacing(graph),
      svgBudget(options.paperWidth),
      svgBudget(options.paperHeight),
    );
    return separateElbows(finish(graph, first, options), options);
  });
}

function placeWithLanes(graph: MeasuredGraph, options: PaperLayoutOptions) {
  const original = placeNormally(graph, options);
  const width = svgBudget(options.paperWidth),
    height = svgBudget(options.paperHeight);
  // Overflow goes through the existing fit/diagnostic pipeline; a second route
  // must never turn a full-size proof into a reduced illustration. Bound the
  // optional paper-layout search for very large manuscripts.
  if (
    original.width > width ||
    original.height > height ||
    graph.edges.length < 3
  )
    return original;
  let best = original;
  const tipRoom = Math.max(7, printMarkerSize(options.strokeWidth) + 1.5);
  let quality = routingQuality(original.edges, tipRoom);
  if (!quality.crossings && !quality.contacts) return original;
  // The edges of a divided row already pass through room of their own.
  const divided = graph.foldRankBounds?.some((bound) => bound.ranksOnly);
  const plan = divided
    ? new Map<string, LaneSide>()
    : bypassLanes(graph, quality.crowded);
  const opposite = new Map<string, LaneSide>(
    [...plan].map(([id, side]) => [id, side === "near" ? "far" : "near"]),
  );
  const extra = options.node.size * 1.5;
  const variants: {
    lanes?: ReadonlyMap<string, LaneSide>;
    peerGap?: number;
    sharedPorts?: ReadonlyMap<string, ReadonlySet<string>>;
    holdAxis?: boolean;
  }[] = [];
  if (quality.sharedPorts.size)
    variants.push({ sharedPorts: quality.sharedPorts });
  if (plan.size) variants.push({ lanes: plan }, { lanes: opposite });
  // When crossing branches share a rank, give its peers space as well as
  // increasing the along-rank gap. The fit calculation limits both axes.
  variants.push({ peerGap: extra });
  if (plan.size && graph.edges.length <= 24)
    variants.push({ lanes: plan, peerGap: extra });
  // A nearly full reading axis need not force the other axis to be dense.
  // Keep the existing rank positions and frame lengths. Spend transverse
  // room only, trying either bank for the long connector that meets the
  // most other lines. An unlabelled edge needs a single clear rail.
  const flat = horizontal(graph.direction),
    along = flat ? "x" : "y";
  const major = flat ? "width" : "height",
    minor = flat ? "height" : "width";
  if (
    !divided &&
    quality.crossings >= 2 &&
    graph.edges.length <= 24 &&
    original[major] >= 0.94 * (flat ? width : height) &&
    (flat ? height : width) - original[minor] >= 4 * options.node.size &&
    graph.groups.every((g) => horizontal(g.direction) === flat)
  ) {
    let load = 0,
      target: string | undefined;
    for (const e of original.edges) {
      const p = e.points;
      const weight =
        ((quality.crowded.get(e.id) ?? 0) *
          Math.abs(p[0][along] - p[p.length - 1][along])) /
        (e.label ? 2 : 1);
      if (weight > load && e.start !== e.end) {
        load = weight;
        target = e.id;
      }
    }
    if (target)
      for (const side of ["far", "near"] as const)
        variants.push({ lanes: new Map([[target, side]]), holdAxis: true });
  }
  // A large chart still gets a second placement, but avoid repeating its
  // full obstacle search for each small variation.
  if (graph.edges.length > 96) variants.length = 1;
  for (const variant of variants) {
    if (variant.holdAxis && quality.crossings < 2) continue;
    const packed = (spacing: number, extra = 0) =>
      pack(
        graph,
        options,
        spacing,
        true,
        variant.holdAxis ? 3 : 0,
        margin,
        extra,
        1,
        variant,
      );
    const preference = variant.peerGap ? 2.5 : preferredSpacing(graph);
    const { first, spacing } = variant.holdAxis
      ? { first: packed(0), spacing: 0 }
      : fitPacked(packed, preference, width, height);
    let candidate = first;
    if (
      options.fillPaperHeight &&
      !horizontal(graph.direction) &&
      candidate.height < original.height
    ) {
      const limit = 6 * options.node.size;
      const full = packed(spacing, limit);
      const growth = full.height - candidate.height;
      if (growth > 0)
        candidate = packed(
          spacing,
          limit * Math.min(1, (original.height - candidate.height) / growth),
        );
    }
    if (variant.holdAxis) holdReadingAxis(candidate, original);
    try {
      const trial = finish(graph, candidate, options, variant.sharedPorts);
      if (
        trial.width > width ||
        trial.height > height ||
        (options.fillPaperHeight &&
          !horizontal(graph.direction) &&
          trial.height < original.height - 0.5)
      )
        continue;
      const next = routingQuality(trial.edges, tipRoom);
      // Compare true crosses and misleading corner contacts together. With
      // equal ambiguity favour fewer bends, then a shorter printed path.
      if (
        next.crossings > quality.crossings ||
        next.contacts > quality.contacts ||
        next.shortApproaches > quality.shortApproaches
      )
        continue;
      const score = (q: typeof quality) =>
        180 * (q.crossings + q.contacts) +
        10 * q.bends +
        q.length / options.node.size;
      if (score(next) + 0.001 < score(quality)) {
        best = trial;
        quality = next;
      }
      if (!quality.crossings && !quality.contacts) break;
    } catch (error) {
      if (!(error instanceof PaperLayoutError)) throw error;
    }
  }
  return best;
}
function placeNormally(
  graph: MeasuredGraph,
  options: PaperLayoutOptions,
): PrintLayout {
  const width = svgBudget(options.paperWidth),
    height = svgBudget(options.paperHeight);
  // Give complex compositions room to breathe on large paper. The upper
  // bound keeps small diagrams compact even if most of the page is empty.
  const preferred = options.balanceBranches ? 1.85 : preferredSpacing(graph);
  let failure: PaperLayoutError | undefined;
  function fitted(preference: number, bypass: number, floor = margin) {
    return fitPacked(
      (spacing) => pack(graph, options, spacing, true, bypass, floor),
      preference,
      width,
      height,
    );
  }

  function tryBoth(
    first: ReturnType<typeof pack>,
    spacing: number,
    bypass: number,
    {
      framePaddingFloor = margin,
      extraVerticalGap = 0,
      exitFraction = 1,
      requireFit = false,
    } = {},
  ) {
    for (const balanced of [true, false]) {
      try {
        const trial = finish(
          graph,
          balanced
            ? first
            : pack(
                graph,
                options,
                spacing,
                false,
                bypass,
                framePaddingFloor,
                extraVerticalGap,
                exitFraction,
              ),
          options,
        );
        if (!requireFit || (trial.width <= width && trial.height <= height))
          return trial;
      } catch (error) {
        if (
          !(error instanceof PaperLayoutError) ||
          ![
            "route-obstructed",
            "label-obstructed",
            "geometry-conflict",
          ].includes(error.code)
        )
          throw error;
        failure ??= error;
      }
    }
  }
  function fillHeight(
    first: ReturnType<typeof pack>,
    spacing: number,
    bypass: number,
  ) {
    if (
      !options.fillPaperHeight ||
      horizontal(graph.direction) ||
      first.width > width ||
      height - first.height < 0.5
    )
      return;
    // Add equal white space beyond each vertical rank's existing requirements.
    // This also expands an ordinary rank whose arrowheads already use all of
    // its nominal spacing. Cap the addition on a sparse diagram at six ems.
    const maxGap = 6 * options.node.size;
    const cap = pack(graph, options, spacing, true, bypass, margin, maxGap);
    const rise = cap.height - first.height;
    if (rise <= 0) return; // No vertical inter-rank gap.
    const run = cap.width - first.width;
    const gap =
      maxGap *
      Math.min(
        1,
        (height - first.height) / rise,
        run > 0 ? (width - first.width) / run : 1,
      );
    if (gap <= 0) return;
    // A change in which row bounds a nested frame can affect the estimate.
    // Check the proposed geometry, then one midpoint before the normal fit.
    for (const extra of [gap, gap / 2]) {
      const packed =
        extra === maxGap
          ? cap
          : pack(graph, options, spacing, true, bypass, margin, extra);
      const trial = tryBoth(packed, spacing, bypass, {
        extraVerticalGap: extra,
      });
      if (
        trial &&
        trial.height > first.height &&
        trial.height <= height &&
        trial.width <= width
      )
        return trial;
    }
  }
  function fitFrameMargins(layout: PrintLayout, bypass: number) {
    // Only a physically overflowing, already routed diagram can spend its
    // discretionary frame padding. Preserve the full ink-to-ink minimum
    // inside every frame and the top-port clearance under its heading.
    const excess = Math.max(layout.width - width, layout.height - height);
    if (excess <= 0 || !graph.groups.length) return layout;
    // Large local type can reserve much more than a normal em in its frame.
    // In that case measure the compact placement before declaring overflow.
    const ordinaryCapacity =
      (2 * margin + options.node.size) * graph.groups.length + 2 * margin;
    if (
      excess > ordinaryCapacity &&
      !graph.nodes.some(
        (n) => n.parent && n.label.font.size > options.node.size,
      )
    )
      return layout;
    function withinBudget(floor: number, exitFraction = 1, lane = bypass) {
      const packed = pack(
        graph,
        options,
        0,
        true,
        lane,
        floor,
        0,
        exitFraction,
      );
      return tryBoth(packed, 0, lane, {
        framePaddingFloor: floor,
        exitFraction,
        requireFit: true,
      });
    }
    let low = 0;
    let best = withinBudget(0);
    if (!best) {
      // A narrower frame can obstruct a return or caption even when the
      // diagram's dimensions decrease. Check the middle of the interval.
      for (const floor of [0.75 * margin, margin / 2]) {
        best = withinBudget(floor);
        if (best) {
          low = floor;
          break;
        }
      }
    }
    if (!best) {
      // In a mixed-direction nest, shrinking every side of a frame can block
      // a turn at its heading. Trade only exit white space in that case.
      for (const fraction of [0.5, 0]) {
        for (const lane of new Set([bypass, 3])) {
          const trial = withinBudget(margin, fraction, lane);
          if (trial) return trial;
        }
      }
      return layout;
    }
    // The outer white margin can absorb a small overrun, and line routing may
    // change when a frame narrows. Verify each trial instead of interpolating
    // already routed coordinates. Four halvings resolve < 0.44 px of margin.
    let high = margin;
    for (let i = 0; i < 4; i++) {
      const floor = (low + high) / 2;
      const candidate = withinBudget(floor);
      if (candidate) {
        best = candidate;
        low = floor;
      } else high = floor;
    }
    return best;
  }
  // Provide side lanes for blocked captions independently of the distance
  // between ranks. Each wider lane gets a paper-constrained trial first.
  // Keep uncompressed candidates available for useful overflow diagnostics.
  const expanded: number[] = [];
  for (const bypass of [0, 3, 6]) {
    const preference = bypass || preferred;
    const { first, spacing } = fitted(preference, bypass);
    const extended = fillHeight(first, spacing, bypass);
    if (extended) return extended;
    const layout = tryBoth(first, spacing, bypass);
    if (layout) return fitFrameMargins(layout, bypass);
    // If squeezing rank gaps blocks a turn or caption, give some of the
    // optional frame padding back to the ranks; verify the routed result.
    if (graph.groups.length && spacing < preference) {
      for (const floor of [margin / 2, 0]) {
        const reduced = fitted(preference, bypass, floor);
        if (reduced.spacing <= spacing) continue;
        const trial = tryBoth(reduced.first, reduced.spacing, bypass, {
          framePaddingFloor: floor,
        });
        if (trial && trial.width <= width && trial.height <= height)
          return trial;
      }
    }
    if (bypass && spacing < preference) expanded.push(bypass);
  }
  for (const bypass of expanded) {
    const layout = tryBoth(pack(graph, options, bypass), bypass, bypass);
    if (layout) return fitFrameMargins(layout, bypass);
  }
  // A wrapped branch caption can occupy several lines beside a neighboring
  // arrow. If normal lanes cannot route it, try another half or full caption
  // along the reading axis. Only return a layout that actually fits the page.
  let captionSpan = 0;
  for (const edge of graph.edges) {
    if (edge.label && edge.label.lines.length > 1)
      captionSpan = Math.max(
        captionSpan,
        horizontal(graph.direction) ? edge.label.width : edge.label.height,
      );
  }
  if (captionSpan) {
    const extra = Math.min(6, captionSpan / options.node.size);
    for (const spacing of [6 + extra / 2, 6 + extra]) {
      const first = pack(graph, options, spacing, true, 6);
      const trial = tryBoth(first, spacing, 6, { requireFit: true });
      if (trial) return trial;
    }
  }
  if (failure) throw failure;
  throw new Error("配置結果がありません。");
}
function finish(
  graph: MeasuredGraph,
  packed: ReturnType<typeof pack>,
  options: PaperLayoutOptions,
  sharedPorts?: ReadonlyMap<string, ReadonlySet<string>>,
): PrintLayout {
  const layout = {
    markerSize: printMarkerSize(options.strokeWidth),
    width: packed.width,
    height: packed.height,
    nodes: packed.nodes,
    groups: packed.groups,
    direction: graph.direction,
    edges: route(graph.edges, { ...packed, sharedPorts }, options),
  };
  // A short self-loop can leave the outermost, pre-reserved band unused.
  // Keep all content and arrowheads inside the real SVG extent used by the host.
  if ([...packed.tracks.values()].some((track) => !track.group)) {
    const boxes = [
      ...layout.groups,
      ...layout.nodes,
      ...layout.edges.flatMap((e) => (e.labelBox ? [e.labelBox] : [])),
    ];
    const padding = Math.max(
      margin,
      layout.markerSize / 2 + options.strokeWidth,
    );
    let right = Math.max(0, ...boxes.map((b) => b.x + b.width)),
      bottom = Math.max(0, ...boxes.map((b) => b.y + b.height));
    for (const e of layout.edges)
      for (const p of e.points) {
        right = Math.max(right, p.x);
        bottom = Math.max(bottom, p.y);
      }
    layout.width = Math.min(layout.width, right + padding);
    layout.height = Math.min(layout.height, bottom + padding);
  }
  containPrintedInk(layout, options);
  const problem = geometryIssues(layout)[0];
  if (problem)
    throw new PaperLayoutError(
      "geometry-conflict",
      problem.subject,
      `${problem.subject} と ${problem.other} の間に十分な余白を取れません（${problem.kind}）。`,
    );
  return layout;
}

/** Include the finished outer edges of shapes, shafts and markers in the
 * physical SVG size. With ordinary rule widths the normal margin suffices. */
export function printedInkBounds(
  layout: Pick<PrintLayout, "nodes" | "edges" | "groups" | "markerSize">,
  options: PaperLayoutOptions,
) {
  let left = Infinity,
    top = Infinity,
    right = -Infinity,
    bottom = -Infinity;
  function include(b: Box) {
    left = Math.min(left, b.x);
    top = Math.min(top, b.y);
    right = Math.max(right, b.x + b.width);
    bottom = Math.max(bottom, b.y + b.height);
  }
  function includeShape(box: Box, padX: number, padY: number) {
    include({
      x: box.x - padX,
      y: box.y - padY,
      width: box.width + 2 * padX,
      height: box.height + 2 * padY,
    });
  }
  for (const group of layout.groups) {
    const radius = group.paint.strokeWidth / 2;
    includeShape(group, radius, radius);
  }
  for (const node of layout.nodes) {
    const { x, y } = nodeStrokeExtents(node);
    includeShape(node, x, y);
  }
  for (const edge of layout.edges) {
    if (edge.labelBox) include(edge.labelBox);
    // Match the three decimal places of the standalone SVG path.
    const p = edge.points.map(({ x, y }) => ({
        x: Number(x.toFixed(3)),
        y: Number(y.toFixed(3)),
      })),
      radius = options.strokeWidth * (edge.stroke === "thick" ? 1 : 0.5);
    for (let i = 1; i < p.length; i++) {
      const a = p[i - 1],
        b = p[i],
        horizontal = a.y === b.y;
      const padX = horizontal ? 0 : radius,
        padY = horizontal ? radius : 0;
      include({
        x: Math.min(a.x, b.x) - padX,
        y: Math.min(a.y, b.y) - padY,
        width: Math.abs(a.x - b.x) + 2 * padX,
        height: Math.abs(a.y - b.y) + 2 * padY,
      });
    }
    for (const [tip, inner, marker, inset] of [
      [p[0], p[1], edge.arrowStart, edge.startMarkerInset],
      [p.at(-1), p.at(-2), edge.arrowEnd, edge.endMarkerInset],
    ] as const) {
      if (!tip || !inner) continue;
      if (options.edgeFinish === "round")
        include({
          x: tip.x - radius,
          y: tip.y - radius,
          width: 2 * radius,
          height: 2 * radius,
        });
      if (marker !== "none")
        include(markerBox(tip, inner, layout.markerSize, inset));
    }
  }
  return { left, top, right, bottom };
}

function containPrintedInk(layout: PrintLayout, options: PaperLayoutOptions) {
  const { left, top, right, bottom } = printedInkBounds(layout, options);
  // Retain ordinary margins wherever possible. A small overshoot can be
  // absorbed by blank paper at either end without moving any element relative
  // to another. Keep at least one CSS pixel beyond all ink when trimming.
  function dimension(min: number, max: number, size: number, limit: number) {
    const before = Math.ceil(Math.max(0, -min) * 1000) / 1000;
    const after = Math.ceil(Math.max(0, max - size) * 1000) / 1000;
    const normal = size + before + after;
    const budget = svgBudget(limit);
    if (normal <= budget || !Number.isFinite(min))
      return { size: normal, shift: before };
    const lowOrigin = max + 1 - budget,
      highOrigin = min - 1;
    if (lowOrigin > highOrigin) return { size: normal, shift: before };
    const origin = Math.min(
      highOrigin,
      Math.max(lowOrigin, (normal - budget) / 2 - before),
    );
    return { size: budget, shift: -origin };
  }
  const x = dimension(left, right, layout.width, options.paperWidth),
    y = dimension(top, bottom, layout.height, options.paperHeight);
  layout.width = x.size;
  layout.height = y.size;
  const dx = x.shift,
    dy = y.shift;
  if (!dx && !dy) return;
  function shift(p: Point) {
    p.x += dx;
    p.y += dy;
  }
  for (const n of layout.nodes) shift(n);
  for (const group of layout.groups) {
    shift(group);
    shift(group.headingBox);
  }
  for (const edge of layout.edges) {
    for (const p of edge.points) shift(p);
    if (edge.labelBox) shift(edge.labelBox);
  }
}
