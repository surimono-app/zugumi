// Browser differential checks. All SVG hit tests use the standalone result.
async (spec) => {
  const api = globalThis.Zugumi;
  const begin = performance.now();
  const result = await api.renderDiagram({
    source: spec.source,
    engine: "print",
    mermaid: globalThis.mermaid,
    paper: api.paperPreset(spec.paper),
    theme: api.builtinThemes[spec.theme],
    mode: spec.mode ?? "view",
    allowOverflow: spec.mode !== "proof",
    ...(spec.appearance && { appearance: spec.appearance }),
    ...(spec.paperFit && { paperFit: spec.paperFit }),
    ...(spec.paperFold && {
      paperFold: spec.paperFold,
      paperFoldWhen: spec.paperFoldWhen,
      paperFoldStyle: spec.paperFoldStyle,
      paperFoldLanes: spec.paperFoldLanes,
    }),
  });
  const elapsedMs = performance.now() - begin;
  const diagnostics = result.diagnostics.map((d) => d.code);
  if (!result.ok) return { ok: false, diagnostics, elapsedMs };

  const { layout } = result;
  const svg = new DOMParser().parseFromString(
    result.svg,
    "image/svg+xml",
  ).documentElement;
  document.body.append(svg);
  try {
    const issues = [];
    const issue = (kind, id) => {
      if (!issues.some((x) => x.kind === kind && x.id === id))
        issues.push({ kind, id });
    };
    const actualNodes = new Map(
      [...svg.querySelectorAll("[data-node]")].map((el) => [
        el.dataset.node,
        el.querySelector('[data-zg-rule="node"]'),
      ]),
    );
    const painted = (shape, p) =>
      shape.isPointInFill(p) || shape.isPointInStroke(p);
    const distance = (a, b) => Math.hypot(b.x - a.x, b.y - a.y);
    const boxInset = (a, b, t = 0.01) =>
      a.x >= b.x - t &&
      a.y >= b.y - t &&
      a.x + a.width <= b.x + b.width + t &&
      a.y + a.height <= b.y + b.height + t;
    const model = new Map(
      [...layout.groups, ...layout.nodes].map((n) => [n.id, n]),
    );
    const page = { x: 0, y: 0, width: layout.width, height: layout.height };
    if (layout.direction !== spec.direction) issue("direction", "graph");
    if (actualNodes.size !== Object.keys(spec.labels).length)
      issue("node-count", "graph");
    if (layout.edges.length !== spec.edges.length) issue("edge-count", "graph");
    let checkedTerminals = 0,
      thickTerminals = 0,
      shortestApproach = Infinity;
    for (const n of layout.nodes) {
      if (
        n.label.lines.join("") !== spec.labels[n.id] ||
        !actualNodes.get(n.id)
      )
        issue("node-text-or-id", n.id);
      if (spec.parents[n.id] !== n.parent) issue("node-parent", n.id);
    }
    const inkBoxes = new Map();
    function intersects(a, b) {
      const x = Math.max(a.x, b.x),
        y = Math.max(a.y, b.y);
      const width = Math.min(a.x + a.width, b.x + b.width) - x;
      const height = Math.min(a.y + a.height, b.y + b.height) - y;
      return width > 0.1 && height > 0.1 ? { x, y, width, height } : null;
    }
    for (const n of model.values()) {
      const stroke = n.paint.strokeWidth / 2;
      let sx = stroke,
        sy = stroke;
      if (n.shape === "diamond") {
        const q = Math.hypot(n.width, n.height);
        const outward = (span) =>
          q / span <= 4 ? (stroke * q) / span : (stroke * span) / q;
        sx = outward(n.height);
        sy = outward(n.width);
      }
      const ink = {
        x: n.x - sx,
        y: n.y - sy,
        width: n.width + 2 * sx,
        height: n.height + 2 * sy,
      };
      inkBoxes.set(n.id, ink);
      if (!boxInset(ink, page)) issue("clipped-node-or-frame", n.id);
      const parent = model.get(spec.parents[n.id]);
      if (parent) {
        const r = parent.paint.strokeWidth / 2;
        const interior = {
          x: parent.x + r,
          y: parent.y + r,
          width: parent.width - 2 * r,
          height: parent.height - 2 * r,
        };
        if (!boxInset(ink, interior)) issue("child-ink-outside-frame", n.id);
      }
    }
    // Avoid treating overlapping rectangle bounds as overlapping circle or
    // diamond paint. Test points in the overlap against the browser's paths.
    const testArea = (area, predicate) => {
      for (const y of [0.02, 0.25, 0.5, 0.75, 0.98])
        for (const x of [0.02, 0.25, 0.5, 0.75, 0.98])
          if (
            predicate({
              x: area.x + x * area.width,
              y: area.y + y * area.height,
            })
          )
            return true;
      return false;
    };
    for (const [i, n] of layout.nodes.entries()) {
      const bounds = inkBoxes.get(n.id),
        shape = actualNodes.get(n.id);
      for (const other of layout.nodes.slice(i + 1)) {
        const area = intersects(bounds, inkBoxes.get(other.id));
        if (
          area &&
          testArea(
            area,
            (p) => painted(shape, p) && painted(actualNodes.get(other.id), p),
          )
        )
          issue("overlapping-node-ink", `${n.id}/${other.id}`);
      }
      for (const group of layout.groups) {
        const area = intersects(bounds, group.headingBox);
        if (area && testArea(area, (p) => painted(shape, p)))
          issue("node-over-heading", `${n.id}/${group.id}`);
      }
    }
    let bends = 0,
      crossings = 0;
    const segments = [];
    for (const [i, edge] of layout.edges.entries()) {
      const expected = spec.edges[i];
      if (
        !expected ||
        JSON.stringify([
          edge.start,
          edge.end,
          edge.arrowStart,
          edge.arrowEnd,
          edge.label?.lines.join("") ?? "",
        ]) !== JSON.stringify(expected)
      )
        issue("edge-semantics", edge.id);
      const p = edge.points;
      bends += Math.max(0, p.length - 2);
      for (let j = 1; j < p.length; j++) {
        const a = p[j - 1],
          b = p[j];
        if (
          !Number.isFinite(a.x + a.y + b.x + b.y) ||
          (Math.abs(a.x - b.x) > 0.001 && Math.abs(a.y - b.y) > 0.001) ||
          distance(a, b) < 0.001
        )
          issue("invalid-segment", edge.id);
        const horizontal = Math.abs(a.y - b.y) < 0.001;
        const axis = horizontal ? "x" : "y",
          cross = horizontal ? "y" : "x";
        const min = Math.min(a[axis], b[axis]),
          max = Math.max(a[axis], b[axis]);
        for (const prior of segments) {
          const same = prior.edge === edge.id;
          if (same && prior.index === j - 1) continue;
          const ox =
            Math.min(Math.max(a.x, b.x), Math.max(prior.a.x, prior.b.x)) -
            Math.max(Math.min(a.x, b.x), Math.min(prior.a.x, prior.b.x));
          const oy =
            Math.min(Math.max(a.y, b.y), Math.max(prior.a.y, prior.b.y)) -
            Math.max(Math.min(a.y, b.y), Math.min(prior.a.y, prior.b.y));
          if (ox < -0.001 || oy < -0.001) continue;
          if (same) issue("self-crossing", edge.id);
          else if (Math.max(ox, oy) > 0.8)
            issue("shared-edge", `${edge.id}/${prior.edge}`);
          else if (
            prior.horizontal !== horizontal &&
            prior.a[axis] > min + 0.001 &&
            prior.a[axis] < max - 0.001 &&
            a[cross] > Math.min(prior.a[cross], prior.b[cross]) + 0.001 &&
            a[cross] < Math.max(prior.a[cross], prior.b[cross]) - 0.001
          )
            crossings++;
        }
        segments.push({ a, b, horizontal, edge: edge.id, index: j });
        for (const n of layout.nodes) {
          if (n.id === edge.start || n.id === edge.end) continue;
          const half = n.paint.strokeWidth / 2;
          const size = axis === "x" ? "width" : "height",
            crossSize = axis === "x" ? "height" : "width";
          if (
            a[cross] < n[cross] - half ||
            a[cross] > n[cross] + n[crossSize] + half
          )
            continue;
          const lo = Math.max(min, n[axis] - half),
            hi = Math.min(max, n[axis] + n[size] + half);
          if (hi - lo < 0.25) continue;
          for (const t of [0.05, 0.25, 0.5, 0.75, 0.95]) {
            const sample = { ...a, [axis]: lo + (hi - lo) * t };
            if (painted(actualNodes.get(n.id), sample)) {
              issue("edge-behind-unrelated-node", `${edge.id}/${n.id}`);
              break;
            }
          }
        }
        for (const other of layout.edges) {
          if (!other.labelBox || edge === other) continue;
          const box = other.labelBox;
          const csize = horizontal ? box.height : box.width,
            size = horizontal ? box.width : box.height;
          if (
            a[cross] > box[cross] + 0.05 &&
            a[cross] < box[cross] + csize - 0.05 &&
            Math.min(max, box[axis] + size) - Math.max(min, box[axis]) > 0.05
          )
            issue("edge-behind-other-caption", `${edge.id}/${other.id}`);
        }
      }
      for (const start of [true, false]) {
        if ((start ? edge.arrowStart : edge.arrowEnd) === "none") continue;
        checkedTerminals++;
        let tip = start ? p[0] : p.at(-1);
        const inner = start ? p[1] : p.at(-2);
        const length = distance(tip, inner);
        const dx = (inner.x - tip.x) / length,
          dy = (inner.y - tip.y) / length;
        const node = start ? edge.start : edge.end,
          shape = actualNodes.get(node);
        if (node in spec.heavy) {
          thickTerminals++;
          const sample = (v) => ({ x: tip.x + dx * v, y: tip.y + dy * v });
          if (painted(shape, sample(0.25)))
            issue(
              "marker-inside-local-outline",
              edge.id + (start ? ":start" : ":end"),
            );
          if (!painted(shape, sample(-0.8)))
            issue("detached-marker", edge.id + (start ? ":start" : ":end"));
        }
        const path = svg.querySelector(
          `[data-edge="${edge.id}"] [data-zg-rule="edge"]`,
        );
        const markerID = path
          .getAttribute(start ? "marker-start" : "marker-end")
          ?.match(/#([^)]*)/)[1];
        const mark = svg.querySelector(`[id="${markerID}"]`);
        const inset =
          ((Number(mark.getAttribute("refX")) - 8) *
            Number(mark.getAttribute("markerWidth"))) /
          8;
        shortestApproach = Math.min(shortestApproach, length - inset);
        if (length - inset + 0.002 < layout.markerSize)
          issue("short-marker-approach", edge.id);
        tip = { x: tip.x + dx * inset, y: tip.y + dy * inset };
        const half = layout.markerSize / 2,
          end = { x: tip.x + dx * 2 * half, y: tip.y + dy * 2 * half };
        const bounds = {
          x: Math.min(tip.x, end.x) - Math.abs(dy) * half,
          y: Math.min(tip.y, end.y) - Math.abs(dx) * half,
          width: Math.abs(end.x - tip.x) + 2 * Math.abs(dy) * half,
          height: Math.abs(end.y - tip.y) + 2 * Math.abs(dx) * half,
        };
        if (!boxInset(bounds, page)) issue("clipped-marker", edge.id);
        for (const other of layout.nodes) {
          if (!intersects(bounds, inkBoxes.get(other.id))) continue;
          const otherShape = actualNodes.get(other.id),
            type = start ? edge.arrowStart : edge.arrowEnd;
          for (const t of [0.5, 0.65, 0.8, 0.95]) {
            const distance = t * layout.markerSize;
            const offset =
              type === "arrow_cross"
                ? (0.5 - t) * layout.markerSize
                : type === "arrow_circle"
                  ? Math.sqrt(Math.max(0, 1 - (2 * t - 1) ** 2)) * 0.85 * half
                  : t * half * 0.85;
            const offsets =
              type === "arrow_point" ? [0, -offset, offset] : [-offset, offset];
            if (
              offsets.some((k) =>
                painted(otherShape, {
                  x: tip.x + dx * distance - dy * k,
                  y: tip.y + dy * distance + dx * k,
                }),
              )
            ) {
              issue(
                other.id === node
                  ? "marker-body-behind-own-node"
                  : "marker-on-other-node",
                `${edge.id}/${other.id}`,
              );
              break;
            }
          }
        }
      }
    }
    return {
      ok: true,
      sourcePreserved: result.source === spec.source,
      fits: result.fits,
      ...(spec.paperFold && { fold: layout.fold ?? null }),
      ...(spec.inspectLayout && { layout, placement: result.placement }),
      ...(spec.inspectOutput && {
        svg: result.svg,
        fontRoles: result.fonts,
        totalScale: result.placement.totalScale,
      }),
      issues,
      diagnostics,
      elapsedMs,
      bends,
      crossings,
      ...(spec.paperFold && {
        actualFold: layout.fold ?? null,
        frameArrangement: layout.frameArrangement ?? null,
      }),
      checkedTerminals,
      thickTerminals,
      shortestApproach: Number.isFinite(shortestApproach)
        ? shortestApproach
        : null,
      widthPx: layout.width,
      heightPx: layout.height,
    };
  } finally {
    svg.remove();
  }
};
