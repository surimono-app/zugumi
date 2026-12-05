// A recipe describes the selected font. The font file and its permission to
// redistribute never leave this tab through a recipe or a network request.
globalThis.ZugumiFontControls = (onChange) => {
  const $ = (id) => document.getElementById(id);
  const api = globalThis.ZugumiPreviewFonts;
  const choice = $("font-choice"),
    panel = $("font-file-panel"),
    status = $("font-status");
  const input = $("font-file"),
    name = $("font-family"),
    embed = $("font-embed");
  const retry = $("font-retry");
  let pending,
    awaitingName,
    fileProblem,
    sequence = 0;
  const params = new URLSearchParams(location.search);
  if (["theme", "serif", "sans"].includes(params.get("fontChoice")))
    choice.value = params.get("fontChoice");
  function update() {
    panel.hidden = choice.value !== "file";
    embed.disabled = !api?.fileFamily || !!pending || !!fileProblem;
    retry.hidden = !awaitingName;
  }
  choice.addEventListener("change", () => {
    sequence++;
    api?.cancelFileLoad();
    pending = undefined;
    awaitingName = undefined;
    fileProblem = undefined;
    status.textContent = api?.fileFamily
      ? `読み込み済み　${api.fileFamily}`
      : "";
    update();
    onChange();
  });
  async function readFile(file) {
    if (!file) return;
    const token = ++sequence;
    awaitingName = undefined;
    fileProblem = "書体を読み込んでいます。";
    embed.checked = false;
    api?.setFileEmbedding(false);
    status.textContent = fileProblem;
    update();
    onChange();
    try {
      const loaded = await api.openFile(file, name.value, pending?.hash);
      if (token !== sequence) return;
      fileProblem = undefined;
      pending = undefined;
      status.textContent = `読み込み済み　${loaded.family}`;
      update();
      onChange();
    } catch (e) {
      if (token !== sequence) return;
      fileProblem = `読み込めませんでした。 ${e.message}`;
      status.textContent = fileProblem;
      if (e.name === "FontNameRequired") {
        awaitingName = file;
        name.focus();
      }
      update();
      onChange();
    }
  }
  input.addEventListener("change", () => {
    const file = input.files[0];
    input.value = "";
    readFile(file);
  });
  retry.addEventListener("click", () => readFile(awaitingName));
  name.addEventListener("keydown", (event) => {
    if (awaitingName && event.key === "Enter" && !event.isComposing) {
      event.preventDefault();
      readFile(awaitingName);
    }
  });
  embed.addEventListener("change", () => {
    api.setFileEmbedding(embed.checked);
    onChange();
  });
  update();
  return {
    choice: () => choice.value,
    canSaveRecipe: () =>
      choice.value !== "file" ||
      (!fileProblem && !!(pending?.name || api?.fileFamily)),
    async options(theme) {
      if (choice.value === "file" && fileProblem) throw new Error(fileProblem);
      if (pending)
        throw new Error(`比較条件の書体「${pending.name}」を選んでください。`);
      if (api) return api.options(theme, choice.value);
      if (choice.value !== "theme")
        throw new Error("この環境では図の書体を切り替えられません。");
      return { theme };
    },
    values() {
      return {
        fontChoice: choice.value,
        ...(choice.value === "file" && !fileProblem
          ? {
              fontFamily: pending?.name || api.fileFamily,
              fontHash: pending?.hash || api.fileHash,
            }
          : {}),
      };
    },
    restore(record) {
      sequence++;
      api?.cancelFileLoad();
      awaitingName = undefined;
      choice.value = record.fontChoice ?? "theme";
      pending = undefined;
      fileProblem = undefined;
      if (choice.value === "file") {
        const nameMatches =
          !!record.fontFamily && api?.fileFamily === record.fontFamily;
        if (!record.fontFamily) {
          name.value = "";
          status.textContent = "使用する書体ファイルを選んでください。";
          fileProblem = status.textContent;
        } else if (
          !nameMatches ||
          (record.fontHash && api.fileHash !== record.fontHash)
        ) {
          pending = { name: record.fontFamily, hash: record.fontHash };
          name.value = record.fontFamily;
          status.textContent = `比較条件を復元するには「${record.fontFamily}」のファイルを選んでください。`;
        } else status.textContent = `読み込み済み　${api.fileFamily}`;
        // A shared recipe cannot grant permission to distribute the selected file.
        embed.checked = false;
        api?.setFileEmbedding(false);
      }
      update();
    },
  };
};
