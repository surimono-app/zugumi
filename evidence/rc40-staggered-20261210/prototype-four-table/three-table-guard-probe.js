// src/native-er-branch.ts
function erBranchHub(boxes, ends, leafCount = 2) {
  if (leafCount !== 2 && leafCount !== 3 || boxes.length !== leafCount + 1 || ends.length !== leafCount || boxes.some((box) => Object.values(box).some((value) => !Number.isFinite(value))) || boxes.some((box) => box.width <= 0 || box.height <= 0))
    return;
  const degrees = boxes.map(() => 0);
  const pairs = new Set;
  for (const [a, b] of ends) {
    if (!Number.isInteger(a) || !Number.isInteger(b) || a < 0 || b < 0 || a >= boxes.length || b >= boxes.length || a === b)
      return;
    const key = [a, b].sort().join(":");
    if (pairs.has(key))
      return;
    pairs.add(key);
    degrees[a]++;
    degrees[b]++;
  }
  const hub = degrees.indexOf(leafCount);
  if (hub < 0 || degrees.some((degree, i) => i !== hub && degree !== 1))
    return;
  const leaves = boxes.map((_, i) => i).filter((i) => i !== hub);
  const root = boxes[hub];
  const side = leaves.every((i) => boxes[i].x >= root.x + root.width + 1) ? 1 : leaves.every((i) => boxes[i].x + boxes[i].width <= root.x - 1) ? -1 : 0;
  if (!side)
    return;
  leaves.sort((a, b) => boxes[a].y - boxes[b].y);
  if (leaves.slice(1).some((id, index) => boxes[leaves[index]].y + boxes[leaves[index]].height + 1 > boxes[id].y))
    return;
  return { hub, leaves, side };
}

// src/native-er-clearance.ts
var erFiniteBox = (box) => [box.left, box.top, box.right, box.bottom].every(Number.isFinite) && box.left <= box.right && box.top <= box.bottom;
var erBoxesTouch = (a, b, padding = 0) => a.left < b.right + padding && a.right > b.left - padding && a.top < b.bottom + padding && a.bottom > b.top - padding;
function erExpanded(box, padding) {
  return {
    left: box.left - padding,
    top: box.top - padding,
    right: box.right + padding,
    bottom: box.bottom + padding
  };
}
var number = String.raw`[+-]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][+-]?\d+)?`;
var pathToken = new RegExp(`[A-Za-z]|${number}`, "gu");
function erPathTokens(path) {
  if (!path || path.length > 8192)
    return;
  const tokens = path.match(pathToken);
  if (!tokens || tokens.length > 512 || path.replace(pathToken, "").replace(/[\s,]/gu, "") !== "")
    return;
  return tokens;
}
function erAbsoluteControlPoints(path) {
  const tokens = erPathTokens(path);
  if (tokens?.[0] !== "M")
    return;
  const points = [];
  for (let at = 0;at < tokens.length; ) {
    const command = tokens[at++];
    const length = command === "M" && points.length === 0 ? 2 : command === "L" ? 2 : command === "Q" ? 4 : command === "C" ? 6 : 0;
    if (!length || at + length > tokens.length)
      return;
    for (let i = 0;i < length; i += 2) {
      const x = Number(tokens[at + i]), y = Number(tokens[at + i + 1]);
      if (!Number.isFinite(x) || !Number.isFinite(y))
        return;
      points.push({ x, y });
    }
    at += length;
  }
  if (points.length < 2)
    return;
  return points;
}
function erMonotoneHorizontalEnds(path) {
  const points = erAbsoluteControlPoints(path);
  if (!points)
    return;
  const start = points[0], end = points[points.length - 1], dx = end.x - start.x, dy = end.y - start.y;
  if (!Number.isFinite(dx) || !Number.isFinite(dy) || Math.abs(dx) < 0.000001)
    return;
  const xSign = Math.sign(dx), ySign = Math.sign(dy);
  const first = points.find((point) => Math.hypot(point.x - start.x, point.y - start.y) > 0.000001), last = [...points].reverse().find((point) => Math.hypot(point.x - end.x, point.y - end.y) > 0.000001);
  if (!first || !last || Math.abs(first.y - start.y) > 0.000001 || Math.abs(last.y - end.y) > 0.000001 || points.some((point, index) => index > 0 && (point.x - points[index - 1].x) * xSign < -0.000001 || (ySign === 0 ? Math.abs(point.y - start.y) > 0.000001 : index > 0 && (point.y - points[index - 1].y) * ySign < -0.000001)))
    return;
  return { start, end };
}

// src/engines/class-reflow.ts
var segmenter = new Intl.Segmenter("ja", { granularity: "grapheme" });
function classBreak(letters, at) {
  const before = letters[at - 1], after = letters[at], next = letters[at + 1];
  if (!before || !after)
    return 0;
  if (/[\s,(:_-]$/u.test(before))
    return 3;
  if (/[\p{Ll}\p{N}]$/u.test(before) && /^\p{Lu}/u.test(after) || /\p{Lu}$/u.test(before) && /^\p{Lu}/u.test(after) && /^\p{Ll}/u.test(next ?? ""))
    return 2;
  if (/[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u.test(before + after) && !/^[、。，．！？：；）］｝」』】〉》ぁぃぅぇぉっゃゅょァィゥェォッャュョー)\]}]/u.test(after) && !/[（［｛「『【〈《([{]$/u.test(before))
    return 1;
  return 0;
}
function classSoftLines(text, width, measure) {
  if (text.length > 512 || !(width > 0))
    return;
  const letters = [...segmenter.segment(text)].map((part) => part.segment);
  const lines = [];
  let offset = 0;
  while (offset < letters.length) {
    if (lines.length === 8)
      return;
    let low = offset, high = letters.length;
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if (measure(letters.slice(offset, middle).join(""), letters.slice(0, offset).join("").length) <= width)
        low = middle;
      else
        high = middle - 1;
    }
    if (low === offset)
      return;
    let end = low;
    if (low < letters.length) {
      let best = 0;
      for (let i = low;i > offset; i--) {
        const priority = classBreak(letters, i);
        if (priority > best) {
          end = i;
          best = priority;
        }
      }
    }
    lines.push(letters.slice(offset, end).join(""));
    offset = end;
  }
  return lines.length ? lines : [""];
}
function relativeMatrix(el, svg) {
  const root = svg.getScreenCTM(), own = el.getScreenCTM();
  if (!root || !own)
    return;
  const matrix = root.inverse().multiply(own);
  if (Math.abs(matrix.a - 1) > 0.001 || Math.abs(matrix.d - 1) > 0.001 || Math.abs(matrix.b) > 0.001 || Math.abs(matrix.c) > 0.001)
    return;
  return matrix;
}
function rootBox(el, svg) {
  const m = relativeMatrix(el, svg);
  if (!m)
    return;
  const b = el.getBBox();
  return { x: b.x + m.e, y: b.y + m.f, width: b.width, height: b.height };
}
function prepareText(text) {
  const original = text.textContent ?? "";
  const rows = [...text.children];
  if (rows.length !== 1 || rows[0].localName !== "tspan" || rows[0].children.length === 0)
    return;
  const leaves = [...rows[0].children];
  if (leaves.some((el) => el.localName !== "tspan" || el.children.length))
    return;
  let index = 0;
  const runs = leaves.map((el) => {
    const value = el.textContent ?? "", style = getComputedStyle(el), start = index;
    index += value.length;
    return {
      start,
      text: value,
      element: el,
      font: `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`
    };
  });
  if (runs.map((run) => run.text).join("") !== original)
    return;
  const canvas = text.ownerDocument.createElement("canvas"), context = canvas.getContext("2d");
  if (!context)
    return;
  const measure = (value, start) => {
    const end = start + value.length;
    let sum = 0;
    for (const run of runs) {
      const a = Math.max(start, run.start), b = Math.min(end, run.start + run.text.length);
      if (a >= b)
        continue;
      context.font = run.font;
      sum += context.measureText(run.text.slice(a - run.start, b - run.start)).width;
    }
    return sum;
  };
  const size = Number.parseFloat(getComputedStyle(text).fontSize);
  if (!(size > 0))
    return;
  return { original, row: rows[0], runs, size, measure };
}
function wordWidth(prepared) {
  const letters = [...segmenter.segment(prepared.original)].map((part) => part.segment);
  let start = 0, offset = 0, width = 0;
  for (let at = 1;at <= letters.length; at++)
    if (at === letters.length || classBreak(letters, at)) {
      const token = letters.slice(start, at).join("");
      width = Math.max(width, prepared.measure(token, offset));
      offset += token.length;
      start = at;
    }
  return width;
}
function wrapText(text, width, prepared) {
  const { original, row, runs, size, measure } = prepared;
  const measuredLines = classSoftLines(original, width - 1, measure);
  if (!measuredLines || measuredLines.join("") !== original)
    return false;
  let at = 0;
  const replacement = measuredLines.map((line, i) => {
    const outer = row.cloneNode(false);
    outer.setAttribute("x", "0");
    outer.setAttribute("y", String(i * size * 1.35));
    outer.removeAttribute("dy");
    for (const run of runs) {
      const a = Math.max(at, run.start), b = Math.min(at + line.length, run.start + run.text.length);
      if (a >= b)
        continue;
      const span = run.element.cloneNode(false);
      span.textContent = run.text.slice(a - run.start, b - run.start);
      outer.append(span);
    }
    at += line.length;
    return outer;
  });
  text.replaceChildren(...replacement);
  text.removeAttribute("y");
  text.style.setProperty("white-space", "pre", "important");
  if (text.getBBox().width > width + 1)
    throw new Error("Class reflow exceeded the measured line width");
  return true;
}

// src/native-er-comments.ts
function readPlainErCommentRecords(source, maximum) {
  if (source.length > 8192)
    return;
  const records = new Map;
  let current;
  for (const line of source.split(`
`)) {
    if (!line.trim() || /^\s*%%/u.test(line))
      continue;
    if (current) {
      if (/^\s*\}\s*$/u.test(line)) {
        if (!current.length)
          return;
        current = undefined;
        continue;
      }
      const field = /^\s*(\S+)\s+(\S+)(?:\s+((?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))*))?(?:\s+"([^"\r\n]*)")?\s*$/u.exec(line);
      if (!field || current.length >= 12 || /[<>&\\]/u.test(field[4] ?? ""))
        return;
      current.push({
        type: field[1],
        name: field[2],
        keys: (field[3] ?? "").replace(/\s+/gu, ""),
        comment: field[4] ?? ""
      });
      continue;
    }
    const opening = /^\s*([\p{L}_][\p{L}\p{N}_-]*)\s*\{\s*$/u.exec(line);
    if (opening) {
      if (records.has(opening[1]) || records.size >= maximum)
        return;
      current = [];
      records.set(opening[1], current);
    } else if (/\{\s*$|^\s*\}\s*$/u.test(line))
      return;
  }
  return !current && records.size ? records : undefined;
}
function plainErCellRecords(source) {
  return readPlainErCommentRecords(source, 12);
}
function preparePlainErComment(text, original) {
  if (!original || original.length > 512 || text.textContent !== original)
    return;
  const rows = [...text.children];
  if (rows.length < 2 || rows.length > 8 || rows.some((row) => row.localName !== "tspan" || !row.classList.contains("row") || !row.children.length || [...row.children].some((leaf) => leaf.localName !== "tspan" || leaf.children.length)))
    return;
  const attributes = (row) => JSON.stringify([...row.attributes].filter((attribute) => !["x", "y", "dy"].includes(attribute.name)).map((attribute) => [attribute.name, attribute.value]).sort((a, b) => a[0].localeCompare(b[0])));
  if (rows.some((row) => attributes(row) !== attributes(rows[0])))
    return;
  const merged = rows[0].cloneNode(false);
  for (const row of rows)
    for (const leaf of row.children)
      merged.append(leaf.cloneNode(true));
  try {
    text.replaceChildren(merged);
    return prepareText(text);
  } finally {
    text.replaceChildren(...rows);
  }
}

// src/native-er-staggered-branch.ts
function erSegmentHitsBox(a, b, box, padding = 0) {
  let first = 0;
  let last = 1;
  for (const [key, low, high] of [
    ["x", box.left - padding, box.right + padding],
    ["y", box.top - padding, box.bottom + padding]
  ]) {
    const delta = b[key] - a[key];
    if (Math.abs(delta) < 0.000000001) {
      if (a[key] < low || a[key] > high)
        return false;
      continue;
    }
    let entry = (low - a[key]) / delta;
    let exit = (high - a[key]) / delta;
    if (entry > exit)
      [entry, exit] = [exit, entry];
    first = Math.max(first, entry);
    last = Math.min(last, exit);
    if (first > last)
      return false;
  }
  return true;
}
function planErStaggeredBranch(input) {
  const {
    tables,
    hub,
    leaves,
    edges,
    availableWidth,
    availableHeight,
    outer,
    leg
  } = input;
  const positive = (values) => values.every((v) => Number.isFinite(v) && v > 0);
  if (tables.length !== 3 || leaves.length !== 2 || edges.length !== 2 || !Number.isInteger(hub) || hub < 0 || hub > 2 || new Set([hub, ...leaves]).size !== 3 || leaves.some((id) => !Number.isInteger(id) || id < 0 || id > 2) || !positive([availableWidth, availableHeight, outer, leg]) || tables.some((t) => !positive([t.width, t.height])) || new Set(edges.map((e) => e.leaf)).size !== 2 || edges.some((e) => !leaves.includes(e.leaf) || !positive([e.forward, e.backward, e.captionWidth, e.captionHeight]) || [e.startGap, e.endGap].some((g) => !Number.isFinite(g) || g < 0 || g > 24) || [e.startY, e.endY].some((y) => !Number.isFinite(y) || Math.abs(y) >= 0.48)))
    return;
  const parent = tables[hub];
  const gap = Math.max(48, ...edges.map((e) => e.captionHeight * 2 + 16));
  const right = outer + parent.width;
  const outside = right + Math.max(...edges.map((e) => e.startGap + e.forward)) + leg;
  const upperTop = outer;
  const hubTop = upperTop + tables[leaves[0]].height + gap;
  const lowerTop = hubTop + parent.height + gap;
  const positions = tables.map(() => ({ x: 0, y: 0 }));
  positions[hub] = {
    x: outer + parent.width / 2,
    y: hubTop + parent.height / 2
  };
  positions[leaves[0]] = {
    x: outside - tables[leaves[0]].width / 2,
    y: upperTop + tables[leaves[0]].height / 2
  };
  positions[leaves[1]] = {
    x: outside - tables[leaves[1]].width / 2,
    y: lowerTop + tables[leaves[1]].height / 2
  };
  if (leaves.some((id) => positions[id].x <= positions[hub].x + 1))
    return;
  const boxes = tables.map((table, id) => ({
    left: positions[id].x - table.width / 2,
    right: positions[id].x + table.width / 2,
    top: positions[id].y - table.height / 2,
    bottom: positions[id].y + table.height / 2
  }));
  const routes = edges.map((edge) => {
    const index = leaves.indexOf(edge.leaf);
    const start = {
      x: right + edge.startGap,
      y: positions[hub].y + edge.startY * parent.height
    };
    const end = {
      x: boxes[edge.leaf].left - edge.endGap,
      y: positions[edge.leaf].y + edge.endY * tables[edge.leaf].height
    };
    const inside = end.x - edge.backward - leg;
    const y = index === 0 ? hubTop - gap / 2 : hubTop + parent.height + gap / 2;
    const captionY = y + (index === 0 ? -1 : 1) * (edge.captionHeight / 2 + 4);
    return {
      leaf: edge.leaf,
      points: [
        start,
        { x: outside, y: start.y },
        { x: outside, y },
        { x: inside, y },
        { x: inside, y: end.y },
        end
      ],
      caption: { x: (outside + inside) / 2, y: captionY },
      captionBox: {
        left: (outside + inside - edge.captionWidth) / 2,
        right: (outside + inside + edge.captionWidth) / 2,
        top: captionY - edge.captionHeight / 2,
        bottom: captionY + edge.captionHeight / 2
      }
    };
  });
  const upper = routes.find((route) => route.leaf === leaves[0]);
  const lower = routes.find((route) => route.leaf === leaves[1]);
  if (!upper || !lower || upper.points[0].y >= lower.points[0].y)
    return;
  const xs = [
    ...boxes.flatMap((b) => [b.left, b.right]),
    ...routes.flatMap((r) => [
      r.captionBox.left,
      r.captionBox.right,
      ...r.points.map((p) => p.x)
    ])
  ];
  const ys = [
    ...boxes.flatMap((b) => [b.top, b.bottom]),
    ...routes.flatMap((r) => [
      r.captionBox.top,
      r.captionBox.bottom,
      ...r.points.map((p) => p.y)
    ])
  ];
  if (![...xs, ...ys].every(Number.isFinite))
    return;
  const left = Math.min(...xs) - outer, top = Math.min(...ys) - outer;
  const width = Math.max(...xs) + outer - left;
  const height = Math.max(...ys) + outer - top;
  if (!positive([width, height]) || width > availableWidth + 0.01 || height > availableHeight + 0.01)
    return;
  return { positions, boxes, routes, left, top, width, height, gap, outside };
}

// src/native-er-visibility.ts
var markerSpecs = {
  onlyOne: [
    { x: 0, y: 9, width: 18, height: 18, path: "M9,0 L9,18 M15,0 L15,18" },
    { x: 18, y: 9, width: 18, height: 18, path: "M3,0 L3,18 M9,0 L9,18" }
  ],
  zeroOrOne: [
    {
      x: 0,
      y: 9,
      width: 30,
      height: 18,
      path: "M9,0 L9,18",
      circle: [21, 9, 6]
    },
    {
      x: 30,
      y: 9,
      width: 30,
      height: 18,
      path: "M21,0 L21,18",
      circle: [9, 9, 6]
    }
  ],
  oneOrMore: [
    {
      x: 18,
      y: 18,
      width: 45,
      height: 36,
      path: "M0,18 Q18,0 36,18 Q18,36 0,18 M42,9 L42,27"
    },
    {
      x: 27,
      y: 18,
      width: 45,
      height: 36,
      path: "M3,9 L3,27 M9,18 Q27,0 45,18 Q27,36 9,18"
    }
  ],
  zeroOrMore: [
    {
      x: 18,
      y: 18,
      width: 57,
      height: 36,
      path: "M0,18 Q18,0 36,18 Q18,36 0,18",
      circle: [48, 18, 6]
    },
    {
      x: 39,
      y: 18,
      width: 57,
      height: 36,
      path: "M21,18 Q39,0 57,18 Q39,36 21,18",
      circle: [9, 18, 6]
    }
  ]
};
function plainPaint(element, svg) {
  let current = element;
  while (current && current !== svg.parentElement) {
    const style = getComputedStyle(current);
    if (style.filter !== "none" || style.clipPath !== "none" || style.mask && style.mask !== "none" || style.mixBlendMode !== "normal" || style.vectorEffect !== "none" || style.textShadow && style.textShadow !== "none" || current.style?.getPropertyValue("transform"))
      return false;
    if (current === svg)
      return true;
    current = current.parentElement;
  }
  return false;
}
function strokePad(element) {
  const style = getComputedStyle(element);
  if (style.stroke === "none")
    return 0;
  if (!["miter", "bevel", "round"].includes(style.strokeLinejoin) || !["butt", "round", "square"].includes(style.strokeLinecap))
    return;
  const width = Number.parseFloat(style.strokeWidth);
  const miter = style.strokeLinejoin === "miter" ? Number.parseFloat(style.strokeMiterlimit) : 1;
  if (!Number.isFinite(width) || width < 0 || width > 16 || !Number.isFinite(miter) || miter < 1 || miter > 16)
    return;
  return width / 2 * (element.localName === "circle" ? 1 : miter);
}
function transformed(box, matrix) {
  const points = [
    [box.left, box.top],
    [box.right, box.top],
    [box.left, box.bottom],
    [box.right, box.bottom]
  ].map(([x, y]) => new DOMPoint(x, y).matrixTransform(matrix));
  const result = {
    left: Math.min(...points.map((p) => p.x)),
    top: Math.min(...points.map((p) => p.y)),
    right: Math.max(...points.map((p) => p.x)),
    bottom: Math.max(...points.map((p) => p.y))
  };
  return erFiniteBox(result) ? result : undefined;
}
function markerBounds(svg, path, side, endpoint, sign) {
  const style = getComputedStyle(path), reference = side === "start" ? style.markerStart : style.markerEnd;
  const id = /^url\(["']?#([^"')]+)["']?\)$/u.exec(reference)?.[1];
  const matches = [...svg.querySelectorAll("marker")].filter((m) => m.id === id);
  if (matches.length !== 1)
    return;
  const marker = matches[0];
  const kind = Object.keys(markerSpecs).find((name) => marker.classList.contains(name));
  if (!kind || marker.classList.length !== 3 || !marker.classList.contains("marker") || !marker.classList.contains("er"))
    return;
  const spec = markerSpecs[kind][side === "start" ? 0 : 1];
  if (marker.getAttribute("orient") !== "auto" || marker.hasAttribute("viewBox") || marker.hasAttribute("transform") || getComputedStyle(marker).transform !== "none" || !plainPaint(marker, svg) || Number(marker.getAttribute("refX")) !== spec.x || Number(marker.getAttribute("refY")) !== spec.y || Number(marker.getAttribute("markerWidth")) !== spec.width || Number(marker.getAttribute("markerHeight")) !== spec.height)
    return;
  const units = marker.getAttribute("markerUnits") ?? "strokeWidth";
  if (!["strokeWidth", "userSpaceOnUse"].includes(units))
    return;
  const unit = units === "strokeWidth" ? Number.parseFloat(style.strokeWidth) : 1;
  if (!Number.isFinite(unit) || unit <= 0 || unit > 16)
    return;
  const paths = [...marker.querySelectorAll(":scope > path")], circles = [...marker.querySelectorAll(":scope > circle")];
  const circle = "circle" in spec ? spec.circle : undefined;
  if (paths.length !== 1 || circles.length !== Number(!!circle) || marker.children.length !== 1 + Number(!!circle) || erPathTokens(paths[0].getAttribute("d") ?? "")?.join(" ") !== erPathTokens(spec.path)?.join(" "))
    return;
  if (circle && ["cx", "cy", "r"].some((attribute, i) => Number(circles[0].getAttribute(attribute)) !== circle[i]))
    return;
  const matrix = new DOMMatrix().translate(endpoint.x, endpoint.y).rotate(sign > 0 ? 0 : 180).scale(unit).translate(-spec.x, -spec.y);
  const result = [];
  for (const shape of [...paths, ...circles]) {
    if (shape.hasAttribute("transform") || getComputedStyle(shape).transform !== "none" || !plainPaint(shape, svg))
      return;
    const b = shape.getBBox(), pad = strokePad(shape);
    if (pad === undefined)
      return;
    const box = transformed(erExpanded({ left: b.x, top: b.y, right: b.x + b.width, bottom: b.y + b.height }, pad), matrix);
    if (!box)
      return;
    result.push(box);
  }
  return result;
}
function knownErRelationshipPaint(svg, path) {
  const style = getComputedStyle(path);
  return plainPaint(path, svg) && (!style.markerMid || style.markerMid === "none") && !!markerBounds(svg, path, "start", { x: 0, y: 0 }, 1) && !!markerBounds(svg, path, "end", { x: 0, y: 0 }, 1);
}

// src/engines/er-comment-branch-identity.ts
function erCommentBranchIdentity(svg, mutable) {
  const elements = () => [svg, ...svg.querySelectorAll("*")].filter((element) => element.localName === "text" || !element.closest("text"));
  const originalElements = elements();
  const properties = [
    "fill",
    "stroke",
    "stroke-width",
    "stroke-dasharray",
    "stroke-linecap",
    "stroke-linejoin",
    "opacity",
    "fill-opacity",
    "stroke-opacity",
    "font-size",
    "font-family",
    "font-weight",
    "font-style",
    "text-decoration-line",
    "text-decoration-color",
    "text-decoration-style",
    "text-decoration-thickness",
    "letter-spacing",
    "word-spacing",
    "display",
    "visibility",
    "filter",
    "clip-path",
    "mask",
    "mix-blend-mode",
    "vector-effect",
    "text-shadow"
  ];
  const attributes = (element) => [...element.attributes].filter((attribute) => !mutable.get(element)?.has(attribute.name)).map((attribute) => {
    if (attribute.name !== "style")
      return [attribute.namespaceURI, attribute.name, attribute.value];
    const style = element.style;
    const declarations = [...style].filter((name) => !mutable.get(element)?.has(`style.${name}`)).map((name) => [
      name,
      style.getPropertyValue(name),
      style.getPropertyPriority(name)
    ]).sort();
    return declarations.length ? [null, "style", declarations] : null;
  }).filter((attribute) => attribute !== null).sort();
  const paint = (element) => {
    const style = getComputedStyle(element);
    return properties.map((property) => style.getPropertyValue(property));
  };
  const characterPaint = (span, text) => {
    const rows = [];
    let opacity = 1;
    for (let ancestor = span;ancestor; ancestor = ancestor.parentElement) {
      const style = getComputedStyle(ancestor);
      const alpha = Number(style.opacity);
      if (!Number.isFinite(alpha))
        throw Error("ER text ancestor opacity is unmeasured");
      opacity *= alpha;
      if (ancestor !== span && ancestor !== text && text.contains(ancestor))
        rows.push(properties.map((property) => style.getPropertyValue(property)));
      if (ancestor === svg)
        return [paint(span), rows, opacity];
    }
    throw Error("ER text escaped its SVG ancestry");
  };
  const snapshot = () => {
    const current = elements();
    if (current.length !== originalElements.length || current.some((element, index) => element !== originalElements[index]))
      throw Error("ER comment branch element ownership changed");
    return JSON.stringify(current.map((element) => {
      const characters = element.localName === "text" ? [...element.querySelectorAll("tspan")].filter((span) => !span.children.length).flatMap((span) => {
        const values = attributes(span);
        const style = characterPaint(span, element);
        return [...span.textContent ?? ""].map((character) => [
          character,
          values,
          style
        ]);
      }) : undefined;
      return [
        attributes(element),
        paint(element),
        element.localName === "text" || element.localName === "style" ? element.textContent : undefined,
        characters
      ];
    }));
  };
  const original = snapshot();
  return () => original === snapshot();
}

// src/native-er-record-graph.ts
function erClassicRecordShape(fill, outline) {
  const a = erPathTokens(fill), b = erPathTokens(outline);
  if (!a || !b || a.length !== 12 || b.length !== 80)
    return false;
  const corners = [];
  for (let i = 0;i < 4; i++) {
    if (a[i * 3] !== (i === 0 ? "M" : "L"))
      return false;
    const x = Number(a[i * 3 + 1]), y = Number(a[i * 3 + 2]);
    if (!Number.isFinite(x) || !Number.isFinite(y))
      return false;
    corners.push({ x, y });
  }
  const equal = (x, y) => Math.abs(x - y) <= 0.0000001;
  for (let i = 0;i < 4; i++) {
    const start = corners[i], end = corners[(i + 1) % 4], opposite = corners[(i + 2) % 4];
    const vertical = equal(start.x, end.x), horizontal = equal(start.y, end.y);
    if (vertical === horizontal || (vertical ? !equal(end.y, opposite.y) : !equal(end.x, opposite.x)))
      return false;
    for (let pass = 0;pass < 2; pass++) {
      const at = (i * 2 + pass) * 10;
      if (b[at] !== "M" || b[at + 3] !== "C")
        return false;
      const points = [1, 4, 6, 8].map((offset) => ({
        x: Number(b[at + offset]),
        y: Number(b[at + offset + 1])
      }));
      if (points.some((point) => !Number.isFinite(point.x) || !Number.isFinite(point.y)) || !equal(points[0].x, start.x) || !equal(points[0].y, start.y) || !equal(points[3].x, end.x) || !equal(points[3].y, end.y))
        return false;
      if (points.some((point) => vertical ? !equal(point.x, start.x) || point.y < Math.min(start.y, end.y) - 0.0000001 || point.y > Math.max(start.y, end.y) + 0.0000001 : !equal(point.y, start.y) || point.x < Math.min(start.x, end.x) - 0.0000001 || point.x > Math.max(start.x, end.x) + 0.0000001))
        return false;
    }
  }
  return true;
}
function erRecordRelations(source, expectedCount) {
  if (source.length > 8192)
    return;
  const result = [];
  let inside = false, declaration = false, directions = 0;
  const left = {
    "||": "onlyOne",
    "|o": "zeroOrOne",
    "}|": "oneOrMore",
    "}o": "zeroOrMore"
  };
  const right = {
    "||": "onlyOne",
    "o|": "zeroOrOne",
    "|{": "oneOrMore",
    "o{": "zeroOrMore"
  };
  for (const line of source.split(`
`)) {
    if (!line.trim() || /^\s*%%/u.test(line))
      continue;
    if (inside) {
      if (/^\s*\}\s*$/u.test(line))
        inside = false;
      continue;
    }
    if (/^\s*erDiagram\s*$/u.test(line)) {
      if (declaration)
        return;
      declaration = true;
      continue;
    }
    if (/^\s*direction\s+(LR|RL)\s*$/u.test(line)) {
      if (++directions > 1)
        return;
      continue;
    }
    if (/^\s*[\p{L}_][\p{L}\p{N}_-]*\s*\{\s*$/u.test(line)) {
      inside = true;
      continue;
    }
    if (/^\s*(?:classDef|class|style)\s+/u.test(line))
      continue;
    const edge = /^\s*([\p{L}_][\p{L}\p{N}_-]*)\s+(\|\||\|o|\}\||\}o)(--|\.\.)(\|\||o\||\|\{|o\{)\s+([\p{L}_][\p{L}\p{N}_-]*)\s*:\s*(?:"([^"<>\\&\r\n]*)"|([^"<>\\&\r\n]*))\s*$/u.exec(line);
    if (!edge || result.length >= expectedCount)
      return;
    result.push({
      from: edge[1],
      to: edge[5],
      start: left[edge[2]],
      end: right[edge[4]],
      dashed: edge[3] === "..",
      label: (edge[6] ?? edge[7]).trim()
    });
  }
  return declaration && directions === 1 && !inside && result.length === expectedCount ? result : undefined;
}

// src/engines/er-layout-paint.ts
function hasUnmeasuredPaint(element) {
  const style = getComputedStyle(element);
  return Boolean(element.style.getPropertyValue("transform") || style.filter !== "none" || style.clipPath !== "none" || style.mask && style.mask !== "none" || style.mixBlendMode !== "normal" || style.vectorEffect !== "none" || style.textShadow && style.textShadow !== "none");
}
function hasUnmeasuredErLayoutPaint(svg, elements) {
  const visited = new Set;
  for (const element of elements) {
    let current = element;
    for (;current && !visited.has(current); current = current.parentElement) {
      if (current.namespaceURI !== svg.namespaceURI || hasUnmeasuredPaint(current))
        return true;
      visited.add(current);
      if (current === svg)
        break;
    }
    if (!current)
      return true;
  }
  return false;
}

// src/native-er-title.ts
function matchesAuthoredErTitle(text, expected) {
  if (!expected || text.textContent !== expected.join(""))
    return false;
  const rows = [...text.children];
  return rows.length === expected.length && rows.every((row, index) => row.localName === "tspan" && row.classList.contains("row") && row.textContent === expected[index] && row.children.length > 0 && [...row.children].every((leaf) => leaf.localName === "tspan" && !leaf.children.length));
}

// src/engines/er-reflow.ts
function pathGroup(group, d) {
  for (const path of group.querySelectorAll(":scope > path"))
    path.setAttribute("d", d);
}
function rectangle(x, y, width, height) {
  return `M${x},${y} H${x + width} V${y + height} H${x} Z`;
}
function cell(group, originalComment, titleRows) {
  const text = group.querySelector(":scope > text");
  if (!text || group.querySelector("foreignObject"))
    return;
  const data = text.textContent?.trim() ? prepareText(text) ?? (originalComment ? preparePlainErComment(text, originalComment) : undefined) : undefined;
  const fixedTitle = matchesAuthoredErTitle(text, titleRows);
  if (text.textContent?.trim() && !data && !fixedTitle)
    return;
  return { group, text, data, fixedTitle };
}
function inspectTable(node, svg, comments, titles) {
  if (node.getAttribute("data-look") !== "classic")
    return;
  const outer = node.querySelector(":scope > g.outer-path");
  const titleGroup = node.querySelector(":scope > g.label.name");
  if (!outer || !titleGroup)
    return;
  const title = cell(titleGroup, undefined, titles?.get(titleGroup.querySelector("text")?.textContent ?? "")), box = rootBox(outer, svg);
  if (!title?.data && !title?.fixedTitle || !box || !relativeMatrix(node, svg))
    return;
  const kinds = [
    "attribute-type",
    "attribute-name",
    "attribute-keys",
    "attribute-comment"
  ];
  const columns = kinds.map((kind) => [
    ...node.querySelectorAll(`:scope > g.label.${kind}`)
  ]);
  const count = columns[0].length;
  if (!count || count > 12 || columns.some((column) => column.length !== count))
    return;
  const rows = [];
  const original = comments?.get(title.text.textContent ?? "");
  const matchedComments = original?.length === count && original.every((record, row) => columns[0][row].textContent === record.type && columns[1][row].textContent === record.name && columns[2][row].textContent?.replace(/\s+/gu, "") === record.keys && columns[3][row].textContent === record.comment) ? original : undefined;
  for (let row = 0;row < count; row++) {
    const cells = columns.map((column, index) => cell(column[row], index === 3 ? matchedComments?.[row].comment : undefined));
    if (cells.some((item) => !item))
      return;
    rows.push(cells);
  }
  const fills = [
    ...node.querySelectorAll(":scope > g.row-rect-even,:scope > g.row-rect-odd")
  ];
  const rules = [...node.querySelectorAll(":scope > g.divider")];
  const widths = kinds.map((_, index) => Math.max(0, ...rows.map((row) => row[index].text.getBBox().width)));
  if (fills.length !== count || rules.length !== 3 + Number(widths[2] > 0) + Number(widths[3] > 0))
    return;
  if ([outer, ...fills, ...rules].some((group) => !group.querySelector(":scope > path")))
    return;
  if (node.querySelectorAll("text").length !== count * 4 + 1)
    return;
  return {
    node,
    outer,
    title,
    rows,
    fills,
    rules,
    box,
    widths,
    width: box.width,
    height: box.height,
    x: 0
  };
}
function tableRuleWidth(table) {
  const stroke = Math.max(...[table.outer, ...table.rules].flatMap((group) => [...group.querySelectorAll(":scope > path")].map((path) => {
    const style = getComputedStyle(path);
    return style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth);
  })));
  if (!Number.isFinite(stroke) || stroke < 0)
    throw Error("Unknown ER rule width");
  return stroke;
}
function reshapeStacked(table, budget, minimumPad = 3) {
  const stroke = tableRuleWidth(table);
  const pad = Math.max(minimumPad, stroke * 2 + 1), leading = 3;
  const word = (item) => item.data ? wordWidth(item.data) + 2 : item.fixedTitle ? item.text.getBBox().width : 0;
  for (const row of table.rows) {
    const keys = row[2];
    if (keys.data && /^(?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))+$/u.test(keys.data.original) && !wrapText(keys.text, word(keys), keys.data))
      throw Error("ER compound key wrapping failed");
  }
  const metaWidth = Math.max(...table.rows.map((row) => row[0].text.getBBox().width + row[2].text.getBBox().width + (row[2].data ? 6 : 0)));
  const width = Math.max(48, Math.min(160, budget), word(table.title) + pad, metaWidth + pad, ...table.rows.flatMap((row) => [word(row[1]) + pad, word(row[3]) + pad]));
  for (const item of [
    table.title,
    ...table.rows.flatMap((row) => [row[1], row[3]])
  ]) {
    if (item.data && !wrapText(item.text, width - pad, item.data))
      throw Error("ER stacked record wrapping failed");
  }
  table.width = Math.max(width, table.title.text.getBBox().width + pad, ...table.rows.flatMap((row) => [
    row[1].text.getBBox().width + pad,
    row[3].text.getBBox().width + pad
  ]));
  const header = table.title.text.getBBox().height + pad;
  const heights = table.rows.map((row) => {
    const meta = Math.max(row[0].text.getBBox().height, row[2].text.getBBox().height);
    return pad + meta + leading + row[1].text.getBBox().height + (row[3].data ? leading + row[3].text.getBBox().height : 0);
  });
  table.height = header + heights.reduce((sum, height) => sum + height, 0);
  const left = -table.width / 2, top = -table.height / 2;
  const place = (item, x, y2) => {
    const box = item.text.getBBox();
    item.group.setAttribute("transform", `translate(${x - box.x},${y2 - box.y})`);
  };
  place(table.title, -table.title.text.getBBox().width / 2, top + pad / 2);
  pathGroup(table.outer, rectangle(left, top, table.width, table.height));
  let y = top + header;
  for (const [index, row] of table.rows.entries()) {
    const typeBox = row[0].text.getBBox(), keyBox = row[2].text.getBBox();
    const nameY = y + pad / 2 + Math.max(typeBox.height, keyBox.height) + leading;
    place(row[0], left + pad / 2, y + pad / 2);
    place(row[2], left + pad / 2 + typeBox.width + 6, y + pad / 2);
    place(row[1], left + pad / 2, nameY);
    place(row[3], left + pad / 2, nameY + row[1].text.getBBox().height + leading);
    pathGroup(table.fills[index], rectangle(left, y, table.width, heights[index]));
    y += heights[index];
  }
  for (const [index, rule] of table.rules.entries())
    pathGroup(rule, index === 0 || index === table.rules.length - 1 ? `M${left},${top + header} H${-left}` : "");
  table.node.setAttribute("data-zg-er-row-layout", "stacked");
}

// src/engines/er-record-graph.ts
var center = (box) => box.y + box.height / 2;
function inspectErRecordGraph(svg, paper, source, tableCount, mark, parseEnds, relationshipCount = 3) {
  if (![paper.widthPt, paper.heightPt, paper.plannedScale].every((value) => Number.isFinite(value) && value > 0))
    return false;
  const directions = [...source.matchAll(/^\s*direction\s+(LR|RL)\s*$/gmu)];
  if (directions.length !== 1)
    return false;
  if (svg.hasAttribute("transform") || getComputedStyle(svg).transform !== "none")
    return false;
  const available = paper.widthPt / (0.75 * paper.plannedScale);
  if (!(available > 0) || svg.viewBox.baseVal.width <= available + 0.05)
    return false;
  if (svg.querySelector(`.cluster,.clusters > g,foreignObject,use,image,svg,[data-zg-er-reflow],[data-zg-er-cell-padding],[data-zg-er-cycle-reflow],[${mark}]`))
    return false;
  const records = plainErCellRecords(source);
  const nodes = [...svg.querySelectorAll("g.node")];
  if (records?.size !== tableCount || nodes.length !== tableCount)
    return false;
  const nodeIds = nodes.map((node) => node.id);
  if (nodeIds.some((id) => !id) || new Set(nodeIds).size !== tableCount)
    return false;
  if (nodes.some((node) => [...node.querySelectorAll("*")].some((element) => {
    const emptyBackground = element.localName === "rect" && element.matches("g.label > g > rect.background") && element.getBBox().width === 0 && element.getBBox().height === 0 && Number(element.getAttribute("width") ?? 0) === 0 && Number(element.getAttribute("height") ?? 0) === 0 && !element.hasAttribute("transform") && !element.style.getPropertyValue("transform") && getComputedStyle(element).filter === "none" && getComputedStyle(element).clipPath === "none" && getComputedStyle(element).stroke === "none";
    return !emptyBackground && !["g", "path", "text", "tspan"].includes(element.localName) || !relativeMatrix(element, svg);
  })))
    return false;
  const knownChild = "g.outer-path,g.label.name,g.label.attribute-type,g.label.attribute-name,g.label.attribute-keys,g.label.attribute-comment,g.row-rect-even,g.row-rect-odd,g.divider";
  if (nodes.some((node) => [...node.children].some((child) => !child.matches(knownChild))))
    return false;
  if (hasUnmeasuredErLayoutPaint(svg, svg.querySelectorAll("g.node, g.node *, g.edgeLabel, g.edgeLabel *")))
    return false;
  for (const node of nodes) {
    const groups = [
      ...node.querySelectorAll(":scope > g.outer-path,:scope > g.row-rect-even,:scope > g.row-rect-odd,:scope > g.divider")
    ];
    if (groups.some((group) => {
      const children = [...group.children];
      if (children.length !== 2 || children.some((child) => child.localName !== "path"))
        return true;
      const fill = getComputedStyle(children[0]);
      const outline = getComputedStyle(children[1]);
      const opaque = (paint) => paint === "none" || /^rgb\(\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*\)$/u.test(paint);
      if (fill.stroke !== "none" && Number.parseFloat(fill.strokeWidth) !== 0 || outline.fill !== "none" && outline.fill !== fill.fill || [fill, outline].some((style) => !opaque(style.fill) || !opaque(style.stroke) || [style.opacity, style.fillOpacity, style.strokeOpacity].some((value) => Number(value) !== 1)) || Number(getComputedStyle(group).opacity) !== 1)
        return true;
      return !erClassicRecordShape(children[0].getAttribute("d") ?? "", children[1].getAttribute("d") ?? "");
    }) || [...node.querySelectorAll("path")].some((path) => !groups.includes(path.parentElement)))
      return false;
  }
  const inspected = nodes.map((node) => inspectTable(node, svg, records));
  if (inspected.some((table) => !table))
    return false;
  const tables = inspected;
  const names = tables.map((table) => table.title.text.textContent ?? "");
  if (new Set(names).size !== tableCount)
    return false;
  for (const [i, table] of tables.entries()) {
    const rows = records.get(names[i]);
    if (rows?.length !== table.rows.length || table.rows.some((row, index) => row[0].text.textContent !== rows[index].type || row[1].text.textContent !== rows[index].name || row[2].text.textContent?.replace(/\s+/gu, "") !== rows[index].keys || row[3].text.textContent !== rows[index].comment) || tableRuleWidth(table) > 3)
      return false;
  }
  const paths = [
    ...svg.querySelectorAll('path[data-edge="true"]')
  ];
  if (paths.length !== relationshipCount || paths.some((path) => !path.classList.contains("relationshipLine")))
    return false;
  const nearest = (point) => tables.map((table, index) => ({
    index,
    distance: Math.hypot(Math.max(table.box.x - point.x, 0, point.x - table.box.x - table.box.width), Math.max(table.box.y - point.y, 0, point.y - table.box.y - table.box.height))
  })).sort((a, b) => a.distance - b.distance);
  const edges = paths.map((path) => {
    if (!knownErRelationshipPaint(svg, path))
      return;
    const stroke2 = Number.parseFloat(getComputedStyle(path).strokeWidth);
    if (!Number.isFinite(stroke2) || stroke2 <= 0 || stroke2 > 3)
      return;
    const ends = parseEnds(path.getAttribute("d") ?? "");
    const matrix = relativeMatrix(path, svg);
    if (!ends || !matrix)
      return;
    const points = [ends.start, ends.end].map((point) => ({
      x: point.x + matrix.e,
      y: point.y + matrix.f
    }));
    const owners = points.map(nearest);
    if (owners.some((list) => list[0].distance > 24 || list[1].distance < list[0].distance + 1))
      return;
    const ids = owners.map((list) => list[0].index);
    if (ids[0] === ids[1])
      return;
    const sign = Math.sign(points[1].x - points[0].x);
    const offsets = points.map((point, i) => {
      const box = tables[ids[i]].box;
      const side2 = i === 0 ? sign : -sign;
      return {
        gap: (point.x - box.x - (side2 > 0 ? box.width : 0)) * side2,
        y: (point.y - center(box)) / box.height
      };
    });
    if (offsets.some((offset) => offset.gap < -0.1 || offset.gap > 24 || Math.abs(offset.y) >= 0.48))
      return;
    return {
      path,
      original: points,
      detour: "detour" in ends ? ends.detour : undefined,
      ids,
      offsets,
      sign,
      matrix,
      stroke: stroke2,
      id: path.getAttribute("data-id")
    };
  });
  if (edges.some((edge) => !edge))
    return false;
  const routes = edges;
  if (routes.some((route) => !route.id) || new Set(routes.map((route) => route.id)).size !== relationshipCount)
    return false;
  const side = directions[0][1] === "LR" ? 1 : -1;
  const relations = erRecordRelations(source, relationshipCount);
  if (!relations)
    return false;
  for (const route of routes) {
    const relation = relations.find((relation2) => relation2.from === names[route.ids[0]] && relation2.to === names[route.ids[1]]);
    if (!relation)
      return false;
    for (const end of ["start", "end"]) {
      const reference = route.path.getAttribute(`marker-${end}`);
      const id = /^url\(#([^)]*)\)$/u.exec(reference ?? "")?.[1];
      const marker = id ? [...svg.querySelectorAll("marker")].find((marker2) => marker2.id === id) : undefined;
      if (!marker?.classList.contains(relation[end]))
        return false;
    }
    if (route.path.classList.contains("edge-pattern-dashed") !== relation.dashed)
      return false;
  }
  const labels = [...svg.querySelectorAll("g.edgeLabel")].filter((label) => label.textContent?.trim()).map((group) => {
    const owners = group.querySelectorAll("g.label[data-id]");
    const box = rootBox(group, svg);
    if (owners.length !== 1 || !box || group.querySelectorAll("text").length !== 1)
      return;
    const edge = routes.find((route) => route.id === owners[0].getAttribute("data-id"));
    return edge ? { group, box, edge } : undefined;
  });
  if (labels.some((label) => !label) || [...svg.querySelectorAll("text")].some((text) => !text.closest("g.node,g.edgeLabel,defs")))
    return false;
  const captions = labels;
  if (new Set(captions.map((label) => label.edge.id)).size !== captions.length)
    return false;
  if (captions.length !== relationshipCount || captions.some((label) => {
    const relation = relations.find((relation2) => relation2.from === names[label.edge.ids[0]] && relation2.to === names[label.edge.ids[1]]);
    return !relation || label.group.textContent?.trim() !== relation.label;
  }))
    return false;
  const stroke = Math.max(...tables.map(tableRuleWidth), ...routes.map((route) => route.stroke));
  return { tables, routes, captions, side, available, stroke };
}

// src/engines/er-staggered-branch-reflow.ts
var MARK = "data-zg-er-staggered-branch";
function applyStaggeredBranch(svg, paper, source, outer, leg) {
  const records = plainErCellRecords(source);
  if (records?.size !== 3 || [...records.values()].some((rows) => rows.some((row) => row.comment.trim())) || !/^\s*direction\s+LR\s*$/mu.test(source) || svg.querySelector("[data-zg-er-row-padding],[data-zg-er-branch-reflow]"))
    return false;
  const graph = inspectErRecordGraph(svg, paper, source, 3, MARK, erMonotoneHorizontalEnds, 2);
  if (graph === false || graph.side !== 1)
    return false;
  const { tables, routes, captions, available } = graph;
  const branch = erBranchHub(tables.map((table) => table.box), routes.map((route) => route.ids));
  if (branch?.side !== 1 || routes.some((route) => route.ids[0] !== branch.hub || route.sign !== 1))
    return false;
  const factor = 0.75 * paper.plannedScale;
  const rule = Math.max(...tables.map(tableRuleWidth));
  if ((outer - Math.max(rule, graph.stroke) / 2) * factor < 2 || (leg - graph.stroke / 2) * factor < 2)
    return false;
  const box = (element, padding = 0) => {
    const b = rootBox(element, svg);
    if (!b || !Object.values(b).every(Number.isFinite))
      throw Error("Staggered ER measurement is incomplete");
    return erExpanded({ left: b.x, top: b.y, right: b.x + b.width, bottom: b.y + b.height }, padding);
  };
  for (const table of tables) {
    const fill = table.outer.querySelector(":scope > path");
    if (!fill)
      return false;
    for (let ancestor = fill;ancestor; ancestor = ancestor.parentElement) {
      const paint = getComputedStyle(ancestor);
      if (Number(paint.opacity) !== 1 || paint.display === "none" || paint.visibility !== "visible")
        return false;
      if (ancestor === svg)
        break;
    }
    const style = getComputedStyle(fill);
    if (!/^rgb\(\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*\)$/u.test(style.fill) || Number(style.fillOpacity) !== 1 || Number(style.opacity) !== 1)
      return false;
    if ([table.title, ...table.rows.flat()].some((cell2) => {
      const paint = getComputedStyle(cell2.text);
      return paint.stroke !== "none" && Number.parseFloat(paint.strokeWidth) > 0;
    }))
      return false;
  }
  if ([...svg.querySelectorAll("text,tspan")].some((text) => {
    if (text.closest("defs"))
      return false;
    const style = getComputedStyle(text);
    return style.stroke !== "none" && Number.parseFloat(style.strokeWidth) > 0;
  }))
    return false;
  const oldBoxes = tables.map((table) => box(table.outer));
  const measured = routes.map((route) => {
    const start = markerBounds(svg, route.path, "start", { x: 0, y: 0 }, 1);
    const end = markerBounds(svg, route.path, "end", { x: 0, y: 0 }, 1);
    const caption = captions.find((label) => label.edge === route);
    if (!start || !end || !caption)
      throw Error("Staggered ER marker or caption ownership is incomplete");
    return {
      route,
      caption,
      start,
      end,
      forward: Math.max(0, ...start.map((part) => part.right)),
      backward: Math.max(0, ...end.map((part) => -part.left))
    };
  });
  const mutable = new Map([
    [svg, new Set(["viewBox"])],
    ...routes.map((route) => [route.path, new Set(["d", "data-points"])]),
    ...captions.map((caption) => [caption.group, new Set(["transform"])])
  ]);
  for (const table of tables) {
    mutable.set(table.node, new Set(["transform", MARK, "data-zg-er-row-layout"]));
    for (const cell2 of [table.title, ...table.rows.flat()]) {
      mutable.set(cell2.group, new Set(["transform"]));
      mutable.set(cell2.text, new Set([
        "y",
        "style.white-space",
        "style.white-space-collapse",
        "style.text-wrap-mode",
        "style.white-space-trim"
      ]));
    }
    for (const group of [table.outer, ...table.fills, ...table.rules])
      for (const path of group.querySelectorAll(":scope > path"))
        mutable.set(path, new Set(["d"]));
  }
  const identityUnchanged = erCommentBranchIdentity(svg, mutable);
  const expected = new Map;
  const write = (element, name, value) => {
    if (!expected.has(element))
      expected.set(element, new Map);
    expected.get(element)?.set(name, value);
    if (value === null)
      element.removeAttribute(name);
    else
      element.setAttribute(name, value);
  };
  const geometryUnchanged = () => [...expected].every(([element, attributes]) => [...attributes].every(([name, value]) => element.getAttribute(name) === value));
  const pad = Math.max(8.25, 2 * (2.1 / factor + rule / 2));
  for (const [index, table] of tables.entries())
    reshapeStacked(table, index === branch.hub ? 48 : 160, pad);
  for (const table of tables) {
    const rectangle2 = (group) => {
      const paths = [
        ...group.querySelectorAll(":scope > path")
      ];
      const d = paths[0]?.getAttribute("d"), tokens = erPathTokens(d ?? "");
      if (paths.length !== 2 || paths[1].getAttribute("d") !== d || !tokens || tokens.length !== 10 || tokens[0] !== "M" || tokens[3] !== "H" || tokens[5] !== "V" || tokens[7] !== "H" || tokens[9] !== "Z")
        throw Error("Staggered ER rectangle paint changed");
      const [left, top, right, bottom, close] = [1, 2, 4, 6, 8].map((i) => Number(tokens[i]));
      if (![left, top, right, bottom, close].every(Number.isFinite) || right <= left || bottom <= top || left !== close)
        throw Error("Staggered ER rectangle is invalid");
      return { left, top, right, bottom };
    };
    const outerBox = rectangle2(table.outer);
    if (Math.abs(outerBox.left + table.width / 2) > 0.0000001 || Math.abs(outerBox.top + table.height / 2) > 0.0000001 || Math.abs(outerBox.right - table.width / 2) > 0.0000001 || Math.abs(outerBox.bottom - table.height / 2) > 0.0000001)
      throw Error("Staggered ER outer rectangle differs from its plan");
    const rows = table.fills.map(rectangle2), header = rows[0].top;
    for (const [index, row] of rows.entries())
      if (row.left !== outerBox.left || row.right !== outerBox.right || index > 0 && Math.abs(rows[index - 1].bottom - row.top) > 0.0000001 || index === rows.length - 1 && Math.abs(row.bottom - outerBox.bottom) > 0.0000001)
        throw Error("Staggered ER records no longer tile their table");
    for (const [index, group] of table.rules.entries()) {
      const value = index === 0 || index === table.rules.length - 1 ? `M${outerBox.left},${header} H${outerBox.right}` : "";
      if ([...group.querySelectorAll(":scope > path")].some((path) => path.getAttribute("d") !== value))
        throw Error("Staggered ER header rule changed");
    }
  }
  for (const [element, fields] of mutable) {
    const attributes = new Map;
    for (const name of fields)
      if (!name.startsWith("style."))
        attributes.set(name, element.getAttribute(name));
    expected.set(element, attributes);
  }
  const plan = planErStaggeredBranch({
    tables,
    hub: branch.hub,
    leaves: branch.leaves,
    edges: measured.map(({ route, caption, forward, backward }) => ({
      leaf: route.ids[1],
      startGap: Math.max(0, route.offsets[0].gap),
      startY: route.offsets[0].y,
      endGap: Math.max(0, route.offsets[1].gap),
      endY: route.offsets[1].y,
      forward,
      backward,
      captionWidth: caption.box.width,
      captionHeight: caption.box.height
    })),
    availableWidth: available,
    availableHeight: paper.heightPt / factor,
    outer,
    leg
  });
  if (!plan) {
    if (!identityUnchanged())
      throw Error("Staggered ER identity changed during an infeasible trial");
    return false;
  }
  for (const [index, table] of tables.entries()) {
    const matrix = relativeMatrix(table.node.parentElement, svg);
    if (!matrix)
      throw Error("Staggered ER parent coordinates changed");
    write(table.node, "transform", `translate(${plan.positions[index].x - matrix.e},${plan.positions[index].y - matrix.f})`);
    write(table.node, MARK, "true");
  }
  const markers = [];
  const clipped = (part, owner, point) => {
    const bounds2 = {
      left: Math.max(part.left + point.x, owner.left),
      right: Math.min(part.right + point.x, owner.right),
      top: Math.max(part.top + point.y, owner.top),
      bottom: Math.min(part.bottom + point.y, owner.bottom)
    };
    if (bounds2.left >= bounds2.right || bounds2.top >= bounds2.bottom)
      return null;
    return [
      bounds2.left - point.x,
      bounds2.top - point.y,
      bounds2.right - point.x,
      bounds2.bottom - point.y
    ];
  };
  const currentBoxes = tables.map((table) => box(table.outer));
  for (const [index, item] of measured.entries()) {
    const { route, caption } = item;
    const geometry = plan.routes[index];
    const points = geometry.points;
    write(route.path, "d", points.map((point, i) => `${i ? "L" : "M"}${point.x - route.matrix.e},${point.y - route.matrix.f}`).join(" "));
    write(route.path, "data-points", null);
    write(caption.group, "transform", `translate(${geometry.caption.x - caption.box.x - caption.box.width / 2},${geometry.caption.y - caption.box.y - caption.box.height / 2}) ${caption.group.getAttribute("transform") ?? ""}`);
    for (const [side, parts] of [item.start, item.end].entries()) {
      const owner = route.ids[side], point = points[side === 0 ? 0 : points.length - 1];
      if (!(route.path.compareDocumentPosition(tables[owner].outer) & Node.DOCUMENT_POSITION_FOLLOWING))
        throw Error("Staggered ER table no longer paints after its marker");
      for (const part of parts) {
        const before = clipped(part, oldBoxes[owner], route.original[side]);
        const after = clipped(part, currentBoxes[owner], point);
        if (before === null !== (after === null) || before && after && before.some((value, i) => Math.abs(value - after[i]) > 0.02))
          throw Error("Staggered ER own-table marker clipping changed");
        markers.push({
          owner,
          edge: index,
          bounds: {
            left: point.x + part.left,
            top: point.y + part.top,
            right: point.x + part.right,
            bottom: point.y + part.bottom
          }
        });
      }
    }
  }
  const clearance = 2 / factor;
  const tableInk = tables.map((table) => box(table.outer, tableRuleWidth(table) / 2));
  const captionInk = captions.map((caption) => box(caption.group));
  const routeSegments = plan.routes.map((route, edge) => route.points.slice(1).map((point, i) => ({
    start: route.points[i],
    end: point,
    edge,
    segment: i
  })));
  for (const [i, table] of tableInk.entries())
    if (tableInk.slice(i + 1).some((other) => erBoxesTouch(table, other, clearance)))
      throw Error("Staggered ER table bands overlap");
  for (const [i, caption] of captionInk.entries()) {
    if ([
      ...tableInk,
      ...markers.map((marker) => marker.bounds),
      ...captionInk.filter((_, j) => i !== j)
    ].some((other) => erBoxesTouch(caption, other, clearance)) || routeSegments.flat().some((segment) => erSegmentHitsBox(segment.start, segment.end, caption, clearance + routes[segment.edge].stroke / 2)))
      throw Error("Staggered ER caption touches ink");
  }
  for (const [edge, segments] of routeSegments.entries()) {
    const route = routes[edge];
    for (const segment of segments) {
      for (const [index, table] of tableInk.entries()) {
        const ownStart = segment.segment === 0 && index === route.ids[0];
        const ownEnd = segment.segment === 4 && index === route.ids[1];
        if (!ownStart && !ownEnd && erSegmentHitsBox(segment.start, segment.end, table, route.stroke / 2))
          throw Error("Staggered ER route crosses a table");
      }
      for (const other of routeSegments.filter((_, i) => i !== edge).flat()) {
        const otherBox = {
          left: Math.min(other.start.x, other.end.x),
          right: Math.max(other.start.x, other.end.x),
          top: Math.min(other.start.y, other.end.y),
          bottom: Math.max(other.start.y, other.end.y)
        };
        if (erSegmentHitsBox(segment.start, segment.end, otherBox, clearance + (route.stroke + routes[other.edge].stroke) / 2))
          throw Error("Staggered ER relationships cross");
      }
    }
  }
  for (const [index, marker] of markers.entries()) {
    if (tableInk.some((table, owner) => owner !== marker.owner && erBoxesTouch(marker.bounds, table, clearance)) || markers.slice(index + 1).some((other) => other.edge !== marker.edge && erBoxesTouch(marker.bounds, other.bounds, clearance)) || routeSegments.flat().some((segment) => {
      const ownEndpointLeg = segment.edge === marker.edge && (segment.segment === 0 || segment.segment === 4);
      return !ownEndpointLeg && erSegmentHitsBox(segment.start, segment.end, marker.bounds, clearance + routes[segment.edge].stroke / 2);
    }))
      throw Error("Staggered ER marker touches unrelated ink");
  }
  for (const table of tables) {
    const half = tableRuleWidth(table) / 2;
    const title = box(table.title.text), outerBox = box(table.outer), first = box(table.fills[0]);
    if (Math.min(title.left - outerBox.left, outerBox.right - title.right, title.top - outerBox.top, first.top - title.bottom) < half + clearance - 0.02)
      throw Error("Staggered ER title lost its physical gutter");
    for (const [index, row] of table.rows.entries()) {
      const record = box(table.fills[index]);
      const cells = row.filter((cell2) => cell2.text.textContent?.trim()).map((cell2) => box(cell2.text));
      for (const [i, cell2] of cells.entries()) {
        if (Math.min(cell2.left - record.left, record.right - cell2.right, cell2.top - record.top, record.bottom - cell2.bottom) < half + clearance - 0.02 || cells.slice(i + 1).some((other) => erBoxesTouch(cell2, other, 0)))
          throw Error("Staggered ER record lost its physical gutter");
      }
    }
  }
  const finished = svg.innerHTML;
  const bounds = svg.getBBox();
  if (![bounds.x, bounds.y, bounds.width, bounds.height].every(Number.isFinite) || bounds.width <= 0 || bounds.height <= 0 || bounds.width + outer * 2 > available + 0.01 || (bounds.height + outer * 2) * factor > paper.heightPt + 0.01)
    throw Error("Staggered ER result escaped its measured paper");
  const viewport = {
    left: bounds.x - outer,
    top: bounds.y - outer,
    right: bounds.x + bounds.width + outer,
    bottom: bounds.y + bounds.height + outer
  };
  if ([
    ...tableInk,
    ...captionInk,
    ...markers.map((marker) => marker.bounds)
  ].some((ink) => ink.left < viewport.left || ink.right > viewport.right || ink.top < viewport.top || ink.bottom > viewport.bottom))
    throw Error("Staggered ER ink escaped its view box");
  const viewBox = `${viewport.left} ${viewport.top} ${bounds.width + outer * 2} ${bounds.height + outer * 2}`;
  write(svg, "viewBox", viewBox);
  if (!identityUnchanged() || !geometryUnchanged() || svg.innerHTML !== finished || svg.getAttribute("viewBox") !== viewBox)
    throw Error("Staggered ER source, ownership or paint changed");
  return true;
}
function reflowErStaggeredBranch(svg, paper, source) {
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map((attribute) => attribute.cloneNode());
  const restore = () => {
    svg.innerHTML = original;
    for (const attribute of [...svg.attributes])
      svg.removeAttributeNode(attribute);
    for (const attribute of attributes)
      svg.setAttributeNodeNS(attribute.cloneNode());
  };
  for (const [outer, leg] of [
    [10, 8],
    [4, 6]
  ]) {
    try {
      if (applyStaggeredBranch(svg, paper, source, outer, leg))
        return true;
    } catch {
      restore();
      return false;
    }
    restore();
  }
  return false;
}

// tests/browser_er_staggered_branch.ts
Object.assign(globalThis, {
  ZugumiErStaggeredBranchProbe: reflowErStaggeredBranch
});
