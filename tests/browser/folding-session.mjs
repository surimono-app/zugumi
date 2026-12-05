() => {
  const byId = (id) => document.getElementById(id);
  const papers = byId("papers");
  const renderer = Zugumi.renderDiagram;
  const active = new Map();
  let gate;
  let completed = 0;
  let releasedOldCalls = 0;
  let deferredStarts = 0;

  new MutationObserver((records) => {
    if (
      papers.getAttribute("aria-busy") === "false" &&
      records.some((record) => record.oldValue === "true")
    )
      completed++;
  }).observe(papers, {
    attributes: true,
    attributeOldValue: true,
    attributeFilter: ["aria-busy"],
  });

  Object.defineProperty(Zugumi, "renderDiagram", {
    configurable: true,
    value: async (request) => {
      const current = gate;
      const result = await renderer(request);
      if (current) {
        current.started++;
        deferredStarts++;
        await current.wait;
        if (!request.signal.aborted)
          throw new Error("Old paper did not receive abort");
        releasedOldCalls++;
        if (current.throwOnRelease) throw new Error("検証用の遅延失敗");
      }
      if (!request.signal.aborted) {
        const size =
          request.paper.widthPt === Zugumi.paperPreset("A4").widthPt
            ? "A4"
            : "A5";
        active.set(size, { request, result });
      }
      return result;
    },
  });

  function setMenu(id, value) {
    const menu = byId(id);
    if (menu.value === value) return;
    menu.value = value;
    if (menu.value !== value)
      throw new Error(`Unknown selection ${id} = ${value}`);
    menu.dispatchEvent(new Event("change", { bubbles: true }));
  }
  function select(state) {
    setMenu("mode", state.mode);
    setMenu("manuscript", state.id);
    setMenu("theme", state.theme);
    setMenu("paper-fold", state.policy);
    byId("fold-elongated").checked = state.trigger === "elongated";
    byId("fold-elongated").dispatchEvent(
      new Event("change", { bubbles: true }),
    );
    for (const size of ["A4", "A5"])
      byId(`height-${size.toLowerCase()}`).value = state.height?.[size] ?? "";
    byId("height-form").requestSubmit();
  }
  function check(state) {
    const source =
      state.source ??
      ZugumiCatalog.manuscripts.find((m) => m.id === state.id).source;
    const sheets = [];
    for (const col of document.querySelectorAll(".column")) {
      const size = col.dataset.size;
      const { request, result } = active.get(size);
      const height = state.height?.[size];
      const pt =
        height === undefined
          ? Zugumi.paperPreset(size).heightPt
          : Zugumi.mmToPt(height);
      const svg = col.querySelector(".drawing svg");
      const save = col.querySelector(".save");
      if (
        request.source !== source ||
        result.source !== source ||
        byId("source").textContent !== source ||
        request.mode !== state.mode ||
        request.paperFold !== state.policy ||
        request.paperFoldWhen !== state.trigger ||
        request.theme.id !== state.theme ||
        Math.abs(request.paper.heightPt - pt) > 0.00001
      )
        throw new Error(`Rendered settings or source are stale on ${size}`);
      if (result.ok !== !!svg || (result.ok && save.hidden))
        throw new Error(`Unexpected sheet state ${size}`);
      const fold = result.layout?.fold;
      const kind = !result.ok ? "rejected" : (fold?.axis ?? "normal");
      const expected = state.expected?.[size];
      if (expected && !expected.includes(kind))
        throw new Error(`${size} expected ${expected}, rendered ${kind}`);
      if (result.ok) {
        if (
          result.layout.nodes.length !==
            svg.querySelectorAll("[data-node]").length ||
          result.layout.edges.length !==
            svg.querySelectorAll("[data-edge]").length
        )
          throw new Error("Drawing lost nodes or edges");
        if (
          fold &&
          !col
            .querySelector(".dimensions")
            .textContent.includes(
              fold.lanes + (fold.axis === "rows" ? "行" : "列"),
            )
        )
          throw new Error("Applied fold is missing from the rendered sheet");
        if (
          !save.download.includes(`-${state.theme}`) ||
          !save.download.endsWith(`-${size}.svg`)
        )
          throw new Error("Save filename refers to other settings");
        if (
          state.policy !== "off" &&
          !save.download.includes(`-fold-${state.policy}`)
        )
          throw new Error("Save filename has no folding policy");
        const canonical = new DOMParser().parseFromString(
          result.svg,
          "image/svg+xml",
        ).documentElement;
        if (!canonical.isEqualNode(svg))
          throw new Error("Displayed SVG differs from renderer");
      }
      sheets.push(kind);
    }
    return sheets;
  }
  window.foldRun = {
    select,
    check,
    get completed() {
      return completed;
    },
    defer(throwOnRelease) {
      let release;
      const wait = new Promise((resolve) => {
        release = resolve;
      });
      gate = { wait, release, started: 0, throwOnRelease };
    },
    get started() {
      return gate?.started;
    },
    supersede(state) {
      const old = gate;
      gate = undefined;
      select(state);
      return old.release;
    },
    release() {
      this.releaseOld();
      this.releaseOld = undefined;
    },
    get finishedOld() {
      return releasedOldCalls;
    },
    get deferredStarts() {
      return deferredStarts;
    },
  };
};
