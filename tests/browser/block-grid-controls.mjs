// Invoke in a loaded distribution with its registered fonts and one captured
// provider SVG. Fixed and auto receive identical provider bytes in each pair.
export async function inspectBlockGridControls(Zugumi, source, providerSvg) {
  function changed(edit) {
    const doc = new DOMParser().parseFromString(providerSvg, "image/svg+xml");
    edit(doc.documentElement);
    return new XMLSerializer().serializeToString(doc);
  }
  async function drawing(markup, fit) {
    let draws = 0;
    const result = await Zugumi.renderDiagram({
      source,
      engine: "print",
      theme: Zugumi.builtinThemes.sumikei,
      paper: Zugumi.paperPreset("A5"),
      paperFit: fit,
      mode: "proof",
      allowFontFallback: true,
      allowThemeDifferences: [
        "groupHeader",
        "colors.band",
        "colors.accent",
        "sizes.paddingPt",
        "sizes.edgePaddingPt",
      ],
      mermaid: {
        initialize() {},
        async parse() {
          return true;
        },
        async render() {
          draws++;
          return { svg: markup };
        },
      },
    });
    if (!result.ok || draws !== 1 || !result.svg)
      throw Error(
        `Unexpected provider rendering: ${JSON.stringify(result.diagnostics)}`,
      );
    const doc = new DOMParser().parseFromString(result.svg, "image/svg+xml");
    // Normalization generates a fresh prefix for each call.
    return result.svg.replaceAll(
      doc.documentElement.id.replace(/-0$/u, ""),
      "block-test",
    );
  }
  const edge = (svg) => svg.querySelector("g.block > path[data-edge]");
  const mutations = {
    unmodified: null,
    owner: (svg) => edge(svg).setAttribute("data-id", "foreign-edge"),
    direction: (svg) => edge(svg).setAttribute("data-points", btoa("[]")),
    nodeIdentity: (svg) =>
      svg.querySelector("g.node").setAttribute("id", "unrelated"),
    marker: (svg) =>
      svg
        .querySelector("marker[id$='_block-pointEnd']")
        .setAttribute("refX", "4"),
    edgeOrder: (svg) => svg.querySelector("g.block").append(edge(svg)),
    unknownChild: (svg) =>
      svg
        .querySelector("g.block")
        .append(svg.ownerDocument.createElementNS(svg.namespaceURI, "g")),
    outerMargin: (svg) => {
      const [x, y, w, h] = svg.getAttribute("viewBox").split(" ").map(Number);
      svg.setAttribute("viewBox", [x - 3, y, w + 3, h].join(" "));
    },
  };
  const rows = [];
  for (const [name, edit] of Object.entries(mutations)) {
    const markup = edit ? changed(edit) : providerSvg;
    const fixed = await drawing(markup, "fixed"),
      auto = await drawing(markup, "auto");
    if ((fixed === auto) !== Boolean(edit))
      throw Error(`Unexpected SVG comparison for ${name}`);
    rows.push({ name, identical: fixed === auto });
  }
  return rows;
}
