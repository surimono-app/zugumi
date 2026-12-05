/** Independent browser observation: no Zugumi layout or marker helper is imported. */
async (source) => {
  const parsed = new DOMParser().parseFromString(source, "image/svg+xml");
  document.body.replaceChildren(
    document.importNode(parsed.documentElement, true),
  );
  await document.fonts.ready;
  const svg = document.querySelector("svg"),
    original = svg.outerHTML;
  const inverse = svg.getScreenCTM().inverse();
  const rootMatrix = (el) => inverse.multiply(el.getScreenCTM());
  const xy = (p) => ({ x: p.x, y: p.y });
  const matrix = (m) => [m.a, m.b, m.c, m.d, m.e, m.f];
  const box = (b, m, pad = 0) => {
    const ps = [
      [b.x - pad, b.y - pad],
      [b.x + b.width + pad, b.y - pad],
      [b.x - pad, b.y + b.height + pad],
      [b.x + b.width + pad, b.y + b.height + pad],
    ].map(([x, y]) => new DOMPoint(x, y).matrixTransform(m));
    const x = Math.min(...ps.map((p) => p.x)),
      y = Math.min(...ps.map((p) => p.y));
    return {
      x,
      y,
      width: Math.max(...ps.map((p) => p.x)) - x,
      height: Math.max(...ps.map((p) => p.y)) - y,
    };
  };
  const overlap = (a, b, pad = 0) =>
    Math.min(a.x + a.width + pad, b.x + b.width) - Math.max(a.x - pad, b.x) >
      0.001 &&
    Math.min(a.y + a.height + pad, b.y + b.height) - Math.max(a.y - pad, b.y) >
      0.001;
  const inside = (p, b, pad = 0) =>
    p.x >= b.x - pad &&
    p.x <= b.x + b.width + pad &&
    p.y >= b.y - pad &&
    p.y <= b.y + b.height + pad;
  const united = (boxes) =>
    boxes.length
      ? {
          x: Math.min(...boxes.map((b) => b.x)),
          y: Math.min(...boxes.map((b) => b.y)),
          width:
            Math.max(...boxes.map((b) => b.x + b.width)) -
            Math.min(...boxes.map((b) => b.x)),
          height:
            Math.max(...boxes.map((b) => b.y + b.height)) -
            Math.min(...boxes.map((b) => b.y)),
        }
      : null;
  const alpha = (paint) =>
    paint === "none" || paint === "transparent"
      ? 0
      : paint.startsWith("rgba(")
        ? Number(paint.match(/,\s*([.\d]+)\)$/)?.[1] ?? 1)
        : 1;
  const opacity = (el) => {
    let value = 1;
    for (let n = el; n instanceof SVGElement; n = n.parentElement) {
      const s = getComputedStyle(n);
      value *= Number(s.opacity);
      if (s.display === "none" || s.visibility === "hidden") return 0;
    }
    return value;
  };
  const paint = (el) => {
    const s = getComputedStyle(el);
    return {
      fill: s.fill,
      stroke: s.stroke,
      strokeWidth: Number.parseFloat(s.strokeWidth),
      fillOpacity: Number(s.fillOpacity),
      strokeOpacity: Number(s.strokeOpacity),
      opacity: opacity(el),
      linecap: s.strokeLinecap,
      linejoin: s.strokeLinejoin,
      miterlimit: Number(s.strokeMiterlimit),
    };
  };
  const elements = [...svg.querySelectorAll("path.relationshipLine")],
    ids = elements.map((p) => p.getAttribute("data-id"));
  const labels = [...svg.querySelectorAll("g.edgeLabel g.label[data-id]")].map(
    (g, index) => {
      const edgeId = g.getAttribute("data-id"),
        texts = [...g.querySelectorAll("text")],
        chars = [];
      for (const t of texts) {
        const m = rootMatrix(t);
        for (let i = 0; i < t.getNumberOfChars(); i++) {
          const b = t.getExtentOfChar(i);
          if (b.width && b.height) chars.push(box(b, m));
        }
      }
      const backgrounds = [...g.querySelectorAll("rect.background")].map(
        (b) => ({
          element: b,
          edgeId,
          box: box(b.getBBox(), rootMatrix(b)),
          localBox: {
            x: b.x.baseVal.value,
            y: b.y.baseVal.value,
            width: b.width.baseVal.value,
            height: b.height.baseVal.value,
          },
          matrix: matrix(rootMatrix(b)),
          paint: paint(b),
          inverse: rootMatrix(b).inverse(),
        }),
      );
      return {
        element: g,
        index,
        edgeId,
        text: g.textContent,
        textSVG: texts.map((t) => t.outerHTML),
        rows: texts.flatMap((t) =>
          [...t.querySelectorAll(":scope > tspan.row")].map(
            (r) => r.textContent,
          ),
        ),
        paints: texts.flatMap((t) =>
          [...t.querySelectorAll("tspan")]
            .filter((e) => !e.children.length && e.textContent)
            .map((e) => {
              const s = getComputedStyle(e);
              return {
                text: e.textContent,
                fill: s.fill,
                stroke: s.stroke,
                fontFamily: s.fontFamily,
                fontWeight: s.fontWeight,
                fontStyle: s.fontStyle,
                opacity: opacity(e),
              };
            }),
        ),
        chars,
        box: united([...chars, ...backgrounds.map((b) => b.box)]),
        backgrounds,
        fonts: texts.map((t) => {
          const m = t.getScreenCTM();
          return (
            Number.parseFloat(getComputedStyle(t).fontSize) *
            Math.hypot(m.a, m.b) *
            0.75
          );
        }),
        clearance: g
          .closest("g.edgeLabel")
          .getAttribute("data-zg-er-label-clearance"),
        transform: g.closest("g.edgeLabel").getAttribute("transform"),
      };
    },
  );
  const backgrounds = labels.flatMap((l) => l.backgrounds);
  const markers = [],
    unknown = [],
    routes = [];
  for (const [edgeIndex, edge] of elements.entries()) {
    const edgeId = edge.getAttribute("data-id"),
      em = rootMatrix(edge),
      length = edge.getTotalLength(),
      points = [];
    const count = Math.max(1, Math.ceil(length / 0.75));
    for (let i = 0; i <= count; i++)
      points.push(
        xy(edge.getPointAtLength((length * i) / count).matrixTransform(em)),
      );
    routes.push({
      edgeId,
      d: edge.getAttribute("d"),
      matrix: matrix(em),
      paint: paint(edge),
      points,
    });
    for (const side of ["start", "end"]) {
      const reference = edge.getAttribute(`marker-${side}`),
        id = reference?.match(/#([^"')]+)["']?\)/)?.[1],
        marker = id && document.getElementById(id);
      if (!marker) {
        unknown.push({ edgeId, side, reason: "missing-marker" });
        continue;
      }
      if (
        marker.hasAttribute("viewBox") ||
        marker.hasAttribute("transform") ||
        marker.getAttribute("orient") !== "auto" ||
        [...marker.children].some(
          (c) =>
            !["path", "circle", "line", "polyline"].includes(c.localName) ||
            c.hasAttribute("transform"),
        )
      ) {
        unknown.push({ edgeId, side, reason: "unsupported-marker-shape" });
        continue;
      }
      const at = side === "start" ? 0 : length,
        p = edge.getPointAtLength(at),
        a = edge.getPointAtLength(Math.max(0, at - 0.001)),
        b = edge.getPointAtLength(Math.min(length, at + 0.001));
      const angle = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI,
        units = marker.getAttribute("markerUnits") || "strokeWidth",
        edgePaint = paint(edge);
      if (!["strokeWidth", "userSpaceOnUse"].includes(units)) {
        unknown.push({ edgeId, side, reason: "marker-units" });
        continue;
      }
      const scale = units === "strokeWidth" ? edgePaint.strokeWidth : 1;
      const m = em
        .translate(p.x, p.y)
        .rotate(angle)
        .scale(scale)
        .translate(
          Number(marker.getAttribute("refX") || 0) * -1,
          Number(marker.getAttribute("refY") || 0) * -1,
        );
      const parts = [];
      for (const [partIndex, child] of [...marker.children].entries()) {
        const style = paint(child),
          b = child.getBBox(),
          stroke =
            alpha(style.stroke) * style.strokeOpacity * style.opacity > 0
              ? style.strokeWidth
              : 0;
        const pad =
          (stroke / 2) *
          (child.localName !== "circle" && style.linejoin === "miter"
            ? Math.max(1, style.miterlimit)
            : 1);
        const localBox = { x: b.x, y: b.y, width: b.width, height: b.height },
          bounds = box(b, m, pad),
          occlusions = {},
          strokeOcclusions = {},
          textContacts = {},
          firstOccluded = [];
        const ink = [];
        let fillSamples = 0,
          strokeSamples = 0;
        for (let y = b.y - pad + 0.25; y <= b.y + b.height + pad; y += 0.5)
          for (let x = b.x - pad + 0.25; x <= b.x + b.width + pad; x += 0.5) {
            const q = new DOMPoint(x, y),
              inFill =
                alpha(style.fill) * style.fillOpacity * style.opacity > 0 &&
                child.isPointInFill(q),
              inStroke = stroke > 0 && child.isPointInStroke(q);
            if (!inFill && !inStroke) continue;
            fillSamples += Number(inFill);
            strokeSamples += Number(inStroke);
            const point = q.matrixTransform(m);
            ink.push(point);
            for (const bg of backgrounds) {
              const opaque =
                bg.paint.opacity *
                  bg.paint.fillOpacity *
                  alpha(bg.paint.fill) >=
                0.999;
              const later = !!(
                edge.compareDocumentPosition(bg.element) &
                Node.DOCUMENT_POSITION_FOLLOWING
              );
              if (
                opaque &&
                later &&
                inside(point, bg.box) &&
                bg.element.isPointInFill(point.matrixTransform(bg.inverse))
              ) {
                occlusions[bg.edgeId] = (occlusions[bg.edgeId] || 0) + 1;
                if (inStroke)
                  strokeOcclusions[bg.edgeId] =
                    (strokeOcclusions[bg.edgeId] || 0) + 1;
                if (firstOccluded.length < 8) firstOccluded.push(xy(point));
              }
            }
            for (const label of labels)
              if (label.chars.some((c) => inside(point, c)))
                textContacts[label.edgeId] =
                  (textContacts[label.edgeId] || 0) + 1;
          }
        const attributes = Object.fromEntries(
          [...child.attributes].map((a) => [a.name, a.value]),
        );
        parts.push({
          index: partIndex,
          kind: child.localName,
          attributes,
          paint: style,
          localBox,
          box: bounds,
          inkSamples: ink.length,
          fillSamples,
          strokeSamples,
          occlusions,
          strokeOcclusions,
          textContacts,
          firstOccluded,
        });
      }
      markers.push({
        edgeId,
        edgeIndex,
        side,
        markerClass: marker.getAttribute("class"),
        definition: marker.innerHTML,
        units,
        refX: Number(marker.getAttribute("refX") || 0),
        refY: Number(marker.getAttribute("refY") || 0),
        angle,
        matrix: matrix(m),
        endpoint: xy(p.matrixTransform(em)),
        parts,
      });
    }
  }
  const nodes = [...svg.querySelectorAll("g.node")]
    .map((n) => {
      const shapes = [...n.querySelectorAll(":scope > g.outer-path > path")];
      return {
        nodeId: n.id,
        text: n.textContent,
        box: united(
          shapes.map((s) =>
            box(s.getBBox(), rootMatrix(s), paint(s).strokeWidth / 2),
          ),
        ),
      };
    })
    .filter((n) => n.box);
  const captionConflicts = [];
  for (const label of labels) {
    if (!label.box) continue;
    for (const node of nodes)
      if (overlap(label.box, node.box))
        captionConflicts.push({
          label: label.edgeId,
          kind: "node",
          other: node.text,
        });
    for (const other of labels)
      if (
        other.index > label.index &&
        other.box &&
        overlap(label.box, other.box)
      )
        captionConflicts.push({
          label: label.edgeId,
          kind: "caption",
          other: other.edgeId,
        });
    for (const route of routes) {
      const scale = Math.hypot(route.matrix[0], route.matrix[1]),
        stroke = (route.paint.strokeWidth * scale) / 2;
      const contacts = route.points.filter((p) => inside(p, label.box, stroke));
      if (contacts.length) {
        const edge = elements.find(
          (e) => e.getAttribute("data-id") === route.edgeId,
        );
        const maskedOwnRoute =
          route.edgeId === label.edgeId &&
          !label.clearance &&
          contacts.every((p) =>
            label.backgrounds.some(
              (bg) =>
                bg.paint.opacity *
                  bg.paint.fillOpacity *
                  alpha(bg.paint.fill) >=
                  0.999 &&
                edge.compareDocumentPosition(bg.element) &
                  Node.DOCUMENT_POSITION_FOLLOWING &&
                inside(p, bg.box) &&
                bg.element.isPointInFill(
                  new DOMPoint(p.x, p.y).matrixTransform(bg.inverse),
                ),
            ),
          );
        captionConflicts.push({
          label: label.edgeId,
          kind: "route",
          other: route.edgeId,
          maskedOwnRoute,
        });
      }
    }
  }
  const opaqueBackgroundBoxContacts = [];
  for (const [markerIndex, marker] of markers.entries())
    for (const [partIndex, part] of marker.parts.entries())
      for (const bg of backgrounds) {
        const opaque =
            bg.paint.opacity * bg.paint.fillOpacity * alpha(bg.paint.fill) >=
            0.999,
          later = !!(
            elements[marker.edgeIndex].compareDocumentPosition(bg.element) &
            Node.DOCUMENT_POSITION_FOLLOWING
          );
        if (opaque && later && overlap(part.box, bg.box))
          opaqueBackgroundBoxContacts.push({
            markerIndex,
            partIndex,
            label: bg.edgeId,
          });
      }
  const outputLabels = labels.map((l) => ({
    index: l.index,
    edgeId: l.edgeId,
    text: l.text,
    textSVG: l.textSVG,
    rows: l.rows,
    paints: l.paints,
    chars: l.chars,
    box: l.box,
    fonts: l.fonts,
    clearance: l.clearance,
    transform: l.transform,
    backgrounds: l.backgrounds.map((bg) => ({
      edgeId: bg.edgeId,
      box: bg.box,
      localBox: bg.localBox,
      matrix: bg.matrix,
      paint: bg.paint,
      paintedAfterEdges: elements.map((e) => ({
        edgeId: e.getAttribute("data-id"),
        after: !!(
          e.compareDocumentPosition(bg.element) &
          Node.DOCUMENT_POSITION_FOLLOWING
        ),
      })),
    })),
  }));
  if (original !== svg.outerHTML)
    throw Error("Independent observation mutated SVG");
  return {
    coordinateSpace: "svg-root",
    sampleStep: 0.5,
    idsUnique:
      ids.every(Boolean) &&
      new Set(ids).size === ids.length &&
      new Set(labels.map((l) => l.edgeId)).size === labels.length,
    labelsMapped: labels.every(
      (l) => ids.filter((id) => id === l.edgeId).length === 1,
    ),
    viewBox: {
      x: svg.viewBox.baseVal.x,
      y: svg.viewBox.baseVal.y,
      width: svg.viewBox.baseVal.width,
      height: svg.viewBox.baseVal.height,
    },
    labels: outputLabels,
    markers,
    unknown,
    nodes,
    routes: routes.map(({ points, ...rest }) => rest),
    captionConflicts,
    opaqueBackgroundBoxContacts,
    opaqueOccludedInkSamples: markers.reduce(
      (n, m) =>
        n +
        m.parts.reduce(
          (s, p) => s + Object.values(p.occlusions).reduce((a, b) => a + b, 0),
          0,
        ),
      0,
    ),
    markerInkTextContacts: markers.reduce(
      (n, m) =>
        n +
        m.parts.reduce(
          (s, p) =>
            s + Object.values(p.textContacts).reduce((a, b) => a + b, 0),
          0,
        ),
      0,
    ),
    svgUnchanged: true,
  };
};
