/** Proof overlay for a single exported print diagram. All physical measurements
 * use its placement, independently of the dialog's display magnification. */
globalThis.ZugumiRouteMeter = (resize) => {
  const panel = document.getElementById("route-controls");
  const select = document.getElementById("route-edge");
  const names = document.getElementById("route-endpoints");
  const values = document.getElementById("route-values");
  const overlay = document.getElementById("route-overlay");
  const highlight = document.getElementById("route-highlight");
  const stage = document.getElementById("loupe-stage");
  const format = new Intl.NumberFormat("ja-JP", { maximumFractionDigits: 2 });
  let chart, selected;

  function reveal() {
    if (!selected) return;
    const transform = overlay.getScreenCTM();
    if (!transform) return;
    const bounds = highlight.getBoundingClientRect();
    const screen = stage.getBoundingClientRect();
    const end = new DOMPoint(selected.x, selected.y).matrixTransform(transform);
    function offset(min, max, start, size, tip) {
      const inset = 14;
      if (min >= start + inset && max <= start + size - inset) return 0;
      const target = max - min < size - inset * 2 ? (min + max) / 2 : tip;
      return target - (start + size / 2);
    }
    stage.scrollBy(
      offset(bounds.left, bounds.right, screen.left, stage.clientWidth, end.x),
      offset(bounds.top, bounds.bottom, screen.top, stage.clientHeight, end.y),
    );
  }
  function clear() {
    selected = undefined;
    highlight.removeAttribute("d");
    overlay.setAttribute("hidden", "");
    names.textContent = "";
    values.replaceChildren();
  }
  function update() {
    clear();
    if (!chart || select.value === "") {
      resize();
      return;
    }
    const edge = chart.layout.edges[Number(select.value)];
    // The print exporter writes each coordinate with three fractional digits.
    const points = edge.points.map((p) => ({
      x: Number(p.x.toFixed(3)),
      y: Number(p.y.toFixed(3)),
    }));
    const mmPerUnit =
      (chart.widthPt * chart.sheetScale * 25.4) / (chart.viewBox[2] * 72);
    let direction,
      bends = 0,
      total = 0,
      last = 0;
    for (let i = 1; i < points.length; i++) {
      const dx = points[i].x - points[i - 1].x,
        dy = points[i].y - points[i - 1].y;
      const length = Math.hypot(dx, dy);
      if (!length) continue;
      const next = dx ? Math.sign(dx) : 2 * Math.sign(dy);
      if (next !== direction) {
        if (direction !== undefined) bends++;
        direction = next;
        last = 0;
      }
      total += length;
      last += length;
    }
    const marker = {
      arrow_point: "矢先",
      arrow_circle: "丸印",
      arrow_cross: "交差印",
    }[edge.arrowEnd];
    const terminal = marker
      ? `${marker}の手前 ${format.format(last * mmPerUnit)} mm`
      : "終点に矢印なし";
    names.textContent = select.selectedOptions[0].text;
    for (const value of [
      `曲がり ${bends} 回`,
      `全長 ${format.format(total * mmPerUnit)} mm`,
      terminal,
    ]) {
      const part = document.createElement("span");
      part.textContent = value;
      values.append(part);
    }
    highlight.setAttribute(
      "d",
      points.map((p, i) => `${i ? "L" : "M"}${p.x},${p.y}`).join(" "),
    );
    overlay.removeAttribute("hidden");
    selected = points.at(-1);
    resize();
  }
  function setChart(geometry) {
    clear();
    chart = geometry?.layout?.edges.length ? geometry : undefined;
    panel.hidden = !chart;
    select.replaceChildren(new Option("選択なし", ""));
    const shields = document.getElementById("route-mask-labels");
    shields.replaceChildren();
    if (!chart) return;
    overlay.setAttribute("viewBox", chart.viewBox.join(" "));
    const keys = ["x", "y", "width", "height"];
    for (const id of ["route-mask", "route-mask-paper"]) {
      const element = document.getElementById(id);
      for (const [index, name] of keys.entries())
        element.setAttribute(name, String(chart.viewBox[index]));
    }
    // The original chart masks the line behind each caption. Preserve the
    // same readable gap in the highlight, including labels on a return edge.
    for (const { labelBox } of chart.layout.edges) {
      if (!labelBox) continue;
      const mask = document.createElementNS(overlay.namespaceURI, "rect");
      for (const key of keys) mask.setAttribute(key, String(labelBox[key]));
      shields.append(mask);
    }
    const nodeNames = new Map(
      chart.layout.nodes.map((n) => [n.id, n.label.lines.join("") || n.id]),
    );
    const titles = chart.layout.edges.map((e) => {
      const route = `${nodeNames.get(e.start) ?? e.start} → ${nodeNames.get(e.end) ?? e.end}`;
      return e.label ? `${route}（${e.label.lines.join("")}）` : route;
    });
    // Parallel and identically named connections must be individually selectable.
    const totals = new Map(),
      ordinal = new Map();
    for (const title of titles) totals.set(title, (totals.get(title) ?? 0) + 1);
    const choices = document.createDocumentFragment();
    for (const [i, title] of titles.entries()) {
      const count = (ordinal.get(title) ?? 0) + 1;
      ordinal.set(title, count);
      const suffix =
        totals.get(title) > 1 ? ` [${count}/${totals.get(title)}]` : "";
      choices.append(new Option(title + suffix, String(i)));
    }
    select.append(choices);
  }
  select.addEventListener("change", update);
  return { setChart, reveal };
};
