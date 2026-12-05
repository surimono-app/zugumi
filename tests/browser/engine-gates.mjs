// Consumer-facing checks run against the built classic scripts on a blank page.
export async function checkEngineGates({ source, mermaid, api }) {
  let checked = 0;
  const assert = (condition, hint) => {
    if (!condition) throw new Error(hint);
    checked++;
  };
  const allowed = [
    "sizes.paddingPt",
    "sizes.edgePaddingPt",
    "groupHeader",
    "colors.band",
  ];
  const base = {
    mermaid,
    source,
    availableFonts: ["Noto Sans CJK JP"],
    allowThemeDifferences: allowed,
    mode: "view",
    allowOverflow: true,
  };
  const draw = (engine, extra = {}) =>
    api.renderDiagram({ ...base, engine, ...extra });
  const xml = (result) => {
    assert(
      result.ok,
      result.diagnostics
        .map((d) => `${d.code} ${d.path} ${d.message}`)
        .join("\n"),
    );
    return new DOMParser().parseFromString(result.svg, "image/svg+xml");
  };
  const labels = (doc, role) =>
    [...doc.querySelectorAll(`text[data-zg-role="${role}"]`)].map(
      (el) => el.textContent,
    );
  for (const engine of ["mermaid", "beautiful", "print"]) {
    const drawResult = await draw(engine);
    const doc = xml(drawResult);
    assert(drawResult.engine === engine, `${engine} selected`);
    assert(doc.querySelectorAll("g.node").length === 14, `${engine} 14 nodes`);
    assert(
      doc.querySelectorAll("[data-zg-rule=edge]").length === 14,
      `${engine} 14 edges`,
    );
    assert(
      doc.querySelectorAll("g.cluster").length === 2,
      `${engine} two groups`,
    );
    assert(
      [...doc.querySelectorAll("[data-zg-rule=edge]")].every((el) =>
        el.hasAttribute("marker-end"),
      ),
      `${engine} arrowheads`,
    );
    const outline = doc.querySelector('g[data-node="outline"] text');
    assert(
      outline &&
        [...outline.children].filter((el) => el.localName === "tspan").length >=
          2,
      `${engine} explicit line break`,
    );
    assert(
      labels(doc, "node").includes("特集の構成を決める"),
      `${engine} searchable`,
    );
    assert(
      labels(doc, "edge").sort().join("|") ===
        ["海辺", "林", "比較できる過去記事がある場合"].sort().join("|"),
      `${engine} visible labels`,
    );
    assert(
      !doc.querySelector("foreignObject,image,style,script"),
      `${engine} static`,
    );
    assert(
      !doc.documentElement.outerHTML.includes("fonts.googleapis.com"),
      `${engine} offline font`,
    );
    const ids = [...doc.querySelectorAll("[id]")].map((el) => el.id);
    assert(new Set(ids).size === ids.length, `${engine} unique IDs`);
    for (const el of doc.querySelectorAll("[marker-start],[marker-end]")) {
      for (const attr of ["marker-start", "marker-end"]) {
        const value = el.getAttribute(attr) ?? "";
        const fragment = /^url\(#([^)]*)\)$/.exec(value);
        if (fragment)
          assert(
            !!doc.getElementById(fragment[1]),
            `${engine} resolves ${attr}`,
          );
      }
    }
  }
  const oneLine = "flowchart TD\nA --> B; B --> C";
  const twoLines = oneLine.replace("; ", "\n");
  const refusal = await draw("beautiful", {
    source: oneLine,
    mode: "proof",
    fallbacks: ["mermaid"],
  });
  assert(
    !refusal.ok &&
      refusal.diagnostics.some((d) => d.code === "beautiful-incompatible"),
    "proof refuses lossy parse",
  );
  const noFallback = await draw("beautiful", { source: oneLine, mode: "view" });
  assert(
    !noFallback.ok && noFallback.source === oneLine,
    "view without fallback retains original",
  );
  const allowedFallback = await draw("beautiful", {
    source: oneLine,
    fallbacks: ["mermaid"],
  });
  const fallback = xml(allowedFallback);
  assert(
    allowedFallback.engine === "mermaid" &&
      allowedFallback.diagnostics.some((d) => d.code === "engine-substituted"),
    "explicit whole-graph fallback",
  );
  assert(
    fallback.querySelectorAll("[data-zg-rule=edge]").length === 2 &&
      fallback.querySelectorAll("g.node").length === 3,
    "two semicolon connections survive",
  );
  const native = xml(await draw("beautiful", { source: twoLines }));
  assert(
    native.querySelectorAll("[data-zg-rule=edge]").length === 2,
    "native two-line rendering",
  );
  const bad = await draw("mermaid", { source: "flowchart TD\n A[忘れた括弧" });
  assert(
    !bad.ok && bad.diagnostics.some((d) => d.code === "syntax-error"),
    "syntax separately reported",
  );
  const c = new AbortController();
  c.abort();
  const cancel = await draw("mermaid", { signal: c.signal });
  assert(
    !cancel.ok && cancel.diagnostics.some((d) => d.code === "aborted"),
    "pre-aborted",
  );
  const mid = new AbortController();
  let release, entered;
  const waiting = new Promise((resolve) => {
    entered = resolve;
  });
  const hold = new Promise((resolve) => {
    release = resolve;
  });
  const deferred = {
    initialize() {},
    async parse() {
      entered();
      await hold;
      return {};
    },
    async render() {
      throw new Error("aborted task must not render");
    },
  };
  const pending = draw("mermaid", {
    source: twoLines,
    mermaid: deferred,
    signal: mid.signal,
  });
  await waiting;
  mid.abort();
  const stopped = await pending;
  assert(
    !stopped.ok && stopped.diagnostics.some((d) => d.code === "aborted"),
    "mid-flight abort resolves while engine busy",
  );
  release();
  const color = (c) => ({
    schemaVersion: 1,
    id: "custom",
    version: "1",
    colors: { rule: c },
  });
  const pair = await Promise.all([
    draw("mermaid", { source: twoLines, theme: color("#112233") }),
    draw("mermaid", { source: twoLines, theme: color("#445566") }),
  ]);
  for (const [i, result] of pair.entries()) {
    const doc = xml(result);
    assert(
      doc.querySelector("[data-zg-rule=edge]").getAttribute("stroke") ===
        ["rgb(17, 34, 51)", "rgb(68, 85, 102)"][i],
      "concurrent configuration isolated",
    );
  }
  const styledSource =
    "flowchart TD\nA[著者色]:::ink --> B\nclassDef ink fill:#ffaa88,stroke:#221100";
  for (const engine of ["mermaid", "beautiful", "print"]) {
    const d = xml(await draw(engine, { source: styledSource }));
    const node = d.querySelector('g[data-node="A"] [data-zg-rule=node]');
    assert(
      node?.getAttribute("fill") === "rgb(255, 170, 136)",
      `${engine} authored fill`,
    );
    assert(
      node?.getAttribute("stroke") === "rgb(34, 17, 0)",
      `${engine} authored rule`,
    );
  }
  // A literal local family can contain punctuation that is not a CSS identifier.
  const dottedFamily = "A.B Font";
  const face = new FontFace(dottedFamily, 'local("Noto Sans CJK JP")');
  await face.load();
  document.fonts.add(face);
  try {
    const fonts = {
      node: [dottedFamily],
      edge: [dottedFamily],
      group: [dottedFamily],
    };
    for (const engine of ["mermaid", "beautiful", "print"]) {
      const result = await draw(engine, {
        source:
          "flowchart TD\nsubgraph S[取材班]\nA[編集] -->|校正| B[版下]\nend",
        mode: "proof",
        availableFonts: [dottedFamily],
        theme: { schemaVersion: 1, id: "literal-family", version: "1", fonts },
      });
      const standalone = xml(result);
      for (const role of ["node", "edge", "group"]) {
        const name = standalone
          .querySelector(`text[data-zg-role="${role}"]`)
          ?.closest("[font-family]")
          ?.getAttribute("font-family");
        assert(
          name?.replace(/^["']|["']$/g, "") === dottedFamily,
          `${engine} literal family for ${role}: ${name}`,
        );
      }
    }
  } finally {
    document.fonts.delete(face);
  }
  const groupSource =
    "flowchart TD\nsubgraph S[取材班]\nA --> B\nend\nstyle S fill:#ffeeaa,stroke:#112233,color:#993311,stroke-width:2px,font-family:Noto Serif CJK JP";
  for (const engine of ["mermaid", "beautiful", "print"]) {
    const doc = xml(
      await draw(engine, {
        source: groupSource,
        availableFonts: ["Noto Sans CJK JP", "Noto Serif CJK JP"],
      }),
    );
    const g = doc.querySelector('g[data-group="S"]');
    assert(g, `${engine} stable group identity`);
    const border = g.querySelector(":scope > rect");
    assert(
      border.getAttribute("fill") === "rgb(255, 238, 170)" &&
        border.getAttribute("stroke") === "rgb(17, 34, 51)",
      `${engine} group author colours`,
    );
    assert(
      border.getAttribute("stroke-width") === "2px",
      `${engine} group stroke width`,
    );
    const text = g.querySelector("text");
    assert(
      text.getAttribute("fill") === "rgb(153, 51, 17)" &&
        text.getAttribute("font-family").includes("Serif"),
      `${engine} group author font and ink`,
    );
  }
  const huge =
    "flowchart TB\nA[とても長いラベルの書体の話] --> B[終]\nstyle A font-size:64px";
  const clipped = await draw("beautiful", { source: huge });
  assert(
    !clipped.ok &&
      clipped.diagnostics.some(
        (d) => d.code === "label-overflow" && d.path === "nodes.A.label",
      ),
    "oversized authored label is reported at node A",
  );
  const fallbackLarge = await draw("beautiful", {
    source: huge,
    fallbacks: ["mermaid"],
  });
  assert(
    fallbackLarge.ok && fallbackLarge.engine === "mermaid",
    "whole-graph fallback for oversized label",
  );
  const ends = "flowchart LR\nA o--o B\nB x--x C\nC <--> D";
  for (const engine of ["mermaid", "print"]) {
    const doc = xml(await draw(engine, { source: ends }));
    const edges = [...doc.querySelectorAll("[data-zg-rule=edge]")];
    const marker = (edge, k) =>
      doc.getElementById(edge.getAttribute(k).slice(5, -1));
    for (const position of ["marker-start", "marker-end"]) {
      assert(
        marker(edges[0], position).querySelector("circle"),
        `${engine} circle endpoint`,
      );
      const cross = marker(edges[1], position).querySelector("path");
      assert(
        cross && (cross.getAttribute("d").match(/M/gi) ?? []).length === 2,
        `${engine} cross endpoint`,
      );
      const arrow = marker(edges[2], position).querySelector("path,polygon");
      assert(arrow, `${engine} pointed endpoint`);
    }
  }
  const provider = globalThis.ZugumiBeautiful;
  for (const kind of ["duplicate", "misplaced", "shape"]) {
    // Simulate regressions in a successful upstream renderer; the reference
    // parser still returns the complete, correct graph for the same source.
    globalThis.ZugumiBeautiful = {
      ...provider,
      renderMermaidSVG(s, opts) {
        const doc = new DOMParser().parseFromString(
          provider.renderMermaidSVG(s, opts),
          "image/svg+xml",
        );
        const node = doc.querySelector('g.node[data-id="coast"]');
        if (kind === "duplicate")
          node.replaceWith(
            doc.querySelector('g.node[data-id="woods"]').cloneNode(true),
          );
        if (kind === "misplaced")
          node.setAttribute("transform", "translate(0,1300)");
        if (kind === "shape") {
          const diamond = doc.querySelector(
            'g.node[data-id="subject"] polygon',
          );
          const dummy = doc.createElementNS(
            "http://www.w3.org/2000/svg",
            "rect",
          );
          dummy.setAttribute("width", "200");
          dummy.setAttribute("height", "120");
          diamond.replaceWith(dummy);
        }
        return new XMLSerializer().serializeToString(doc);
      },
    };
    try {
      const r = await draw("beautiful");
      assert(
        !r.ok && r.diagnostics.some((d) => d.code === "beautiful-incompatible"),
        `visible SVG mismatch (${kind})`,
      );
    } finally {
      globalThis.ZugumiBeautiful = provider;
    }
  }
  const reserved = "flowchart TD\ncall(観察)\ncall --> B";
  for (const engine of ["mermaid", "print", "beautiful"]) {
    const r = await draw(engine, { source: reserved });
    assert(
      !r.ok &&
        r.diagnostics.some(
          (d) =>
            d.code ===
            (engine === "beautiful"
              ? "beautiful-incompatible"
              : "syntax-error"),
        ),
      `${engine} reserved node id call`,
    );
  }
  const unknownAssignment =
    "flowchart TD\nA --> B\nclassDef hot fill:yellow\nclass Missing hot";
  for (const engine of ["mermaid", "beautiful", "print"]) {
    const result = await draw(engine, {
      source: unknownAssignment,
      mode: "proof",
    });
    assert(
      !result.ok &&
        result.source === unknownAssignment &&
        result.diagnostics.some(
          (d) =>
            d.code === "source-style-target" &&
            d.path === "source.style.Missing",
        ),
      engine + " absent class-assignment target",
    );
  }
  const compositeStyle =
    "flowchart TD\nA[原稿] --> B[校正]\nstyle A,B fill:yellow";
  for (const engine of ["mermaid", "beautiful", "print"]) {
    const result = await draw(engine, {
      source: compositeStyle,
      mode: "proof",
    });
    assert(
      !result.ok &&
        result.source === compositeStyle &&
        result.diagnostics.some(
          (d) => d.code === "source-unsupported" && d.path === "source.line[3]",
        ),
      engine + " ambiguous composite style target",
    );
  }
  const fineGroup =
    "flowchart TD\nsubgraph S[取材班]\nA --> B\nend\nstyle S stroke-width:0.1px";
  for (const engine of ["mermaid", "beautiful", "print"]) {
    const r = await draw(engine, { source: fineGroup, mode: "proof" });
    assert(
      !r.ok && r.diagnostics.some((d) => d.code === "paper.below-minimum"),
      `${engine} checks authored group border minimum`,
    );
  }
  return checked;
}
