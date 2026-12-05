async (scenario) => {
  const get = (id) => document.getElementById(id);
  const paper = get("papers");
  const columns = Array.from(paper.querySelectorAll(".column"));
  const ensure = (ok, why) => {
    if (!ok) throw new Error(why);
  };
  const select = (
    source,
    engine = "print",
    theme = "sumikei",
    mode = "view",
  ) => {
    get("manuscript").value = source;
    get("engine").value = engine;
    get("theme").value = theme;
    get("mode").value = mode;
    get("mode").dispatchEvent(new Event("change", { bubbles: true }));
  };
  const ready = () =>
    new Promise((resolve, reject) => {
      if (paper.getAttribute("aria-busy") === "false") return resolve();
      const observer = new MutationObserver(() => {
        if (paper.getAttribute("aria-busy") !== "false") return;
        clearTimeout(deadline);
        observer.disconnect();
        resolve();
      });
      const deadline = setTimeout(() => {
        observer.disconnect();
        reject(new Error(`Still busy: ${get("status").textContent}`));
      }, 15000);
      observer.observe(paper, {
        attributes: true,
        attributeFilter: ["aria-busy"],
      });
    });
  // A deferred public call gives the test precise control over when an old
  // response arrives. The selected engine still generates each successful SVG.
  const api = globalThis.Zugumi;
  const render = api.renderDiagram;
  const renderedSheets = new Map();
  let currentGate = null;
  function hold() {
    let release;
    const promise = new Promise((resolve) => {
      release = resolve;
    });
    currentGate = { promise, release, started: 0, aborted: 0 };
    return currentGate;
  }
  async function waitForBoth(gate) {
    // Font loading is asynchronous even when local assets are already cached.
    for (let attempt = 0; attempt < 100; attempt++) {
      if (gate.started === 2) return;
      await new Promise((resolve) => setTimeout(resolve, 10));
    }
    throw new Error("Both paper renderers did not enter the controlled call");
  }
  Object.defineProperty(api, "renderDiagram", {
    configurable: true,
    value: async (options) => {
      const gate = currentGate;
      if (gate) {
        gate.started++;
        options.signal.addEventListener("abort", () => gate.aborted++, {
          once: true,
        });
        const rejectPaper = await gate.promise;
        if (
          rejectPaper === "both" ||
          (rejectPaper === "A4" &&
            options.paper.widthPt === api.paperPreset("A4").widthPt)
        ) {
          throw new Error("検証用の描画失敗");
        }
      }
      const result = await render(options);
      if (result.ok && !options.signal.aborted) {
        const size =
          options.paper.widthPt === api.paperPreset("A4").widthPt ? "A4" : "A5";
        renderedSheets.set(size, result);
      }
      return result;
    },
  });
  const verifyPending = () => {
    ensure(
      paper.getAttribute("aria-busy") === "true",
      "The pending request lost its busy state",
    );
    ensure(
      get("status").textContent.includes("組版中"),
      "The pending status was overwritten",
    );
    ensure(
      globalThis.svgBlobProbe.size === 0,
      "The previous source still owns a downloadable URL",
    );
    for (const col of columns) {
      const save = col.querySelector("a.save");
      ensure(
        save.hidden && !save.hasAttribute("href"),
        "A previous download is still actionable",
      );
      ensure(
        !col.querySelector(".drawing svg"),
        "The previous drawing is still mounted",
      );
      ensure(
        !col.querySelector(".failure"),
        "A previous diagnosis is still visible",
      );
    }
  };
  async function verifyLatest(id, expectedCount, options = {}) {
    const entry = globalThis.ZugumiCatalog.manuscripts.find((m) => m.id === id);
    ensure(
      get("source").textContent === entry.source,
      "Published source differs from selection",
    );
    ensure(
      get("status").textContent.includes(`${expectedCount} 枚のSVGを生成`),
      "Wrong completion count",
    );
    ensure(
      globalThis.svgBlobProbe.size === expectedCount,
      "The number of live SVG URLs differs",
    );
    const results = [];
    for (const col of columns) {
      const size = col.dataset.size;
      ensure(
        col.querySelector(".running span").textContent === entry.name,
        "Wrong paper header",
      );
      const save = col.querySelector("a.save");
      const svg = col.querySelector(".drawing svg");
      if (!svg) {
        ensure(
          save.hidden && !save.hasAttribute("href"),
          "A failed paper has a download",
        );
        ensure(!!col.querySelector(".failure"), "Missing paper-level failure");
        results.push({ size, svg: false });
        continue;
      }
      const blob = globalThis.svgBlobProbe.get(save.href);
      ensure(!save.hidden && blob, "Visible diagram has no matching live link");
      ensure(
        save.download ===
          `${id}-${get("engine").value}-${get("theme").value}-${size}.svg`,
        "Wrong download filename",
      );
      const generated = renderedSheets.get(size);
      ensure(
        generated?.source === entry.source,
        "The renderer returned a different source",
      );
      const plain = new DOMParser().parseFromString(
        generated.svg,
        "image/svg+xml",
      ).documentElement;
      ensure(
        plain.isEqualNode(svg),
        "The displayed SVG differs from the current render result",
      );
      const downloaded = await blob.text();
      const standalone =
        globalThis.ZugumiPreviewFonts?.standalone(
          generated.svg,
          generated.fonts,
        ) ?? generated.svg;
      ensure(
        downloaded === standalone,
        "Saved SVG differs from the current standalone output",
      );
      const saved = new DOMParser().parseFromString(
        downloaded,
        "image/svg+xml",
      ).documentElement;
      if (options.text)
        ensure(
          saved.textContent.includes(options.text),
          "Expected label missing from download",
        );
      results.push({ size, svg: true, bytes: blob.size });
    }
    ensure(
      results.filter((r) => r.svg).length === expectedCount,
      "Wrong number of displayed sheets",
    );
    return results;
  }
  if (scenario === "pending") {
    const deferred = hold();
    select("decision");
    verifyPending();
    await waitForBoth(deferred);
    deferred.release(null);
    await ready();
    return verifyLatest("decision", 2, { text: "受付へ差し戻す" });
  }
  if (scenario === "stale-rejection") {
    const old = hold();
    select("decision");
    await waitForBoth(old);
    const latest = hold();
    select("long-chain");
    await waitForBoth(latest);
    old.release("both");
    await new Promise((resolve) => setTimeout(resolve, 0));
    ensure(
      old.started === 2 && old.aborted === 2,
      "Superseded request was not aborted",
    );
    verifyPending();
    latest.release(null);
    await ready();
    return verifyLatest("long-chain", 2, { text: "台帳を閉じる" });
  }
  if (scenario === "partial-rejection") {
    const deferred = hold();
    select("decision");
    await waitForBoth(deferred);
    deferred.release("A4");
    await ready();
    const sheets = await verifyLatest("decision", 1);
    ensure(!sheets[0].svg && sheets[1].svg, "Expected only A4 to fail");
    ensure(
      columns[0].querySelector(".failure").textContent.includes("検証用"),
      "Missing exception detail",
    );
    currentGate = null;
    select("field-notes");
    await ready();
    await verifyLatest("field-notes", 2, { text: "配布部数を記録する" });
    return { sheetsAfterFailure: sheets, recovered: true };
  }
  if (scenario === "native-burst") {
    // Dispatch actual redraws, sometimes before font readiness and sometimes
    // after Mermaid has entered its asynchronous renderer.
    const inputs = ["field-notes", "long-chain", "decision", "horizontal"];
    for (let index = 0; index < 48; index++) {
      select(inputs[index % inputs.length], index % 3 ? "mermaid" : "print");
      if (index % 4 === 0)
        await new Promise((resolve) => setTimeout(resolve, 12));
    }
    select("long-chain", "print", "shoseki");
    await ready();
    const sheets = await verifyLatest("long-chain", 2, {
      text: "台帳を閉じる",
    });
    return { changes: 48, sheets };
  }
  const pending = [];
  for (let i = 0; i < 40; i++) {
    pending.push(hold());
    select(i % 2 ? "horizontal" : "decision", i % 3 ? "mermaid" : "beautiful");
    await waitForBoth(pending.at(-1));
  }
  currentGate = null;
  select("field-notes", "print", "shoseki");
  await ready();
  // The promises deliberately finish in reverse order, mixing success and rejection.
  for (const [i, gate] of pending.reverse().entries())
    gate.release(i % 2 ? null : "both");
  await new Promise((resolve) => setTimeout(resolve, 0));
  ensure(
    pending.every((g) => g.started === 2 && g.aborted === 2),
    "Some superseded renders survived",
  );
  return {
    superseded: pending.length,
    final: await verifyLatest("field-notes", 2, { text: "配布部数を記録する" }),
  };
};
