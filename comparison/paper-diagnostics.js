(() => {
  const orientationMessages = {
    fixed: "指定寸法を維持するため、向きの比較なし",
    "source-limit": "原稿が長いため、向きの比較を省略",
    "ambiguous-source": "向きの指定を安全に分離できないため、原稿の配置を維持",
    "label-limit": "文字の数が上限を超えるため、向きの比較を省略",
    "not-needed": "元の向きで収まるため、向きの比較なし",
    "candidate-unavailable": "別の向きを検証できなかったため、原稿の配置を維持",
    "print-only": "向きの比較は印刷向けで使用",
  };
  function describeOrientation(layout) {
    if (layout?.orientationPolicy !== "auto") return "";
    return [
      layout.sourceDirection && layout.selectedDirection
        ? `原稿${layout.sourceDirection}・採用${layout.selectedDirection}`
        : "",
      orientationMessages[layout.orientationStatus] || "",
    ]
      .filter(Boolean)
      .join(" ／ ");
  }
  const names = {
    paperFit: "fit",
    nativeOrientation: "orientation",
    minFontSizePt: "minFontPt",
    paperFold: "fold",
    paperFoldLanes: "lanes",
    paperFoldStyle: "style",
    paperFoldWhen: "when",
  };
  function describeOptions(options) {
    return Object.entries(options)
      .flatMap(([key, value]) =>
        key === "appearance"
          ? Object.entries(value).map(([k, v]) => `${k}=${v}`)
          : [`${names[key] ?? key}=${value}`],
      )
      .join("　");
  }
  function describeManuscript(input) {
    return [
      describeOptions(input.options),
      ...(input.rules ?? []).map(
        (rule) =>
          `本文の${rule.dimension === "width" ? "幅" : "高さ"} ${rule.maximumMm} mm以下　${describeOptions(rule.options)}`,
      ),
    ]
      .filter(Boolean)
      .join(" ／ ");
  }
  const strategies = {
    original: "テーマの指定寸法",
    rewrap: "行長を調整",
    compact: "箱の余白を縮小",
    "balanced-branches": "分岐と合流を整列",
    "balanced-type": "文字と行長を調整",
    "minimum-type": "文字の下限を使用",
  };
  const nativeStrategies = {
    standard: "元の配置",
    compact: "余白を調整",
    wrapped: "文字と表を折り返す",
    direction: "別の向きを比較",
    "er-readable": "表の説明幅を調整",
    "state-layout": "状態の配置を比較",
    "sequence-fragments": "区間と列幅を調整",
    "sequence-tab-padding": "条件タブの余白を調整",
    "c4-authored-captions": "指定位置を保って図形の間隔を調整",
  };
  function showReadability(host, layout) {
    const audit = layout?.readability;
    if (!host || !audit) return;
    const panel = document.createElement("details"),
      title = document.createElement("summary"),
      status = document.createElement("p"),
      scope = document.createElement("p");
    panel.className = "label-readability";
    title.textContent = "文字と改行を確認";
    status.className = "readability-status";
    status.textContent = audit.complete
      ? audit.measuredLabels
        ? `対象の${audit.measuredLabels}件を計測 · 単語の分断 ${audit.wordSplits}か所 · 1文字ずつの縦積み ${audit.stackedLabels}件`
        : "この図には計測対象の文字がありません。"
      : `一部未計測 · 計測済み ${audit.measuredLabels}件 · ${audit.unmeasuredLabels > 0 ? `少なくとも${audit.unmeasuredLabels}件が未計測` : "計測範囲を確定できません"}。図全体の評価は未確定です。`;
    scope.textContent =
      layout.diagramType === "sequenceDiagram"
        ? "対象は区間の条件見出しです。参加者名・メッセージ・注記はこの計測に含みません。作者の改行は、単語の分断や縦積みに数えません。"
        : "対象は状態名・複合状態名・遷移名です。実際の表示行を原稿と照合しています。作者の改行は、単語の分断や縦積みに数えません。数値が0でも、すべての見栄えを評価できるわけではありません。";
    panel.append(title, status, scope);
    const reasons = {
      "unsupported-diagram": "この図種の文字は計測対象外です。",
      "audit-limit": "原稿や文字数が計測の上限を超えています。",
      "unsupported-source": "計測に対応していない記法が含まれています。",
      "unmeasurable-lines": "実際の表示行を特定できない文字があります。",
      "rendered-label-unmatched":
        "表示文字と原稿を対応付けられない箇所があります。",
      "ambiguous-source-label":
        "同じ表示文字に複数の改行指定があり、対応を確定できません。",
      "source-label-unmatched":
        "原稿の文字を表示結果に対応付けられない箇所があります。",
    };
    if (!audit.complete) {
      const note = document.createElement("p");
      note.className = "readability-reasons";
      note.textContent = [
        ...new Set(
          audit.reasons.map(
            (reason) => reasons[reason] ?? "未計測の箇所があります。",
          ),
        ),
      ].join(" ");
      panel.append(note);
    }
    const roles = {
      node: "状態名",
      group: "複合状態名",
      edge: "遷移名",
      condition: "条件見出し",
    };
    // Put actionable issues first, then wrapped labels, preserving source order
    // within each group. Render source and lines literally, never as markup.
    const priority = (item) =>
      item.wordSplits || item.stacked ? 2 : item.lines.length > 1 ? 1 : 0;
    const entries = [...audit.details].sort(
      (a, b) => priority(b) - priority(a),
    );
    const list = document.createElement("ul");
    list.className = "readability-list";
    function append(entries) {
      for (const item of entries) {
        const row = document.createElement("li"),
          heading = document.createElement("p"),
          originalLabel = document.createElement("span"),
          original = document.createElement("pre"),
          actualLabel = document.createElement("span"),
          lines = document.createElement("div");
        row.className = "readability-item";
        heading.className = "readability-role";
        heading.textContent = roles[item.role] ?? "文字";
        originalLabel.textContent = "原稿の文字";
        originalLabel.className = actualLabel.className = "readability-caption";
        original.className = "readability-source";
        original.textContent = item.label;
        actualLabel.textContent = `実際の表示（${item.lines.length}行）`;
        lines.className = "readability-lines";
        for (const line of item.lines) {
          const span = document.createElement("span");
          span.className = "readability-line";
          if (line === "") {
            span.dataset.empty = "true";
            span.textContent = "（空行）";
          } else span.textContent = line;
          lines.append(span);
        }
        row.append(heading, originalLabel, original, actualLabel, lines);
        if (item.wordSplits || item.stacked) {
          const issue = document.createElement("p");
          issue.className = "readability-issue";
          issue.textContent = [
            item.wordSplits ? `単語の分断 ${item.wordSplits}か所` : "",
            item.stacked ? "1文字ずつの縦積み" : "",
          ]
            .filter(Boolean)
            .join(" ／ ");
          row.append(issue);
        }
        list.append(row);
      }
    }
    append(entries.slice(0, 20));
    panel.append(list);
    if (entries.length > 20) {
      const more = document.createElement("button");
      more.type = "button";
      more.textContent = `残り${entries.length - 20}件も表示`;
      more.addEventListener(
        "click",
        () => {
          append(entries.slice(20));
          more.remove();
        },
        { once: true },
      );
      panel.append(more);
    }
    host.append(panel);
  }
  function showNativeTrials(host, layout) {
    if (!host || !layout?.trials?.length) return;
    const details = document.createElement("details");
    details.className = "layout-trials native-trials";
    const summary = document.createElement("summary");
    summary.textContent = `組版候補を比較（${layout.trials.length}件）`;
    const wrap = document.createElement("div"),
      table = document.createElement("table");
    wrap.className = "trial-table";
    wrap.tabIndex = 0;
    wrap.setAttribute("role", "region");
    wrap.setAttribute("aria-label", "組版候補の比較");
    const header = table.createTHead().insertRow();
    for (const label of [
      "組み方",
      "縮小前の幅 × 高さ",
      "原寸で本文内",
      "収めた場合の最小文字",
      "文字の重なり",
      "枠内のはみ出し",
      "図外の文字",
      "線の交差・重なり",
      "図形との接触",
      "単語の分断",
      "1文字ずつの縦積み",
    ]) {
      const cell = document.createElement("th");
      cell.scope = "col";
      cell.textContent = label;
      header.append(cell);
    }
    const body = table.createTBody(),
      count = (value) => (Number.isFinite(value) ? String(value) : "未計測");
    for (const trial of layout.trials) {
      const row = body.insertRow(),
        title = document.createElement("th");
      title.scope = "row";
      title.textContent =
        (trial.selected ? "採用 · " : "") +
        (nativeStrategies[trial.strategy] ?? trial.strategy);
      row.append(title);
      const mm = (value) => ((value * 25.4) / 72).toFixed(1);
      for (const value of [
        trial.rendered
          ? Number.isFinite(trial.widthPt) && Number.isFinite(trial.heightPt)
            ? `${mm(trial.widthPt)} × ${mm(trial.heightPt)} mm`
            : "未計測"
          : "描画できず",
        trial.rendered
          ? typeof trial.fitsAtPlannedScale === "boolean"
            ? trial.fitsAtPlannedScale
              ? "収まる"
              : "縮小が必要"
            : "未計測"
          : "—",
        Number.isFinite(trial.fitSmallestTextPt)
          ? `${trial.fitSmallestTextPt.toFixed(2)} pt`
          : "未計測",
        count(trial.overlappingLabels),
        count(trial.overfullLabels),
        count(trial.outsideLabels),
        count(trial.crossings),
        count(trial.contacts),
        count(trial.wordSplits),
        count(trial.stackedLabels),
      ])
        row.insertCell().textContent = value;
    }
    const note = document.createElement("p");
    note.textContent =
      "最小文字は各候補を本文の幅・高さに収めた場合の比較値です。実際の出力では文字と罫線の下限も守るため、採用候補でも紙面超過の診断が残る場合があります。単語の分断と縦積みは、状態図の名称・遷移名とシーケンス図の条件見出しを原稿と照合して計測します。指定した改行は含めません。未計測の項目はゼロとして評価しません。";
    wrap.append(table);
    details.append(summary, wrap, note);
    host.append(details);
    showReadability(host, layout);
  }
  function showTrials(host, result) {
    if (result.nativeLayout) return showNativeTrials(host, result.nativeLayout);
    const fit = result.layout?.printFit;
    if (!host || !fit?.trials?.length) return;
    const details = document.createElement("details");
    details.className = "layout-trials";
    const summary = document.createElement("summary");
    summary.textContent = `組版候補を比較（${fit.trials.length}件）`;
    const wrap = document.createElement("div"),
      table = document.createElement("table");
    wrap.className = "trial-table";
    const header = table.createTHead().insertRow();
    for (const label of [
      "組み方",
      "段数",
      "本文内",
      "工程名",
      "交差",
      "接触",
      "曲がり",
      "大回り",
      "単語の分断",
      "評価点",
    ]) {
      const th = document.createElement("th");
      th.textContent = label;
      th.scope = "col";
      header.append(th);
    }
    const body = table.createTBody();
    for (const trial of fit.trials) {
      const row = body.insertRow();
      const title = document.createElement("th");
      title.scope = "row";
      title.textContent =
        (trial.selected ? "採用 · " : "") +
        (strategies[trial.strategy] ?? trial.strategy);
      row.append(title);
      for (const value of [
        trial.lanes || 1,
        trial.fits ? "収まる" : "超過",
        trial.bodyPt.toFixed(1) + " pt",
        trial.crossings,
        trial.contacts,
        trial.bends,
        trial.detours ?? "—",
        trial.wordSplits,
        trial.score.toFixed(1),
      ])
        row.insertCell().textContent = String(value);
    }
    const note = document.createElement("p");
    note.textContent =
      "評価点は同じ図と紙面での比較値です。小さいほど減点が少なく、紙面に収まるか、指定した段数や配線条件を守れるかも採用に影響します。";
    wrap.append(table);
    details.append(summary, wrap, note);
    host.append(details);
  }
  // Keep the screen choice for later, and show the value actually supplied by the
  // manuscript. An inactive select displaying the old value is ambiguous.
  function authoredField(control, value, unavailable = false, suffix = "") {
    const active = value !== undefined;
    control.disabled = unavailable || active;
    control.hidden = active;
    const id = `${control.id}-authored`;
    let label = control.ownerDocument.getElementById(id);
    if (!active) {
      label?.remove();
      return;
    }
    if (!label) {
      label = control.ownerDocument.createElement("span");
      label.id = id;
      control.after(label);
    }
    const name = [...control.options].find(
      (o) => o.value === String(value),
    )?.text;
    label.textContent = `${name ?? String(value) + suffix}（原稿指定）`;
  }
  function foldMode(hints, chosen) {
    return hints.paperFoldLanes ? "manual" : (hints.paperFold ?? chosen);
  }
  function resolveFold(hints, controls) {
    const mode = foldMode(hints, controls.mode);
    if (mode === "off") return { paperFold: "off" };
    return {
      paperFold: hints.paperFold ?? (mode === "manual" ? "branches" : mode),
      paperFoldLanes:
        hints.paperFoldLanes ??
        (mode === "manual" ? controls.lanes : undefined),
      paperFoldStyle: hints.paperFoldStyle ?? controls.style,
      paperFoldWhen:
        hints.paperFoldWhen ??
        (["linear", "branches"].includes(mode) ? controls.when : undefined),
    };
  }
  function printedNodeSize(result) {
    const fit = result.layout?.printFit;
    const number = (value) => Number(value.toFixed(2));
    if (fit && fit.bodyPt > 0 && fit.smallestTextPt > 0)
      return (
        `工程名（中央値） ${number(fit.bodyPt)} pt　図中最小 ${number(fit.smallestTextPt)} pt` +
        (fit.overviewScale < 0.99999
          ? `　本文内に縮めた場合の最小 ${number(fit.smallestTextPt * fit.overviewScale)} pt相当`
          : "")
      );
    const points =
      result.appearance?.text
        .filter((t) => t.role === "node" && t.sizePt > 0)
        .map((t) => t.sizePt * result.placement.totalScale) ?? [];
    if (!points.length) return "";
    const lo = Number(Math.min(...points).toFixed(2)),
      hi = Number(Math.max(...points).toFixed(2));
    return `工程名 ${lo === hi ? lo : `${lo}〜${hi}`} pt`;
  }
  // Each trial uses the original paper and type dimensions unless named otherwise.
  // Delay these proof renders until the reader asks. The chosen page and SVG stay available.
  function offer(host, api, request, result, current) {
    if (request.engine !== "print" || !host) return;
    const diagnostics = [
      ...result.diagnostics,
      ...(result.proofDiagnostics || []),
    ];
    const failure = diagnostics.find(
      (d) => d.code === "paper-fold-unavailable",
    );
    const overflow = diagnostics.some((d) => d.code === "paper.overflow");
    if (!failure && !overflow) return;
    const panel = document.createElement("div"),
      action = document.createElement("button");
    const status = document.createElement("p"),
      list = document.createElement("ul");
    panel.className = "fold-advice";
    action.type = "button";
    action.textContent = "別の段数・用紙で収まるか確認";
    status.setAttribute("role", "status");
    list.hidden = true;
    panel.append(action, status, list);
    host.append(panel);
    action.addEventListener("click", async () => {
      if (!current()) return;
      const paper = request.paper,
        mm = (n) => api.ptToMm(n).toFixed(1);
      const wider = {
        ...api.paperPreset("A4"),
        plannedScale: paper.plannedScale,
      };
      const trials = [];
      const auto = {
        paperFold: "auto",
        paperFoldLanes: undefined,
        paperFoldStyle: "auto",
        paperFoldWhen: undefined,
      };
      const bound = failure?.maximumLanes;
      const requested = request.paperFoldLanes;
      const label = "同じ本文・";
      trials.push({ name: `${label}段数と読み順を自動`, paper, fold: auto });
      if (requested && requested >= 2) {
        // A numeric bound is structural. A larger sheet cannot create more stages.
        const nearby = new Set([
          Math.min(bound ?? requested - 1, requested - 1),
          requested + 1,
        ]);
        for (const n of nearby)
          if (n >= 2 && (bound === undefined || n <= bound))
            trials.push({
              name: `${label + n}段・読み順を自動`,
              paper,
              fold: { ...auto, paperFold: "branches", paperFoldLanes: n },
            });
        if ((!bound || requested <= bound) && request.paperFoldStyle !== "auto")
          trials.push({
            name: `${label + requested}段・読み順を自動`,
            paper,
            fold: { ...auto, paperFold: "branches", paperFoldLanes: requested },
          });
      }
      const larger =
        wider.widthPt >= paper.widthPt - 0.01 &&
        wider.heightPt >= paper.heightPt - 0.01 &&
        (wider.widthPt > paper.widthPt + 0.01 ||
          wider.heightPt > paper.heightPt + 0.01);
      if (larger) {
        const hold = requested && (!bound || requested <= bound);
        trials.push({
          name: `A4本文（180 × 267 mm）・${hold ? `${requested}段` : "自動"}`,
          paper: wider,
          fold: hold
            ? {
                ...auto,
                paperFold: "branches",
                paperFoldLanes: requested,
                paperFoldStyle: request.paperFoldStyle,
              }
            : auto,
        });
      }
      action.disabled = true;
      let closest;
      let accepted = 0,
        measured = 0;
      list.hidden = false;
      try {
        for (const trial of trials) {
          if (!current()) return;
          status.textContent = `校正中　${measured + 1} / ${trials.length}`;
          const proof = await api.renderDiagram({
            ...request,
            ...trial.fold,
            paper: trial.paper,
            mode: "proof",
            useManuscriptOptions: false,
            allowOverflow: false,
            allowVerticalPagination: false,
          });
          if (!current()) return;
          measured++;
          const actual = proof.layout?.fold || proof.layout?.frameArrangement;
          if (
            !proof.ok ||
            !proof.fits ||
            proof.placement.additionalScale !== 1 ||
            proof.diagnostics.some(
              (d) => d.code === "paper-fold-unavailable",
            ) ||
            (trial.fold.paperFoldLanes &&
              actual?.lanes !== trial.fold.paperFoldLanes)
          ) {
            // Only compare candidates for which the renderer measured a physical
            // overflow. A topology or font rejection alone supplies no distance.
            const excess = proof.diagnostics.filter(
              (d) =>
                d.code === "paper.overflow" &&
                typeof d.actual === "number" &&
                typeof d.expected === "number",
            );
            const distance = excess.reduce(
              (total, d) => total + d.actual - d.expected,
              0,
            );
            if (excess.length && (!closest || distance < closest.distance)) {
              const gaps = excess
                .map(
                  (d) =>
                    (d.path === "paper.widthPt" ? "幅" : "高さ") +
                    "が " +
                    mm(d.actual - d.expected) +
                    " mm超過",
                )
                .join("、");
              closest = { distance, text: `${trial.name}　${gaps}` };
            }
            continue;
          }
          accepted++;
          const line = document.createElement("li");
          const size = proof.placement.after;
          const reading =
            actual?.style === "snake"
              ? "・蛇行"
              : actual?.style === "return"
                ? "・先頭に戻る"
                : "";
          const layout = actual
            ? actual.lanes + (actual.axis === "rows" ? "行" : "列") + reading
            : "通常配置";
          line.textContent = `${trial.name}　${layout}　${mm(size.widthPt)} × ${mm(size.heightPt)} mm`;
          list.append(line);
        }
        status.textContent = accepted
          ? `${measured}条件を校正し、追加縮小なしで収まる条件を${accepted}件確認しました。`
          : `${measured}条件を校正しましたが、追加縮小なしで収まる代案は見つかりませんでした。`;
        if (!accepted && closest) {
          const line = document.createElement("li");
          line.textContent = `試した中で超過の合計が最も小さい条件　${closest.text}`;
          list.append(line);
        }
        action.hidden = true;
      } catch {
        if (!current()) return;
        list.replaceChildren();
        status.textContent = "校正を完了できませんでした。もう一度試せます。";
        action.disabled = false;
      }
    });
  }
  globalThis.ZugumiPaperDiagnostics = {
    offer,
    describeOptions,
    describeManuscript,
    describeOrientation,
    showTrials,
    authoredField,
    foldMode,
    resolveFold,
    printedNodeSize,
  };
})();
