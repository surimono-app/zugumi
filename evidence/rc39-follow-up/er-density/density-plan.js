(() => {
  var __defProp = Object.defineProperty;
  var __getOwnPropNames = Object.getOwnPropertyNames;
  var __getOwnPropDesc = Object.getOwnPropertyDescriptor;
  var __hasOwnProp = Object.prototype.hasOwnProperty;
  function __accessProp(key) {
    return this[key];
  }
  var __toCommonJS = (from) => {
    var entry = (__moduleCache ??= new WeakMap).get(from), desc;
    if (entry)
      return entry;
    entry = __defProp({}, "__esModule", { value: true });
    if (from && typeof from === "object" || typeof from === "function") {
      for (var key of __getOwnPropNames(from))
        if (!__hasOwnProp.call(entry, key))
          __defProp(entry, key, {
            get: __accessProp.bind(from, key),
            enumerable: !(desc = __getOwnPropDesc(from, key)) || desc.enumerable
          });
    }
    __moduleCache.set(from, entry);
    return entry;
  };
  var __moduleCache;
  var __returnValue = (v) => v;
  function __exportSetter(name, newValue) {
    this[name] = __returnValue.bind(null, newValue);
  }
  var __export = (target, all) => {
    for (var name in all)
      __defProp(target, name, {
        get: all[name],
        enumerable: true,
        configurable: true,
        set: __exportSetter.bind(all, name)
      });
  };

  // next-er-density-experiment/density-plan.ts
  var exports_density_plan = {};
  __export(exports_density_plan, {
    padErTableRows: () => padErTableRows,
    padErTableCells: () => padErTableCells
  });

  // zugumi/src/native-er-cell-space.ts
  function erInnerTableSpace(boxes, index, minimumGap) {
    if (boxes.length !== 3 || !Number.isInteger(index) || index < 0 || index >= boxes.length || !Number.isFinite(minimumGap) || minimumGap <= 0 || boxes.some((box) => Object.values(box).some((value) => !Number.isFinite(value)) || box.width <= 0 || box.height <= 0))
      return;
    const own = boxes[index];
    const others = boxes.filter((_, i) => i !== index);
    const siblings = others.filter((box) => Math.abs(box.y - own.y) < 0.1 && Math.abs(box.height - own.height) < 0.1);
    if (siblings.length !== 1)
      return;
    const sibling = siblings[0];
    const parent = others.find((box) => box !== sibling);
    if (!parent || !(parent.y + parent.height + 16 <= own.y || own.y + own.height + 16 <= parent.y))
      return;
    const side = sibling.x > own.x ? 1 : -1;
    const gap = side > 0 ? sibling.x - own.x - own.width : own.x - sibling.x - sibling.width;
    const maximum = Math.min(32, gap - minimumGap);
    return maximum > 0.1 ? { side, maximum } : undefined;
  }

  // zugumi/src/native-er-clearance.ts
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

  // zugumi/src/engines/class-reflow.ts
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

  // zugumi/src/native-er-comments.ts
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

  // zugumi/src/native-er-padding.ts
  function stretchErPathY(path, scale, offset) {
    if (!Number.isFinite(scale) || scale < 1 || scale > 2 || !Number.isFinite(offset) || Math.abs(offset) > 1e7 || path.length > 8192)
      return;
    const tokens = path.match(/[MLQC]|[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:e[-+]?\d+)?/gu);
    if (!tokens?.length || path.replace(/[MLQC]|[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:e[-+]?\d+)?/gu, "").replace(/[\s,]/gu, ""))
      return;
    const output = [];
    let index = 0;
    while (index < tokens.length) {
      const command = tokens[index++];
      const count = command === "M" || command === "L" ? 2 : command === "Q" ? 4 : command === "C" ? 6 : 0;
      if (!count || output.length === 0 !== (command === "M"))
        return;
      const values = tokens.slice(index, index + count).map(Number);
      if (values.length !== count || values.some((value) => !Number.isFinite(value) || Math.abs(value) > 1e7))
        return;
      output.push(command + values.map((value, i) => i % 2 ? (value + offset) * scale - offset : value).join(","));
      index += count;
    }
    return output.length > 1 ? output.join(" ") : undefined;
  }

  // zugumi/src/native-er-visibility.ts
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

  // zugumi/src/native-er-title.ts
  function matchesAuthoredErTitle(text, expected) {
    if (!expected || text.textContent !== expected.join(""))
      return false;
    const rows = [...text.children];
    return rows.length === expected.length && rows.every((row, index) => row.localName === "tspan" && row.classList.contains("row") && row.textContent === expected[index] && row.children.length > 0 && [...row.children].every((leaf) => leaf.localName === "tspan" && !leaf.children.length));
  }

  // zugumi/src/engines/er-reflow.ts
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

  // next-er-density-experiment/density-plan.ts
  function width(item) {
    return item.data?.measure(item.data.original, 0) ?? item.text.getBBox().width;
  }
  function planCells(table, pad) {
    const present = table.widths.map((value, i) => value > 0 || i < 2);
    const fixed = [0, 2].map((i) => present[i] ? Math.max(...table.rows.map((row) => width(row[i]))) + pad : 0);
    const fullName = Math.max(...table.rows.map((row) => width(row[1])));
    const minName = Math.max(...table.rows.map((row) => row[1].data ? wordWidth(row[1].data) + 1 : Number.POSITIVE_INFINITY));
    const minComment = present[3] ? Math.max(...table.rows.map((row) => row[3].data ? wordWidth(row[3].data) + 1 : 0)) : 0;
    const available = table.box.width - fixed[0] - fixed[1] - pad * (1 + Number(present[3]));
    const largestName = Math.min(Math.max(fullName, minName), available - minComment);
    if (!(largestName >= minName))
      return;
    const trials = new Set([minName, largestName]);
    for (let i = 1;i < 12; i++)
      trials.add(minName + (largestName - minName) * i / 12);
    const header = table.title.text.getBBox().height + pad;
    let best;
    for (const nameWidth of trials) {
      const commentWidth = available - nameWidth;
      let valid = true;
      for (const row of table.rows) {
        if (!row[1].data || !wrapText(row[1].text, nameWidth, row[1].data))
          valid = false;
        if (row[3].data && !wrapText(row[3].text, commentWidth, row[3].data))
          valid = false;
      }
      if (!valid)
        continue;
      const heights = table.rows.map((row) => Math.max(...row.map((item) => item.text.getBBox().height)) + pad);
      const minimumHeight = header + heights.reduce((sum, value) => sum + value, 0);
      const widths = [
        fixed[0],
        nameWidth + pad,
        fixed[1],
        present[3] ? commentWidth + pad : 0
      ];
      if (!best || minimumHeight < best.minimumHeight - 0.05 || Math.abs(minimumHeight - best.minimumHeight) < 0.05 && nameWidth > best.widths[1] - pad)
        best = { widths, header, heights, minimumHeight, pad };
    }
    if (!best)
      return;
    for (const row of table.rows) {
      if (!row[1].data || !wrapText(row[1].text, best.widths[1] - pad, row[1].data))
        return;
      if (row[3].data && !wrapText(row[3].text, best.widths[3] - pad, row[3].data))
        return;
    }
    return best;
  }
  function planRows(table, pad, svg) {
    const outer = rootBox(table.outer, svg);
    const title = rootBox(table.title.text, svg);
    const known = (box) => box && [box.x, box.y, box.width, box.height].every(Number.isFinite) && box.width >= 0 && box.height >= 0;
    if (!outer || !title || !known(outer) || !known(title))
      return;
    const present = table.widths.map((value, i) => value > 0 || i < 2);
    const vertical = table.rules.map((rule) => rootBox(rule, svg));
    if (vertical.some((box) => !known(box)))
      return;
    const cuts = [
      outer.x,
      ...vertical.filter((box) => box && box.width < 0.1 && box.height > 1).map((box) => box?.x ?? NaN).sort((a, b) => a - b),
      outer.x + outer.width
    ];
    if (cuts.length !== present.filter(Boolean).length + 1 || cuts.some((value, i) => !Number.isFinite(value) || i > 0 && value <= cuts[i - 1]))
      return;
    let index = 0;
    const widths = present.map((value) => value ? cuts[++index] - cuts[index - 1] : 0);
    const boxes = table.rows.map((row) => row.map((item) => rootBox(item.text, svg)));
    if (boxes.some((row) => row.some((box) => !known(box))))
      return;
    const header = title.height + pad;
    const heights = boxes.map((row) => Math.max(...row.map((box) => box?.height ?? NaN)) + pad);
    const horizontal = {
      title: title.x - outer.x,
      titleWidth: title.width,
      widths: boxes.map((row) => row.map((box) => box?.width ?? NaN)),
      rows: boxes.map((row) => row.map((box) => (box?.x ?? NaN) - outer.x))
    };
    return {
      widths,
      header,
      heights,
      minimumHeight: header + heights.reduce((sum, value) => sum + value, 0),
      pad,
      horizontal
    };
  }
  function occupiedErInk(svg, paths) {
    const occupied = [];
    for (const path of paths) {
      const matrix = relativeMatrix(path, svg);
      const points = erAbsoluteControlPoints(path.getAttribute("d") ?? "");
      const bounds = rootBox(path, svg);
      const stroke = Number.parseFloat(getComputedStyle(path).strokeWidth);
      if (!matrix || !points || !bounds || !Number.isFinite(stroke))
        return;
      occupied.push(erExpanded({
        left: bounds.x,
        top: bounds.y,
        right: bounds.x + bounds.width,
        bottom: bounds.y + bounds.height
      }, stroke / 2));
      for (const side of ["start", "end"]) {
        const ordered = side === "start" ? points : [...points].reverse();
        const end = ordered[0];
        const next = ordered.find((point) => Math.hypot(point.x - end.x, point.y - end.y) > 0.01);
        if (!next)
          return;
        if (Math.abs(next.x - end.x) > 0.01)
          return;
        const direction = side === "start" ? next.y - end.y : end.y - next.y;
        const rotation = direction > 0 ? 1 : -1;
        const ink = markerBounds(svg, path, side, { x: 0, y: 0 }, 1);
        if (!ink)
          return;
        for (const box of ink) {
          const corners = [
            [box.left, box.top],
            [box.left, box.bottom],
            [box.right, box.top],
            [box.right, box.bottom]
          ].map(([x, y]) => ({
            x: end.x + matrix.e - rotation * y,
            y: end.y + matrix.f + rotation * x
          }));
          occupied.push({
            left: Math.min(...corners.map((point) => point.x)),
            right: Math.max(...corners.map((point) => point.x)),
            top: Math.min(...corners.map((point) => point.y)),
            bottom: Math.max(...corners.map((point) => point.y))
          });
        }
      }
    }
    for (const label of svg.querySelectorAll("g.edgeLabel")) {
      const box = rootBox(label, svg);
      if (!box)
        return;
      occupied.push({
        left: box.x,
        top: box.y,
        right: box.x + box.width,
        bottom: box.y + box.height
      });
    }
    return occupied.every((box) => Object.values(box).every(Number.isFinite)) ? occupied : undefined;
  }
  function applyCells(table, plan, scale, svg) {
    const original = table.outer.getBBox();
    const left = original.x + (plan.expanded ? plan.expanded.x - table.box.x : 0);
    const tableWidth = plan.expanded?.width ?? original.width;
    const height = original.height * scale;
    const center = original.y + original.height / 2;
    const top = center - height / 2;
    const spare = Math.max(0, height - plan.minimumHeight) / table.rows.length;
    const parent = table.node.parentElement;
    const parentMatrix = relativeMatrix(parent, svg);
    if (!parentMatrix)
      throw Error("Unknown ER parent coordinates");
    table.node.setAttribute("transform", `translate(${table.box.x - original.x - parentMatrix.e},${(table.box.y + table.box.height / 2) * scale - center - parentMatrix.f})`);
    const place = (item, x2, y2) => {
      const box = item.text.getBBox();
      item.group.setAttribute("transform", `translate(${x2 - box.x},${y2 - box.y})`);
    };
    place(table.title, left + (plan.horizontal?.title ?? (tableWidth - table.title.text.getBBox().width) / 2), top + plan.pad / 2);
    pathGroup(table.outer, rectangle(left, top, tableWidth, height));
    let y = top + plan.header;
    for (const [index, row] of table.rows.entries()) {
      let x2 = left;
      for (const [column, item] of row.entries()) {
        place(item, plan.horizontal ? left + plan.horizontal.rows[index][column] : x2 + plan.pad / 2, y + plan.pad / 2);
        x2 += plan.widths[column];
      }
      pathGroup(table.fills[index], rectangle(left, y, tableWidth, plan.heights[index] + spare));
      y += plan.heights[index] + spare;
    }
    const rules = [`M${left},${top + plan.header} H${left + tableWidth}`];
    let x = left;
    for (let i = 0;i < 3; i++) {
      x += plan.widths[i];
      if (plan.widths[i] > 0 && plan.widths.slice(i + 1).some((value) => value > 0))
        rules.push(`M${x},${top + plan.header} V${top + height}`);
    }
    rules.push(rules[0]);
    if (rules.length !== table.rules.length)
      throw Error("ER divider ownership changed");
    for (const [index, rule] of table.rules.entries())
      pathGroup(rule, rules[index]);
    table.node.setAttribute(plan.horizontal ? "data-zg-er-row-padding" : "data-zg-er-cell-padding", "true");
    if (plan.expanded)
      table.node.setAttribute("data-zg-er-inner-gap", "true");
  }
  function verifyCells(table, plan, outputScale, svg) {
    const outer = rootBox(table.outer, svg);
    const title = rootBox(table.title.text, svg);
    const firstRow = rootBox(table.fills[0], svg);
    if (!outer || !title || !firstRow)
      throw Error("ER cell bounds unavailable");
    if (plan.horizontal && (![title.x, title.width].every(Number.isFinite) || Math.abs(title.x - outer.x - plan.horizontal.title) > 0.05 || Math.abs(title.width - plan.horizontal.titleWidth) > 0.05))
      throw Error("ER row padding changed horizontal heading placement");
    const minimum = 2.5 / outputScale + tableRuleWidth(table) / 2;
    const clear = (gaps) => gaps.every((gap) => Number.isFinite(gap) && gap >= minimum - 0.05);
    if (!clear([title.y - outer.y, firstRow.y - title.y - title.height]))
      throw Error("ER heading lost its vertical clearance");
    for (const [index, row] of table.rows.entries()) {
      const bounds = rootBox(table.fills[index], svg);
      if (!bounds)
        throw Error("ER row bounds unavailable");
      let x = outer.x;
      for (const [column, item] of row.entries()) {
        const right = plan.widths.slice(column + 1).some((value) => value > 0) ? x + plan.widths[column] : outer.x + outer.width;
        if (item.text.textContent?.trim()) {
          const ink = rootBox(item.text, svg);
          if (!ink || !clear([
            ...plan.horizontal ? [] : [ink.x - x, right - ink.x - ink.width],
            ink.y - bounds.y,
            bounds.y + bounds.height - ink.y - ink.height
          ]))
            throw Error("ER cell lost its measured clearance");
          if (plan.horizontal && ink && (![ink.x, ink.width].every(Number.isFinite) || Math.abs(ink.x - outer.x - plan.horizontal.rows[index][column]) > 0.05 || Math.abs(ink.width - plan.horizontal.widths[index][column]) > 0.05))
            throw Error("ER row padding changed horizontal text placement");
        }
        x += plan.widths[column];
      }
    }
  }
  function applyKnownCells(svg, source, paper, verticalOnly = false) {
    if (svg.querySelector(".cluster,.clusters > g,foreignObject,use,image,svg,[data-zg-er-reflow],[data-zg-er-cell-padding],[data-zg-er-row-padding]"))
      return false;
    const records = plainErCellRecords(source);
    const nodes = [...svg.querySelectorAll("g.node")];
    if (!records || !nodes.length || nodes.length !== records.size)
      return false;
    if (verticalOnly && (records.size !== 3 || [...records.values()].some((rows) => rows.some((row) => !row.comment.trim()))))
      return false;
    const names = nodes.map((node) => node.querySelector(":scope > g.label.name")?.textContent ?? "");
    if (new Set(names).size !== names.length || names.some((name) => !records.has(name)))
      return false;
    const knownChild = "g.outer-path,g.label.name,g.label.attribute-type,g.label.attribute-name,g.label.attribute-keys,g.label.attribute-comment,g.row-rect-even,g.row-rect-odd,g.divider";
    if (nodes.some((node) => [...node.children].some((child) => !child.matches(knownChild))))
      return false;
    const tables = nodes.map((node) => inspectTable(node, svg, records));
    if (tables.some((table) => !table))
      return false;
    if (tables.some((table) => {
      if (!table)
        return true;
      const expected = records.get(table.title.text.textContent ?? "");
      return expected?.length !== table.rows.length || table.rows.some((row, i) => {
        const record = expected[i];
        return row[0].text.textContent !== record.type || row[1].text.textContent !== record.name || row[2].text.textContent?.replace(/\s+/gu, "") !== record.keys || row[3].text.textContent !== record.comment;
      });
    }))
      return false;
    const paths = [
      ...svg.querySelectorAll('path.relationshipLine[data-edge="true"]')
    ];
    if ([...svg.querySelectorAll('path[data-edge="true"]')].length !== paths.length)
      return false;
    const routes = paths.map((path) => ({
      path,
      matrix: relativeMatrix(path, svg),
      d: path.getAttribute("d") ?? ""
    }));
    if (routes.some((route) => !route.matrix || !knownErRelationshipPaint(svg, route.path) || !stretchErPathY(route.d, 1, route.matrix.f)))
      return false;
    const labels = [...svg.querySelectorAll("g.edgeLabel")].map((group) => ({ group, box: rootBox(group, svg) }));
    if (labels.some((label) => !label.box) || [...svg.querySelectorAll("text")].some((text) => !text.closest("g.node,g.edgeLabel,defs")))
      return false;
    const view = svg.viewBox.baseVal;
    const viewport = {
      x: view.x,
      y: view.y,
      width: view.width,
      height: view.height
    };
    if (!(viewport.width > 0 && viewport.height > 0))
      return false;
    const outputScale = Math.min(paper.plannedScale, paper.widthPt / (0.75 * viewport.width), paper.heightPt / (0.75 * viewport.height));
    if (!(outputScale > 0))
      return false;
    const before = svg.getBBox();
    if (![before.x, before.y, before.width, before.height].every(Number.isFinite) || before.width <= 0 || before.height <= 0)
      return false;
    const inspected = tables;
    const plans = [];
    const descriptiveBranch = records.size === 3 && paths.length === 2 && [...records.values()].every((rows) => rows.every((row) => row.comment.trim()));
    for (const [index, table] of inspected.entries()) {
      const stroke = tableRuleWidth(table);
      if (stroke > 3)
        return false;
      const pad = 2 * (3 / outputScale + stroke / 2);
      let plan = verticalOnly ? planRows(table, pad, svg) : planCells(table, pad);
      if (!plan && !verticalOnly && descriptiveBranch) {
        const boxes = inspected.map((item, i) => ({
          ...item.box,
          ...plans[i]?.expanded
        }));
        const fontSizes = inspected.flatMap((item) => item.rows.flatMap((row) => row.map((cell2) => Number.parseFloat(getComputedStyle(cell2.text).fontSize))));
        const gap = Math.max(12 / outputScale, ...fontSizes);
        const space = fontSizes.every((size) => Number.isFinite(size) && size > 0) ? erInnerTableSpace(boxes, index, gap) : undefined;
        const occupied = space ? occupiedErInk(svg, paths) : undefined;
        if (space && occupied) {
          const trials = Array.from({ length: Math.ceil(space.maximum / 2) }, (_, i) => Math.min((i + 1) * 2, space.maximum));
          let best;
          for (const extra of trials) {
            const expanded = {
              x: table.box.x - (space.side < 0 ? extra : 0),
              width: table.box.width + extra
            };
            const strip = {
              left: space.side < 0 ? expanded.x : table.box.x + table.box.width,
              right: space.side < 0 ? table.box.x : expanded.x + expanded.width,
              top: table.box.y,
              bottom: table.box.y + table.box.height
            };
            if (occupied.some((box) => erBoxesTouch(strip, box, 2 / outputScale)))
              continue;
            const candidate = planCells({ ...table, box: { ...table.box, ...expanded } }, pad);
            if (candidate && (!best || candidate.minimumHeight < best.minimumHeight - 0.05))
              best = { ...candidate, expanded };
          }
          if (best?.expanded) {
            const selected = planCells({ ...table, box: { ...table.box, ...best.expanded } }, pad);
            if (selected)
              plan = { ...selected, expanded: best.expanded };
          }
        }
      }
      if (!plan)
        return false;
      plans.push(plan);
    }
    const scale = Math.max(1, ...plans.map((plan, i) => plan.minimumHeight / inspected[i].box.height));
    if (!Number.isFinite(scale) || scale > 2 || viewport.height * scale * outputScale * 0.75 > paper.heightPt + 0.01)
      return false;
    for (const [i, table] of inspected.entries())
      applyCells(table, plans[i], scale, svg);
    for (const route of routes) {
      const path = stretchErPathY(route.d, scale, route.matrix?.f ?? 0);
      if (!path)
        throw Error("Unknown ER route after spacing");
      route.path.setAttribute("d", path);
      route.path.removeAttribute("data-points");
    }
    for (const { group, box } of labels) {
      if (!box)
        throw Error("ER caption bounds changed");
      const dy = (box.y + box.height / 2) * (scale - 1);
      group.setAttribute("transform", `translate(0,${dy}) ${group.getAttribute("transform") ?? ""}`);
    }
    for (const [index, table] of inspected.entries())
      verifyCells(table, plans[index], outputScale, svg);
    svg.setAttribute("viewBox", `${viewport.x} ${viewport.y * scale} ${viewport.width} ${viewport.height * scale}`);
    const after = svg.getBBox();
    if (![after.x, after.y, after.width, after.height].every(Number.isFinite) || after.width <= 0 || after.height <= 0 || Math.abs(after.width - before.width) > 0.1)
      throw Error("ER padding changed the width budget");
    return true;
  }
  function padKnownErCells(svg, source, paper, verticalOnly = false) {
    const original = svg.innerHTML;
    const attributes = [...svg.attributes].map((attribute) => attribute.cloneNode());
    try {
      if (applyKnownCells(svg, source, paper, verticalOnly))
        return true;
    } catch {}
    svg.innerHTML = original;
    for (const attribute of [...svg.attributes])
      svg.removeAttributeNode(attribute);
    for (const attribute of attributes)
      svg.setAttributeNodeNS(attribute);
    return false;
  }
  function padErTableCells(svg, source, paper) {
    return padKnownErCells(svg, source, paper);
  }
  function padErTableRows(svg, source, paper) {
    return padKnownErCells(svg, source, paper, true);
  }
  globalThis.ZugumiDensityPlan = (raw, source, donationPt, apply = false) => {
    document.body.innerHTML = raw;
    const svg = document.querySelector("svg");
    const attributes = [...svg.attributes].map((a) => a.cloneNode());
    const text = svg.querySelector("text");
    const matrix = text.getScreenCTM();
    const physicalScale = Math.hypot(matrix.a, matrix.b) * 0.75;
    const root = [...svg.children].find((g) => g.localName === "g" && /^scale\(/u.test(g.getAttribute("transform") || ""));
    const originalRootTransform = root?.getAttribute("transform");
    if (root) {
      const s = Number(/scale\(([^)]+)\)/u.exec(root.getAttribute("transform"))[1]), v = svg.viewBox.baseVal;
      svg.setAttribute("viewBox", [v.x / s, v.y / s, v.width / s, v.height / s].join(" "));
      root.removeAttribute("transform");
      svg.setAttribute("width", v.width + "px");
      svg.setAttribute("height", v.height + "px");
    }
    for (const text2 of svg.querySelectorAll("text")) {
      const rows = [...text2.children];
      if (rows.length <= 1)
        continue;
      const leaves = [...text2.querySelectorAll("tspan")].filter((t) => !t.children.length);
      const paint = (t) => {
        const s = getComputedStyle(t);
        return [s.fontFamily, s.fontSize, s.fontWeight, s.fontStyle, s.fill, s.textDecorationLine].join("|");
      };
      if (!leaves.length || leaves.some((t) => paint(t) !== paint(leaves[0])))
        throw Error("Nonuniform experimental text");
      const row = rows[0].cloneNode(false), leaf = leaves[0].cloneNode(false);
      leaf.textContent = text2.textContent;
      row.append(leaf);
      text2.replaceChildren(row);
    }
    const records = plainErCellRecords(source);
    const tables = [...svg.querySelectorAll("g.node")].map((n) => inspectTable(n, svg, records));
    if (tables.some((t) => !t))
      throw Error("Unrecognized saved tables");
    const left = tables.find((t) => t.title.text.textContent === "PAYMENT_ATTEMPT"), right = tables.find((t) => t.title.text.textContent === "CUSTOMER");
    const gapPt = (right.box.x - left.box.x - left.box.width) * physicalScale;
    const extraPt = Math.max(0, gapPt - 9) + donationPt;
    const paths = [...svg.querySelectorAll('path.relationshipLine[data-edge="true"]')];
    const ink = occupiedErInk(svg, paths);
    const strip = { left: left.box.x + left.box.width, right: left.box.x + left.box.width + extraPt / physicalScale, top: left.box.y, bottom: left.box.y + left.box.height };
    const touches = ink?.filter((b) => erBoxesTouch(strip, b, 1.5 / physicalScale)).length ?? -1;
    const plans = [];
    const results = tables.map((t) => {
      const deltaPt = t === left ? extraPt : t === right ? -donationPt : 0;
      const pad = (4.5 + tableRuleWidth(t) * physicalScale) / physicalScale;
      const plan = planCells({ ...t, box: { ...t.box, width: t.box.width + deltaPt / physicalScale } }, pad);
      if (!plan)
        throw Error("Candidate has no cell plan");
      plans.push({ ...plan, expanded: { x: t.box.x + (t === right ? donationPt / physicalScale : 0), width: t.box.width + deltaPt / physicalScale } });
      return {
        table: t.title.text.textContent,
        oldWidthPt: t.box.width * physicalScale,
        newWidthPt: t.box.width * physicalScale + deltaPt,
        padPt: pad * physicalScale,
        minimumHeightPt: plan ? plan.minimumHeight * physicalScale : null,
        widthsPt: plan?.widths.map((w) => w * physicalScale),
        rows: t.rows.map((row) => row.map((c) => ({ text: c.text.textContent, lines: [...c.text.querySelectorAll(":scope > tspan.row")].map((r) => r.textContent), widthPt: c.text.getBBox().width * physicalScale }))),
        rowHeightsPt: plan?.heights.map((h) => h * physicalScale),
        headerHeightPt: plan ? plan.header * physicalScale : null
      };
    });
    let savedSVG;
    if (apply) {
      for (const [i, t] of tables.entries())
        applyCells(t, plans[i], 1, svg);
      if (root && originalRootTransform)
        root.setAttribute("transform", originalRootTransform);
      for (const a of [...svg.attributes])
        svg.removeAttributeNode(a);
      for (const a of attributes)
        svg.setAttributeNodeNS(a);
      savedSVG = new XMLSerializer().serializeToString(svg);
    }
    return { savedSVG, donationPt, extraPt, gapBeforePt: gapPt, gapAfterPt: 9, physicalScale, expandedStripPaintContacts: touches, tables: results };
  };
})();
