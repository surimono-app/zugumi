(() => {
  // src/native-sequence-activation.ts
  function sequenceAnalysisLines(source) {
    return source.split(/\r?\n/u).flatMap((row) => {
      const line = row.trim();
      const message = /^([A-Za-z_][\w-]*?)\s*(-->>|->>|-->|->|--x|-x|--\)|-\))\s*([+-])\s*([A-Za-z_][\w-]*)\s*:\s*(\S.*)$/u.exec(line);
      if (!message)
        return [line];
      const [, from, arrow, action, to, text] = message;
      return [
        `${from}${arrow}${to}: ${text}`,
        action === "+" ? `activate ${to}` : `deactivate ${from}`
      ];
    });
  }

  // src/native-sequence-height.ts
  function sequenceHeightSource(source) {
    if (source.length > 16384 || /[;<]|&(?:#\w+|\w+);|#\d+;|%%\s*\{/u.test(source.replace(/<br\s*\/?\s*>/giu, "")))
      return;
    const lines = sequenceAnalysisLines(source).filter((line) => line && !line.startsWith("%%"));
    if (lines.shift() !== "sequenceDiagram" || lines.length > 512)
      return;
    const participants = [];
    const messages = [];
    const stack = [];
    const active = new Map;
    const conditions = [];
    let frames = 0;
    let activations = 0;
    let eventsStarted = false;
    for (const line of lines) {
      const actor = /^participant\s+([A-Za-z_][\w-]*)(?:\s+as\s+.+)?$/u.exec(line);
      if (actor) {
        if (eventsStarted || participants.includes(actor[1]) || /<br\s*\/?\s*>/iu.test(line))
          return;
        participants.push(actor[1]);
        continue;
      }
      eventsStarted = true;
      const message = /^([A-Za-z_][\w-]*?)\s*(?:-->>|->>|-->|->|--x|-x|--\)|-\))\s*([A-Za-z_][\w-]*)\s*:\s*\S.*$/u.exec(line);
      if (message) {
        const [, from, to] = message;
        if (!participants.includes(from) || !participants.includes(to) || /<br\s*\/?\s*>/iu.test(line))
          return;
        messages.push({ from, to });
        continue;
      }
      const life = /^(activate|deactivate)\s+(\S+)$/u.exec(line);
      if (life) {
        if (!participants.includes(life[2]))
          return;
        const next = (active.get(life[2]) ?? 0) + (life[1] === "activate" ? 1 : -1);
        if (next < 0 || next > 8)
          return;
        active.set(life[2], next);
        if (life[1] === "activate")
          activations += 1;
        continue;
      }
      const frame = /^(alt|opt|loop|par|critical|break)\s+(\S.*)$/u.exec(line);
      if (frame) {
        stack.push(frame[1]);
        frames += 1;
        conditions.push(`[${frame[2]}]`.split(/<br\s*\/?\s*>/iu));
        if (stack.length > 12)
          return;
        continue;
      }
      const branch = /^(else|and|option)(?:\s+(.*))?$/u.exec(line);
      if (branch) {
        const parent = { else: "alt", and: "par", option: "critical" }[branch[1]];
        if (stack.at(-1) !== parent)
          return;
        conditions.push(`[${branch[2] ?? ""}]`.split(/<br\s*\/?\s*>/iu));
        continue;
      }
      if (line === "end") {
        if (!stack.pop())
          return;
        continue;
      }
      return;
    }
    if (participants.length < 2 || participants.length > 12 || !messages.length || stack.length || [...active.values()].some((count) => count !== 0))
      return;
    return {
      participants,
      messages,
      frames,
      activations,
      ...conditions.some((rows) => rows.length > 1) ? { conditions } : {}
    };
  }
  function sequenceHeightSelfCurve(path) {
    if (path.length > 512)
      return false;
    const match = /^M\s+([^MC]+)\s+C\s+([^MC]+)$/u.exec(path.trim());
    if (!match)
      return false;
    const numeric = /^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/iu;
    const read = (part) => {
      const text = part.trim();
      if (!text || /^,|,$|,\s*,/u.test(text))
        return [];
      const tokens = text.split(/[\s,]+/u);
      return tokens.every((token) => numeric.test(token)) ? tokens.map(Number) : [];
    };
    const start = read(match[1]);
    const curve = read(match[2]);
    if (start.length !== 2 || curve.length !== 6 || ![...start, ...curve].every(Number.isFinite))
      return false;
    const [x, y] = start;
    const [x1, y1, x2, y2, endX, endY] = curve;
    return x === endX && y < endY && x1 === x2 && x1 > x && y1 <= y && y2 >= endY;
  }

  // src/native-sequence-message-clearance.ts
  function sequenceMessageStrokePadding(shape, stroke, join, miter, cap = "butt", axisAligned = false) {
    if (![stroke, miter].every(Number.isFinite) || stroke < 0 || miter < 1 || ![
      "line",
      "rect",
      "circle",
      "ellipse",
      "path",
      "polygon",
      "polyline",
      "text"
    ].includes(shape) || !["miter", "round", "bevel"].includes(join) || !["butt", "round", "square"].includes(cap))
      return;
    const joined = ["path", "polygon", "polyline", "text"].includes(shape);
    const open = ["path", "polyline", "text"].includes(shape) || shape === "line" && !axisAligned;
    const capFactor = open && cap === "square" ? Math.SQRT2 : 1;
    return stroke * Math.max(joined && join === "miter" ? miter : 1, capFactor) / 2;
  }
  function sequenceMessagePathStrokePadding(path, stroke, join, miter, cap = "butt") {
    return sequenceMessageStrokePadding(sequenceHeightSelfCurve(path) ? "line" : "path", stroke, join, miter, cap);
  }
  function sequenceMessageHorizontalMarkerBox(bounds, reference, endpoint, direction, scale) {
    if (![
      ...Object.values(bounds),
      reference.x,
      reference.y,
      endpoint.x,
      endpoint.y,
      direction,
      scale
    ].every(Number.isFinite) || bounds.right < bounds.left || bounds.bottom < bounds.top || ![1, -1].includes(direction) || scale <= 0)
      return;
    const x = [bounds.left, bounds.right].map((value) => endpoint.x + (value - reference.x) * direction * scale);
    const y = [bounds.top, bounds.bottom].map((value) => endpoint.y + (value - reference.y) * direction * scale);
    if (![...x, ...y].every(Number.isFinite))
      return;
    return {
      left: Math.min(...x),
      right: Math.max(...x),
      top: Math.min(...y),
      bottom: Math.max(...y)
    };
  }
  var numeric = (element, name) => {
    const text = element.getAttribute(name);
    if (!text || !/^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/iu.test(text))
      return;
    const value = Number(text);
    return Number.isFinite(value) ? value : undefined;
  };
  var axisAlignedLine = (element) => {
    if (element.localName !== "line")
      return false;
    const values = ["x1", "y1", "x2", "y2"].map((name) => numeric(element, name));
    return values.every((value) => value !== undefined) && (values[0] === values[2] || values[1] === values[3]);
  };
  var combine = (boxes) => ({
    left: Math.min(...boxes.map((box) => box.left)),
    right: Math.max(...boxes.map((box) => box.right)),
    top: Math.min(...boxes.map((box) => box.top)),
    bottom: Math.max(...boxes.map((box) => box.bottom))
  });
  var sequenceMessageGeometry = (svg) => {
    try {
      if ([
        ...svg.querySelectorAll("foreignObject,use,image,svg,clipPath,mask,filter")
      ].some((element) => !element.closest("defs,marker")))
        return;
      const containers = [svg, ...svg.querySelectorAll("g")];
      const plain = (element) => {
        const style = getComputedStyle(element);
        return [
          style.filter,
          style.clipPath,
          style.mask,
          style.vectorEffect
        ].every((value) => !value || value === "none");
      };
      if (containers.length > 1024 || containers.some((element) => !plain(element)))
        return;
      const root = svg.getCTM();
      if (!root)
        return;
      const inverse = root.inverse();
      const pathData = new Map;
      const matchesPathData = (element, style) => {
        if (element.localName !== "path")
          return true;
        const painted = style.getPropertyValue("d").trim();
        if (!painted)
          return globalThis.CSS?.supports?.("d", 'path("M 0 0 L 1 1")') === false;
        const data = element.getAttribute("d") ?? "";
        let normalized = pathData.get(data);
        if (normalized === undefined) {
          const detached = svg.ownerDocument.createElementNS(svg.namespaceURI, "path");
          detached.style.setProperty("d", `path(${JSON.stringify(data)})`);
          normalized = detached.style.getPropertyValue("d").trim();
          pathData.set(data, normalized);
        }
        return !!normalized && painted === normalized;
      };
      const matrix = (element) => {
        const own = element.getCTM();
        if (!own)
          return;
        const relative = inverse.multiply(own);
        if (![
          relative.a,
          relative.b,
          relative.c,
          relative.d,
          relative.e,
          relative.f
        ].every(Number.isFinite) || relative.a <= 0 || Math.abs(relative.a - relative.d) > 0.000001 || Math.abs(relative.b) > 0.000001 || Math.abs(relative.c) > 0.000001)
          return;
        return relative;
      };
      const box = (element) => {
        const transform = matrix(element);
        if (!transform)
          return;
        const local = element.getBBox();
        const style = getComputedStyle(element);
        if (!matchesPathData(element, style))
          return;
        if ([style.filter, style.clipPath, style.mask, style.vectorEffect].some((value) => value && value !== "none"))
          return;
        const stroke = style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth);
        const selfMessage = element.matches("path.messageLine0,path.messageLine1") && element.getAttribute("data-et") === "message" && !!element.getAttribute("data-from") && element.getAttribute("data-from") === element.getAttribute("data-to");
        const spread = selfMessage ? sequenceMessagePathStrokePadding(element.getAttribute("d") ?? "", stroke, style.strokeLinejoin, Number.parseFloat(style.strokeMiterlimit), style.strokeLinecap) : sequenceMessageStrokePadding(element.localName, stroke, style.strokeLinejoin, Number.parseFloat(style.strokeMiterlimit), style.strokeLinecap, axisAlignedLine(element));
        if (spread === undefined)
          return;
        const pad = spread * transform.a;
        if (![local.x, local.y, local.width, local.height, pad].every(Number.isFinite) || local.width < 0 || local.height < 0)
          return;
        return {
          left: local.x * transform.a + transform.e - pad,
          right: (local.x + local.width) * transform.a + transform.e + pad,
          top: local.y * transform.d + transform.f - pad,
          bottom: (local.y + local.height) * transform.d + transform.f + pad
        };
      };
      return { matrix, box, plain, matchesPathData };
    } catch {
      return;
    }
  };
  function measureSequenceMessageInk(svg, geometry = sequenceMessageGeometry(svg)) {
    if (!geometry)
      return;
    try {
      const { matrix, box, plain, matchesPathData } = geometry;
      const graphics = [
        ...svg.querySelectorAll("text,rect,line,path,polygon,polyline,circle,ellipse")
      ].filter((element) => !element.closest("defs,marker,clipPath,mask,pattern") && !element.matches('[data-zg-role="paper"]'));
      if (graphics.length > 2048)
        return;
      const ink = new Map;
      const markerInk = [];
      const markerOwners = [];
      const styles = new Map;
      const appearance = (element) => {
        const style = getComputedStyle(element);
        return [
          "font-family",
          "font-size",
          "font-weight",
          "font-style",
          "font-stretch",
          "letter-spacing",
          "word-spacing",
          "fill",
          "fill-opacity",
          "stroke",
          "stroke-width",
          "stroke-dasharray",
          "stroke-linecap",
          "stroke-linejoin",
          "stroke-miterlimit",
          "stroke-opacity",
          "marker-start",
          "marker-mid",
          "marker-end",
          "opacity",
          "visibility",
          "display",
          "filter",
          "clip-path",
          "mask",
          "vector-effect",
          "text-anchor",
          "writing-mode",
          "transform",
          "d"
        ].map((name) => style.getPropertyValue(name)).join("|");
      };
      for (const element of graphics) {
        const style = getComputedStyle(element);
        if (style.display === "none" || style.visibility === "hidden" || Number(style.opacity) === 0 || style.fill === "none" && style.stroke === "none")
          continue;
        const bounds = box(element), transform = matrix(element);
        if (!bounds || !transform)
          return;
        for (const name of ["marker-start", "marker-mid", "marker-end"]) {
          const value = element.getAttribute(name);
          if (!value || value === "none") {
            if (style.getPropertyValue(name) && style.getPropertyValue(name) !== "none")
              return;
            continue;
          }
          if (name === "marker-mid" || !element.matches("line,path"))
            return;
          let markerRadius = 0;
          const markerBounds = [];
          const reference = /^url\(#([^\s)]+)\)$/u.exec(value);
          const paintedReference = /^url\((["']?)([^"'\s()]+)\1\)$/u.exec(style.getPropertyValue(name).trim());
          if (!reference || !paintedReference)
            return;
          const documentReference = new URL(svg.ownerDocument.URL);
          documentReference.hash = reference[1];
          if (new URL(paintedReference[2], svg.baseURI).href !== documentReference.href)
            return;
          const marker = [
            ...svg.querySelectorAll("marker")
          ].find((item) => item.id === reference[1]);
          if (!marker || marker.hasAttribute("viewBox") || marker.hasAttribute("transform") || !plain(marker) || getComputedStyle(marker).transform !== "none" || !["auto", "auto-start-reverse"].includes(marker.getAttribute("orient") ?? ""))
            return;
          const refX = numeric(marker, "refX"), refY = numeric(marker, "refY");
          const units = marker.getAttribute("markerUnits") ?? "strokeWidth";
          if (refX === undefined || refY === undefined || !["userSpaceOnUse", "strokeWidth"].includes(units) || !marker.children.length || marker.children.length > 8)
            return;
          const multiplier = units === "userSpaceOnUse" ? 1 : Number.parseFloat(style.strokeWidth);
          for (const child of marker.children) {
            if (!child.matches("path,polygon,polyline,circle,ellipse,line") || child.hasAttribute("transform") || !plain(child) || getComputedStyle(child).transform !== "none")
              return;
            const childBox = child.getBBox(), childStyle = getComputedStyle(child);
            if (!matchesPathData(child, childStyle))
              return;
            const childStroke = childStyle.stroke === "none" ? 0 : Number.parseFloat(childStyle.strokeWidth);
            const spread = sequenceMessageStrokePadding(child.localName, childStroke, childStyle.strokeLinejoin, Number.parseFloat(childStyle.strokeMiterlimit), childStyle.strokeLinecap, axisAlignedLine(child));
            if (spread === undefined)
              return;
            markerBounds.push({
              left: childBox.x - spread,
              right: childBox.x + childBox.width + spread,
              top: childBox.y - spread,
              bottom: childBox.y + childBox.height + spread
            });
            const radius = Math.hypot(Math.max(Math.abs(childBox.x - refX), Math.abs(childBox.x + childBox.width - refX)) + spread, Math.max(Math.abs(childBox.y - refY), Math.abs(childBox.y + childBox.height - refY)) + spread) * multiplier * transform.a;
            if (!Number.isFinite(radius))
              return;
            markerRadius = Math.max(markerRadius, radius);
            styles.set(child, appearance(child));
          }
          const geometry2 = element;
          const endpoint = geometry2.getPointAtLength(name === "marker-start" ? 0 : geometry2.getTotalLength());
          const x = endpoint.x * transform.a + transform.e;
          const y = endpoint.y * transform.d + transform.f;
          if (![x, y].every(Number.isFinite))
            return;
          const x1 = numeric(element, "x1"), x2 = numeric(element, "x2"), y1 = numeric(element, "y1"), y2 = numeric(element, "y2");
          if (element.localName === "line" && x1 !== undefined && x2 !== undefined && y1 !== undefined && y1 === y2 && x1 !== x2) {
            const reverseStart = name === "marker-start" && marker.getAttribute("orient") === "auto-start-reverse";
            const direction = Math.sign(x2 - x1) * (reverseStart ? -1 : 1);
            const oriented = markerBounds.map((item) => sequenceMessageHorizontalMarkerBox(item, { x: refX, y: refY }, { x, y }, direction, multiplier * transform.a));
            if (oriented.some((item) => !item))
              return;
            markerInk.push(combine(oriented));
          } else {
            markerInk.push({
              left: x - markerRadius,
              right: x + markerRadius,
              top: y - markerRadius,
              bottom: y + markerRadius
            });
          }
          markerOwners.push({
            element,
            end: name,
            box: markerInk[markerInk.length - 1]
          });
        }
        ink.set(element, bounds);
        styles.set(element, appearance(element));
      }
      return { ...geometry, ink, markerInk, markerOwners, styles, appearance };
    } catch {
      return;
    }
  }

  // src/native-sequence-caption-ink.ts
  function strokeScale(matrix) {
    const sum = matrix.a ** 2 + matrix.b ** 2 + matrix.c ** 2 + matrix.d ** 2;
    const determinant = matrix.a * matrix.d - matrix.b * matrix.c;
    return Math.sqrt((sum + Math.sqrt(Math.max(0, sum ** 2 - 4 * determinant ** 2))) / 2);
  }
  function sequenceCaptionActivationBands(svg, top, bottom) {
    const matrix = svg.getCTM();
    if (!matrix || !Number.isFinite(top) || !Number.isFinite(bottom) || top >= bottom)
      return;
    const inverse = matrix.inverse();
    const bars = [...svg.querySelectorAll("rect")].filter((rect) => [...rect.classList].some((name) => /^activation\d*$/u.test(name)));
    if (bars.length > 64)
      return;
    const bands = [];
    for (const rect of bars) {
      const local = rect.getBBox(), transform = rect.getCTM();
      if (!transform)
        return;
      const relative = inverse.multiply(transform);
      const corners = [
        [local.x, local.y],
        [local.x + local.width, local.y],
        [local.x, local.y + local.height],
        [local.x + local.width, local.y + local.height]
      ].map(([x, y]) => ({
        x: relative.a * x + relative.c * y + relative.e,
        y: relative.b * x + relative.d * y + relative.f
      }));
      const left = Math.min(...corners.map((p) => p.x)), right = Math.max(...corners.map((p) => p.x));
      const low = Math.min(...corners.map((p) => p.y)), high = Math.max(...corners.map((p) => p.y));
      if (![left, right, low, high].every(Number.isFinite))
        return;
      const clearance = 2 + (Number.parseFloat(getComputedStyle(rect).strokeWidth) || 0) * strokeScale(relative) / 2;
      if (high + clearance > top && low - clearance < bottom)
        bands.push({ left: left - clearance, right: right + clearance });
    }
    return bands;
  }
  function sequenceCaptionsAvoidActivations(svg, selected) {
    const root = svg.getCTM();
    if (!root)
      return;
    const inverse = root.inverse();
    const captions = selected ?? [
      ...svg.querySelectorAll("text.loopText,text.sectionTitle")
    ];
    if (captions.length > 128)
      return;
    for (const caption of captions) {
      if (!caption.textContent?.replace(/[\s\u200b]/gu, ""))
        continue;
      const local = caption.getBBox();
      const matrix = caption.getCTM();
      if (!matrix || local.width <= 0 || local.height <= 0)
        return;
      const relative = inverse.multiply(matrix);
      const corners = [
        [local.x, local.y],
        [local.x + local.width, local.y],
        [local.x, local.y + local.height],
        [local.x + local.width, local.y + local.height]
      ].map(([x, y]) => ({
        x: relative.a * x + relative.c * y + relative.e,
        y: relative.b * x + relative.d * y + relative.f
      }));
      const left = Math.min(...corners.map((point) => point.x));
      const right = Math.max(...corners.map((point) => point.x));
      const top = Math.min(...corners.map((point) => point.y));
      const bottom = Math.max(...corners.map((point) => point.y));
      if (![left, right, top, bottom].every(Number.isFinite))
        return;
      const bands = sequenceCaptionActivationBands(svg, top, bottom);
      if (!bands)
        return;
      if (bands.some((band) => left < band.right && right > band.left))
        return false;
    }
    return true;
  }
  function sequenceCaptionsAvoidSequenceInk(svg, selected, replacing) {
    const activations = sequenceCaptionsAvoidActivations(svg, selected);
    if (activations !== true)
      return activations;
    const root = svg.getCTM();
    if (!root)
      return;
    const inverse = root.inverse();
    const bounds = (element) => {
      const local = element.getBBox(), matrix = element.getCTM();
      if (!matrix)
        return;
      const relative = inverse.multiply(matrix);
      const corners = [
        [local.x, local.y],
        [local.x + local.width, local.y],
        [local.x, local.y + local.height],
        [local.x + local.width, local.y + local.height]
      ].map(([x, y]) => ({
        x: relative.a * x + relative.c * y + relative.e,
        y: relative.b * x + relative.d * y + relative.f
      }));
      const style = getComputedStyle(element);
      const stroke = style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth) * strokeScale(relative) / 2;
      const left = Math.min(...corners.map((p) => p.x)) - stroke;
      const right = Math.max(...corners.map((p) => p.x)) + stroke;
      const top = Math.min(...corners.map((p) => p.y)) - stroke;
      const bottom = Math.max(...corners.map((p) => p.y)) + stroke;
      if (![left, right, top, bottom].every(Number.isFinite) || right < left || bottom < top)
        return;
      return { left, right, top, bottom };
    };
    const captions = (selected ?? [
      ...svg.querySelectorAll("text.loopText,text.sectionTitle,[data-zg-sequence-caption-background]")
    ]).filter((e) => e.tagName !== "text" || e.textContent?.replace(/[\s\u200b]/gu, ""));
    const replaced = new Set(replacing ?? []);
    for (const text of replacing ?? []) {
      let background = text.previousElementSibling;
      while (background && selected?.includes(background))
        background = background.previousElementSibling;
      if (background?.hasAttribute("data-zg-sequence-caption-background"))
        replaced.add(background);
    }
    const obstacles = [
      ...svg.querySelectorAll(replacing ? "text,rect,line,path,polygon,polyline,circle,ellipse,foreignObject" : 'rect[class^="activation"],line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1,line.loopLine,polygon.labelBox,text.labelText')
    ].filter((element) => {
      if (!replacing)
        return true;
      if (replaced.has(element) || selected?.includes(element) || element.closest("defs,marker,clipPath,mask,pattern") || element.matches('line.actor-line,[data-zg-role="paper"]'))
        return false;
      const style = getComputedStyle(element);
      return style.visibility !== "hidden" && style.display !== "none" && Number(style.opacity) !== 0 && (style.fill !== "none" || style.stroke !== "none");
    });
    if (captions.length > 256 || obstacles.length > 512)
      return;
    const measured = obstacles.map(bounds);
    if (measured.some((b) => !b))
      return;
    for (const caption of captions) {
      const box = bounds(caption);
      if (!box || box.right <= box.left || box.bottom <= box.top)
        return;
      if (measured.some((b) => b && box.left < b.right - 0.01 && box.right > b.left + 0.01 && box.top < b.bottom - 0.01 && box.bottom > b.top + 0.01))
        return false;
    }
    return true;
  }

  // src/native-sequence-self-clearance.ts
  function sequenceSelfMarkerMatches(arrow, path) {
    if (!/^(?:-->>|->>|-->|->|--x|-x|--\)|-\))$/u.test(arrow))
      return false;
    const kind = arrow.replace(/^--?/u, "");
    if (kind === ">")
      return path === null;
    if (path === null || path.length > 256)
      return false;
    const tokens = path.match(/[MLZz]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?/giu);
    if (!tokens || tokens.join("") !== path.replace(/[\s,]/gu, ""))
      return false;
    const normalized = tokens.map((token) => /^[MLZz]$/u.test(token) ? token.replace("Z", "z") : String(Number(token))).join(" ");
    const expected = {
      ">>": "M -1 0 L 10 5 L 0 10 z",
      x: "M 1 2 L 6 7 M 6 2 L 1 7",
      ")": "M 18 7 L 9 13 L 14 7 L 9 1 z"
    };
    return normalized === expected[kind];
  }
  function sequenceMessageSource(source) {
    const parsed = sequenceHeightSource(source);
    if (!parsed)
      return;
    const frames = [];
    const stack = [];
    const active = new Map;
    const activationEvents = [];
    const activeStarts = new Map;
    const messages = [];
    let event = 0;
    for (const line of sequenceAnalysisLines(source)) {
      if (!line || line.startsWith("%%") || line === "sequenceDiagram" || /^participant\s/u.test(line))
        continue;
      const id = `i${event++}`;
      const message = /^([A-Za-z_][\w-]*?)\s*(-->>|->>|-->|->|--x|-x|--\)|-\))\s*([A-Za-z_][\w-]*)\s*:\s*(\S.*)$/u.exec(line);
      if (message) {
        const [, from, arrow, to, text] = message;
        messages.push({
          id,
          from,
          arrow,
          to,
          text,
          active: active.get(from) ?? 0,
          membership: stack.map(({ frame, branch: branch2 }) => ({ frame, branch: branch2 }))
        });
        continue;
      }
      const life = /^(activate|deactivate)\s+(\S+)$/u.exec(line);
      if (life) {
        const starts = activeStarts.get(life[2]) ?? [];
        if (life[1] === "activate") {
          starts.push({ id, depth: starts.length });
          activeStarts.set(life[2], starts);
        } else {
          const opening2 = starts.pop();
          if (!opening2)
            return;
          activationEvents.push({
            start: opening2.id,
            end: id,
            owner: life[2],
            depth: opening2.depth
          });
        }
        active.set(life[2], (active.get(life[2]) ?? 0) + (life[1] === "activate" ? 1 : -1));
        continue;
      }
      const opening = /^(alt|opt|loop|par|critical|break)\s+(\S.*)$/u.exec(line);
      if (opening) {
        const frame = { id: "", kind: opening[1], conditions: [opening[2]] };
        frames.push(frame);
        stack.push({ frame, branch: 0 });
        continue;
      }
      const branch = /^(else|and|option)(?:\s+(.*))?$/u.exec(line);
      if (branch) {
        const current = stack.at(-1);
        if (!current)
          return;
        current.frame.conditions.push(branch[2] ?? "");
        current.branch += 1;
        continue;
      }
      if (line === "end") {
        const current = stack.pop();
        if (!current)
          return;
        current.frame.id = id;
        continue;
      }
      return;
    }
    if (messages.length !== parsed.messages.length || messages.length > 128 || frames.length !== parsed.frames || frames.some((frame) => !frame.id))
      return;
    return {
      participants: parsed.participants,
      activations: parsed.activations,
      activationEvents: activationEvents.sort((a, b) => Number(a.start.slice(1)) - Number(b.start.slice(1))),
      frames,
      messages: messages.map(({ membership, ...message }) => ({
        ...message,
        frames: membership.map(({ frame, branch }) => ({ id: frame.id, branch }))
      }))
    };
  }

  // src/native-sequence-participants.ts
  var compact = (text) => text.replace(/[\s\u200b]+/gu, "");
  var number = (element, name) => element.hasAttribute(name) ? Number(element.getAttribute(name)) : NaN;
  function fitSequenceRetainedTextBoxes(svg, source, scope = "all") {
    const original = svg.innerHTML;
    try {
      const parsed = sequenceMessageSource(source);
      if (!parsed?.frames.length)
        return false;
      const aliases = new Map([
        ...source.matchAll(/^[ \t]*participant[ \t]+([A-Za-z_][\w-]*)[ \t]+as[ \t]+([^\r\n]+)$/gmu)
      ].map((match) => [match[1], match[2]]));
      if (aliases.size !== parsed.participants.length || [...aliases.values()].some((label) => /[<>;&@#]/u.test(label)))
        return false;
      const identity = (element) => {
        for (let current = element;current; current = current.parentElement) {
          if (current.hasAttribute("transform") || getComputedStyle(current).transform !== "none")
            return false;
          if (current === svg)
            return true;
        }
        return false;
      };
      if (!identity(svg))
        return false;
      const stroke = (element) => {
        const style = getComputedStyle(element);
        const width = style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth);
        if (!Number.isFinite(width) || width < 0 || width > 8)
          throw Error("unknown retained text stroke");
        return width / 2;
      };
      const box = (element) => {
        if (!identity(element))
          throw Error("transformed retained text");
        const b = element.getBBox();
        if (![b.x, b.y, b.width, b.height].every(Number.isFinite) || b.width <= 0 || b.height <= 0)
          throw Error("unmeasured retained text");
        return {
          left: b.x,
          right: b.x + b.width,
          top: b.y,
          bottom: b.y + b.height
        };
      };
      const ink = (elements) => {
        const boxes = elements.map((element) => {
          if ([...element.querySelectorAll("*")].some((child) => child.tagName !== "tspan" || child.children.length || !identity(child)))
            throw Error("unknown retained text child");
          const measured = box(element);
          const leaves = [element, ...element.querySelectorAll("tspan")].filter((child) => [...child.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && node.textContent?.trim()));
          const outset = Math.max(0, ...leaves.map(stroke));
          return {
            left: measured.left - outset,
            right: measured.right + outset,
            top: measured.top - outset,
            bottom: measured.bottom + outset
          };
        });
        return {
          left: Math.min(...boxes.map((b) => b.left)),
          right: Math.max(...boxes.map((b) => b.right)),
          top: Math.min(...boxes.map((b) => b.top)),
          bottom: Math.max(...boxes.map((b) => b.bottom))
        };
      };
      const changes = [];
      const move = (text, axis, delta) => {
        if (Math.abs(delta) < 0.01)
          return;
        for (const element of [text, ...text.querySelectorAll("tspan")]) {
          if (!element.hasAttribute(axis))
            continue;
          const before = number(element, axis);
          if (!Number.isFinite(before))
            throw Error("unknown retained text coordinate");
          changes.push({ element, name: axis, value: String(before + delta) });
        }
      };
      const checks = [];
      const groups = [
        ...svg.querySelectorAll('g[data-et="participant"]')
      ];
      if (groups.length !== aliases.size || new Set(groups.map((group) => group.getAttribute("data-id"))).size !== groups.length)
        return false;
      for (const group of groups) {
        const id = group.getAttribute("data-id") ?? "";
        const rectangles = [
          ...group.querySelectorAll("rect.actor-top")
        ];
        const texts = [...group.querySelectorAll("text.actor")];
        if (!aliases.has(id) || group.getAttribute("data-type") !== "participant" || rectangles.length !== 1 || !texts.length || [...group.querySelectorAll("*")].some((child) => !child.matches("rect.actor-top,text.actor,tspan")) || compact(texts.map((text) => text.textContent).join("")) !== compact(aliases.get(id) ?? ""))
          return false;
        if (scope === "tabs")
          continue;
        const rect = rectangles[0], measured = box(rect), content = ink(texts), halfStroke = stroke(rect);
        const inset = Math.max(2.5, ...texts.map((text) => Number.parseFloat(getComputedStyle(text).fontSize) * 0.2));
        const area = {
          left: measured.left + halfStroke,
          right: measured.right - halfStroke,
          top: measured.top + halfStroke,
          bottom: measured.bottom - halfStroke
        };
        if (!Number.isFinite(inset) || content.right - content.left > area.right - area.left - 2 * inset + 0.01 || content.bottom - content.top > area.bottom - area.top - 2 * inset + 0.01)
          return false;
        const dx = (area.left + area.right - content.left - content.right) / 2;
        const dy = (area.top + area.bottom - content.top - content.bottom) / 2;
        for (const text of texts) {
          move(text, "x", dx);
          move(text, "y", dy);
        }
        checks.push({ texts, area, inset });
      }
      const frames = [
        ...svg.querySelectorAll('g[data-et="control-structure"]')
      ];
      if (frames.length !== parsed.frames.length || new Set(frames.map((frame) => frame.getAttribute("data-id"))).size !== frames.length)
        return false;
      for (const frame of frames) {
        const expected = parsed.frames.find((item) => item.id === frame.getAttribute("data-id"));
        const owned = (items) => items.filter((item) => item.closest('g[data-et="control-structure"]') === frame);
        const tabs = owned([
          ...frame.querySelectorAll("polygon.labelBox")
        ]);
        const texts = owned([
          ...frame.querySelectorAll("text.labelText")
        ]);
        const captions = owned([
          ...frame.querySelectorAll("text.loopText,text.sectionTitle")
        ]);
        const borders = owned([
          ...frame.querySelectorAll("line.loopLine")
        ]);
        if (!expected || tabs.length !== 1 || texts.length !== 1 || borders.length < 4 || compact(texts[0].textContent ?? "") !== expected.kind || compact(captions.map((text) => text.textContent).join("")) !== compact(expected.conditions.map((condition) => `[${condition.replace(/<br\s*\/?\s*>/giu, "")}]`).join("")))
          return false;
        const tab = tabs[0], content = ink(texts), halfStroke = stroke(tab);
        if (!identity(tab))
          return false;
        const values = (tab.getAttribute("points") ?? "").trim().split(/[\s,]+/u).map(Number);
        if (values.length !== 10 || !values.every(Number.isFinite))
          return false;
        const [
          left,
          top,
          right,
          top2,
          right2,
          bevelTop,
          bevelLeft,
          bottom,
          left2,
          bottom2
        ] = values;
        if (Math.abs(left - left2) > 0.01 || Math.abs(right - right2) > 0.01 || Math.abs(top - top2) > 0.01 || Math.abs(bottom - bottom2) > 0.01 || !(left < bevelLeft && bevelLeft < right && top < bevelTop && bevelTop < bottom))
          return false;
        const notchWidth = right - bevelLeft, notchHeight = bottom - bevelTop;
        const inset = Math.max(scope === "tabs" ? 4 : 3, Number.parseFloat(getComputedStyle(texts[0]).fontSize) * 0.25);
        const width = Math.max(right - left, content.right - content.left + inset * 2 + halfStroke * 2 + notchWidth);
        const height = Math.max(bottom - top, content.bottom - content.top + inset * 2 + halfStroke * 2);
        const frameRight = Math.max(...borders.flatMap((line) => [number(line, "x1"), number(line, "x2")]));
        const frameBottom = Math.max(...borders.flatMap((line) => [number(line, "y1"), number(line, "y2")]));
        if (![inset, width, height, frameRight, frameBottom].every(Number.isFinite) || left + width + halfStroke >= frameRight || top + height + halfStroke >= frameBottom)
          return false;
        if (width > right - left + 0.01 || height > bottom - top + 0.01)
          changes.push({
            element: tab,
            name: "points",
            value: [
              left,
              top,
              left + width,
              top,
              left + width,
              top + height - notchHeight,
              left + width - notchWidth,
              top + height,
              left,
              top + height
            ].join(" ")
          });
        const area = {
          left: left + halfStroke,
          right: left + width - notchWidth - halfStroke,
          top: top + halfStroke,
          bottom: top + height - halfStroke
        };
        move(texts[0], "x", (area.left + area.right - content.left - content.right) / 2);
        move(texts[0], "y", (area.top + area.bottom - content.top - content.bottom) / 2);
        checks.push({ texts, area, inset });
      }
      for (const change of changes)
        change.element.setAttribute(change.name, change.value);
      for (const check of checks) {
        const bounds = ink(check.texts);
        if (bounds.left < check.area.left + check.inset - 0.02 || bounds.right > check.area.right - check.inset + 0.02 || bounds.top < check.area.top + check.inset - 0.02 || bounds.bottom > check.area.bottom - check.inset + 0.02)
          throw Error("retained text does not fit");
      }
      return true;
    } catch {
      svg.innerHTML = original;
      return false;
    }
  }

  // src/native-sequence-tabs.ts
  function measureTabEventContacts(svg, parsed, tabs) {
    const measured = measureSequenceMessageInk(svg);
    if (!measured)
      return;
    const { ink, markerOwners, matrix } = measured;
    const compact2 = (text) => text.replace(/[\s\u200b]/gu, "");
    const raw = (element) => {
      const transform = matrix(element), box = element.getBBox();
      if (!transform || ![box.x, box.y, box.width, box.height].every(Number.isFinite))
        return;
      return {
        left: box.x * transform.a + transform.e,
        right: (box.x + box.width) * transform.a + transform.e,
        top: box.y * transform.d + transform.f,
        bottom: (box.y + box.height) * transform.d + transform.f
      };
    };
    const lines = [...svg.querySelectorAll("line.actor-line")];
    const actors = new Map;
    for (const line of lines) {
      const id = line.getAttribute("data-id") ?? line.getAttribute("name"), box = raw(line);
      if (!id || !parsed.participants.includes(id) || actors.has(id) || !ink.has(line) || !box || Math.abs(box.left - box.right) > 0.04 || box.bottom <= box.top)
        return;
      actors.set(id, (box.left + box.right) / 2);
    }
    if (actors.size !== parsed.participants.length)
      return;
    const frames = [
      ...svg.querySelectorAll('g[data-et="control-structure"]')
    ];
    if (frames.length !== parsed.frames.length || new Set(frames.map((frame) => frame.getAttribute("data-id"))).size !== frames.length)
      return;
    const frameMembers = [];
    for (const frame of frames) {
      const id = frame.getAttribute("data-id");
      if (!id || !parsed.frames.some((expected) => expected.id === id))
        return;
      const borders = [
        ...frame.querySelectorAll("line.loopLine")
      ].filter((line) => line.closest('g[data-et="control-structure"]') === frame);
      if (borders.length < 4)
        return;
      const bounds = borders.map((line) => ink.has(line) ? raw(line) : undefined);
      if (bounds.some((box) => !box || box.right - box.left > 0.04 && box.bottom - box.top > 0.04))
        return;
      const measuredBorders = bounds;
      const left = Math.min(...measuredBorders.map((box) => box.left)), right = Math.max(...measuredBorders.map((box) => box.right));
      if (right <= left)
        return;
      const members = parsed.participants.filter((participant) => {
        const x = actors.get(participant);
        return x > left && x < right;
      });
      if (!members.length)
        return;
      frameMembers.push([id, members]);
    }
    const events = [
      ...svg.querySelectorAll('[data-et="message"]')
    ];
    const labels = [...svg.querySelectorAll("text.messageText")];
    const activations = [
      ...svg.querySelectorAll('rect[class^="activation"]')
    ];
    if (events.length !== parsed.messages.length || labels.length > 256 || activations.length !== parsed.activationEvents.length || activations.length > 128)
      return;
    const obstacles = [];
    const seenRows = new Set;
    const eventKeys = new Map;
    for (const [index, event] of events.entries()) {
      const expected = parsed.messages[index];
      if (event.getAttribute("data-id") !== expected.id || event.getAttribute("data-from") !== expected.from || event.getAttribute("data-to") !== expected.to || !event.matches(`line.messageLine${expected.arrow.startsWith("--") ? 1 : 0},path.messageLine${expected.arrow.startsWith("--") ? 1 : 0}`) || !ink.has(event) || event.hasAttribute("marker-start") || event.hasAttribute("marker-mid"))
        return;
      const end = event.getAttribute("marker-end");
      let markerPath = null;
      if (end && end !== "none") {
        const id = /^url\(#([^\s)]+)\)$/u.exec(end)?.[1];
        const markers = [
          ...svg.querySelectorAll("marker")
        ].filter((item) => item.id === id);
        if (markers.length !== 1 || markers[0].children.length !== 1 || markers[0].firstElementChild?.localName !== "path")
          return;
        markerPath = markers[0].firstElementChild.getAttribute("d");
      }
      if (!sequenceSelfMarkerMatches(expected.arrow, markerPath))
        return;
      const key = JSON.stringify([
        "message",
        expected.id,
        expected.from,
        expected.to
      ]);
      eventKeys.set(event, key);
      obstacles.push({ key, boxes: [ink.get(event)] });
      const rows = [];
      for (let row = event.previousElementSibling;row?.matches("text.messageText"); row = row.previousElementSibling)
        rows.unshift(row);
      if (!rows.length || rows.some((row) => seenRows.has(row) || !ink.has(row)) || compact2(rows.map((row) => row.textContent ?? "").join("")) !== compact2(expected.text))
        return;
      for (const row of rows)
        seenRows.add(row);
      obstacles.push({
        key: JSON.stringify([
          "message-text",
          expected.id,
          expected.from,
          expected.to
        ]),
        boxes: rows.map((row) => ink.get(row))
      });
    }
    if (seenRows.size !== labels.length)
      return;
    for (const marker of markerOwners) {
      const key = eventKeys.get(marker.element);
      if (!key)
        return;
      obstacles.push({
        key: JSON.stringify([marker.end, key]),
        boxes: [marker.box]
      });
    }
    const activationKeys = [];
    const groups = new Map;
    for (const [index, activation] of activations.entries()) {
      const box = raw(activation), className = activation.getAttribute("class");
      if (!box || !ink.has(activation) || box.right <= box.left || box.bottom <= box.top)
        return;
      const matches = parsed.activationEvents.filter((expected) => className === `activation${expected.depth % 3}` && Math.abs((box.left + box.right) / 2 - (actors.get(expected.owner) ?? NaN) - expected.depth * (box.right - box.left) / 2) <= 0.1);
      const owners = [
        ...new Set(matches.map((expected) => JSON.stringify([expected.owner, expected.depth])))
      ];
      if (owners.length !== 1)
        return;
      const group = groups.get(owners[0]) ?? [];
      group.push({ element: activation, box, index });
      groups.set(owners[0], group);
    }
    for (const [key, group] of groups) {
      const expected = parsed.activationEvents.filter((event) => JSON.stringify([event.owner, event.depth]) === key);
      group.sort((a, b) => a.box.top - b.box.top);
      if (group.length !== expected.length || group.some((item, index) => index > 0 && item.box.top < group[index - 1].box.bottom - 0.04))
        return;
      for (const [index, item] of group.entries()) {
        const event = expected[index];
        const identity = JSON.stringify([
          "activation",
          item.index,
          event.start,
          event.end,
          event.owner,
          event.depth
        ]);
        activationKeys[item.index] = identity;
        obstacles.push({
          key: identity,
          boxes: [ink.get(item.element)]
        });
      }
    }
    if (activationKeys.length !== activations.length || activationKeys.some((key) => !key))
      return;
    const contacts = [];
    for (const tab of tabs) {
      const polygon = ink.get(tab.polygon), text = ink.get(tab.text);
      if (!polygon || !text)
        return;
      for (const obstacle of obstacles)
        if ([polygon, text].some((a) => obstacle.boxes.some((b) => a.left < b.right - 0.01 && a.right > b.left + 0.01 && a.top < b.bottom - 0.01 && a.bottom > b.top + 0.01)))
          contacts.push(JSON.stringify([tab.id, obstacle.key]));
    }
    return {
      signature: JSON.stringify({
        messages: parsed.messages,
        frameMembers: frameMembers.sort(([left], [right]) => left.localeCompare(right)),
        activations: activationKeys,
        markers: markerOwners.map((marker) => [
          eventKeys.get(marker.element),
          marker.end
        ])
      }),
      contacts: contacts.sort()
    };
  }
  function measureSequenceTabInsets(svg, source) {
    try {
      const parsed = sequenceMessageSource(source);
      if (!parsed?.frames.length || parsed.frames.length > 32)
        return;
      const frames = [
        ...svg.querySelectorAll('g[data-et="control-structure"]')
      ];
      if (frames.length !== parsed.frames.length || new Set(frames.map((frame) => frame.getAttribute("data-id"))).size !== frames.length)
        return;
      const identity = (element) => {
        for (let current = element;current; current = current.parentElement) {
          if (current.hasAttribute("transform") || getComputedStyle(current).transform !== "none")
            return false;
          if (current === svg)
            return true;
        }
        return false;
      };
      const stroke = (element) => {
        const style = getComputedStyle(element);
        const width = style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth);
        if (!Number.isFinite(width) || width < 0 || width > 8)
          throw Error("Unmeasured sequence tab stroke.");
        return width / 2;
      };
      const signature = [], insets = [];
      const measuredTabs = [];
      for (const frame of frames) {
        const expected = parsed.frames.find((item) => item.id === frame.getAttribute("data-id"));
        const owned = (items) => items.filter((item) => item.closest('g[data-et="control-structure"]') === frame);
        const tabs = owned([
          ...frame.querySelectorAll("polygon.labelBox")
        ]);
        const texts = owned([
          ...frame.querySelectorAll("text.labelText")
        ]);
        if (!expected || tabs.length !== 1 || texts.length !== 1 || !identity(tabs[0]) || !identity(texts[0]) || texts[0].textContent?.trim() !== expected.kind || [...texts[0].querySelectorAll("*")].some((child) => child.tagName !== "tspan" || child.children.length || !identity(child)))
          return;
        const points = (tabs[0].getAttribute("points") ?? "").trim().split(/[\s,]+/u).map(Number);
        if (points.length !== 10 || !points.every(Number.isFinite))
          return;
        const [
          left,
          top,
          right,
          top2,
          right2,
          bevelTop,
          bevelLeft,
          bottom,
          left2,
          bottom2
        ] = points;
        if (Math.abs(left - left2) > 0.01 || Math.abs(right - right2) > 0.01 || Math.abs(top - top2) > 0.01 || Math.abs(bottom - bottom2) > 0.01 || !(left < bevelLeft && bevelLeft < right && top < bevelTop && bevelTop < bottom))
          return;
        const box = texts[0].getBBox(), halfStroke = stroke(tabs[0]), textStroke = Math.max(stroke(texts[0]), ...[...texts[0].querySelectorAll("tspan")].map(stroke));
        if (![box.x, box.y, box.width, box.height].every(Number.isFinite) || box.width <= 0 || box.height <= 0)
          return;
        insets.push(box.x - textStroke - left - halfStroke, bevelLeft - halfStroke - box.x - box.width - textStroke, box.y - textStroke - top - halfStroke, bottom - halfStroke - box.y - box.height - textStroke);
        signature.push(`${expected.id}:${expected.kind}`);
        measuredTabs.push({ id: expected.id, polygon: tabs[0], text: texts[0] });
      }
      const ink = measureTabEventContacts(svg, parsed, measuredTabs);
      if (!ink)
        return;
      return {
        signature: JSON.stringify(signature.sort()),
        count: frames.length,
        minimumInsetPx: Math.min(...insets),
        ink
      };
    } catch {
      return;
    }
  }

  // src/native-sequence-tab-clearance.ts
  function sequenceTabClearanceAdmitted(before, after, minimumInsetPx) {
    return Boolean(before && after && Number.isInteger(before.count) && before.count >= 1 && before.count <= 32 && before.count === after.count && before.signature === after.signature && before.ink && after.ink && before.ink.signature === after.ink.signature && [before.minimumInsetPx, after.minimumInsetPx, minimumInsetPx].every(Number.isFinite) && minimumInsetPx > 0 && before.minimumInsetPx < 0 && after.minimumInsetPx >= minimumInsetPx - 0.02 && !after.ink.contacts.some((contact) => !before.ink?.contacts.includes(contact)));
  }
  function sequenceTabFrameContacts(svg, source) {
    if (source.length > 8192)
      return;
    const parsed = sequenceMessageSource(source);
    if (!parsed?.frames.length || parsed.frames.length > 32)
      return;
    const measured = measureSequenceMessageInk(svg);
    if (!measured)
      return;
    const frames = [
      ...svg.querySelectorAll('g[data-et="control-structure"]')
    ];
    if (frames.length !== parsed.frames.length)
      return;
    const same = (a, b) => Math.abs(a - b) <= 0.04;
    const raw = (element) => {
      const matrix = measured.matrix(element), box = element.getBBox();
      if (!matrix || ![box.x, box.y, box.width, box.height].every(Number.isFinite))
        return;
      return {
        left: box.x * matrix.a + matrix.e,
        right: (box.x + box.width) * matrix.a + matrix.e,
        top: box.y * matrix.d + matrix.f,
        bottom: (box.y + box.height) * matrix.d + matrix.f
      };
    };
    const regions = new Map;
    const shapes = [];
    const ids = new Set;
    for (const frame of frames) {
      const id = frame.getAttribute("data-id"), expected = parsed.frames.find((item) => item.id === id);
      if (!id || !expected || ids.has(id))
        return;
      ids.add(id);
      for (const [kind, selector] of [
        ["tab", "polygon.labelBox"],
        ["keyword", "text.labelText"],
        ["border", "line.loopLine"]
      ]) {
        const owned = [
          ...frame.querySelectorAll(selector)
        ].filter((element) => element.closest('g[data-et="control-structure"]') === frame);
        if (kind === "border" && owned.length < 4 || kind !== "border" && owned.length !== 1)
          return;
        for (const [index, element] of owned.entries()) {
          if (!measured.ink.has(element))
            return;
          shapes.push({ id, kind, index, element });
        }
        if (kind !== "border")
          continue;
        const lines = owned.map(raw);
        if (lines.some((line) => !line))
          return;
        const known = lines, horizontal = known.filter((line) => same(line.top, line.bottom) && line.right > line.left).sort((a, b) => a.top - b.top), vertical = known.filter((line) => same(line.left, line.right) && line.bottom > line.top);
        if (horizontal.length !== expected.conditions.length + 1 || vertical.length !== 2 || known.length !== horizontal.length + vertical.length)
          return;
        const bounds = {
          left: Math.min(...known.map((line) => line.left)),
          right: Math.max(...known.map((line) => line.right)),
          top: horizontal[0].top,
          bottom: horizontal.at(-1)?.top ?? NaN
        };
        if (horizontal.some((line, index) => !same(line.left, bounds.left) || !same(line.right, bounds.right) || index > 0 && line.top <= horizontal[index - 1].top) || vertical.some((line) => !same(line.top, bounds.top) || !same(line.bottom, bounds.bottom)) || !vertical.some((line) => same(line.left, bounds.left)) || !vertical.some((line) => same(line.left, bounds.right)))
          return;
        regions.set(id, {
          bounds,
          divisions: horizontal.map((line) => line.top)
        });
        const tab = shapes.find((shape) => shape.id === id && shape.kind === "tab");
        const tabBox = tab && raw(tab.element);
        if (!tabBox || !same(tabBox.left, bounds.left) || !same(tabBox.top, bounds.top))
          return;
      }
    }
    for (const [index, expected] of parsed.frames.entries()) {
      const outer = regions.get(expected.id);
      if (!outer)
        return;
      for (const later of parsed.frames.slice(index + 1)) {
        const inner = regions.get(later.id);
        if (!inner)
          return;
        const nested = Number(later.id.slice(1)) < Number(expected.id.slice(1));
        if (nested ? !(inner.bounds.top > outer.bounds.top && inner.bounds.bottom < outer.bounds.bottom && inner.bounds.left >= outer.bounds.left && inner.bounds.right <= outer.bounds.right) : inner.bounds.top < outer.bounds.bottom - 0.04)
          return;
      }
    }
    const events = [
      ...svg.querySelectorAll('[data-et="message"]')
    ];
    if (events.length !== parsed.messages.length)
      return;
    for (const [index, event] of events.entries()) {
      const expected = parsed.messages[index], box = raw(event);
      if (!box || event.getAttribute("data-id") !== expected.id || event.getAttribute("data-from") !== expected.from || event.getAttribute("data-to") !== expected.to)
        return;
      for (const [id, region] of regions) {
        const membership = expected.frames.find((item) => item.id === id);
        if (membership) {
          const top = region.divisions[membership.branch], bottom = region.divisions[membership.branch + 1];
          if (top === undefined || bottom === undefined || box.top < top || box.bottom > bottom || box.left < region.bounds.left - 0.04 || box.right > region.bounds.right + 0.04)
            return;
        } else if (box.top < region.bounds.bottom - 0.04 && box.bottom > region.bounds.top + 0.04 && box.left < region.bounds.right - 0.04 && box.right > region.bounds.left + 0.04)
          return;
      }
    }
    const contacts = [];
    for (const [index, a] of shapes.entries()) {
      for (const b of shapes.slice(index + 1)) {
        if (a.kind === "border" && b.kind === "border" || a.id === b.id && a.kind !== "border" && b.kind !== "border")
          continue;
        const first = measured.ink.get(a.element), second = measured.ink.get(b.element);
        if (!first || !second)
          return;
        if (first.left < second.right - 0.01 && first.right > second.left + 0.01 && first.top < second.bottom - 0.01 && first.bottom > second.top + 0.01)
          contacts.push(JSON.stringify([
            [a.id, a.kind, a.index],
            [b.id, b.kind, b.index]
          ]));
      }
    }
    return contacts.sort();
  }
  function unchangedTabSurroundings(svg) {
    const copy = svg.cloneNode(true);
    for (const polygon of copy.querySelectorAll("polygon.labelBox"))
      polygon.removeAttribute("points");
    for (const word of copy.querySelectorAll("text.labelText"))
      for (const element of [word, ...word.querySelectorAll("*")]) {
        element.removeAttribute("x");
        element.removeAttribute("y");
      }
    return copy.outerHTML;
  }
  function clearSequenceKeywordTab(svg, source, ordinarySizePx = 0, paper) {
    const original = svg.innerHTML;
    const attributes = [...svg.attributes].map((attribute) => attribute.cloneNode());
    try {
      if (source.length > 8192)
        return false;
      const parsed = sequenceMessageSource(source);
      if (!parsed?.frames.length || parsed.frames.length > 32)
        return false;
      if (paper && (parsed.frames.length > 1 || parsed.frames[0].kind !== "loop")) {
        const view = svg.viewBox.baseVal;
        const scale = 0.75 * paper.plannedScale;
        if (![view.width, view.height, paper.widthPt, paper.heightPt, scale].every((value) => Number.isFinite(value) && value > 0) || view.width * scale > paper.widthPt + 0.01 || view.height * scale > paper.heightPt + 0.01)
          return false;
      }
      const before = measureSequenceTabInsets(svg, source);
      if (before?.count !== parsed.frames.length || before.minimumInsetPx >= 0 || !before.ink || sequenceCaptionsAvoidSequenceInk(svg) !== true)
        return false;
      const keywords = [...svg.querySelectorAll("text.labelText")];
      if (keywords.length !== before.count)
        return false;
      const sizes = keywords.map((keyword) => Number.parseFloat(getComputedStyle(keyword).fontSize));
      if (!Number.isFinite(ordinarySizePx) || ordinarySizePx < 0 || sizes.some((size) => !Number.isFinite(size) || size <= ordinarySizePx + 0.2))
        return false;
      const frameContacts = sequenceTabFrameContacts(svg, source);
      if (!frameContacts)
        return false;
      const surrounding = unchangedTabSurroundings(svg);
      if (!fitSequenceRetainedTextBoxes(svg, source, "tabs"))
        throw Error("A keyword tab could not retain its measured text.");
      const afterContacts = sequenceTabFrameContacts(svg, source);
      if (!sequenceTabClearanceAdmitted(before, measureSequenceTabInsets(svg, source), Math.max(...sizes) * 0.2) || !afterContacts || afterContacts.some((contact) => !frameContacts.includes(contact)) || sequenceCaptionsAvoidSequenceInk(svg) !== true || unchangedTabSurroundings(svg) !== surrounding)
        throw Error("A keyword tab changed its source-bound surroundings.");
      return true;
    } catch {
      svg.innerHTML = original;
      for (const attribute of [...svg.attributes])
        svg.removeAttributeNode(attribute);
      for (const attribute of attributes)
        svg.setAttributeNodeNS(attribute);
      return false;
    }
  }

  // ../../../../tmp/zugumi-keyword-diagnostic-0j28q9za/keyword-gate-entry.ts
  function surroundings(svg) {
    const copy = svg.cloneNode(true);
    for (const tab of copy.querySelectorAll("polygon.labelBox"))
      tab.removeAttribute("points");
    for (const word of copy.querySelectorAll("text.labelText"))
      for (const element of [word, ...word.querySelectorAll("*")]) {
        element.removeAttribute("x");
        element.removeAttribute("y");
      }
    return copy.outerHTML;
  }
  function paintedBox(svg, element) {
    const root = svg.getCTM(), matrix = element.getCTM();
    if (!root || !matrix)
      throw Error("Unmeasured diagnostic coordinate system");
    const m = root.inverse().multiply(matrix), b = element.getBBox();
    const corners = [
      [b.x, b.y],
      [b.x + b.width, b.y],
      [b.x, b.y + b.height],
      [b.x + b.width, b.y + b.height]
    ].map(([x, y]) => ({ x: m.a * x + m.c * y + m.e, y: m.b * x + m.d * y + m.f }));
    const sum = m.a ** 2 + m.b ** 2 + m.c ** 2 + m.d ** 2;
    const determinant = m.a * m.d - m.b * m.c;
    const scale = Math.sqrt((sum + Math.sqrt(Math.max(0, sum ** 2 - 4 * determinant ** 2))) / 2);
    const style = getComputedStyle(element);
    const halfStroke = style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth) * scale / 2;
    const box = {
      left: Math.min(...corners.map((p) => p.x)) - halfStroke,
      right: Math.max(...corners.map((p) => p.x)) + halfStroke,
      top: Math.min(...corners.map((p) => p.y)) - halfStroke,
      bottom: Math.max(...corners.map((p) => p.y)) + halfStroke
    };
    if (!Object.values(box).every(Number.isFinite))
      throw Error("Unmeasured diagnostic box");
    return box;
  }
  function captionPairs(svg) {
    const identify = (element, index) => ({
      index,
      frame: element.closest('g[data-et="control-structure"]')?.getAttribute("data-id") ?? null,
      tag: element.tagName,
      class: element.getAttribute("class"),
      text: element.tagName === "text" ? element.textContent : null,
      box: paintedBox(svg, element)
    });
    const captions = [...svg.querySelectorAll("text.loopText,text.sectionTitle,[data-zg-sequence-caption-background]")].filter((e) => e.tagName !== "text" || e.textContent?.replace(/[\s\u200b]/gu, "")).map(identify);
    const obstacles = [...svg.querySelectorAll('rect[class^="activation"],line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1,line.loopLine,polygon.labelBox,text.labelText')].map(identify);
    return captions.flatMap((caption) => obstacles.flatMap((obstacle) => {
      const a = caption.box, b = obstacle.box;
      return a.left < b.right - 0.01 && a.right > b.left + 0.01 && a.top < b.bottom - 0.01 && a.bottom > b.top + 0.01 ? [{ caption, obstacle }] : [];
    }));
  }
  function snapshot(svg, source) {
    const tabs = measureSequenceTabInsets(svg, source);
    return {
      tabs,
      frameContacts: sequenceTabFrameContacts(svg, source) ?? null,
      captionsClear: sequenceCaptionsAvoidSequenceInk(svg) ?? null,
      captionPairs: captionPairs(svg),
      keywords: [...svg.querySelectorAll("text.labelText")].map((word) => ({
        frame: word.closest('g[data-et="control-structure"]')?.getAttribute("data-id"),
        text: word.textContent,
        sizePx: Number.parseFloat(getComputedStyle(word).fontSize),
        box: paintedBox(svg, word)
      })),
      polygons: [...svg.querySelectorAll("polygon.labelBox")].map((tab) => ({
        frame: tab.closest('g[data-et="control-structure"]')?.getAttribute("data-id"),
        points: tab.getAttribute("points"),
        box: paintedBox(svg, tab)
      }))
    };
  }
  Reflect.set(globalThis, "diagnoseKeywordGate", async ({ markup, source, paper, ordinarySizePx }) => {
    const restore = () => {
      document.body.innerHTML = markup;
      const svg2 = document.querySelector("svg");
      if (!svg2)
        throw Error("Saved SVG is missing");
      return svg2;
    };
    let svg = restore();
    await document.fonts.ready;
    const original = svg.outerHTML, parsed = sequenceMessageSource(source);
    const view = svg.viewBox.baseVal, scale = 0.75 * paper.plannedScale;
    const before = snapshot(svg, source), surroundingBefore = surroundings(svg);
    const viewport = { x: view.x, y: view.y, width: view.width, height: view.height };
    const nativeSizePt = { width: view.width * scale, height: view.height * scale };
    const sizes = before.keywords.map((word) => word.sizePx);
    const gates = [
      { predicate: "source.length <= 8192", pass: source.length <= 8192 },
      { predicate: "source frame count is 1..32", pass: !!parsed?.frames.length && parsed.frames.length <= 32 },
      { predicate: "native viewport fits paper for non-loop or multiple frames", pass: !!parsed?.frames.length && (parsed.frames.length === 1 && parsed.frames[0].kind === "loop" || [view.width, view.height, paper.widthPt, paper.heightPt, scale].every((n) => Number.isFinite(n) && n > 0) && nativeSizePt.width <= paper.widthPt + 0.01 && nativeSizePt.height <= paper.heightPt + 0.01) },
      { predicate: "measured tab count matches source", pass: !!before.tabs && before.tabs.count === parsed?.frames.length },
      { predicate: "at least one keyword has negative inset", pass: (before.tabs?.minimumInsetPx ?? Infinity) < 0 },
      { predicate: "event ink is measurable", pass: !!before.tabs?.ink },
      { predicate: "captions clear before tab fitting", pass: before.captionsClear === true },
      { predicate: "every keyword is larger than ordinarySizePx + 0.2", pass: sizes.length === before.tabs?.count && Number.isFinite(ordinarySizePx) && ordinarySizePx >= 0 && sizes.every((size) => Number.isFinite(size) && size > ordinarySizePx + 0.2) },
      { predicate: "frame topology and ownership are measurable", pass: before.frameContacts !== null }
    ];
    const retainedBoxes = fitSequenceRetainedTextBoxes(svg, source, "tabs");
    const candidate = snapshot(svg, source);
    const candidateSvg = svg.outerHTML;
    const newEventContacts = candidate.tabs?.ink?.contacts.filter((contact) => !before.tabs?.ink?.contacts.includes(contact)) ?? null;
    const newFrameContacts = candidate.frameContacts?.filter((contact) => !before.frameContacts?.includes(contact)) ?? null;
    gates.push({ predicate: "fitSequenceRetainedTextBoxes(tabs) succeeds", pass: retainedBoxes }, { predicate: "sequenceTabClearanceAdmitted(before, after, maxSize * 0.2)", pass: sequenceTabClearanceAdmitted(before.tabs, candidate.tabs, Math.max(...sizes) * 0.2) }, { predicate: "no new frame contacts", pass: newFrameContacts !== null && newFrameContacts.length === 0 }, { predicate: "captions clear after tab fitting", pass: candidate.captionsClear === true }, { predicate: "all non-tab surroundings remain exact", pass: surroundings(svg) === surroundingBefore });
    svg = restore();
    const applied = clearSequenceKeywordTab(svg, source, ordinarySizePx, paper);
    const transactionUnchanged = svg.outerHTML === original;
    const transactionMatchesCandidate = applied && svg.outerHTML === candidateSvg;
    return {
      analysisMode: "saved-svg gate replay; not a trace of public candidate construction",
      ordinarySizePx,
      paper,
      viewport,
      nativeSizePt,
      parsedFrames: parsed?.frames ?? null,
      before,
      candidate,
      gates,
      firstRejectedPredicate: gates.find((gate) => !gate.pass)?.predicate ?? null,
      newEventContacts,
      newFrameContacts,
      retainedBoxes,
      applied,
      transactionUnchanged,
      transactionMatchesCandidate,
      candidateSvg,
      transactionSvg: svg.outerHTML
    };
  });
})();
