(() => {
  const byId = (id) => document.getElementById(id);
  const source = byId("source");
  const choices = Object.fromEntries(
    ["paper", "engine", "theme", "font", "mode"].map((id) => [id, byId(id)]),
  );
  const api = globalThis.Zugumi;
  const ready = Boolean(api && globalThis.mermaid);
  const setupMessage =
    "Local assets are missing. Run bun install --frozen-lockfile and bun run build in the repository, then reopen this page.";
  const status = byId("status");
  const renderButton = byId("render");
  const saveSvg = byId("save-svg");
  const drawing = byId("drawing");
  const preview = byId("preview-stage");
  let generation = 0;
  let active = null;
  let accepted = null;

  const latin = ["Arial", "Liberation Sans", "Helvetica", "DejaVu Sans"];
  const japanese = [
    "Noto Sans CJK JP",
    "Noto Sans JP",
    "Hiragino Sans",
    "Yu Gothic",
    "BIZ UDPGothic",
  ];
  const summaries = {
    aborted: "The render was cancelled. The manuscript is unchanged.",
    "request.invalid": "A request value is missing or invalid.",
    "syntax-error": "The selected renderer could not parse this manuscript.",
    "source-unsupported":
      "This source contains a construct outside the supported static SVG subset.",
    "source.style.unsupported":
      "An authored style cannot be applied faithfully.",
    "beautiful-incompatible":
      "This manuscript is outside the verified Beautiful flowchart subset.",
    "engine-diagram-unsupported":
      "The selected engine does not support this diagram family.",
    "theme-unapplied":
      "The selected engine cannot reproduce this theme property exactly.",
    "theme.source-conflict":
      "An authored style conflicts with a required theme property.",
    "appearance.theme-conflict":
      "An appearance option conflicts with a required theme property.",
    "font.unavailable":
      "A requested font is unavailable under the selected acceptance policy.",
    "font.source-unavailable":
      "A font named in the manuscript is not available locally.",
    "font.substitution":
      "An installed alternative was selected from the explicit font candidates.",
    "font.source-substitution":
      "A source-authored font was replaced under the viewing policy.",
    "font.glyph-missing":
      "The selected font does not cover all of the manuscript's characters.",
    "font.coverage-unavailable":
      "The renderer could not verify font coverage for this output.",
    "paper.overflow": "The complete diagram exceeds the usable page area.",
    "paper.below-minimum":
      "At this placement, measured text or rules are below the required physical minimum.",
    "paper-fold-unavailable":
      "The requested folding arrangement could not be accepted. Inspect the returned layout.",
    "measurement.missing":
      "A required physical measurement could not be established.",
    "native-label-geometry":
      "The renderer could not verify all required label geometry.",
    "native-label-overflow":
      "Measured diagram labels extend beyond their accepted area.",
    "native-label-readability": "A label readability check needs attention.",
    "native-fold-unsupported":
      "Flowchart folding is unavailable for this diagram family.",
    "native-height-unsupported":
      "Height filling is unavailable for this diagram family.",
    "native-orientation-unsupported":
      "Direction comparison is unavailable for this diagram family. Preserve the manuscript's direction.",
    "c4-repeated-relation":
      "This repeated C4 relationship is outside the verified print-layout subset. Keep the source and review the supported C4Dynamic forms.",
    "manuscript-option.invalid":
      "A Zugumi option in the manuscript is invalid.",
    "appearance.low-contrast":
      "The selected appearance does not meet the contrast check.",
    "render.failed":
      "Rendering did not complete. Review the manuscript and the selected engine.",
    "engine-error":
      "The selected renderer could not produce an accepted drawing.",
  };

  const settings = () =>
    Object.fromEntries(
      Object.entries(choices).map(([key, input]) => [key, input.value]),
    );
  const fingerprint = () =>
    JSON.stringify({ source: source.value, ...settings() });
  const mm = (value) => api.ptToMm(value).toFixed(1).replace(/\.0$/u, "");
  const dimensions = (value) =>
    `${mm(value.widthPt)} × ${mm(value.heightPt)} mm`;
  const say = (message, tone = "neutral") => {
    status.textContent = message;
    status.dataset.tone = tone;
  };

  function showDiagnostics(items, empty = "No diagnostics were returned.") {
    byId("diagnostic-summary").textContent =
      `Diagnostics${items.length ? ` · ${items.length}` : ""}`;
    const list = byId("diagnostic-list");
    list.replaceChildren();
    if (!items.length) {
      const item = document.createElement("li");
      item.textContent = empty;
      list.append(item);
    }
    for (const diagnostic of items) {
      const item = document.createElement("li");
      const code = document.createElement("code");
      code.textContent = diagnostic.code;
      const explanation = document.createElement("div");
      explanation.textContent =
        summaries[diagnostic.code] ??
        "The renderer reported a condition for review. Inspect its code and values below.";
      const values = document.createElement("pre");
      values.className = "diagnostic-values";
      const fields = [
        ["Path", diagnostic.path],
        ["Location", diagnostic.location],
        ["Expected", diagnostic.expected],
        ["Actual", diagnostic.actual],
        ["Cause", diagnostic.foldCause],
      ].filter(([, value]) => value !== undefined);
      values.textContent = fields
        .map(
          ([name, value]) =>
            `${name}: ${typeof value === "string" ? value : JSON.stringify(value)}`,
        )
        .join("\n");
      item.append(code, explanation, values);
      list.append(item);
    }
  }

  function blankPreview(message) {
    const placeholder = document.createElement("p");
    placeholder.className = "placeholder";
    placeholder.textContent = message;
    drawing.replaceChildren(placeholder);
    byId("diagram-size").textContent = "Not rendered";
    byId("paper-fit").textContent = "Not checked";
    byId("selected-font").textContent = "Not resolved";
  }

  function updatePage() {
    const [width, height] =
      choices.paper.value === "A4" ? [210, 297] : [148, 210];
    byId("paper-label").textContent = choices.paper.value;
    byId("paper-sheet").style.aspectRatio = `${width} / ${height}`;
    drawing.style.inset = `${(15 / height) * 100}% ${(15 / width) * 100}%`;
    byId("area-size").textContent = `${width - 30} × ${height - 30} mm`;
    byId("source-length").textContent =
      `${Array.from(source.value).length.toLocaleString("en")} characters`;
    byId("save-source").disabled = source.value.length === 0;
    byId("policy-help").textContent =
      choices.mode.value === "proof"
        ? "Proof uses strict acceptance checks. An unsuccessful request produces diagnostics and no downloadable SVG. All pages use 15 mm margins."
        : "View permits supported theme differences. It is not a print proof. Page overflow and automatic engine substitution remain disabled.";
  }

  function invalidate() {
    generation += 1;
    active?.abort();
    active = null;
    accepted = null;
    saveSvg.disabled = true;
    preview.setAttribute("aria-busy", "false");
    renderButton.disabled = !ready || !source.value.trim();
    renderButton.textContent = "Render diagram";
    source.removeAttribute("aria-invalid");
    updatePage();
    blankPreview("Render the current manuscript to see its layout.");
    showDiagnostics([], "The current manuscript has not been checked.");
    say(
      ready
        ? "Changes pending. Render to update the preview and SVG download."
        : setupMessage,
      ready ? "neutral" : "error",
    );
  }

  async function render() {
    if (!ready || !source.value.trim()) return;
    active?.abort();
    const controller = new AbortController();
    active = controller;
    const ticket = ++generation;
    const key = fingerprint();
    const manuscript = source.value;
    const selected = settings();
    accepted = null;
    saveSvg.disabled = true;
    renderButton.disabled = true;
    renderButton.textContent = "Rendering…";
    preview.setAttribute("aria-busy", "true");
    blankPreview("Measuring fonts and laying out the diagram…");
    showDiagnostics([], "Checks are running.");
    say("Rendering the current manuscript…");
    const isCurrent = () =>
      ticket === generation &&
      key === fingerprint() &&
      !controller.signal.aborted;
    try {
      const useJapanese =
        selected.font === "japanese" ||
        (selected.font === "auto" &&
          /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u.test(
            manuscript,
          ));
      const fonts = useJapanese ? japanese : latin;
      const theme = {
        ...api.builtinThemes[selected.theme],
        fonts: { node: fonts, edge: fonts, group: fonts },
      };
      const result = await api.renderDiagram({
        source: manuscript,
        mermaid: globalThis.mermaid,
        engine: selected.engine,
        mode: selected.mode,
        theme,
        paper: api.paperPreset(selected.paper, 15, 1),
        paperFit: "auto",
        ...(selected.engine === "print" &&
        api.standardDiagramType(manuscript) === "flowchart"
          ? { paperFold: "auto" }
          : {}),
        allowFontFallback: true,
        ...(selected.mode === "view"
          ? {
              allowThemeDifferences: [
                "groupHeader",
                "colors.band",
                "colors.accent",
                "sizes.paddingPt",
                "sizes.edgePaddingPt",
              ],
            }
          : {}),
        signal: controller.signal,
      });
      if (!isCurrent()) return;
      showDiagnostics(result.diagnostics);
      if (!result.ok) {
        blankPreview(
          "No SVG was accepted for this request. Review the diagnostics below.",
        );
        byId("paper-fit").textContent = "No accepted output";
        say(
          `${selected.mode === "proof" ? "Proof" : "View"} request failed. The manuscript is unchanged; SVG download is unavailable.`,
          "error",
        );
        if (
          result.diagnostics.some(
            (item) => item.path === "source" || item.code === "syntax-error",
          )
        )
          source.setAttribute("aria-invalid", "true");
        return;
      }
      if (result.source !== manuscript) throw Error("source-preservation");
      const parsed = new DOMParser().parseFromString(
        result.svg,
        "image/svg+xml",
      );
      if (
        parsed.querySelector("parsererror") ||
        parsed.documentElement.localName !== "svg"
      )
        throw Error("invalid-svg");
      const svg = document.importNode(parsed.documentElement, true);
      svg.style.width = `${(result.placement.after.widthPt / result.paper.widthPt) * 100}%`;
      svg.style.height = "auto";
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", "Rendered diagram preview");
      drawing.replaceChildren(svg);
      byId("diagram-size").textContent = dimensions(result.placement.after);
      byId("paper-fit").textContent = result.fits
        ? "Within the usable area"
        : "Exceeds the usable area";
      byId("selected-font").textContent = [
        ...new Set(Object.values(result.fonts)),
      ].join(", ");
      source.removeAttribute("aria-invalid");
      accepted = { key, result, selected };
      saveSvg.disabled = false;
      const notes = result.diagnostics.length
        ? ` ${result.diagnostics.length} diagnostic${result.diagnostics.length === 1 ? "" : "s"} to review.`
        : "";
      say(
        selected.mode === "proof"
          ? `Proof checks passed. Inspect the drawing before printing.${notes}`
          : `View rendered. This result is not a print proof.${notes}`,
        selected.mode === "proof" && result.fits && !result.diagnostics.length
          ? "success"
          : "warning",
      );
    } catch {
      if (!isCurrent()) return;
      accepted = null;
      saveSvg.disabled = true;
      blankPreview("The request could not be completed.");
      say(
        "Rendering failed. Your source is unchanged. Check the local build and try again.",
        "error",
      );
      showDiagnostics([{ code: "render.failed", path: "render" }]);
    } finally {
      if (ticket === generation) {
        active = null;
        preview.setAttribute("aria-busy", "false");
        renderButton.disabled = !source.value.trim();
        renderButton.textContent = "Render diagram";
      }
    }
  }

  function download(name, text, type) {
    const url = URL.createObjectURL(new Blob([text], { type }));
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  source.addEventListener("input", invalidate);
  for (const input of Object.values(choices))
    input.addEventListener("change", invalidate);
  byId("render-form").addEventListener("submit", (event) => {
    event.preventDefault();
    void render();
  });
  source.addEventListener("keydown", (event) => {
    if (
      event.key === "Enter" &&
      (event.ctrlKey || event.metaKey) &&
      !event.isComposing
    ) {
      event.preventDefault();
      void render();
    }
  });
  byId("save-source").addEventListener("click", () => {
    download("zugumi-manuscript.mmd", source.value, "text/plain;charset=utf-8");
  });
  saveSvg.addEventListener("click", () => {
    if (!accepted || accepted.key !== fingerprint()) {
      invalidate();
      return;
    }
    download(
      `zugumi-${accepted.selected.paper}-${accepted.result.engine}-${accepted.selected.mode}.svg`,
      accepted.result.svg,
      "image/svg+xml;charset=utf-8",
    );
  });
  window.addEventListener("pagehide", () => active?.abort());

  updatePage();
  if (!ready) {
    renderButton.disabled = true;
    say(setupMessage, "error");
    blankPreview("Build the repository to load the renderer.");
    showDiagnostics(
      [],
      "The renderer is unavailable; no manuscript checks have run.",
    );
    return;
  }
  byId("version").textContent = api.version;
  if (!globalThis.ZugumiBeautiful) {
    const option = choices.engine.querySelector('option[value="beautiful"]');
    option.disabled = true;
    option.textContent = "Beautiful · asset missing";
  }
  void render();
})();
