/** Independent painted-ink observation, without production layout helpers. */
async (drawing) => {
  document.body.innerHTML = drawing;
  await document.fonts.ready;
  const svg = document.querySelector("svg");
  const inverse = svg.getScreenCTM().inverse();
  const relative = (el) => inverse.multiply(el.getScreenCTM());
  const alpha = (value) =>
    value === "none" || value === "transparent"
      ? 0
      : value.startsWith("rgba(")
        ? Number(value.match(/,\s*([.\d]+)\)$/)?.[1] ?? 1)
        : 1;
  const opacity = (el) => {
    let result = 1;
    for (let node = el; node instanceof SVGElement; node = node.parentElement) {
      const style = getComputedStyle(node);
      result *= Number(style.opacity);
      if (style.display === "none" || style.visibility === "hidden") return 0;
    }
    return result;
  };
  const bounds = (b, m, pad = 0) => {
    const ps = [
      [b.x - pad, b.y - pad],
      [b.x + b.width + pad, b.y - pad],
      [b.x - pad, b.y + b.height + pad],
      [b.x + b.width + pad, b.y + b.height + pad],
    ].map(([x, y]) => new DOMPoint(x, y).matrixTransform(m));
    return {
      left: Math.min(...ps.map((p) => p.x)),
      right: Math.max(...ps.map((p) => p.x)),
      top: Math.min(...ps.map((p) => p.y)),
      bottom: Math.max(...ps.map((p) => p.y)),
    };
  };
  const contains = (box, p) =>
    p.x >= box.left && p.x <= box.right && p.y >= box.top && p.y <= box.bottom;
  const shapes = [
    ...svg.querySelectorAll("path,rect,polygon,polyline,circle,ellipse"),
  ]
    .filter(
      (el) => !el.closest("defs") && typeof el.isPointInFill === "function",
    )
    .map((el) => {
      const style = getComputedStyle(el),
        m = relative(el);
      return {
        el,
        node:
          el.closest("g.node")?.querySelector("g.label.name")?.textContent ??
          null,
        box: bounds(el.getBBox(), m),
        inverse: m.inverse(),
        opaque:
          alpha(style.fill) * Number(style.fillOpacity) * opacity(el) >= 0.999,
      };
    })
    .filter((s) => s.opaque);
  const opaqueTables = [...svg.querySelectorAll('g.node')].map(node => {
    const outer = node.querySelector('g.outer-path > path');
    const style = getComputedStyle(outer);
    if (alpha(style.fill) * Number(style.fillOpacity) * opacity(outer) < .999)
      throw Error('The owned table mask is not opaque');
    return { name: node.querySelector('g.label.name').textContent, box: bounds(outer.getBBox(), relative(outer)) };
  });
  const texts = [...svg.querySelectorAll("text")]
    .filter((el) => !el.closest("defs") && opacity(el) > 0)
    .map((el) => {
      const m = relative(el),
        chars = [];
      for (let i = 0; i < el.getNumberOfChars(); i++) {
        const b = el.getExtentOfChar(i);
        if (b.width && b.height) chars.push(bounds(b, m));
      }
      return {
        el,
        text: el.textContent,
        node:
          el.closest("g.node")?.querySelector("g.label.name")?.textContent ??
          null,
        chars,
      };
    });
  const edges = [...svg.querySelectorAll("path.relationshipLine")].map(
    (el) => ({
      el,
      id: el.getAttribute("data-id"),
      m: relative(el),
      inverse: relative(el).inverse(),
    }),
  );
  const parts = [];
  for (const edge of edges)
    for (const side of ["start", "end"]) {
      const id = edge.el
        .getAttribute(`marker-${side}`)
        ?.match(/#([^"')]+)["']?\)/)?.[1];
      const marker = id && document.getElementById(id);
      if (!marker) throw Error("Unmeasured marker");
      const length = edge.el.getTotalLength(),
        at = side === "start" ? 0 : length;
      const endpoint = edge.el.getPointAtLength(at),
        a = edge.el.getPointAtLength(Math.max(0, at - 0.001)),
        b = edge.el.getPointAtLength(Math.min(length, at + 0.001));
      const angle = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI;
      const units = marker.getAttribute("markerUnits") || "strokeWidth",
        scale =
          units === "strokeWidth"
            ? parseFloat(getComputedStyle(edge.el).strokeWidth)
            : 1;
      if (!["strokeWidth", "userSpaceOnUse"].includes(units))
        throw Error("Unmeasured marker units");
      const m = edge.m
        .translate(endpoint.x, endpoint.y)
        .rotate(angle)
        .scale(scale)
        .translate(
          -Number(marker.getAttribute("refX") || 0),
          -Number(marker.getAttribute("refY") || 0),
        );
      for (const [index, el] of [...marker.children].entries()) {
        const style = getComputedStyle(el),
          stroke =
            alpha(style.stroke) * Number(style.strokeOpacity) * opacity(el) > 0
              ? parseFloat(style.strokeWidth)
              : 0;
        const pad =
          (stroke / 2) *
          (style.strokeLinejoin === "miter" && el.localName !== "circle"
            ? parseFloat(style.strokeMiterlimit)
            : 1);
        parts.push({
          edge,
          side,
          index,
          el,
          m,
          inverse: m.inverse(),
          box: bounds(el.getBBox(), m, pad),
          local: el.getBBox(),
          pad,
          fill: alpha(style.fill) * Number(style.fillOpacity) * opacity(el) > 0,
          stroke: stroke > 0,
        });
      }
    }
  const ink = (part, p) =>
    (part.fill && part.el.isPointInFill(p)) ||
    (part.stroke && part.el.isPointInStroke(p));
  const records = [];
  const view = svg.viewBox.baseVal;
  for (const part of parts) {
    const row = {
      edge: part.edge.id,
      side: part.side,
      part: part.index,
      samples: 0,
      visible: 0,
      occludedByNode: {},
      occludedByOtherShape: 0,
      visibleTextContacts: {},
      visibleOtherRouteContacts: {},
      visibleOtherMarkerContacts: {},
      outsideViewBox: 0,
    };
    const sourceNames = /^id_entity-(.*)-[0-9]+_entity-(.*)-[0-9]+_[0-9]+$/u.exec(part.edge.id);
    if (!sourceNames) throw Error('No source-owned endpoint identity');
    const owner = opaqueTables.find(table => table.name === sourceNames[part.side === 'start' ? 1 : 2]);
    if (!owner) throw Error('No source-owned opaque table');
    const localMask = bounds({x:owner.box.left,y:owner.box.top,width:owner.box.right-owner.box.left,height:owner.box.bottom-owner.box.top}, part.inverse);
    const { local: b, pad } = part;
    const localInk = {left:b.x-pad,top:b.y-pad,right:b.x+b.width+pad,bottom:b.y+b.height+pad};
    const clip = {left:Math.max(localMask.left,localInk.left),top:Math.max(localMask.top,localInk.top),right:Math.min(localMask.right,localInk.right),bottom:Math.min(localMask.bottom,localInk.bottom)};
    row.ownedMaskClip = clip.left < clip.right && clip.top < clip.bottom ? clip : null;
    row.sourceOwner = owner.name;
    row.boundaryEpsilonRootUnits = .0001;
    row.boundarySamples = [];
    row.stableVisible = 0;
    row.stableOwnOccluded = 0;
    row.stableVisibleSamples = [];
    row.stableOwnOccludedSamples = [];
    row.visibleSamples = [];
    row.ownOccludedSamples = [];
    row.rootUnitsPerMarkerUnit = Math.hypot(part.m.a, part.m.b);
    row.physicalPtPerRootUnit = parseFloat(svg.getAttribute('width')) / svg.viewBox.baseVal.width;
    row.boundaryEpsilonPt = row.boundaryEpsilonRootUnits * row.physicalPtPerRootUnit;
    for (let y = b.y - pad + 0.25; y <= b.y + b.height + pad; y += 0.5)
      for (let x = b.x - pad + 0.25; x <= b.x + b.width + pad; x += 0.5) {
        const point = new DOMPoint(x, y);
        if (!ink(part, point)) continue;
        row.samples++;
        const p = point.matrixTransform(part.m);
        const epsilon = row.boundaryEpsilonRootUnits, mask = owner.box;
        const boundary = ((Math.abs(p.x-mask.left)<=epsilon || Math.abs(p.x-mask.right)<=epsilon) && p.y>=mask.top-epsilon && p.y<=mask.bottom+epsilon) ||
          ((Math.abs(p.y-mask.top)<=epsilon || Math.abs(p.y-mask.bottom)<=epsilon) && p.x>=mask.left-epsilon && p.x<=mask.right+epsilon);
        if (boundary) row.boundarySamples.push({x,y});
        const occluding = shapes.filter(
          (shape) =>
            contains(shape.box, p) &&
            part.edge.el.compareDocumentPosition(shape.el) &
              Node.DOCUMENT_POSITION_FOLLOWING &&
            shape.el.isPointInFill(p.matrixTransform(shape.inverse)),
        );
        if (occluding.length) {
          if (occluding.some(shape=>shape.node===owner.name)) {
            row.ownOccludedSamples.push(`${x},${y}`);
            if (!boundary) {row.stableOwnOccluded++;row.stableOwnOccludedSamples.push(`${x},${y}`);}
          }
          for (const name of new Set(
            occluding.map((s) => s.node).filter(Boolean),
          ))
            row.occludedByNode[name] = (row.occludedByNode[name] || 0) + 1;
          if (occluding.some((s) => !s.node)) row.occludedByOtherShape++;
          continue;
        }
        row.visible++;
        row.visibleSamples.push(`${x},${y}`);
        if (!boundary) {row.stableVisible++;row.stableVisibleSamples.push(`${x},${y}`);}
        if (
          p.x < view.x ||
          p.x > view.x + view.width ||
          p.y < view.y ||
          p.y > view.y + view.height
        )
          row.outsideViewBox++;
        for (const t of texts)
          if (t.chars.some((c) => contains(c, p)))
            row.visibleTextContacts[t.text] =
              (row.visibleTextContacts[t.text] || 0) + 1;
        for (const e of edges)
          if (
            e !== part.edge &&
            e.el.isPointInStroke(p.matrixTransform(e.inverse))
          )
            row.visibleOtherRouteContacts[e.id] =
              (row.visibleOtherRouteContacts[e.id] || 0) + 1;
        for (const p2 of parts)
          if (
            p2.edge !== part.edge &&
            contains(p2.box, p) &&
            ink(p2, p.matrixTransform(p2.inverse))
          ) {
            const key = `${p2.edge.id}/${p2.side}/${p2.index}`;
            row.visibleOtherMarkerContacts[key] =
              (row.visibleOtherMarkerContacts[key] || 0) + 1;
          }
      }
    records.push(row);
  }
  return {
    samplingStep: 0.5,
    scope:
      "Actual marker fill/stroke samples, later opaque table paint and glyph extents; digital geometry only",
    parts: records,
    visibleTextContacts: records.reduce(
      (n, r) =>
        n + Object.values(r.visibleTextContacts).reduce((a, b) => a + b, 0),
      0,
    ),
    visibleOtherRouteContacts: records.reduce(
      (n, r) =>
        n +
        Object.values(r.visibleOtherRouteContacts).reduce((a, b) => a + b, 0),
      0,
    ),
    visibleOtherMarkerContacts: records.reduce(
      (n, r) =>
        n +
        Object.values(r.visibleOtherMarkerContacts).reduce((a, b) => a + b, 0),
      0,
    ),
    outsideViewBox: records.reduce((n, r) => n + r.outsideViewBox, 0),
  };
};
