// The native runner calls this in its retained WKContentWorld. The same
// function is used by the Linux smoke test for the browser-side contract.
globalThis.runZugumiMacProof = async (input) => {
  const pre = document.querySelector(".mermaid-block > .mermaid-source");
  pre.textContent = input.source;
  globalThis.surimonoRenderedDiagrams = new Set();
  const attempt = await globalThis.ZugumiSurimono.renderBlock(pre, {
    widthPx: input.widthPx,
    heightPx: input.heightPx,
    plannedScale: input.scale,
    request: {
      engine: "print",
      mermaid: globalThis.mermaid,
      mode: "proof",
      // 7.55/0.51 reserve accounts for the quantization previously measured
      // in Linux. The native test still checks the actual PDF against 7.5/0.5.
      theme: {
        schemaVersion: 1,
        id: "mac-print-proof",
        version: "1",
        fonts: { node: [input.font], edge: [input.font], group: [input.font] },
        sizes: { edgePt: 7.55, rulePt: 0.51 },
      },
      availableFonts: [input.font],
      allowVerticalPagination: false,
    },
  });
  if (!attempt.ok) {
    return {
      ok: false,
      sourcePreserved:
        attempt.source === input.source &&
        pre.isConnected &&
        pre.textContent === input.source,
      source: attempt.source,
      svgCount: document.querySelectorAll(".mermaid-block > svg").length,
      diagnostics: attempt.diagnostics.map(({ code, path }) => ({
        code,
        path,
      })),
    };
  }
  const finished = globalThis.ZugumiSurimono.finishPlacement(attempt);
  if (!finished.ok) throw new Error(JSON.stringify(finished.diagnostics));
  const whole = attempt.svg.surimonoWhole;
  if (
    !whole ||
    whole === attempt.svg ||
    !globalThis.surimonoRenderedDiagrams.has(attempt.svg)
  ) {
    throw new Error("用紙用SVGと保存用原図を独立して登録できませんでした。");
  }
  await document.fonts.ready;
  if (input.scenario === "sankey") {
    const xml = new XMLSerializer();
    return {
      ok: true,
      fits: attempt.result.fits,
      sourcePreserved:
        attempt.result.source === input.source && !pre.isConnected,
      source: attempt.result.source,
      whole: xml.serializeToString(whole),
      paper: xml.serializeToString(attempt.svg),
    };
  }
  const pageBox = attempt.svg.getBoundingClientRect();
  const positionChecks = [
    "観察記録を募る",
    "誌面を組む",
    "冊子を綴じる",
    "観察会で配る",
  ];
  const labels = [...attempt.svg.querySelectorAll("text[data-zg-role='node']")];
  const anchors = positionChecks.map((label) => {
    const text = labels.find((element) => element.textContent === label);
    if (!text)
      throw new Error(`図上で検査対象のラベルを見つけられません。${label}`);
    const box = text.getBoundingClientRect();
    return {
      label,
      x: (box.x + box.width / 2 - pageBox.x) / pageBox.width,
      y: (box.y + box.height / 2 - pageBox.y) / pageBox.height,
    };
  });
  return {
    ok: true,
    sourcePreserved: attempt.result.source === input.source && !pre.isConnected,
    source: attempt.result.source,
    svg: new XMLSerializer().serializeToString(whole),
    fonts: attempt.result.fonts,
    anchors,
    fits: attempt.result.fits,
    originalViewBox: attempt.result.viewBox,
    intrinsic: attempt.result.placement.before,
    placed: attempt.result.placement.after,
    additionalScale: finished.additionalScale,
    diagnostics: attempt.result.diagnostics.map((d) => d.code),
  };
};
