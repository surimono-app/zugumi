// Runs in a real browser: CSS resolution, SVG layout and the static file contract.
export function checkStaticSvg({ normalizeSvg, prepareOutput }) {
  let checked = 0;
  function assert(condition, hint) {
    if (!condition) throw new Error(hint);
    checked++;
  }
  function rejects(svg, code) {
    try {
      normalizeSvg(svg);
    } catch (error) {
      assert(
        error.code === code,
        `expected ${code}, got ${error.code}: ${error.message}`,
      );
      return;
    }
    throw new Error(`Expected ${code}: ${svg.slice(0, 230)}`);
  }
  const wrap = (content) =>
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">${content}</svg>`;
  const input = wrap(
    '<style>.line { stroke: #123456; stroke-dasharray: 4 2; }</style><defs><marker id="a"><path d="M0 0L3 2L0 4z"/></marker></defs><path class="line" d="M10 10L90 50" marker-end="url(#a)"/><text x="5" y="10">日本語</text>',
  );
  const first = normalizeSvg(input).svg;
  const second = normalizeSvg(input).svg;
  const parse = (svg) => new DOMParser().parseFromString(svg, "image/svg+xml");
  const one = parse(first);
  assert(one.documentElement.getAttribute("width") === "200", "canvas width");
  assert(
    one.querySelector("text").textContent === "日本語",
    "Japanese searchable",
  );
  assert(!one.querySelector("style"), "CSS is frozen");
  const path = one.querySelector("path.line");
  assert(
    path.getAttribute("stroke") === "rgb(18, 52, 86)",
    "stroke is resolved",
  );
  assert(
    path.getAttribute("stroke-dasharray").includes("4"),
    "dotted survives",
  );
  const nested = wrap(
    '<style>g.placed{transform:translate(9px,4px)} text{font:12px "Noto Sans CJK JP";fill:#223344} tspan.outer{font-size:1.5em} tspan.inner{font-size:.5em;fill:#774411;font-weight:bold}</style><g class="placed"><text x="8" y="30">始<tspan class="outer">い<tspan class="inner" dy="-1">校</tspan></tspan><tspan x="8" dy="18">次行</tspan></text></g>',
  );
  function sample(svg) {
    const host = document.createElement("div");
    const root = host.attachShadow({ mode: "open" });
    root.append(document.importNode(parse(svg).documentElement, true));
    document.body.append(host);
    try {
      const svgEl = root.querySelector("svg");
      svgEl.setAttribute("width", "200");
      svgEl.setAttribute("height", "100");
      const text = root.querySelector(".inner"),
        cs = getComputedStyle(text),
        r = text.getBoundingClientRect(),
        origin = svgEl.getBoundingClientRect();
      return {
        value: [cs.fontSize, cs.fontFamily, cs.fontWeight, cs.fill],
        x: r.x - origin.x,
        y: r.y - origin.y,
      };
    } finally {
      host.remove();
    }
  }
  const expected = sample(nested),
    observed = sample(normalizeSvg(nested).svg);
  assert(
    JSON.stringify(expected.value) === JSON.stringify(observed.value),
    "nested tspan font, fill and weight survive reopening",
  );
  assert(
    Math.abs(expected.x - observed.x) < 0.1 &&
      Math.abs(expected.y - observed.y) < 0.1,
    "group translation and nested text position survive reopening",
  );
  const intrinsic = wrap(
    '<style>.fixed{width:37px;height:17px;x:13px;y:9px}</style><rect class="fixed"/>',
  );
  const kept = parse(normalizeSvg(intrinsic).svg);
  assert(
    kept.querySelector("rect").style.width === "37px" &&
      kept.querySelector("rect").style.x === "13px",
    "CSS shape geometry survives",
  );
  rejects(
    wrap(
      '<g transform="scale(.6)"><path data-zg-rule="node" stroke="#111" d="M0 0 L20 20"/></g>',
    ),
    "unsupported-svg-transform",
  );
  rejects(
    wrap('<path data-zg-rule="node" stroke="black" d="M5 5 L80 80"/>').replace(
      "<svg ",
      '<svg transform="scale(.5)" ',
    ),
    "unsupported-svg-transform",
  );
  rejects(
    wrap(
      '<style>.thin{vector-effect:non-scaling-stroke}</style><path class="thin" data-zg-rule="node" stroke="black" d="M5 5 L80 80"/>',
    ),
    "unsupported-svg-transform",
  );
  const mixed = normalizeSvg(
    wrap(
      '<text data-zg-role="edge" x="8" y="20" font-size="12px">条件<tspan font-size="8px">注記</tspan> 終</text><path data-zg-rule="edge" d="M5 40L50 40" stroke="black" stroke-width="1px"/>',
    ),
  );
  const { samples } = prepareOutput(mixed.svg, mixed.viewBox, {
    widthPt: 180,
    heightPt: 200,
    plannedScale: 1,
  });
  assert(
    samples.some((s) => s.kind === "edge" && s.pt === 9),
    "direct text keeps the parent 12px sample",
  );
  assert(
    samples.some((s) => s.kind === "edge" && s.pt === 6),
    "nested 8px edge label sampled at 6pt",
  );
  const colorProof = normalizeSvg(
    wrap(`
    <g data-node="mixed"><rect data-zg-rule="node" width="60" height="26" fill="white" stroke="black"/>
      <text data-zg-role="node" y="16" fill="black">本文<tspan fill="#ddd">淡い文字</tspan><tspan fill="#eee">注記</tspan></text>
    </g>
    <g data-node="hidden"><rect data-zg-rule="node" width="60" height="26" fill="white" stroke="black"/>
      <text data-zg-role="node" y="16" fill="black">本文<tspan fill="white" visibility="hidden">非表示</tspan></text>
    </g>
    <g data-node="translucent" opacity=".5"><rect data-zg-rule="node" width="60" height="26" fill="white" stroke="black"/>
      <text data-zg-role="node" y="16" fill="white">半透明</text>
    </g>
    <g data-node="compound"><rect data-zg-rule="node" width="60" height="26" fill="white" stroke="black"/>
      <rect data-zg-rule="node" width="20" height="10" fill="black" stroke="black"/>
      <text data-zg-role="node" y="16" fill="white">複数色</text>
    </g>`),
  );
  const contrast = prepareOutput(colorProof.svg, colorProof.viewBox, {
    widthPt: 180,
    heightPt: 200,
    plannedScale: 1,
  }).readability;
  assert(
    contrast.length === 1 && contrast[0].path === "nodes.mixed.contrast",
    "readability checks solid, visible label runs against their printed box",
  );
  assert(
    contrast[0].actual > 1.15 && contrast[0].actual < 1.17,
    "one note per node retains the faintest of its visible runs",
  );
  const marker = one.querySelector("marker").id;
  assert(
    marker !== parse(second).querySelector("marker").id,
    "independent namespaces",
  );
  assert(
    path.getAttribute("marker-end").includes(`#${marker}`),
    "local marker resolves",
  );
  const plain = wrap(
    '<foreignObject x="10" y="5" width="120" height="82"><div xmlns="http://www.w3.org/1999/xhtml"><p>色校<br/>再校</p></div></foreignObject>',
  );
  const converted = parse(normalizeSvg(plain).svg);
  assert(!converted.querySelector("foreignObject"), "plain HTML static");
  assert(
    Array.from(converted.querySelectorAll("tspan"), (s) => s.textContent).join(
      "/",
    ) === "色校/再校",
    "line breaks preserved",
  );
  const blocks = wrap(
    '<foreignObject x="11" y="7" width="140" height="84"><div xmlns="http://www.w3.org/1999/xhtml"><div>A &amp; B</div><div>（次の行）</div></div></foreignObject>',
  );
  const runs = [...parse(normalizeSvg(blocks).svg).querySelectorAll("tspan")];
  assert(
    runs.map((e) => e.textContent).join("|") === "A & B|（次の行）",
    "HTML blocks and character references",
  );
  assert(
    Number(runs[1].getAttribute("y")) > Number(runs[0].getAttribute("y")),
    "block lines remain distinct",
  );
  assert(
    Math.abs(Number(runs[0].getAttribute("x")) - 11) < 0.2,
    "original HTML text alignment",
  );
  const htmlAligned = wrap(
    '<foreignObject x="10" width="100" height="40"><div xmlns="http://www.w3.org/1999/xhtml" style="text-align: right">右端</div></foreignObject>',
  );
  const right = parse(normalizeSvg(htmlAligned).svg).querySelector("tspan");
  assert(
    !!right && Number(right.getAttribute("x")) > 45,
    "right aligned label measured in its original frame",
  );
  rejects(
    wrap(
      '<foreignObject width="20" height="20"><div xmlns="http://www.w3.org/1999/xhtml"><em>強調</em></div></foreignObject>',
    ),
    "unsupported-label",
  );
  rejects(wrap("<script>void 0</script>"), "unsafe-svg");
  rejects(wrap('<rect width="10" height="2" onclick="void 0"/>'), "unsafe-svg");
  rejects(
    wrap(
      '<style>.x{fill:url(https://example.invalid/paint)}</style><path class="x"/>',
    ),
    "unsafe-svg",
  );
  rejects(wrap('<path marker-end="url(#missing)"/>'), "broken-svg-reference");
  rejects(
    wrap('<a href="https://example.invalid"><text>参照</text></a>'),
    "unsafe-svg",
  );
  rejects(
    wrap('<image href="https://example.invalid/logo.svg"/>'),
    "unsafe-svg",
  );
  rejects(wrap('<g id="twice"/><g id="twice"/>'), "duplicate-svg-id");
  rejects(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 0 20"/>',
    "invalid-viewbox",
  );
  return checked;
}
