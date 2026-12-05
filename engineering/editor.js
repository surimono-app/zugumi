(() => {
  const $ = (id) => document.getElementById(id);
  const documents = globalThis.ZugumiCatalog.manuscripts
    .filter((item) => item.diagramType)
    .map(({ id, name, diagramType, purpose, source }) => ({
      id: id.slice("dev-".length),
      title: name,
      type: diagramType,
      purpose,
      source,
    }));
  const drafts = globalThis.ZugumiManuscriptDrafts;
  const api = globalThis.Zugumi;
  const font = globalThis.ZugumiEngineeringFont;
  const family = "Zugumi Engineering Sans";
  const repertoire = new Set(font.codepoints);
  const snapshot = new URL(location.href);
  let active,
    applied,
    ticket = 0,
    svgURL,
    sourceURL,
    sourceTimer,
    abort;
  const art = $("drawing");
  const familyReady = (async () => {
    const bytes = Uint8Array.from(atob(font.data), (c) => c.charCodeAt(0));
    const face = await new FontFace(family, bytes).load();
    document.fonts.add(face);
    return face;
  })();

  function clearGraphic() {
    art.hidden = true;
    art.removeAttribute("src");
    $("svg").hidden = true;
    $("svg").removeAttribute("href");
    $("print").disabled = true;
    $("measures").textContent = "";
    if (svgURL) URL.revokeObjectURL(svgURL);
    svgURL = undefined;
  }
  function cancel() {
    ticket++;
    abort?.abort();
    clearGraphic();
  }
  function sourceDownload() {
    clearTimeout(sourceTimer);
    if (sourceURL) URL.revokeObjectURL(sourceURL);
    sourceURL = URL.createObjectURL(
      new Blob([$("source").value], { type: "text/plain;charset=utf-8" }),
    );
    $("save-source").href = sourceURL;
    $("save-source").download = `${active.id}.mmd`;
  }
  function changes() {
    cancel();
    const stored = drafts.store(active, applied, $("source").value);
    $("status").textContent = stored
      ? "編集中。「図に反映」を押すと新しい紙面を表示します。"
      : "編集中。下書きを残すには「原稿を保存」を選んでください。";
    // Avoid allocating a complete Blob for each keypress. A click always flushes the latest text.
    clearTimeout(sourceTimer);
    sourceTimer = setTimeout(sourceDownload, 180);
  }
  function paper() {
    return $("paper").value === "A5"
      ? { width: 118, height: 180, name: "A5" }
      : { width: 180, height: 267, name: "A4" };
  }
  function zoom() {
    const box = paper(),
      level = $("zoom").value;
    $("sheet").classList.toggle("diagram-only", level === "drawing");
    $("sheet").style.width =
      level === "fit" || level === "drawing"
        ? "100%"
        : `${((box.width * 96) / 25.4) * Number(level)}px`;
    $("sheet").style.setProperty("--area-ratio", `${box.width}/${box.height}`);
    $("sheet").style.setProperty("--paper-width", `${box.width}mm`);
    $("sheet").style.setProperty("--paper-height", `${box.height}mm`);
    $("print-size").textContent = `@page{size:${box.name};margin:15mm}`;
  }
  async function draw() {
    cancel();
    const generation = ticket;
    const code = $("source").value,
      chosen = $("engine").value,
      box = paper();
    const canOrient = ["classDiagram", "stateDiagram-v2", "erDiagram"].includes(
      api.standardDiagramType(code),
    );
    $("orientation-field").hidden = !canOrient;
    $("orientation").disabled =
      chosen !== "print" || $("fit").value === "fixed";
    abort = new AbortController();
    const signal = abort.signal;
    $("status").textContent = "図を組んでいます。";
    zoom();
    try {
      await familyReady;
      if (generation !== ticket) return;
      let result;
      if (chosen === "print") {
        const hints = api.readManuscriptOptions(
          code,
          api.paperPreset(box.name),
        );
        if (!hints.ok)
          throw new Error(hints.diagnostics.map((d) => d.message).join(" "));
        const opts = hints.value.options;
        const preset = api.builtinThemes[opts.theme || "sumikei"];
        const fonts = { node: [family], edge: [family], group: [family] };
        result = await api.renderDiagram({
          source: code,
          mermaid,
          engine: "print",
          mode: "view",
          allowOverflow: true,
          theme: { ...preset, fonts },
          paper: api.paperPreset(box.name),
          paperFold:
            api.standardDiagramType(code) === "flowchart"
              ? opts.paperFold || "auto"
              : undefined,
          paperFit:
            $("fit").value === "source" ? opts.paperFit : $("fit").value,
          nativeOrientation:
            canOrient && $("orientation").value !== "source"
              ? $("orientation").value
              : undefined,
          additionalFonts: [family],
          signal,
        });
      } else
        result = await api.renderStandardDiagram({
          source: code,
          mermaid,
          fontFamily: family,
          paper: api.paperPreset(box.name),
          paperFit: $("fit").value === "source" ? undefined : $("fit").value,
          signal,
        });
      if (generation !== ticket) return;
      if (!result.ok)
        throw new Error(result.diagnostics.map((d) => d.message).join(" "));
      const xml = new DOMParser().parseFromString(result.svg, "image/svg+xml");
      const root = xml.documentElement;
      const labels = [...root.querySelectorAll("text")]
        .map((e) => e.textContent)
        .join("");
      const extra = [
        ...new Set(
          Array.from(labels).filter(
            (c) => !repertoire.has(c.codePointAt(0)) && c.trim(),
          ),
        ),
      ];
      const ns = "http://www.w3.org/2000/svg";
      const style = xml.createElementNS(ns, "style");
      style.textContent =
        '@font-face{font-family:"' +
        family +
        '";src:url(data:font/woff;base64,' +
        font.data +
        ') format("woff")}';
      const license = xml.createElementNS(ns, "metadata");
      license.textContent = font.license;
      root.prepend(style, license);
      const mm = 25.4 / 96;
      const w = result.viewBox[2] * mm,
        h = result.viewBox[3] * mm;
      const placed = result.placement?.after;
      const placementScale = placed ? api.ptToMm(placed.widthPt) / w : 1;
      const scale = Math.min(placementScale, box.width / w, box.height / h);
      root.setAttribute("width", `${(w * scale).toFixed(6)}mm`);
      root.setAttribute("height", `${(h * scale).toFixed(6)}mm`);
      const file = new Blob([new XMLSerializer().serializeToString(root)], {
        type: "image/svg+xml;charset=utf-8",
      });
      svgURL = URL.createObjectURL(file);
      art.src = svgURL;
      await art.decode();
      if (generation !== ticket) return;
      art.style.width = `${(100 * w * scale) / box.width}%`;
      art.alt = `${active.title}の編集結果`;
      art.hidden = false;
      const link = $("svg");
      link.href = svgURL;
      link.download = `${active.id}-${box.name}.svg`;
      link.hidden = false;
      $("print").disabled = false;
      const folding = result.layout?.fold;
      const lines = folding
        ? ` ／ ${folding.lanes}${folding.axis === "rows" ? "行" : "列"}`
        : "";
      const diag = (result.diagnostics || []).map((d) => d.message);
      if (extra.length)
        diag.push(
          "見本書体にない文字は閲覧端末の書体で補います（" +
            extra.slice(0, 8).join("") +
            "）。",
        );
      $("status").textContent =
        (chosen === "print"
          ? `図組 印刷向け・${result.nativeLayout?.diagramType ?? api.standardDiagramType(code)}`
          : `Mermaid 標準・${result.diagramType}`) +
        lines +
        "。" +
        diag.join(" ");
      $("measures").textContent =
        "原図 " +
        w.toFixed(1) +
        " × " +
        h.toFixed(1) +
        " mm ／ " +
        box.name +
        "本文で " +
        (100 * scale).toFixed(1) +
        "%";
      const layout = result.nativeLayout ?? result.paperLayout;
      if (layout) {
        $("measures").textContent +=
          ` ／ ${layout.profile === "compact" ? "紙面に合わせて組版" : "標準の間隔"}（${layout.considered}候補）`;
        const orientationText =
          ZugumiPaperDiagnostics.describeOrientation(layout);
        if (orientationText)
          $("measures").textContent += ` ／ ${orientationText}`;
        if (layout.overlappingLabels === null)
          $("status").textContent +=
            " ラベル数が多いため、文字領域の重なりは未計測です。";
        if (!result.nativeLayout && layout.overlappingLabels)
          $("status").textContent +=
            ` 文字領域が重なる箇所が${layout.overlappingLabels}組あります。`;
        if (!result.nativeLayout && layout.outsideLabels)
          $("status").textContent +=
            ` 外枠を越えるラベルが${layout.outsideLabels}個あります。`;
      }
      if (result.layout) {
        const ink =
          result.layout.printFit ?? api.inspectLayoutRoutes(result.layout);
        $("measures").textContent +=
          ` ／ 交差 ${ink.crossings}・曲がり ${ink.bends}`;
      }
      const naturalMinimum =
        result.layout?.printFit?.smallestTextPt ?? result.smallestTextPt;
      const finalSize = Number.isFinite(result.nativeLayout?.smallestTextPt)
        ? result.nativeLayout.smallestTextPt * (scale / placementScale)
        : naturalMinimum * scale;
      if (Number.isFinite(finalSize)) {
        $("measures").textContent +=
          ` ／ 紙面の最小文字 ${finalSize.toFixed(2)} pt`;
        if (finalSize < 7.5)
          $("status").textContent +=
            " この紙面では最小文字が7.5 ptを下回ります。";
      }
      applied = code;
      drafts.store(active, applied, code);
    } catch (error) {
      if (generation !== ticket) return;
      clearGraphic();
      $("status").textContent = String(error?.message || error);
    }
  }
  function select() {
    active = documents.find((d) => d.id === $("sample").value) || documents[0];
    const { draft, applied: last } = drafts.restore(active);
    applied = last;
    $("source").value = draft;
    $("purpose").textContent = active.purpose;
    const u = new URL(location.href);
    u.searchParams.set("sample", active.id);
    try {
      history.replaceState(history.state, "", u);
    } catch {
      /* Some local file containers limit URL changes. */
    }
    sourceDownload();
    if (draft === applied) draw();
    else changes();
  }
  for (const [type, label] of Object.entries(
    globalThis.ZugumiCatalog.diagramNames,
  )) {
    const group = document.createElement("optgroup");
    group.label = `${label} ／ ${type}`;
    for (const d of documents.filter((item) => item.type === type))
      group.append(new Option(d.title, d.id));
    if (group.children.length) $("sample").append(group);
  }
  const view = snapshot.searchParams.get("view");
  if (
    view === "figure" ||
    (view !== "paper" && matchMedia("(max-width: 750px)").matches)
  )
    $("zoom").value = "drawing";
  const first = snapshot.searchParams.get("sample");
  if (documents.some((d) => d.id === first)) $("sample").value = first;
  if (snapshot.searchParams.get("paper") === "A5") $("paper").value = "A5";
  if (snapshot.searchParams.get("engine") === "standard")
    $("engine").value = "standard";
  if (["auto", "fixed"].includes(snapshot.searchParams.get("fit")))
    $("fit").value = snapshot.searchParams.get("fit");
  if (["auto", "preserve"].includes(snapshot.searchParams.get("orientation")))
    $("orientation").value = snapshot.searchParams.get("orientation");
  function outputSetting() {
    const u = new URL(location.href);
    u.searchParams.set("paper", $("paper").value);
    u.searchParams.set("engine", $("engine").value);
    u.searchParams.set("fit", $("fit").value);
    u.searchParams.set("orientation", $("orientation").value);
    try {
      history.replaceState(history.state, "", u);
    } catch {
      /* File URLs may be read-only. */
    }
    if ($("source").value === applied) draw();
    else {
      zoom();
      changes();
    }
  }
  $("sample").addEventListener("change", select);
  $("source").addEventListener("input", changes);
  $("apply").addEventListener("click", draw);
  $("save-source").addEventListener("click", sourceDownload);
  $("engine").addEventListener("change", outputSetting);
  $("paper").addEventListener("change", outputSetting);
  $("fit").addEventListener("change", outputSetting);
  $("orientation").addEventListener("change", outputSetting);
  $("zoom").addEventListener("change", zoom);
  $("print").addEventListener("click", () => window.print());
  window.addEventListener("pagehide", (event) => {
    if (event.persisted) return;
    cancel();
    clearTimeout(sourceTimer);
    if (sourceURL) URL.revokeObjectURL(sourceURL);
  });
  select();
})();
