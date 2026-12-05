/* Browser-only proof tools for the authored, trusted development manuscripts. */
globalThis.ZugumiSystemProofs = (() => {
  const family = "Noto Sans CJK JP";
  async function prepareFont(encoded) {
    const bytes = Uint8Array.from(atob(encoded), (c) => c.codePointAt(0));
    const face = await new FontFace(family, bytes).load();
    document.fonts.add(face);
    const style = document.createElement("style");
    // Some native types use an inline face during initial layout.
    style.textContent = `svg text, svg tspan {font-family:"${family}" !important}`;
    document.head.append(style);
    await document.fonts.ready;
  }

  // Compute physical size from the SVG coordinate system, independent of the test viewport.
  function measure(markup) {
    const parsed = new DOMParser().parseFromString(markup, "image/svg+xml");
    if (parsed.querySelector("parsererror"))
      throw Error("Invalid upstream SVG XML");
    const svg = document.importNode(parsed.documentElement, true);
    const v = svg.viewBox.baseVal;
    if (!(v.width > 0 && v.height > 0)) throw Error("Missing diagram bounds");
    svg.setAttribute("width", v.width);
    svg.setAttribute("height", v.height);
    svg.style.removeProperty("max-width");
    svg.style.removeProperty("width");
    svg.style.removeProperty("height");
    const tray = document.createElement("div");
    tray.style.cssText = "position:absolute;top:0;left:0;width:max-content";
    document.body.appendChild(tray);
    try {
      tray.appendChild(svg);
      if (svg.querySelector("foreignObject,script"))
        throw Error("Non-vector content found");
      const allText = [...svg.querySelectorAll("text")].filter((t) =>
        t.textContent.trim(),
      );
      const pieces = [...svg.querySelectorAll("text,tspan")].filter(
        (n) =>
          [...n.childNodes].some(
            (c) => c.nodeType === Node.TEXT_NODE && c.data.trim(),
          ) && n.getBBox().width > 0,
      );
      const usable = pieces.filter((t) => {
        const css = getComputedStyle(t);
        return (
          css.display !== "none" &&
          css.visibility !== "hidden" &&
          t.getScreenCTM()
        );
      });
      const rootScale = Math.hypot(svg.getScreenCTM().c, svg.getScreenCTM().d);
      const sizes = usable.map((text) => {
        const m = text.getScreenCTM();
        return (
          (parseFloat(getComputedStyle(text).fontSize) * Math.hypot(m.c, m.d)) /
          rootScale
        );
      });
      if (!sizes.length || !Math.min(...sizes))
        throw Error("No readable labels");
      const bounds = svg.getBoundingClientRect();
      const outside = usable.flatMap((text) => {
        const r = text.getBoundingClientRect();
        const overflow = Math.max(
          bounds.left - r.left,
          r.right - bounds.right,
          bounds.top - r.top,
          r.bottom - bounds.bottom,
        );
        return overflow > 1
          ? [
              {
                text: text.textContent,
                pixels: Math.round(100 * overflow) / 100,
              },
            ]
          : [];
      });
      return {
        svg: new XMLSerializer().serializeToString(svg),
        labels: allText.map((t) => t.textContent.trim()),
        viewBox: [v.x, v.y, v.width, v.height],
        minCssPx: Math.min(...sizes),
        textPieces: usable.length,
        outside,
        families: [
          ...new Set(
            usable.map((t) =>
              getComputedStyle(t).fontFamily.replaceAll('"', ""),
            ),
          ),
        ],
        foreignObjects: svg.querySelectorAll("foreignObject").length,
      };
    } finally {
      tray.remove();
    }
  }
  async function standard({ source, size }) {
    const api = globalThis.Zugumi;
    const result = await api.renderStandardDiagram({
      source,
      mermaid,
      fontFamily: family,
      paper: api.paperPreset(size),
    });
    if (!result.ok)
      throw Error(result.diagnostics.map((d) => d.message).join(" "));
    return { ...measure(result.svg), placement: result.paperLayout };
  }
  return { prepareFont, standard, measure };
})();
