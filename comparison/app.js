(() => {
  const $ = (id) => document.getElementById(id);
  const api = globalThis.Zugumi;
  const catalog = globalThis.ZugumiCatalog;
  const sourcePicker = $("manuscript");
  const themePicker = $("theme");
  const enginePicker = $("engine");
  const modePicker = $("mode");
  const foldPicker = $("paper-fold");
  const foldElongated = $("fold-elongated");
  const foldStyle = $("fold-style"),
    foldLanes = $("fold-lanes");
  const styleNames = { snake: "蛇行", return: "先頭へ戻る" };
  const loupe = $("loupe");
  let inspected;
  const sheets = [...["A4", "A5"]].map((size) => {
    const section =
      $("sheet-template").content.cloneNode(true).firstElementChild;
    section.dataset.size = size;
    const [width, height] = size === "A4" ? [210, 297] : [148, 210];
    section.querySelector("h2").textContent = size;
    section.querySelector(".area-spec").textContent =
      `本文 ${width - 30} × ${height - 30} mm`;
    const paper = section.querySelector(".paper");
    paper.style.width = `${width}mm`;
    paper.style.height = `${height}mm`;
    section.querySelector(".folio i").textContent = size;
    $("papers").append(section);
    return { size, width, height, section, paper, url: null };
  });

  function resizeSheets() {
    const available = sheets.map((s) => s.section.clientWidth);
    const commonScale = Math.min(
      1,
      ...sheets.map((s, i) => available[i] / ((s.width * 96) / 25.4)),
    );
    const fitEach =
      matchMedia("(max-width: 690px)").matches && !$("same-scale").checked;
    for (const { paper, section, width, height } of sheets) {
      const scale = fitEach
        ? Math.min(1, section.clientWidth / ((width * 96) / 25.4))
        : commonScale;
      section.style.setProperty(
        "--display-paper-width",
        `${((width * 96) / 25.4) * scale}px`,
      );
      paper.style.setProperty("--preview-scale", String(scale));
      section
        .querySelector(".stage")
        .style.setProperty(
          "--stage-height",
          `${((height * 96) / 25.4) * scale}px`,
        );
    }
  }
  // Both columns derive their width from the viewport. Observing the entire
  // grid also responds to paper height changes while drawing, which can cause
  // a ResizeObserver feedback notification in WebKit.
  $("same-scale").addEventListener("change", resizeSheets);
  let resizeFrame = 0;
  window.addEventListener("resize", () => {
    if (resizeFrame) return;
    resizeFrame = requestAnimationFrame(() => {
      resizeFrame = 0;
      resizeSheets();
      resizeLoupe();
    });
  });
  if (!api || !catalog || typeof globalThis.ZugumiEditor !== "function") {
    $("status").textContent =
      "比較画面を読み込めません。ZIP全体を展開して comparison/index.html を開いてください。ソースから使う場合はプロジェクト直下で bun run build を実行してください。";
    return;
  }
  const typeLabels = catalog.diagramNames;
  const developmentGroups = new Map();
  for (const { id, name, diagramType } of catalog.manuscripts) {
    if (!diagramType) {
      sourcePicker.add(new Option(name, id));
      continue;
    }
    if (!developmentGroups.has(diagramType)) {
      const group = document.createElement("optgroup");
      group.label = `開発図 ／ ${typeLabels[diagramType] ?? diagramType}`;
      sourcePicker.append(group);
      developmentGroups.set(diagramType, group);
    }
    developmentGroups.get(diagramType).append(new Option(name, id));
  }
  // Keep the everyday menu short. Opening a case or importing its saved
  // settings reveals the full collection in the current workbench.
  const coverage = catalog.coverage ?? [];
  function revealManuscript(id) {
    if (
      sourcePicker.querySelector("[data-coverage]") ||
      !coverage.some((m) => m.id === id)
    )
      return;
    const group = document.createElement("optgroup");
    group.dataset.coverage = "";
    group.label = "検証原稿";
    for (const item of coverage) group.append(new Option(item.name, item.id));
    sourcePicker.append(group);
  }
  const extraThemes = [
    ["aizuri", "藍摺"],
    ["wakaba", "若葉"],
    ["benigara", "弁柄"],
    ["senmei", "鮮明"],
  ];
  const externalOption = themePicker.querySelector('option[value="shiokaze"]');
  for (const [id, name] of extraThemes) {
    if (Object.hasOwn(api.builtinThemes, id))
      themePicker.add(new Option(name, id), externalOption);
  }
  const viewChoices = [...document.querySelectorAll('input[name="art-view"]')];
  function displayUrl(sheet) {
    if (sheet.displayArtwork && !sheet.displayUrl)
      sheet.displayUrl = URL.createObjectURL(
        new Blob([sheet.displayArtwork()], { type: "image/svg+xml" }),
      );
    return sheet.displayUrl ?? sheet.url;
  }
  function showFigure(sheet) {
    const figure = sheet.section.querySelector(".figure-stage img");
    if (sheet.url && !figure.hasAttribute("src"))
      figure.src = displayUrl(sheet);
  }
  function selectView(search) {
    const param = new URLSearchParams(search).get("view");
    const view = ["figure", "paper"].includes(param)
      ? param
      : matchMedia("(max-width: 690px)").matches
        ? "figure"
        : "paper";
    document.body.dataset.artView = view;
    for (const radio of viewChoices) radio.checked = radio.value === view;
    if (view === "figure") sheets.forEach(showFigure);
    resizeSheets();
  }
  selectView(location.search);
  for (const radio of viewChoices) {
    radio.addEventListener("change", () => {
      const url = new URL(location.href);
      url.searchParams.set("view", radio.value);
      try {
        history.pushState(history.state, "", url);
      } catch {
        // Local file viewers can restrict history writes.
      }
      selectView(url.search);
    });
  }
  window.addEventListener("popstate", () => selectView(location.search));
  sourcePicker.addEventListener("change", () => {
    const url = new URL(location.href);
    const key = sourcePicker.value;
    url.searchParams.delete("sample");
    url.searchParams.delete("manuscript");
    if (key.startsWith("dev-")) url.searchParams.set("sample", key.slice(4));
    else url.searchParams.set("manuscript", key);
    try {
      history.replaceState(history.state, "", url);
    } catch {
      // Comparison remains usable in local file viewers with read-only URLs.
    }
  });
  const params = new URLSearchParams(location.search);
  let firstPaper = ["A4", "A5"].includes(params.get("focusPaper"))
    ? params.get("focusPaper")
    : params.get("view") === "figure"
      ? "A4"
      : undefined;
  const initialManuscript =
    globalThis.ZugumiManuscriptDrafts.selection ||
    params.get("manuscript") ||
    (params.has("sample") ? `dev-${params.get("sample")}` : undefined);
  revealManuscript(initialManuscript);
  for (const control of [
    sourcePicker,
    themePicker,
    enginePicker,
    modePicker,
    foldPicker,
  ]) {
    const value =
      control === sourcePicker
        ? initialManuscript
        : params.get(control === foldPicker ? "paperFold" : control.id);
    if ([...control.options].some((option) => option.value === value))
      control.value = value;
  }
  if (params.get("paperFit") === "fixed") $("paper-fit").value = "fixed";
  if (params.get("nativeOrientation") === "auto")
    $("native-orientation").value = "auto";
  foldStyle.value = ["auto", "snake", "return"].includes(
    params.get("paperFoldStyle"),
  )
    ? params.get("paperFoldStyle")
    : "return";
  if (
    [...foldLanes.options].some((o) => o.value === params.get("paperFoldLanes"))
  ) {
    foldLanes.value = params.get("paperFoldLanes");
    if (foldPicker.value !== "off") foldPicker.value = "manual";
  }
  foldElongated.checked = params.get("paperFoldWhen") === "elongated";
  $("build-version").textContent = `v${api.version}`;
  const routeMeter = globalThis.ZugumiRouteMeter(resizeLoupe);
  let controller;
  const preview = globalThis.ZugumiPreviewFonts;
  const fontName = (name) => preview?.familyName(name) ?? name;
  const fontControls = globalThis.ZugumiFontControls(() => {
    editor.invalidateImport();
    requestRedraw();
  });
  const editor = globalThis.ZugumiEditor({
    fontControls,
    manuscripts: [...catalog.manuscripts, ...coverage],
    revealManuscript,
    sourcePicker,
    themePicker,
    enginePicker,
    modePicker,
    requestRedraw,
  });
  const round = (n) => Number(n.toFixed(2)).toString();
  const mm = (pt) => round(api.ptToMm(pt));
  function resizeLoupe() {
    if (!loupe.open || !inspected) return;
    const stage = $("loupe-stage");
    const style = getComputedStyle(stage);
    const roomWidth =
      stage.clientWidth -
      parseFloat(style.paddingLeft) -
      parseFloat(style.paddingRight);
    const roomHeight =
      stage.clientHeight -
      parseFloat(style.paddingTop) -
      parseFloat(style.paddingBottom);
    const width = (inspected.widthPt * 96) / 72;
    const height = (inspected.heightPt * 96) / 72;
    const zoom = $("zoom-level").value;
    const factor =
      zoom === "fit"
        ? Math.min(roomWidth / width, roomHeight / height)
        : zoom === "width"
          ? roomWidth / width
          : Number(zoom) / 100;
    $("loupe-canvas").style.width =
      `${Math.max(1, Math.floor(width * factor))}px`;
    routeMeter.reveal();
  }
  function openLoupe(sheet) {
    if (
      !sheet.url ||
      !sheet.geometry ||
      editor.hasPendingHeight() ||
      editor.state().draft !== editor.state().applied
    )
      return;
    const save = sheet.section.querySelector(".save");
    inspected = sheet.geometry;
    $("loupe-title").textContent =
      `${sheet.size} の図　${sheet.section.querySelector(".running span").textContent}`;
    $("loupe-image").alt = $("loupe-title").textContent;
    $("loupe-image").src = displayUrl(sheet);
    $("loupe-info").textContent =
      `配置寸法 ${mm(inspected.widthPt)} × ${mm(inspected.heightPt)} mm　100%はCSS上の原寸です。` +
      (inspected.layout && inspected.sheetScale < 0.99999
        ? ` 接続線は紙面の縮小（${round(inspected.sheetScale * 100)}%）後の寸法です。`
        : "");
    $("loupe-save").href = sheet.url;
    $("loupe-save").download = save.download;
    $("zoom-level").value = matchMedia("(max-width: 690px)").matches
      ? "width"
      : "fit";
    routeMeter.setChart(inspected);
    loupe.showModal();
    resizeLoupe();
    $("loupe-stage").scrollTo(0, 0);
  }
  $("zoom-level").addEventListener("change", resizeLoupe);
  $("close-loupe").addEventListener("click", () => loupe.close());
  loupe.addEventListener("close", () => {
    if (loupe.open) return;
    inspected = undefined;
    routeMeter.setChart(undefined);
    $("loupe-image").removeAttribute("src");
    $("loupe-save").removeAttribute("href");
    $("loupe-save").removeAttribute("download");
  });
  function statusItems(parent, diagnostics) {
    parent.replaceChildren();
    if (!diagnostics.length) return;
    const details = document.createElement("details"),
      summary = document.createElement("summary"),
      list = document.createElement("ul");
    summary.textContent = `診断 ${diagnostics.length} 件`;
    for (const d of diagnostics) {
      const li = document.createElement("li");
      li.dataset.code = d.code;
      li.textContent = `${d.path} — ${d.message}`;
      list.append(li);
    }
    details.append(summary, list);
    parent.append(details);
  }
  function beginSheet(sheet, entry, themeName, engineName) {
    const { section, paper, width, height, size } = sheet;
    const cap = editor.heightLimit(size);
    section.querySelector(".area-spec").textContent =
      `本文 ${width - 30} × ${height - 30} mm` +
      (cap === undefined ? "" : `　図の上限 ${cap} mm`);
    const save = section.querySelector(".save");
    section.classList.remove("proof-rejected", "view-rejected");
    section.querySelector(".proof-help").hidden = true;
    section.querySelector(".reference-slot").replaceChildren();
    save.hidden = true;
    section.querySelector(".inspect-svg").hidden = true;
    sheet.geometry = undefined;
    save.removeAttribute("href");
    save.removeAttribute("download");
    section.querySelector(".figure-stage img").removeAttribute("src");
    sheet.displayArtwork = undefined;
    if (sheet.displayUrl) {
      URL.revokeObjectURL(sheet.displayUrl);
      sheet.displayUrl = null;
    }
    if (sheet.url) {
      URL.revokeObjectURL(sheet.url);
      sheet.url = null;
    }
    const drawing = paper.querySelector(".drawing");
    drawing.replaceChildren();
    drawing.removeAttribute("style");
    section.querySelector(".dimensions").textContent = "";
    section.querySelector(".font-info").textContent = "";
    section.querySelector(".diagnostics").replaceChildren();
    section.querySelector(".running span").textContent = entry.name;
    section.querySelector(".running em").textContent = themeName;
    section.querySelector(".folio span").textContent = engineName;
  }
  function showFailureHelp(sheet, entry, message, mode, engine, theme) {
    const panel = sheet.section.querySelector(".proof-help");
    const proof = mode === "proof";
    sheet.section.classList.add(proof ? "proof-rejected" : "view-rejected");
    panel.querySelector(".proof-headline").textContent = proof
      ? "校正結果は未生成"
      : "閲覧用の図を生成できません";
    panel.querySelector(".show-view").textContent = proof
      ? "この原稿を閲覧モードで表示"
      : "原稿を編集";
    panel.hidden = false;
    panel.querySelector(".proof-reason").textContent = message;
    if (
      !proof ||
      entry.id !== "field-notes" ||
      !["sumikei", "shoseki", "chohyo", "shiokaze"].includes(theme) ||
      editor.heightLimit(sheet.size) !== undefined ||
      (engine === "print" && foldPicker.value !== "off") ||
      fontControls.choice() !== "theme" ||
      Object.keys(editor.appearanceOptions()).length
    )
      return;
    const figure = document.createElement("figure");
    const caption = document.createElement("figcaption");
    const image = document.createElement("img");
    const label = `${enginePicker.selectedOptions[0].text}・${themePicker.selectedOptions[0].text}・${sheet.size}`;
    caption.textContent = `参考見本（固定PNG）　${label}`;
    image.alt = `${entry.name}を${label}で組んだ参考見本`;
    figure.hidden = true;
    image.onload = () => {
      figure.hidden = false;
    };
    image.onerror = () => {
      figure.remove();
    };
    figure.append(caption, image);
    panel.querySelector(".reference-slot").append(figure);
    image.src = `../evidence/specimens/${engine}-${theme}-${sheet.size.toLowerCase()}.png`;
  }
  function mount(sheet, entry, result, mode, engine, theme, foldingEnabled) {
    const { section, paper, width, height } = sheet;
    const drawing = paper.querySelector(".drawing"),
      save = section.querySelector(".save");
    statusItems(section.querySelector(".diagnostics"), result.diagnostics);
    if (result.ok) {
      const natural = result.placement.after;
      const svg = new DOMParser().parseFromString(
        result.svg,
        "image/svg+xml",
      ).documentElement;
      drawing.append(document.importNode(svg, true));
      const factor = Math.min(
        1,
        ((width - 30) * 72) / 25.4 / natural.widthPt,
        api.mmToPt(editor.heightLimit(sheet.size) ?? height - 30) /
          natural.heightPt,
      );
      drawing.style.transform = `translateX(-50%) scale(${factor})`;
      section.querySelector(".dimensions").textContent =
        `配置寸法 ${mm(natural.widthPt)} × ${mm(natural.heightPt)} mm　` +
        (factor < 0.99999
          ? `全体見本は ${round(factor * 100)}% に縮小`
          : "本文領域内・追加縮小なし");
      if (result.nativeLayout) {
        const { diagramType, profile, considered } = result.nativeLayout;
        const label =
          profile === "compact" ? "紙面に合わせた配置" : "標準の間隔";
        section
          .querySelector(".dimensions")
          .append(
            `　${typeLabels[diagramType] ?? diagramType} ／ ${label}（${considered}候補）`,
          );
        const orientationText = ZugumiPaperDiagnostics.describeOrientation(
          result.nativeLayout,
        );
        if (orientationText)
          section.querySelector(".dimensions").append(` ／ ${orientationText}`);
      }
      if (result.layout && result.engine === "print" && foldingEnabled) {
        const fold = result.layout?.fold;
        const frames = result.layout?.frameArrangement;
        const components = result.layout?.componentArrangement;
        const exactFailed = result.diagnostics.find(
          (d) => d.code === "paper-fold-unavailable",
        );
        const detail = fold
          ? `${fold.lanes}${fold.axis === "rows" ? "行" : "列"}に折り返し（${styleNames[fold.style] || "蛇行"}）${fold.branchBlocks ? `（分岐 ${fold.branchBlocks} か所）` : ""}${fold.cycleBlocks ? `（循環 ${fold.cycleBlocks} 区間）` : ""}`
          : components
            ? `${components.components}個の独立した工程列を${components.lanes}${components.axis === "rows" ? "行" : "列"}に配置`
            : frames
              ? `独立した${frames.frames}枠を${frames.lanes}${frames.axis === "rows" ? "行" : "列"}に配置`
              : exactFailed
                ? `指定${exactFailed.expected}段は不成立・通常配置を表示`
                : result.fits
                  ? "折り返しなし（通常配置で本文内）"
                  : "折り返しで収まる候補がなく、通常配置を表示";
        section.querySelector(".dimensions").append(`　${detail}`);
      }
      section.querySelector(".font-info").textContent =
        `本文 ${fontName(result.fonts.node)}　見出し ${fontName(result.fonts.group)}`;
      const nodePt = Number.isFinite(result.nativeLayout?.smallestTextPt)
        ? `紙面の最小文字 ${round(result.nativeLayout.smallestTextPt * factor)} pt`
        : ZugumiPaperDiagnostics.printedNodeSize(result);
      if (nodePt) section.querySelector(".font-info").append(`　${nodePt}`);
      const exportFonts = globalThis.ZugumiPreviewFonts?.exportFonts(
        svg,
        result.fonts,
      );
      if (exportFonts) {
        const notes = [];
        if (exportFonts.embedded.length)
          notes.push(
            `SVGに埋込　${exportFonts.embedded.map(fontName).join("、")}`,
          );
        if (exportFonts.local.length)
          notes.push(
            `開く端末に必要　${exportFonts.local.map(fontName).join("、")}`,
          );
        section
          .querySelector(".font-info")
          .append(document.createElement("br"), notes.join("　／　"));
      }
      const standalone =
        globalThis.ZugumiPreviewFonts?.standalone(
          result.svg,
          result.fonts,
          svg,
          exportFonts,
        ) ?? result.svg;
      sheet.url = URL.createObjectURL(
        new Blob([standalone], { type: "image/svg+xml" }),
      );
      if (
        fontControls.choice() === "file" &&
        exportFonts?.local.some((f) => fontName(f) !== f)
      ) {
        sheet.displayArtwork = () =>
          preview.displaySvg(result.svg, result.fonts, svg);
      }
      const figure = section.querySelector(".figure-stage img");
      figure.alt = `${entry.name}（${sheet.size}の組版）`;
      if (document.body.dataset.artView === "figure") showFigure(sheet);
      save.href = sheet.url;
      save.download = `${entry.id}-${result.engine}-${result.theme.id}${editor.appearanceSuffix(sheet.size)}-${sheet.size}.svg`;
      save.hidden = false;
      sheet.geometry = {
        ...natural,
        sheetScale: factor,
        viewBox: result.viewBox,
        layout: result.engine === "print" ? result.layout : undefined,
      };
      section.querySelector(".inspect-svg").hidden = false;
    } else {
      drawing.style.cssText = "position:static;width:100%";
      const why = document.createElement("div");
      why.className = "failure";
      // Earlier rendering stages may report a tolerated substitution before the blocking diagnostic.
      const paperFailure =
        mode === "proof" &&
        result.diagnostics.find(
          (d) =>
            d.code === "paper.overflow" || d.code === "paper.below-minimum",
        );
      const reason = paperFailure || result.diagnostics.at(-1);
      why.dataset.code = reason?.code ?? "";
      if (
        reason?.code === "paper.overflow" &&
        typeof reason.actual === "number"
      ) {
        why.dataset.requiredPt = String(reason.actual);
        why.dataset.dimension = reason.path;
      }
      why.textContent = reason?.message ?? "描画できませんでした。";
      if (
        reason?.code === "paper.overflow" &&
        reason.path === "paper.heightPt" &&
        editor.heightLimit(sheet.size) !== undefined
      ) {
        const requiredMm = Math.ceil(api.ptToMm(reason.actual) * 10) / 10;
        why.textContent = `指定した高さは ${editor.heightLimit(sheet.size)} mmです。この配置の高さは ${requiredMm} mmです。`;
      }
      if (
        reason?.code === "paper.overflow" &&
        engine === "print" &&
        foldingEnabled
      ) {
        why.textContent +=
          " この折り返し条件で本文に収まる配置を見つけられませんでした。";
      }
      if (reason?.code === "font.glyph-missing") {
        const missing =
          globalThis.ZugumiPreviewFonts?.missingCharacters(
            reason.expected,
            reason.location || "",
          ) || [];
        if (missing.length) {
          const points = missing
            .slice(0, 4)
            .map((value) => `U+${value.toString(16).toUpperCase()}`)
            .join("、");
          why.textContent += ` 同梱書体の収録範囲外です（${points}）。「図の書体」で「手元の書体ファイル」を選び、該当する文字を含む書体を指定してください。`;
        }
      }
      drawing.append(why);
      showFailureHelp(sheet, entry, why.textContent, mode, engine, theme);
      section.querySelector(".dimensions").textContent =
        "この条件ではSVGを生成できません。";
    }
  }

  async function redraw() {
    controller?.abort();
    const active = new AbortController();
    controller = active;
    if (loupe.open) loupe.close();
    const { sample, applied } = editor.state();
    const entry =
      applied === sample.source
        ? sample
        : {
            id: `${sample.id}-edited`,
            name: `${sample.name}（編集稿）`,
            source: applied,
          };
    editor.syncDraft();
    const parsed = api.readManuscriptOptions(entry.source);
    const useSource = $("manuscript-options").checked;
    const hints = parsed.ok && useSource ? parsed.value.options : {};
    const hasHints =
      !parsed.ok ||
      Object.keys(parsed.value.options).length > 0 ||
      Boolean(parsed.value.rules?.length);
    $("manuscript-option-field").hidden = !hasHints;
    const summary = parsed.ok
      ? ZugumiPaperDiagnostics.describeManuscript(parsed.value)
      : parsed.diagnostics[0].message;
    $("manuscript-option-summary").textContent = hasHints
      ? (useSource ? "原稿の指定　" : "画面の設定を使用中。原稿の指定　") +
        summary
      : "";
    const { authoredField, foldMode, resolveFold } = ZugumiPaperDiagnostics;
    authoredField(themePicker, hints.theme);
    for (const [id, key] of [
      ["rule-pt", "rulePt"],
      ["padding-pt", "paddingPt"],
      ["node-fill", "nodeFill"],
      ["edge-finish", "edgeFinish"],
    ])
      authoredField(
        $(id),
        hints.appearance?.[key],
        false,
        ["paddingPt", "rulePt"].includes(key) ? " pt" : "",
      );
    const appearance = { ...editor.appearanceOptions(), ...hints.appearance };
    const adjustments = Object.keys(appearance).length;
    $("reset-appearance").disabled = adjustments === 0;
    const themeId = hints.theme || themePicker.value;
    const theme =
      themeId === "shiokaze" ? catalog.external : api.builtinThemes[themeId];
    const diagramType = api.standardDiagramType(entry.source);
    const native = diagramType !== undefined && diagramType !== "flowchart";
    const beautiful = enginePicker.querySelector('option[value="beautiful"]');
    beautiful.disabled = native;
    if (native && enginePicker.value === "beautiful") {
      enginePicker.value = "print";
      editor.saveSettings();
    }
    const engine = enginePicker.value,
      mode = modePicker.value;
    const print = engine === "print",
      canFold = print && !native;
    authoredField($("paper-fit"), print ? hints.paperFit : undefined, !print);
    const canOrient = ["classDiagram", "stateDiagram-v2", "erDiagram"].includes(
      diagramType,
    );
    $("native-orientation-field").hidden = !canOrient;
    authoredField(
      $("native-orientation"),
      print ? hints.nativeOrientation : undefined,
      !print ||
        !canOrient ||
        (hints.paperFit || $("paper-fit").value) === "fixed",
    );
    $("fit-help").hidden =
      engine !== "print" || (hints.paperFit || $("paper-fit").value) !== "auto";
    $("fit-help").textContent = native
      ? canOrient
        ? "原稿の向きを維持するか、縦横を比較するかを選べます。接続と文字を保ち、幅・高さ・文字寸法を比べて配置します。採用した向きと最小文字を各用紙の下に表示します。"
        : "この図種の並びを保ち、用紙の幅と高さに合わせて配置します。選んだ配置と、紙面に収めた後の最小文字を各用紙の下に表示します。"
      : "紙面に合わせて調整すると、狭い本文では工程名の改行と文字寸法を検討します。校正後の工程名の大きさを各用紙の下で確認できます。";
    $("fit-label").textContent = native ? "紙面への調整" : "文字と改行";
    foldPicker.closest("label").hidden = native;
    const selectedFold = foldMode(hints, foldPicker.value);
    const manual = selectedFold === "manual";
    authoredField(
      foldPicker,
      canFold && hints.paperFold ? selectedFold : undefined,
      !canFold,
    );
    authoredField(
      foldStyle,
      canFold ? hints.paperFoldStyle : undefined,
      !canFold,
    );
    authoredField(
      foldLanes,
      canFold ? hints.paperFoldLanes : undefined,
      !canFold,
    );
    $("fold-style-field").hidden = !canFold || selectedFold === "off";
    $("fold-lanes-field").hidden = !canFold || !manual;
    $("fold-extra").hidden =
      !canFold ||
      hints.paperFoldWhen !== undefined ||
      !["linear", "branches"].includes(selectedFold);
    const foldHelp = $("fold-help");
    foldHelp.hidden = canFold && selectedFold === "off";
    foldHelp.textContent = native
      ? `紙面の折り返しはフローチャート用です。${typeLabels[diagramType] ?? diagramType}では元の記法の配置を使います。`
      : !print
        ? "紙面の折り返しは「Zugumi 印刷向け」で選択できます。"
        : manual
          ? "縦に進む原稿は列、横に進む原稿は行に分けます。指定数で本文に収まらない場合は診断を表示します。"
          : selectedFold === "auto"
            ? "本文幅・高さに合わせて通常配置と折り返しを選びます。折り返した後の読み順も指定できます。"
            : ((hints.paperFoldWhen ??
                (foldElongated.checked ? "elongated" : "overflow")) ===
              "elongated"
                ? "本文に収まっても縦や横に細長く偏る図で、折り返しを試します。"
                : "本文を超える図で折り返しを試します。") +
              (selectedFold === "branches"
                ? " 分岐から合流までは同じ列・行にまとめます。"
                : "");
    const themeName = [...themePicker.options].find(
        (o) => o.value === themeId,
      ).text,
      engineName = enginePicker.selectedOptions[0].text;
    const revisions = {
      mermaid: "12.2.0",
      beautiful: "1.1.3",
      print: api.version,
    };
    $("source").textContent = entry.source;
    $("status").textContent = "組版中…";
    $("papers").setAttribute("aria-busy", "true");
    for (const sheet of sheets) beginSheet(sheet, entry, themeName, engineName);
    const foldControls = {
      mode: foldPicker.value,
      style: foldStyle.value,
      lanes: Number(foldLanes.value),
      when: foldElongated.checked ? "elongated" : "overflow",
    };
    const fontOptions = await fontControls.options(theme);
    if (active.signal.aborted) return;
    const requests = sheets.map(({ size }) => {
      const paper = {
        ...api.paperPreset(size),
        ...(editor.heightLimit(size) === undefined
          ? {}
          : { heightPt: api.mmToPt(editor.heightLimit(size)) }),
      };
      const scoped =
        useSource && parsed.ok && parsed.value.rules?.length
          ? api.readManuscriptOptions(entry.source, paper)
          : undefined;
      const localHints = scoped?.ok ? scoped.value.options : hints;
      const foldRequest = canFold
        ? resolveFold(localHints, foldControls)
        : native && print
          ? {}
          : { paperFold: "off" };
      return {
        source: entry.source,
        theme,
        appearance,
        engine,
        mode,
        useManuscriptOptions: useSource,
        ...foldRequest,
        paperFit: localHints.paperFit || $("paper-fit").value,
        nativeOrientation:
          print && canOrient
            ? localHints.nativeOrientation || $("native-orientation").value
            : undefined,
        minFontSizePt: localHints.minFontSizePt,
        fillPaperHeight: canFold && editor.heightLimit(size) !== undefined,
        paper,
        mermaid: globalThis.mermaid,
        ...fontOptions,
        allowFontFallback: true,
        allowOverflow: true,
        allowThemeDifferences: [
          "groupHeader",
          "sizes.paddingPt",
          "sizes.edgePaddingPt",
          "colors.band",
          "colors.accent",
        ],
        signal: active.signal,
      };
    });
    const settled = await Promise.allSettled(
      requests.map((req) => api.renderDiagram(req)),
    );
    if (active.signal.aborted) return;
    const results = settled.map((outcome) => {
      if (outcome.status === "fulfilled") return outcome.value;
      return {
        ok: false,
        diagnostics: [
          {
            path: "render",
            message: outcome.reason?.message ?? "描画できませんでした。",
          },
        ],
      };
    });
    for (const [i, sheet] of sheets.entries()) {
      mount(
        sheet,
        entry,
        results[i],
        mode,
        engine,
        theme.id,
        canFold && requests[i].paperFold !== "off",
      );
      ZugumiPaperDiagnostics.showTrials(
        sheet.section.querySelector(".diagnostics"),
        results[i],
      );
      if (!native)
        ZugumiPaperDiagnostics.offer(
          sheet.section.querySelector(".diagnostics"),
          api,
          requests[i],
          results[i],
          () => !active.signal.aborted,
        );
    }
    const ok = results.filter((r) => r.ok).length;
    const folding =
      canFold && requests.some((r) => r.paperFold !== "off")
        ? results
            .map((result, index) => {
              const fold = result.layout?.fold;
              const applied = fold
                ? `${fold.lanes}${fold.axis === "rows" ? "行" : "列"}`
                : result.layout?.componentArrangement
                  ? "独立した工程列を再配置"
                  : result.layout?.frameArrangement
                    ? "独立枠を再配置"
                    : result.diagnostics.some(
                          (d) => d.code === "paper-fold-unavailable",
                        )
                      ? `指定${requests[index].paperFoldLanes}段は不成立`
                      : result.ok
                        ? "通常配置"
                        : "未生成";
              return `${sheets[index].size} ${applied}`;
            })
            .join("、")
        : "";
    $("status").textContent =
      `${engineName} ${revisions[engine]}　／　${themeName} ${theme.version}${adjustments ? `（調整 ${adjustments} 項目）` : ""}　／　${ok} 枚のSVGを生成${folding ? `　／　${folding}` : ""}`;
    $("papers").setAttribute("aria-busy", "false");
    resizeSheets();
    if (firstPaper) {
      sheets
        .find((item) => item.size === firstPaper)
        ?.section.scrollIntoView({ block: "start" });
      firstPaper = undefined;
    }
  }
  for (const sheet of sheets) {
    const { section } = sheet;
    section
      .querySelector(".inspect-svg")
      .addEventListener("click", () => openLoupe(sheet));
    section.querySelector(".show-view").addEventListener("click", () => {
      if (modePicker.value === "view") {
        if ($("editor-panel").hidden) $("open-editor").click();
        $("draft").focus();
        return;
      }
      modePicker.value = "view";
      modePicker.dispatchEvent(new Event("change", { bubbles: true }));
      modePicker.focus();
    });
  }
  function requestRedraw() {
    editor.saveSettings();
    const render = redraw();
    const owner = controller;
    render.catch((error) => {
      if (owner !== controller) return;
      $("status").textContent = error.message;
      $("papers").setAttribute("aria-busy", "false");
    });
  }
  $("controls").addEventListener("change", () => {
    editor.invalidateImport();
    requestRedraw();
  });
  requestRedraw();
})();
