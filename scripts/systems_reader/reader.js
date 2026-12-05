(() => {
  const docs = globalThis.ZugumiSystemCases;
  const proofs = new Map(
    globalThis.ZugumiSystemMeasurements.map((r) => [r.id, r]),
  );
  const groups = {
    architecture: "アーキテクチャ",
    interaction: "相互作用・API",
    domain: "ドメインモデル",
    data: "データ設計・移行",
    review: "プルリクエスト",
    operations: "リリース・運用",
  };
  const types = {
    flowchart: "フローチャート",
    sequenceDiagram: "シーケンス図",
    classDiagram: "クラス図",
    "stateDiagram-v2": "状態図",
    erDiagram: "ER図",
    gitGraph: "Gitグラフ",
    "architecture-beta": "配置構成図",
    C4Context: "C4コンテキスト図",
  };
  const $ = (id) => document.getElementById(id);
  const paperControls = [...document.querySelectorAll('input[name="paper"]')];
  const ids = new Map(docs.map((r, index) => [r.id, index]));
  function options(el, pairs, active) {
    el.replaceChildren(...pairs.map(([key, label]) => new Option(label, key)));
    el.value = active;
    if (el.selectedIndex === -1) el.selectedIndex = 0;
  }
  options($("category"), [["", "すべての用途"], ...Object.entries(groups)], "");
  const start = "site-topology";
  let state, browsing;
  const initial = () => {
    const url = new URL(location.href);
    const p = url.searchParams;
    return {
      category: Object.hasOwn(groups, p.get("category"))
        ? p.get("category")
        : "",
      type: Object.hasOwn(types, p.get("type")) ? p.get("type") : "",
      sample: ids.has(p.get("sample")) ? p.get("sample") : start,
      paper: p.get("paper") === "A4" ? "A4" : "A5",
      renderer: p.get("renderer") === "standard" ? "standard" : "print",
    };
  };
  function here(next) {
    const u = new URL(location.href);
    u.search = "";
    u.hash = "";
    for (const [key, value] of Object.entries(next))
      if (value) u.searchParams.set(key, value);
    return u.href;
  }
  function filter() {
    $("category").value = state.category;
    const categoryDocs = docs.filter(
      (r) => !state.category || r.category === state.category,
    );
    const available = new Set(categoryDocs.map((r) => r.type));
    options(
      $("language"),
      [
        ["", "すべての図"],
        ...Object.entries(types).filter(([k]) => available.has(k)),
      ],
      state.type,
    );
    state.type = $("language").value;
    browsing = categoryDocs.filter((r) => !state.type || r.type === state.type);
    options(
      $("example"),
      browsing.map((r) => [r.id, r.title]),
      state.sample,
    );
    state.sample = $("example").value;
  }
  function shelf() {
    const contents = [];
    for (const [group, groupTitle] of Object.entries(groups)) {
      const rows = browsing.filter((r) => r.category === group);
      if (!rows.length) continue;
      const section = document.createElement("section"),
        h = document.createElement("h3"),
        list = document.createElement("ul");
      section.className = "group";
      h.textContent = groupTitle;
      for (const r of rows) {
        const li = document.createElement("li"),
          a = document.createElement("a");
        a.textContent = r.title;
        a.href = here({
          ...state,
          sample: r.id,
          renderer: r.type === "flowchart" ? "print" : "standard",
        });
        a.dataset.sample = r.id;
        if (r.id === state.sample) a.setAttribute("aria-current", "page");
        li.append(a);
        list.append(li);
      }
      section.append(h, list);
      contents.push(section);
    }
    $("shelf").replaceChildren(...contents);
  }
  const paperSizes = { A4: [210, 297], A5: [148, 210] };
  function layoutName(art, engine) {
    if (engine === "standard")
      return art.profile === "compact" ? "間隔を詰めた配置" : "標準の間隔";
    const fold = art.fold;
    if (!fold) return "通常配置";
    return `${fold.lanes}${fold.axis === "rows" ? "行" : "列"}・${fold.style === "return" ? "先頭に戻る" : "蛇行"}`;
  }
  function comparePapers() {
    const container = $("physical-pair");
    if (!$("paper-comparison").open) {
      container.replaceChildren();
      return;
    }
    const row = docs[ids.get(state.sample)];
    const engine = $("renderer").value;
    const pair = [];
    for (const [paper, [width, height]] of Object.entries(paperSizes)) {
      const art = proofs.get(row.id).papers[paper][engine];
      const figure = document.createElement("figure");
      figure.dataset.paper = paper;
      const name = document.createElement("strong");
      name.textContent = paper;
      const sheet = document.createElement("a");
      sheet.href = art.figure;
      sheet.className = "mini-sheet";
      sheet.setAttribute("aria-label", `${row.title}の${paper}の図を開く`);
      sheet.style.aspectRatio = `${width} / ${height}`;
      const body = document.createElement("span");
      body.className = "mini-body";
      body.style.inset = `${(15 / height) * 100}% ${(15 / width) * 100}%`;
      const image = document.createElement("img");
      image.src = art.figure;
      image.alt = "";
      image.style.width = `${(100 * art.widthMm) / (width - 30)}%`;
      body.append(image);
      sheet.append(body);
      const caption = document.createElement("figcaption");
      caption.textContent = `${art.minTextPt.toFixed(2)} pt ／ ${layoutName(art, engine)}`;
      figure.append(name, sheet, caption);
      pair.push(figure);
    }
    container.replaceChildren(...pair);
  }
  function display(writeHistory) {
    filter();
    const row = docs[ids.get(state.sample)],
      variants = proofs.get(row.id).papers[state.paper];
    for (const r of paperControls) r.checked = r.value === state.paper;
    const printName = row.source.includes("%% zugumi:")
      ? "図組・原稿の指定"
      : "図組・自動配置";
    const engines =
      row.type === "flowchart"
        ? [
            ["print", printName],
            ["standard", "Mermaid標準"],
          ]
        : [["standard", "Mermaid標準"]];
    options($("renderer"), engines, state.renderer);
    const engine = $("renderer").value;
    const art = variants[engine],
      zoom = (art.scale * 100).toFixed(1).replace(/\.0$/, ""),
      min = art.minTextPt.toFixed(1);
    $("family").textContent = `${groups[row.category]}　／　${row.type}`;
    $("case-title").textContent = row.title;
    $("purpose").textContent = row.purpose;
    $("check").textContent = row.check;
    $("drawing-name").textContent =
      state.paper +
      "　" +
      (state.paper === "A4" ? "本文 180 × 267 mm" : "本文 118 × 180 mm");
    if ($("art").getAttribute("src") !== art.figure) $("art").src = art.figure;
    $("art").alt = `${row.title}の${types[row.type]}。${row.purpose}`;
    $("open-art").href = $("open-svg").href = $("save-svg").href = art.figure;
    $("save-svg").download = `${row.id}-${engine}-${state.paper}.svg`;
    $("metrics").textContent =
      "図の寸法 " +
      art.widthMm.toFixed(1) +
      " × " +
      art.heightMm.toFixed(1) +
      " mm　／　配置倍率 " +
      zoom +
      "%　／　最小文字 " +
      min +
      " pt";
    if (engine === "print") {
      const fold = art.fold;
      $("fold-status").textContent = fold
        ? fold.lanes +
          (fold.axis === "rows" ? "行" : "列") +
          "に折り返しています。" +
          (fold.style === "return"
            ? "次の段の先頭へ戻って同じ方向に読みます。"
            : "隣の段では逆方向へ読み進めます。")
        : "この判型では、工程やグループを通常の順序で配置しています。";
    } else {
      $("fold-status").textContent =
        row.type === "flowchart"
          ? "Mermaid標準の配置を本文幅と高さに合わせています。「図組」を選ぶと同じ原稿で折り返しを比較できます。"
          : "この保存見本はMermaid標準で組んでいます。「図組でA4・A5を同時に組む」から、現在の印刷向け配置を確認できます。";
    }
    if (art.routes)
      $("fold-status").textContent +=
        ` 配線の交差は${art.routes.crossings}か所、曲がりは合計${art.routes.bends}回です。`;
    if (engine === "standard")
      $("fold-status").textContent +=
        ` この用紙では${layoutName(art, engine)}を使用します。`;
    if (engine === "print" && row.source.includes("minFontPt=")) {
      $("fold-status").textContent +=
        "原稿のminFontPtは工程名と見出しに適用します。条件名には別の文字寸法を使います。";
    }
    $("size-note").textContent =
      art.minTextPt < 7.5
        ? "この条件では紙面上の最小文字が7.5 ptを下回ります。"
        : "";
    const pairId = row.prPair?.find((id) => id !== row.id);
    $("pair").hidden = !pairId;
    if (pairId) {
      $("pair-link").href = here({
        ...state,
        category: "",
        type: "",
        sample: pairId,
      });
      $("pair-link").textContent = docs[ids.get(pairId)].title;
    }
    $("pdf").textContent =
      row.type === "flowchart" && engine === "standard"
        ? "図組で組んだ原寸PDF"
        : "この原稿を原寸PDFで開く";
    $("pdf").href =
      "development-" +
      state.paper.toLowerCase() +
      ".pdf#page=" +
      (ids.get(row.id) + 1);
    $("code").textContent = row.source;
    $("copy-pr").textContent = pairId
      ? "変更前後をPR用にコピー"
      : "Markdownをコピー";
    $("manual-copy").hidden = true;
    $("markdown").value = "";
    $("copy-result").textContent = "";
    $("save-source").href = `sources/${row.id}.mmd`;
    $("editor").href =
      "../../../engineering/index.html?sample=" +
      encodeURIComponent(row.id) +
      "&paper=" +
      state.paper +
      "&engine=" +
      engine;
    const link = new URL("../../../comparison/index.html", location.href);
    link.searchParams.set("manuscript", `dev-${row.id}`);
    link.searchParams.set("engine", "print");
    link.searchParams.set("focusPaper", state.paper);
    link.searchParams.set("view", "figure");
    $("workbench").href = link.href;
    const index = browsing.findIndex((r) => r.id === row.id);
    $("position").textContent = `${index + 1} / ${browsing.length}`;
    $("previous").disabled = index === 0;
    $("next").disabled = index === browsing.length - 1;
    shelf();
    comparePapers();
    if (writeHistory) {
      const url = here({ ...state, renderer: engine });
      if (url !== location.href)
        history[writeHistory === "replace" ? "replaceState" : "pushState"](
          null,
          "",
          url,
        );
    }
  }
  function markdown(row) {
    const fence = "`".repeat(3);
    return [
      `### ${row.title}`,
      "",
      row.purpose,
      "",
      `${fence}mermaid`,
      row.source.trimEnd(),
      fence,
      "",
      `**レビュー観点**　${row.check}`,
    ].join("\n");
  }

  $("copy-pr").onclick = async () => {
    const key = state.sample;
    const row = docs[ids.get(key)];
    const rows = (row.prPair ?? [key]).map((id) => docs[ids.get(id)]);
    const payload = `${rows.map(markdown).join("\n\n")}\n`;
    let copied = false;
    try {
      await navigator.clipboard.writeText(payload);
      copied = true;
    } catch {
      if (state.sample !== key) return;
      $("manual-copy").hidden = false;
      $("markdown").value = payload;
      $("markdown").focus();
      $("markdown").select();
      try {
        copied = document.execCommand("copy");
      } catch {
        /* Selected text is available for manual copying. */
      }
    }
    if (state.sample !== key) return;
    if (copied) {
      $("manual-copy").hidden = true;
      $("copy-result").textContent = "Markdownをコピーしました。";
      $("copy-pr").focus();
    } else {
      $("copy-result").textContent =
        "クリップボードへ書き込めないため、下の欄でコピーできます。";
    }
  };

  function select(id) {
    state.sample = id;
    state.renderer = "print";
    display(true);
  }
  $("paper-comparison").addEventListener("toggle", comparePapers);
  $("category").onchange = () => {
    state.category = $("category").value;
    state.type = "";
    display(true);
  };
  $("language").onchange = () => {
    state.type = $("language").value;
    display(true);
  };
  $("example").onchange = () => select($("example").value);
  $("renderer").onchange = () => {
    state.renderer = $("renderer").value;
    display("replace");
  };
  for (const r of paperControls)
    r.onchange = () => {
      state.paper = r.value;
      display("replace");
    };
  for (const [key, step] of [
    ["previous", -1],
    ["next", 1],
  ])
    $(key).onclick = () =>
      select(
        browsing[browsing.findIndex((r) => r.id === state.sample) + step].id,
      );
  window.addEventListener("popstate", () => {
    state = initial();
    display(false);
  });
  state = initial();
  display(false);
})();
