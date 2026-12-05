// Offline page controls. The preview always renders the last explicitly applied source.
globalThis.ZugumiEditor = ({
  manuscripts,
  revealManuscript,
  sourcePicker,
  themePicker,
  enginePicker,
  modePicker,
  requestRedraw,
  fontControls,
}) => {
  const $ = (id) => document.getElementById(id);
  const drafts = globalThis.ZugumiManuscriptDrafts;
  sourcePicker.addEventListener("change", () =>
    drafts.select(sourcePicker.value),
  );
  const states = new Map(
    manuscripts.map((sample) => [
      sample.id,
      { sample, ...drafts.restore(sample) },
    ]),
  );
  const state = () => states.get(sourcePicker.value);
  const draft = $("draft");
  const maximumLength = 16384;
  const appearanceFields = [
    [$("rule-pt"), "rulePt", Number],
    [$("padding-pt"), "paddingPt", Number],
    [$("node-fill"), "nodeFill", String],
    [$("edge-finish"), "edgeFinish", String],
  ];
  const foldPicker = $("paper-fold");
  const foldStyle = $("fold-style"),
    foldLanes = $("fold-lanes");
  const foldElongated = $("fold-elongated");
  const heightFields = { A4: $("height-a4"), A5: $("height-a5") };
  let heights = {};
  function setHeightLimits(next) {
    heights = { ...next };
    for (const [size, field] of Object.entries(heightFields))
      field.value = heights[size] === undefined ? "" : String(heights[size]);
  }
  $("height-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const limits = {};
    for (const [size, field] of Object.entries(heightFields))
      if (field.value) limits[size] = Math.round(field.valueAsNumber * 10) / 10;
    invalidateImport();
    setHeightLimits(limits);
    requestRedraw();
  });
  function hasPendingHeight() {
    return Object.entries(heightFields).some(
      ([size, field]) =>
        !field.validity.valid ||
        (field.value
          ? Math.round(field.valueAsNumber * 10) / 10
          : undefined) !== heights[size],
    );
  }
  $("height-form").addEventListener("input", () => {
    invalidateImport();
    syncDraft();
  });
  $("reset-height").addEventListener("click", () => {
    invalidateImport();
    setHeightLimits({});
    requestRedraw();
  });
  function appearanceOptions() {
    return Object.fromEntries(
      appearanceFields
        .filter(([select]) => select.value)
        .map(([select, key, parse]) => [key, parse(select.value)]),
    );
  }
  function appearanceSuffix(paper) {
    const a = appearanceOptions();
    const foldParts =
      !foldPicker.closest("label").hidden &&
      foldPicker.value !== "off" &&
      (!paper || enginePicker.value === "print")
        ? [
            "fold",
            foldPicker.value,
            foldPicker.value === "manual" && foldLanes.value,
            foldStyle.value !== "snake" && foldStyle.value,
            foldElongated.checked && "elongated",
          ]
        : [];
    return [
      ...Object.keys(heightFields)
        .filter(
          (size) => heights[size] !== undefined && (!paper || paper === size),
        )
        .map((size) => `-${size}h${heights[size]}mm`),
      ...foldParts.filter(Boolean).map((value) => `-${value}`),
      a.rulePt && `-rule${a.rulePt}pt`,
      a.paddingPt && `-pad${a.paddingPt}pt`,
      a.nodeFill && `-fill${a.nodeFill.slice(1)}`,
      a.edgeFinish && `-${a.edgeFinish}`,
    ]
      .filter(Boolean)
      .join("");
  }
  function syncDraft(message = "") {
    const { applied, draft: value, sample } = state();
    $("draft-storage").hidden =
      drafts.store(sample, applied, value) && settingsSaved;
    if (draft.value !== value) draft.value = value;
    const dirty = value !== applied;
    const heightDirty = hasPendingHeight();
    const pending = dirty || heightDirty;
    document.body.classList.toggle("draft-dirty", pending);
    $("pending").hidden = !pending;
    $("pending").textContent = heightDirty
      ? dirty
        ? "原稿と高さが未反映です"
        : "高さが未反映です"
      : "未反映の編集があります";
    $("apply-draft").disabled = !dirty;
    $("revert-draft").disabled = !dirty;
    $("restore-sample").disabled = value === sample.source;
    $("download-draft").disabled = !value.length;
    $("download-recipe").disabled = pending || !fontControls.canSaveRecipe();
    draft.removeAttribute("aria-invalid");
    const notice =
      message ||
      (pending
        ? "未反映"
        : applied === sample.source
          ? "見本の原稿"
          : "反映済みの編集稿");
    if ($("draft-state").textContent !== notice)
      $("draft-state").textContent = notice;
  }
  draft.addEventListener("input", () => {
    invalidateImport();
    state().draft = draft.value;
    syncDraft();
  });
  function applyDraft() {
    const current = state();
    if (current.draft === current.applied) return;
    if (!current.draft.trim() || current.draft.length > maximumLength) {
      syncDraft(
        current.draft.trim()
          ? "16,384文字以内にしてから反映してください。"
          : "原稿を入力してから反映してください。",
      );
      draft.setAttribute("aria-invalid", "true");
      draft.focus();
      return;
    }
    invalidateImport();
    current.applied = current.draft;
    requestRedraw();
  }
  draft.addEventListener("keydown", (event) => {
    if (
      !event.isComposing &&
      event.key === "Enter" &&
      (event.ctrlKey || event.metaKey)
    ) {
      event.preventDefault();
      applyDraft();
    }
  });
  $("apply-draft").addEventListener("click", applyDraft);
  $("revert-draft").addEventListener("click", () => {
    invalidateImport();
    state().draft = state().applied;
    syncDraft();
    draft.focus();
  });
  $("restore-sample").addEventListener("click", () => {
    invalidateImport();
    state().draft = state().sample.source;
    syncDraft();
    draft.focus();
  });
  const selections = {
    manuscript: sourcePicker,
    theme: themePicker,
    engine: enginePicker,
    mode: modePicker,
    paperFold: foldPicker,
  };
  const selectedValues = () => ({
    paperFit: $("paper-fit").value,
    nativeOrientation: $("native-orientation").value,
    useManuscriptOptions: $("manuscript-options").checked,
    ...Object.fromEntries(
      Object.entries(selections).map(([key, menu]) => [key, menu.value]),
    ),
    ...fontControls.values(),
    paperFoldStyle: foldStyle.value,
    paperFoldLanes:
      foldPicker.value === "manual" ? Number(foldLanes.value) : undefined,
    paperFoldWhen: foldElongated.checked ? "elongated" : "overflow",
  });
  function fillSelections(values, appearance, limits) {
    $("manuscript-options").checked = values.useManuscriptOptions !== false;
    $("paper-fit").value = values.paperFit ?? "auto";
    $("native-orientation").value = values.nativeOrientation ?? "preserve";
    revealManuscript(values.manuscript);
    drafts.select(values.manuscript);
    setHeightLimits(limits);
    fontControls.restore(values);
    foldStyle.value = values.paperFoldStyle || "snake";
    foldLanes.value = String(values.paperFoldLanes || 2);
    foldElongated.checked = values.paperFoldWhen === "elongated";
    for (const [key, menu] of Object.entries(selections))
      menu.value = values[key];
    for (const [menu, key] of appearanceFields)
      menu.value = String(appearance[key] ?? "");
  }
  function hasOption(menu, value) {
    return (
      typeof value === "string" &&
      [...menu.options].some((option) => option.value === value)
    );
  }
  function readRecipe(text) {
    let record;
    try {
      record = JSON.parse(text);
    } catch {
      throw new Error("比較条件ファイルのJSONを読み取れません。");
    }
    if (
      record?.format !== "zugumi-comparison" ||
      ![1, 2, 3, 4, 5, 6].includes(record.version)
    )
      throw new Error("この版の比較条件ファイルを開けません。");
    if (
      typeof record.source !== "string" ||
      !record.source.trim() ||
      record.source.length > maximumLength
    )
      throw new Error(
        "比較条件の原文は空欄を避け、16,384文字以内にしてください。",
      );
    record.source = record.source.replace(/\r\n?/g, "\n");
    return validateSettings(record);
  }
  function validateSettings(record, allowEmptyFile = false) {
    if (
      record.nativeOrientation !== undefined &&
      !["auto", "preserve"].includes(record.nativeOrientation)
    )
      throw new Error("比較条件の図の向きを選択できません。");
    record.nativeOrientation ??= "preserve";
    if (
      record.paperFit !== undefined &&
      !["auto", "fixed"].includes(record.paperFit)
    )
      throw new Error("比較条件の文字と改行の設定を選択できません。");
    if (record.paperFit === undefined)
      record.paperFit = record.version < 5 ? "fixed" : "auto";
    if (
      record.useManuscriptOptions !== undefined &&
      typeof record.useManuscriptOptions !== "boolean"
    )
      throw new Error("比較条件の原稿内指定の選択を読み取れません。");
    if (record.version >= 5 && typeof record.useManuscriptOptions !== "boolean")
      throw new Error("原稿内の組版指定を使うかを確認してください。");
    if (record.version < 5 && typeof record.source === "string") {
      // Preserve the saved screen settings for recipes written before print hints existed.
      const hints = globalThis.Zugumi.readManuscriptOptions(record.source);
      record.useManuscriptOptions =
        hints.ok &&
        !Object.keys(hints.value.options).length &&
        !hints.value.rules?.length;
    }
    record.fontChoice =
      record.version >= 4 ? (record.fontChoice ?? "theme") : "theme";
    if (!["theme", "sans", "serif", "file"].includes(record.fontChoice))
      throw new Error("比較条件の書体を選択できません。");
    if (
      record.fontChoice === "file" &&
      !(
        allowEmptyFile &&
        record.fontFamily === undefined &&
        record.fontHash === undefined
      ) &&
      (typeof record.fontFamily !== "string" ||
        !record.fontFamily.trim() ||
        (record.fontHash !== undefined &&
          (typeof record.fontHash !== "string" ||
            !/^[0-9a-f]{64}$/u.test(record.fontHash))))
    )
      throw new Error(
        "比較条件の書体ファイル名または識別値を確認してください。",
      );
    if (record.version < 4) {
      record.paperFoldStyle = "snake";
      delete record.paperFoldLanes;
    } else {
      if (!hasOption(foldStyle, record.paperFoldStyle))
        throw new Error("比較条件の paperFoldStyle を選択できません。");
      if (
        record.paperFold === "manual" &&
        (!Number.isInteger(record.paperFoldLanes) ||
          !hasOption(foldLanes, String(record.paperFoldLanes)))
      )
        throw new Error("比較条件の paperFoldLanes を選択できません。");
    }
    if (record.version < 3) record.paperFold = "off";
    if (record.version < 3 || record.paperFoldWhen === undefined)
      record.paperFoldWhen = "overflow";
    if (!["overflow", "elongated"].includes(record.paperFoldWhen))
      throw new Error("比較条件の paperFoldWhen を適用できません。");
    for (const [key, menu] of Object.entries(selections)) {
      if (
        key === "manuscript"
          ? !states.has(record[key])
          : !hasOption(menu, record[key])
      )
        throw new Error(`比較条件の ${key} を選択できません。`);
    }
    if (
      !record.appearance ||
      typeof record.appearance !== "object" ||
      Array.isArray(record.appearance)
    )
      throw new Error("比較条件の appearance を読み取れません。");
    for (const [key, value] of Object.entries(record.appearance)) {
      const field = appearanceFields.find(([, name]) => key === name);
      if (
        !field ||
        typeof value !== (field[2] === Number ? "number" : "string") ||
        !value ||
        !hasOption(field[0], String(value))
      )
        throw new Error(`比較条件の ${key} を適用できません。`);
    }
    if (record.version >= 2) {
      const limits = record.heightMm;
      if (
        !limits ||
        typeof limits !== "object" ||
        Array.isArray(limits) ||
        Object.entries(limits).some(
          ([size, mm]) =>
            !Object.hasOwn(heightFields, size) ||
            !Number.isFinite(mm) ||
            mm < 0.1 ||
            mm > Number(heightFields[size].max) ||
            !Number.isInteger(mm * 10),
        )
      )
        throw new Error("比較条件の図の高さを適用できません。");
    } else {
      record.heightMm = {};
    }
    return record;
  }
  // The source has its own draft record. This small snapshot changes only
  // when controls used to render the paper change, never on each keystroke.
  const snapshot = () =>
    JSON.stringify({
      version: 6,
      ...selectedValues(),
      appearance: appearanceOptions(),
      heightMm: heights,
    });
  let settingsSaved = true;
  const storedSettings = drafts.settings;
  if (storedSettings) {
    try {
      const record = JSON.parse(storedSettings);
      if (
        [4, 6].includes(record?.version) &&
        record.manuscript === sourcePicker.value
      ) {
        validateSettings(record, true);
        fillSelections(record, record.appearance, record.heightMm);
      }
    } catch {
      // Start with the linked options when this entry has an incompatible record.
    }
  }
  let previousSettings = snapshot();
  function saveSettings() {
    const current = snapshot();
    if (current === previousSettings && settingsSaved) return;
    settingsSaved = drafts.saveSettings(current);
    if (settingsSaved) previousSettings = current;
  }
  let fileRead = 0;
  let undoImport;
  function invalidateImport() {
    fileRead++;
    undoImport = undefined;
    $("undo-import").hidden = true;
  }
  function rememberImport(target, changedSettings) {
    const previousSelection = selectedValues();
    const previousAppearance = appearanceOptions();
    const previousLimits = heights;
    const previousHeightDraft = Object.values(heightFields).map(
      (field) => field.value,
    );
    const { draft, applied } = target;
    undoImport = () => {
      target.draft = draft;
      target.applied = applied;
      drafts.store(target.sample, applied, draft);
      fillSelections(previousSelection, previousAppearance, previousLimits);
      Object.values(heightFields).forEach((field, index) => {
        field.value = previousHeightDraft[index];
      });
      invalidateImport();
      if (changedSettings) requestRedraw();
      syncDraft("読み込み前に戻しました。");
    };
    $("undo-import").hidden = false;
  }
  $("undo-import").addEventListener("click", () => undoImport?.());
  const filePicker = $("import-file");
  $("choose-file").addEventListener("click", () => filePicker.click());
  filePicker.addEventListener("change", async () => {
    const file = filePicker.files[0];
    filePicker.value = "";
    if (!file) return;
    const token = ++fileRead;
    try {
      const recipe = /\.json$/i.test(file.name);
      // JSON escapes can use six bytes per UTF-16 code unit.
      const byteLimit = recipe ? maximumLength * 6 + 4096 : maximumLength * 4;
      if (file.size > byteLimit)
        throw new Error(
          "ファイルが大きすぎます。16,384文字以内の原稿を選んでください。",
        );
      const text = new TextDecoder("utf-8", { fatal: true })
        .decode(await file.arrayBuffer())
        .replace(/\r\n?/g, "\n");
      if (token !== fileRead) return;
      if (recipe) {
        const record = readRecipe(text);
        const target = states.get(record.manuscript);
        rememberImport(target, true);
        fillSelections(record, record.appearance, record.heightMm);
        target.draft = record.source;
        target.applied = record.source;
        requestRedraw();
        syncDraft("原稿と比較条件を読み込みました。");
      } else {
        if (text.length > maximumLength)
          throw new Error(
            "原稿が16,384文字を超えています。短くしてから開いてください。",
          );
        const target = state();
        rememberImport(target, false);
        target.draft = text;
        syncDraft("読み込みました。「紙面に反映」で組み直せます。");
      }
      draft.focus();
    } catch (error) {
      if (token === fileRead)
        syncDraft(
          error instanceof TypeError
            ? "文字コードを確認してください。UTF-8のテキストを開けます。"
            : error.message,
        );
    }
  });
  function download(name, text, type) {
    const link = document.createElement("a");
    link.download = name;
    const url = URL.createObjectURL(new Blob([text], { type }));
    link.href = url;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  $("download-draft").addEventListener("click", () => {
    const { sample, draft } = state();
    const suffix = draft === sample.source ? "" : "-edited";
    download(`${sample.id}${suffix}.mmd`, draft, "text/plain;charset=utf-8");
  });
  $("download-recipe").addEventListener("click", () => {
    const { sample, applied, draft } = state();
    if (
      draft !== applied ||
      hasPendingHeight() ||
      !fontControls.canSaveRecipe()
    )
      return;
    const {
      useManuscriptOptions,
      paperFit,
      nativeOrientation,
      paperFold,
      paperFoldWhen,
      paperFoldLanes,
      paperFoldStyle,
      fontChoice,
      fontFamily,
      fontHash,
      ...settings
    } = selectedValues();
    const parsed = globalThis.Zugumi.readManuscriptOptions(applied);
    const hasHints =
      !parsed.ok ||
      Object.keys(parsed.value.options).length > 0 ||
      Boolean(parsed.value.rules?.length);
    const hasOrientationHints =
      parsed.ok &&
      (parsed.value.options.nativeOrientation !== undefined ||
        parsed.value.rules?.some(
          (rule) => rule.options.nativeOrientation !== undefined,
        ));
    const version =
      nativeOrientation === "auto" || hasOrientationHints
        ? 6
        : hasHints || !useManuscriptOptions || paperFit !== "auto"
          ? 5
          : fontChoice !== "theme" ||
              ["manual", "auto"].includes(paperFold) ||
              (paperFold !== "off" && paperFoldStyle !== "snake")
            ? 4
            : paperFold !== "off"
              ? 3
              : Object.keys(heights).length
                ? 2
                : 1;
    const record = {
      format: "zugumi-comparison",
      paperFit,
      ...(version >= 6 ? { nativeOrientation } : {}),
      ...(version >= 5 ? { useManuscriptOptions } : {}),
      version,
      ...(version >= 2 ? { heightMm: heights } : {}),
      ...(version >= 3 ? { paperFold, paperFoldWhen } : {}),
      ...(version >= 4
        ? { paperFoldStyle, paperFoldLanes, fontChoice, fontFamily, fontHash }
        : {}),
      ...settings,
      appearance: appearanceOptions(),
      source: applied,
    };
    download(
      `${sample.id}-${themePicker.value}${appearanceSuffix()}.zugumi.json`,
      `${JSON.stringify(record, null, 2)}\n`,
      "application/json",
    );
  });
  const panels = [
    [$("open-editor"), $("editor-panel")],
    [$("open-height"), $("height-panel")],
    [$("open-appearance"), $("appearance-panel")],
  ];
  for (const [toggle, panel] of panels) {
    toggle.addEventListener("click", () => {
      const opening = panel.hidden;
      for (const [button, region] of panels) {
        const on = region === panel && opening;
        region.hidden = !on;
        button.setAttribute("aria-expanded", String(on));
      }
    });
  }
  for (const select of [
    $("manuscript-options"),
    $("paper-fit"),
    $("native-orientation"),
    foldPicker,
    foldStyle,
    foldLanes,
    foldElongated,
    ...appearanceFields.map(([menu]) => menu),
  ])
    select.addEventListener("change", () => {
      invalidateImport();
      requestRedraw();
    });
  $("reset-appearance").addEventListener("click", () => {
    invalidateImport();
    for (const [select] of appearanceFields) select.value = "";
    requestRedraw();
  });

  return {
    state,
    heightLimit: (size) => heights[size],
    hasPendingHeight,
    appearanceOptions,
    appearanceSuffix,
    saveSettings,
    syncDraft,
    invalidateImport,
  };
};
