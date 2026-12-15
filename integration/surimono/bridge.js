/** Load in the host's retained preparation world. Only drawings returned by
 * that world's Zugumi renderer are eligible for the Surimono print index. */
(() => {
  const printPixelsPerPoint = 1.25;
  const requests = new WeakMap();
  const mounted = new WeakMap();

  function failure(source, code, path, message) {
    return { ok: false, source, diagnostics: [{ code, path, message }] };
  }

  async function renderBlock(
    pre,
    { widthPx, heightPx, plannedScale = 1, request = {} },
  ) {
    const source = pre?.textContent ?? "";
    const block = pre?.parentElement;
    if (
      pre?.getRootNode?.() !== document ||
      !pre.matches(".mermaid-block > .mermaid-source")
    ) {
      return failure(
        source,
        "host.source-changed",
        "source",
        "描画対象の原稿が文書内にありません。",
      );
    }
    let paper;
    try {
      paper = globalThis.Zugumi.surimonoPaper(widthPx, heightPx, plannedScale);
    } catch {
      return failure(
        source,
        "paper.invalid",
        "paper",
        "本文の幅、高さ、予定倍率に正の有限値を指定してください。",
      );
    }
    // A list or quotation can have less space than the page column. Mirror
    // fitPages' print-width measurement before laying out Japanese lines.
    const root = document.documentElement,
      previous = root.style.cssText;
    const zoom = Number.parseFloat(getComputedStyle(root).zoom) || 1;
    root.style.width = `${widthPx / zoom}px`;
    try {
      const style = getComputedStyle(block);
      const contentWidth =
        block.clientWidth -
        (Number.parseFloat(style.paddingLeft) || 0) -
        (Number.parseFloat(style.paddingRight) || 0);
      if (!(contentWidth > 0)) {
        return failure(
          source,
          "host.unmeasurable",
          "paper.widthPt",
          "本文中の図の幅を取得できません。",
        );
      }
      // The pinned host also reserves two CSS pixels for page rounding.
      // Lay out within the space it actually gives the artwork on a full page.
      const verticalInsets = [
        style.marginTop,
        style.marginBottom,
        style.borderTopWidth,
        style.borderBottomWidth,
        style.paddingTop,
        style.paddingBottom,
      ].reduce((total, value) => total + (Number.parseFloat(value) || 0), 2);
      const contentHeight = Math.max(1, heightPx / zoom - verticalInsets);
      paper = globalThis.Zugumi.surimonoPaper(
        Math.min(widthPx, contentWidth),
        Math.min(heightPx, contentHeight),
        plannedScale,
      );
    } finally {
      root.style.cssText = previous;
    }
    // A provider can finish after the host edits the block around the PRE.
    // Do not replace an edited block merely because the source text survived.
    const originalChildren = [...block.childNodes];
    const token = {};
    requests.set(pre, token);
    const result = await globalThis.Zugumi.renderDiagram({
      allowVerticalPagination: true,
      ...request,
      source,
      paper,
    });
    if (
      requests.get(pre) !== token ||
      pre.getRootNode?.() !== document ||
      pre.parentElement !== block ||
      !pre.isConnected ||
      pre.textContent !== source ||
      block.childNodes.length !== originalChildren.length ||
      originalChildren.some((node, index) => block.childNodes[index] !== node)
    ) {
      return failure(
        source,
        "host.source-changed",
        "source",
        "描画中に原稿または対象のブロックが変更されました。",
      );
    }
    if (!result.ok) return result;
    const doc = new DOMParser().parseFromString(result.svg, "image/svg+xml");
    const canonical = doc.documentElement;
    const svg = document.importNode(canonical, true);
    for (const axis of ["width", "height"]) {
      const points = result.placement.after[`${axis}Pt`];
      // diagram-pages.js uses SVGLength.baseVal for 'natural', including for
      // clones. A CSS-only adjustment would be lost on sliced diagrams.
      svg.setAttribute(axis, String(points * printPixelsPerPoint));
    }
    svg.style.width = `${svg.getAttribute("width")}px`;
    svg.style.maxWidth = "100%";
    svg.style.height = "auto";
    block.replaceChildren(svg);
    protectNodeInk(svg);
    if (result.placement.after.heightPt > paper.heightPt) protectMarkerInk(svg);
    globalThis.surimonoCheckedDiagrams ??= new Set();
    globalThis.surimonoCheckedDiagrams.add(svg);
    globalThis.surimonoRenderedDiagrams?.add(svg);
    const attempt = { ok: true, svg, result };
    mounted.set(attempt, {
      block,
      svg,
      canonical,
      pre,
      widthPx,
      heightPx,
      proof: request.mode !== "view",
    });
    return attempt;
  }

  function inkGuard(attribute, box) {
    const guard = document.createElementNS(
      "http://www.w3.org/2000/svg",
      "rect",
    );
    for (const [key, value] of Object.entries(box))
      guard.setAttribute(key, String(value));
    guard.setAttribute("fill", "none");
    guard.setAttribute("stroke", "none");
    guard.setAttribute("aria-hidden", "true");
    guard.setAttribute(attribute, "");
    return guard;
  }

  function protectNodeInk(svg) {
    // Surimono cuts against getBoundingClientRect(), which excludes half of
    // the outline outside a shape. Extend the protected vertical interval in
    // the mounted copy only. No invisible text or duplicate label enters PDFs.
    const guards = [];
    for (const node of svg.querySelectorAll("g.node")) {
      const matrix = node.getScreenCTM();
      const stretch = minimumStretch(matrix);
      if (!(stretch > 0)) continue;
      const inverse = matrix.inverse(),
        box = node.getBBox();
      let bleed = 0;
      for (const shape of node.querySelectorAll('[data-zg-rule="node"]')) {
        const transform = shape.getScreenCTM();
        if (!transform) continue;
        const paint = getComputedStyle(shape);
        if (paint.stroke === "none") continue;
        const local = inverse.multiply(transform);
        // The y row maps a local stroke radius to its vertical projection.
        const projected =
          paint.vectorEffect === "non-scaling-stroke"
            ? 1 / stretch
            : Math.hypot(local.b, local.d);
        const join =
          paint.strokeLinejoin === "miter"
            ? Math.max(1, Number.parseFloat(paint.strokeMiterlimit) || 1)
            : 1;
        bleed = Math.max(
          bleed,
          (Number.parseFloat(paint.strokeWidth) * projected * join) / 2,
        );
      }
      if (!(bleed > 0)) continue;
      // One screen pixel beyond the geometric stroke keeps antialiasing at
      // rectangle borders out of the clipping boundary.
      const pad = bleed + 1 / stretch;
      const guard = inkGuard("data-zugumi-ink-guard", {
        x: box.x,
        y: box.y - pad,
        width: box.width,
        height: box.height + 2 * pad,
      });
      guards.push([node, guard]);
    }
    // Batch geometry reads before writes to avoid relayout per node.
    for (const [node, guard] of guards) node.append(guard);
  }

  function protectMarkerInk(svg) {
    // The host measures shapes, but an SVG path's bounds omit its markers.
    // Protect the endpoint and its rotated viewport together, so a cut can
    // cross the shaft while the complete marker remains on one page.
    const root = svg.getScreenCTM();
    const stretch = minimumStretch(root);
    if (!(stretch > 0)) return;
    const inverse = root.inverse();
    const markers = new Map();
    for (const marker of svg.querySelectorAll("marker[id]")) {
      const w = marker.markerWidth.baseVal.value;
      const h = marker.markerHeight.baseVal.value;
      const box = marker.viewBox.baseVal;
      const hasView = box.width > 0 && box.height > 0;
      const x = hasView ? box.x : 0;
      const y = hasView ? box.y : 0;
      const width = hasView ? box.width : w;
      const height = hasView ? box.height : h;
      if (!(w > 0 && h > 0 && width > 0 && height > 0)) continue;
      const dx = marker.refX.baseVal.value - x;
      const dy = marker.refY.baseVal.value - y;
      const radius = Math.hypot(
        (Math.max(Math.abs(dx), Math.abs(width - dx)) * w) / width,
        (Math.max(Math.abs(dy), Math.abs(height - dy)) * h) / height,
      );
      markers.set(`url(#${marker.id})`, {
        radius,
        usesStroke: marker.getAttribute("markerUnits") !== "userSpaceOnUse",
      });
    }
    if (!markers.size) return;
    const guards = document.createDocumentFragment();
    const spans = new Set();
    for (const edge of svg.querySelectorAll('[data-zg-rule="edge"]')) {
      if (typeof edge.getTotalLength !== "function") continue;
      const matrix = edge.getScreenCTM();
      if (!matrix) continue;
      const local = inverse.multiply(matrix);
      for (const attr of ["marker-start", "marker-end"]) {
        const marker = markers.get(edge.getAttribute(attr));
        if (!marker) continue;
        const along = attr === "marker-start" ? 0 : edge.getTotalLength();
        const point = edge.getPointAtLength(along).matrixTransform(local);
        const unit = marker.usesStroke
          ? Number.parseFloat(getComputedStyle(edge).strokeWidth)
          : 1;
        // Include a screen pixel for stroke antialiasing. A circle bounds all
        // marker orientations, including curved first and last path segments.
        const pad =
          marker.radius * unit * Math.hypot(local.b, local.d) + 1 / stretch;
        const y = point.y - pad;
        const key = `${y}/${pad}`;
        if (spans.has(key)) continue;
        spans.add(key);
        guards.append(
          inkGuard("data-zugumi-marker-guard", {
            x: point.x,
            y,
            width: 1,
            height: 2 * pad,
          }),
        );
      }
    }
    svg.append(guards);
  }

  function forget(svg) {
    const whole = svg.surimonoWhole ?? svg;
    for (const registry of [
      globalThis.surimonoCheckedDiagrams,
      globalThis.surimonoRenderedDiagrams,
    ]) {
      if (!registry) continue;
      for (const node of registry) {
        if (node === svg || node.surimonoWhole === whole) registry.delete(node);
      }
    }
  }

  function coversOriginal(strips, canonical) {
    // DOM SVGRect coordinates are single-precision. Match adjacent viewports
    // within their representation precision, including a nonzero viewBox y.
    const close = (a, b) =>
      Math.abs(a - b) <= Math.max(1, Math.abs(a), Math.abs(b)) * 2 ** -22;
    const original = canonical.viewBox.baseVal;
    let bottom = original.y;
    for (const strip of strips) {
      const box = strip.viewBox.baseVal;
      if (
        !(box.height > 0) ||
        !close(box.x, original.x) ||
        !close(box.width, original.width) ||
        !close(box.y, bottom)
      )
        return false;
      bottom = box.y + box.height;
    }
    return close(bottom, original.y + original.height);
  }

  function minimumStretch(matrix) {
    if (!matrix) return 0;
    const { a, b, c, d } = matrix;
    return Math.abs(Math.hypot(a + d, b - c) - Math.hypot(a - d, b + c)) / 2;
  }

  // A CSS viewport can keep its width while its viewBox is squeezed into a
  // fixed height. Measure the ink coordinate system in both axes. Matching
  // reference viewports account for each engine's subpixel layout grid.
  function paintedScale(strips, expectedWidth, zoom) {
    const references = strips.map((strip) => {
      const ref = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      const view = strip.viewBox.baseVal,
        width = expectedWidth / zoom;
      ref.setAttribute("viewBox", strip.getAttribute("viewBox"));
      ref.setAttribute("width", width);
      ref.setAttribute("height", (width * view.height) / view.width);
      ref.style.cssText =
        "all:initial!important;position:absolute!important;visibility:hidden!important;pointer-events:none!important;display:block!important";
      ref.style.setProperty("width", `${width}px`, "important");
      ref.style.setProperty("height", "auto", "important");
      return ref;
    });
    document.documentElement.append(...references);
    try {
      return Math.min(
        ...strips.map(
          (strip, i) =>
            minimumStretch(strip.getScreenCTM()) /
            minimumStretch(references[i].getScreenCTM()),
        ),
      );
    } finally {
      for (const ref of references) ref.remove();
    }
  }

  function finishPlacement(attempt) {
    const state = mounted.get(attempt);
    const svg = state?.svg;
    const ownsSvg = svg !== undefined && attempt.svg === svg;
    if (
      !state ||
      !ownsSvg ||
      !svg.isConnected ||
      svg.parentElement !== state.block
    ) {
      let stalePlacementReconciled = false;
      if (state && ownsSvg) {
        const origin = svg.surimonoWhole ?? svg;
        const owned = [...state.block.children].filter(
          (node) =>
            globalThis.surimonoCheckedDiagrams?.has(node) &&
            node.surimonoWhole === origin,
        );
        if (
          state.block.isConnected &&
          // A host text or comment node is not an owned diagram band.
          owned.length === state.block.childNodes.length &&
          !state.pre.isConnected
        ) {
          state.block.replaceChildren(state.pre);
        } else {
          for (const remaining of owned) remaining.remove();
        }
        forget(svg);
        // Only this bridge can retire a mounted attempt. A missing state,
        // stale diagnostic, or repeated call is not evidence of cleanup.
        stalePlacementReconciled = mounted.delete(attempt);
      }
      return {
        ...failure(
          attempt?.result?.source ?? "",
          "host.stale-placement",
          "svg",
          "配置対象の図が文書内にありません。",
        ),
        ...(stalePlacementReconciled ? { stalePlacementReconciled: true } : {}),
        strips: 0,
        additionalScale: null,
        widthsPx: [],
        heightsPx: [],
      };
    }
    const { result } = attempt;
    const { block, canonical, pre, widthPx, heightPx, proof } = state;
    const whole = svg.surimonoWhole ?? svg;
    const strips = [...block.children].filter(
      (child) =>
        child === svg ||
        (globalThis.surimonoCheckedDiagrams.has(child) &&
          child.surimonoWhole === whole),
    );
    const root = document.documentElement;
    const previous = root.style.cssText;
    const zoom = Number.parseFloat(getComputedStyle(root).zoom) || 1;
    root.style.width = `${widthPx / zoom}px`;
    let report;
    try {
      const scale = paintedScale(
        strips,
        result.placement.after.widthPt * printPixelsPerPoint,
        zoom,
      );
      const boxes = strips.map((strip) => strip.getBoundingClientRect());
      const measurable =
        Number.isFinite(scale) &&
        scale > 0 &&
        boxes.every((box) => box.width > 0 && box.height > 0);
      const check = globalThis.Zugumi.inspectPlacement(
        result.paper,
        result.placement.before,
        result.placement.samples,
        result.minimums,
        scale,
      );
      const diagnostics = check.ok
        ? []
        : check.diagnostics.filter(
            (issue) =>
              !(
                issue.code === "paper.overflow" &&
                issue.path === "paper.heightPt" &&
                strips.length > 1
              ),
          );
      if (!measurable) {
        diagnostics.push({
          code: "host.unmeasurable",
          path: "svg",
          message: "描画した図の変換倍率または実寸を取得できません。",
        });
      }
      const complete = coversOriginal(strips, canonical);
      if (!complete) {
        diagnostics.push({
          code: "host.incomplete-strips",
          path: "svg.viewBox",
          message:
            "すべての帯を合わせても、元の図の範囲を順番どおりに覆えません。",
        });
      }
      const column = root.getBoundingClientRect();
      if (
        boxes.some(
          (box) =>
            box.left < column.left - 1 / 64 ||
            box.right > column.right + 1 / 64,
        )
      ) {
        diagnostics.push({
          code: "host.strip-width",
          path: "paper.widthPt",
          message: "配置後の図または帯が本文の幅からはみ出します。",
        });
      }
      if (boxes.some((box) => box.height > heightPx + 1 / 64)) {
        diagnostics.push({
          code: "host.strip-height",
          path: "paper.heightPt",
          message: "配置後の図または帯が本文の高さに収まりません。",
        });
      }
      report = {
        ok: measurable && complete && (!proof || diagnostics.length === 0),
        source: result.source,
        strips: strips.length,
        additionalScale: measurable ? scale : null,
        widthsPx: boxes.map((box) => box.width),
        heightsPx: boxes.map((box) => box.height),
        diagnostics,
      };
    } finally {
      root.style.cssText = previous;
    }
    if (report.ok) {
      // The print DOM uses 1.25 px/pt. DiagramGeometry.anchors serializes a
      // standalone SVG in ordinary CSS units, for which 1 pt is 4/3 px.
      // All strips must refer to the same canonical drawing for a single index.
      for (const strip of strips) strip.surimonoWhole = canonical;
    } else {
      forget(svg);
      svg.replaceWith(pre);
      for (const strip of strips.slice(1)) strip.remove();
      mounted.delete(attempt);
    }
    return report;
  }

  globalThis.ZugumiSurimono = Object.freeze({ renderBlock, finishPlacement });
})();
