// The entry page and the specimen catalogue also open on machines without
// Japanese system fonts. Load the same licensed subsets as the comparison.
(() => {
  async function loadFonts() {
    if (!globalThis.ZugumiPreviewFontData || typeof FontFace !== "function")
      return;
    await Promise.all(
      globalThis.ZugumiPreviewFontData.faces.map(async (entry) => {
        const family = entry.family.includes("Serif")
          ? "Zugumi Reader Serif"
          : "Zugumi Reader Sans";
        const bytes = Uint8Array.from(atob(entry.woff), (c) => c.charCodeAt(0));
        const face = await new FontFace(family, bytes).load();
        document.fonts.add(face);
      }),
    );
  }
  globalThis.ZugumiReaderFontsReady = loadFonts().catch(() => {});
})();
