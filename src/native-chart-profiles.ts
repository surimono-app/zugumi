import type { EngineTheme } from "./engines/types";
import type { PaperInput } from "./paper";
import { luminance } from "./theme/readability";

export interface ChartSourcePlan {
  source: string;
  labels: ReadonlyMap<string, string>;
  prefix?: string;
}

/** The bundled Sankey CSV lexer accepts ASCII only. Adapt only its two label
 * columns, using reversible names absent from the complete author manuscript.
 * CSV quoting, escaped quotes and embedded line breaks are decoded without
 * changing numeric cells. Invalid records go to Mermaid unchanged. */
export function prepareChartSource(
  type: string,
  source: string,
): ChartSourcePlan {
  const unchanged = { source, labels: new Map<string, string>() };
  if (type !== "sankey-beta" || !/\P{ASCII}/u.test(source)) return unchanged;
  const header = /^[ \t]*sankey(?:-beta)?[ \t]*\r?\n/mu.exec(source);
  if (!header) return unchanged;
  const offset = header.index + header[0].length;
  const cells: { start: number; end: number; value: string }[] = [];
  let row: typeof cells = [],
    index = offset;
  while (index < source.length) {
    const start = index;
    if (!row.length) {
      let comment = index;
      while (
        comment < source.length &&
        !"\r\n".includes(source[comment]) &&
        /\s/u.test(source[comment])
      )
        comment++;
      if (source.startsWith("%%", comment)) {
        index = comment;
        while (index < source.length && !"\r\n".includes(source[index]))
          index++;
        if (source[index] === "\r" && source[index + 1] === "\n") index++;
        index++;
        continue;
      }
    }
    while (source[index] === " " || source[index] === "\t") index++;
    let value = "";
    if (source[index] === '"') {
      index++;
      let closed = false;
      while (index < source.length) {
        if (source[index] === '"') {
          if (source[index + 1] === '"') {
            value += '"';
            index += 2;
          } else {
            index++;
            closed = true;
            break;
          }
        } else value += source[index++];
      }
      if (!closed) return unchanged;
      while (source[index] === " " || source[index] === "\t") index++;
    } else {
      while (index < source.length && !",\r\n".includes(source[index])) {
        if (source[index] === '"') return unchanged;
        value += source[index++];
      }
    }
    row.push({ start, end: index, value: value.trim() });
    const separator = source[index];
    if (separator === ",") {
      index++;
      continue;
    }
    if (separator !== undefined && separator !== "\r" && separator !== "\n")
      return unchanged;
    if (row.length === 3) cells.push(...row.slice(0, 2));
    else if (
      !(row.length === 1 && (!row[0].value || row[0].value.startsWith("%%")))
    )
      return unchanged;
    row = [];
    if (separator === "\r" && source[index + 1] === "\n") index++;
    index++;
  }
  if (row.length) return unchanged;
  let counter = 0,
    prefix = "ZUGUMI_U0_";
  while (source.includes(prefix)) prefix = `ZUGUMI_U${++counter}_`;
  const labels = new Map<string, string>(),
    reverse = new Map<string, string>();
  let output = "",
    previous = 0;
  for (const cell of cells) {
    if (!/\P{ASCII}/u.test(cell.value)) continue;
    let token = reverse.get(cell.value);
    if (!token) {
      token = `${prefix}${labels.size}__`;
      labels.set(token, cell.value);
      reverse.set(cell.value, token);
    }
    output += source.slice(previous, cell.start) + token;
    previous = cell.end;
  }
  return labels.size
    ? { source: output + source.slice(previous), labels, prefix }
    : unchanged;
}

export function restoreChartLabels(svg: SVGSVGElement, plan: ChartSourcePlan) {
  if (!plan.labels.size || !plan.prefix) return;
  const pattern = new RegExp(`${plan.prefix}\\d+__`, "gu");
  for (const label of svg.querySelectorAll("text")) {
    const walker = document.createTreeWalker(label, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode())
      node.textContent = (node.textContent ?? "").replace(
        pattern,
        (token) => plan.labels.get(token) ?? token,
      );
  }
}

function chartPalette(t: EngineTheme) {
  const channels = (color: string) =>
    [1, 3, 5].map((i) => Number.parseInt(color.slice(i, i + 2), 16));
  const paper = channels(t.paper),
    ink = channels(t.ink);
  const brightness = (color: string) =>
    luminance(`rgb(${channels(color).join(",")})`);
  const background = brightness(t.paper) ?? 1;
  return [0.62, 1, 0.8, 0.7, 0.9, 0.75]
    .map((initial) => {
      let paint = t.ink;
      for (let weight = initial; weight <= 1.001; weight += 0.04) {
        paint = `#${paper
          .map((p, i) =>
            Math.round(p + (ink[i] - p) * Math.min(1, weight))
              .toString(16)
              .padStart(2, "0"),
          )
          .join("")}`;
        const level = brightness(paint) ?? background;
        if (
          (Math.max(level, background) + 0.05) /
            (Math.min(level, background) + 0.05) >=
          3
        )
          return paint;
      }
      return t.ink;
    })
    .join(",");
}

/** Count declared Kanban columns without changing their ordering or task data.
 * An unknown/mixed indentation keeps Mermaid's conventional three-column width.
 * Mermaid itself remains the syntax and data authority. */
export function kanbanColumns(source: string) {
  const lines = source
    .split(/\r?\n/u)
    .filter((line) => !/^\s*(?:%%|kanban\b|$)/u.test(line));
  const declarations = lines.filter((line) => /^\s*[\w-]+\s*\[/u.test(line));
  if (!declarations.length || declarations.some((line) => /^\s*\t/u.test(line)))
    return 3;
  const level = Math.min(...declarations.map((line) => line.search(/\S/u)));
  return Math.max(
    1,
    Math.min(
      32,
      declarations.filter((line) => line.search(/\S/u) === level).length,
    ),
  );
}

/** Public Mermaid 12.2.0 chart options, measured in unscaled CSS pixels.
 * These settings size plotting areas and spacing, never the data, axes, links,
 * bit positions, card order, or treemap weights. Auto compacting has two bounded
 * alternatives. Unknown families retain their existing profile. */
export function chartPaperConfig(
  type: string,
  paper: PaperInput,
  t: EngineTheme,
  compact: boolean,
  source = "",
) {
  const width = Math.max(
    120,
    Math.min(
      1800,
      Math.floor(paper.widthPt / (0.75 * paper.plannedScale)) - 20,
    ),
  );
  const height = Math.max(
    120,
    Math.min(
      1800,
      Math.floor(paper.heightPt / (0.75 * paper.plannedScale)) - 20,
    ),
  );
  const font = t.nodeSizePx;
  const heading = Math.max(font, t.headingSizePx);
  switch (type) {
    case "xychart-beta": {
      const axis = {
        labelFontSize: font,
        titleFontSize: heading,
        labelPadding: 5,
        titlePadding: 8,
      };
      return {
        xyChart: {
          useMaxWidth: false,
          width,
          height: Math.min(height, Math.round(width * (compact ? 0.68 : 0.8))),
          titleFontSize: heading,
          legendFontSize: font,
          titlePadding: 10,
          xAxis: axis,
          yAxis: axis,
        },
        themeVariables: { xyChart: { plotColorPalette: chartPalette(t) } },
      };
    }
    case "sankey-beta":
      return {
        sankey: {
          useMaxWidth: false,
          width: Math.max(120, width - 50),
          height: Math.min(height, Math.round(width * (compact ? 0.65 : 0.8))),
          nodePadding: compact ? 14 : 20,
        },
        themeCSS: `.node-labels text{font-size:${font}px !important}`,
      };
    case "packet-beta":
      return {
        packet: {
          useMaxWidth: false,
          bitWidth: width / 32,
          rowHeight: Math.max(30, Math.ceil(font * 2.5)),
          paddingX: 4,
          paddingY: Math.ceil(font + 4),
        },
        themeVariables: {
          packet: {
            byteFontSize: `${font}px`,
            labelFontSize: `${font}px`,
            titleFontSize: `${heading}px`,
          },
        },
      };
    case "kanban":
      return {
        kanban: {
          useMaxWidth: false,
          sectionWidth: Math.max(
            90,
            Math.floor((width - 16) / kanbanColumns(source)) - 8,
          ),
          padding: compact ? 6 : 8,
        },
        themeCSS: `.cluster-label text{font-size:${heading}px !important}`,
      };
    case "radar-beta": {
      const margin = Math.max(44, Math.ceil(font * 7));
      const diameter = Math.max(100, Math.min(width, height) - 2 * margin);
      return {
        radar: {
          useMaxWidth: false,
          width: diameter,
          height: diameter,
          marginLeft: margin,
          marginRight: margin,
          marginTop: margin,
          marginBottom: margin,
        },
        themeVariables: {
          radar: { axisLabelFontSize: font, legendFontSize: font },
        },
        themeCSS: `.radarTitle{font-size:${heading}px !important}`,
      };
    }
    case "treemap-beta":
      return {
        treemap: {
          useMaxWidth: false,
          nodeWidth: width / 10,
          nodeHeight:
            Math.min(height, Math.round(width * (compact ? 1.2 : 0.9))) / 10,
          padding: compact ? 6 : 10,
          labelFontSize: font,
          valueFontSize: font,
        },
        themeCSS: `.treemapSectionLabel,.treemapSectionValue,.treemapTitle{font-size:${heading}px !important}\n.treemapLabel,.treemapValue{font-size:${font}px !important}`,
      };
    default:
      return undefined;
  }
}

/** Native treemaps intentionally hide text on small areas. Preserve that area
 * encoding but expose unreadable labels to the existing native diagnostics.
 * Packet fields likewise keep their authored bit widths; oversized words must
 * be reported instead of changing the protocol layout. */
export function auditChartLabels(
  svg: SVGSVGElement,
  type: string,
  source = "",
) {
  if (type === "xychart-beta") {
    alignXYBars(svg, source);
    return;
  }
  if (type !== "treemap-beta" && type !== "packet-beta") return;
  const names = new Map<string, number>();
  if (type === "treemap-beta") {
    for (const line of source.split(/\r?\n/u)) {
      const match = /^\s*("(?:\\.|[^"\\])*")\s*(?::::[^\s]+)?\s*$/u.exec(line);
      if (!match) continue;
      try {
        const name: string = JSON.parse(match[1]);
        names.set(name, (names.get(name) ?? 0) + 1);
      } catch {
        /* Mermaid remains the syntax authority. */
      }
    }
  }
  const clips = new Map(
    [...svg.querySelectorAll<SVGClipPathElement>("clipPath[id]")].map(
      (clip) => [clip.id, clip],
    ),
  );
  const labels = svg.querySelectorAll<SVGTextElement>(
    type === "packet-beta"
      ? ".packetLabel"
      : ".treemapSectionLabel,.treemapSectionValue,.treemapLabel,.treemapValue",
  );
  for (const label of labels) {
    // Mermaid adds an unpainted anonymous root header containing aggregate data.
    if (
      label.closest(".treemapSection") &&
      !label.parentElement
        ?.querySelector(".treemapSectionLabel")
        ?.textContent?.trim()
    )
      continue;
    const text = label.textContent?.trim() ?? "";
    if (type === "packet-beta" && !text) continue;
    if (label.classList.contains("treemapSectionLabel")) {
      const count = names.get(text) ?? 0;
      if (count > 0) names.set(text, count - 1);
      else if (text.endsWith("..."))
        label.setAttribute("data-zg-overfull", "chart-truncated");
    }
    const hidden =
      getComputedStyle(label).display === "none" ||
      getComputedStyle(label).visibility === "hidden";
    if (hidden || !label.textContent?.trim()) {
      label.setAttribute("data-zg-overfull", "chart-hidden");
      continue;
    }
    if (label.matches(".treemapSectionLabel,.treemapSectionValue")) {
      const header = label.parentElement?.querySelector<SVGRectElement>(
        ":scope > .treemapSectionHeader",
      );
      const box = label.getBBox(),
        frame = header?.getBBox();
      if (frame && box.height > 0 && box.height <= frame.height) {
        const y = Number(label.getAttribute("y"));
        if (Number.isFinite(y))
          label.setAttribute(
            "y",
            String(y + frame.y + (frame.height - box.height) / 2 - box.y),
          );
      }
    }
    const box = label.getBBox();
    let boundary: DOMRect | undefined;
    if (type === "packet-beta") {
      const field = label.previousElementSibling;
      if (field?.localName === "rect")
        boundary = (field as SVGRectElement).getBBox();
    } else {
      const id = /^url\(#([^)]*)\)$/u.exec(
        label.getAttribute("clip-path") ?? "",
      )?.[1];
      const rect = id && clips.get(id)?.querySelector<SVGRectElement>("rect");
      if (rect) boundary = rect.getBBox();
    }
    if (
      boundary &&
      (box.x < boundary.x - 1 ||
        box.y < boundary.y - 1 ||
        box.x + box.width > boundary.x + boundary.width + 1 ||
        box.y + box.height > boundary.y + boundary.height + 1)
    )
      label.setAttribute("data-zg-overfull", "chart-clipped");
  }
}

/** Mermaid 12.2 anchors every bar at the far plot edge, including negative
 * values. Its other bar endpoint is already the correct data coordinate.
 * Use the renderer's own numeric ticks to restore the zero baseline, for both
 * orientations. A deliberately truncated numeric axis is left unchanged. */
function alignXYBars(svg: SVGSVGElement, source: string) {
  const horizontal = /^\s*xychart(?:-beta)?[ \t]+horizontal\b/mu.test(source);
  const ticks = [
    ...svg.querySelectorAll<SVGTextElement>(
      horizontal ? ".top-axis .label text" : ".left-axis .label text",
    ),
  ]
    .map((label) => {
      const matrix = label.transform.baseVal.consolidate()?.matrix;
      return {
        value: Number(
          label.textContent?.replaceAll(",", "").replaceAll("−", "-"),
        ),
        coordinate: matrix && (horizontal ? matrix.e : matrix.f),
      };
    })
    .filter(
      (tick): tick is { value: number; coordinate: number } =>
        Number.isFinite(tick.value) &&
        tick.coordinate !== undefined &&
        Number.isFinite(tick.coordinate),
    );
  if (ticks.length < 2) return;
  const ordered = ticks.sort((a, b) => a.value - b.value),
    low = ordered[0],
    high = ordered.at(-1);
  if (!high || high.value <= low.value || low.value > 0 || high.value < 0)
    return;
  const unit = (high.coordinate - low.coordinate) / (high.value - low.value);
  if (
    !Number.isFinite(unit) ||
    Math.abs(unit) < 0.0001 ||
    ticks.some(
      (tick) =>
        Math.abs(
          tick.coordinate - (low.coordinate + (tick.value - low.value) * unit),
        ) > 0.1,
    )
  )
    return;
  const zero = low.coordinate - low.value * unit;
  for (const bar of svg.querySelectorAll<SVGRectElement>(
    '[class^="bar-plot-"] rect',
  )) {
    if (bar.hasAttribute("transform")) continue;
    const endpoint = horizontal
      ? bar.x.baseVal.value + bar.width.baseVal.value
      : bar.y.baseVal.value;
    if (!Number.isFinite(endpoint)) continue;
    bar.setAttribute(horizontal ? "x" : "y", String(Math.min(endpoint, zero)));
    bar.setAttribute(
      horizontal ? "width" : "height",
      String(Math.abs(endpoint - zero)),
    );
    bar.setAttribute("data-zg-xy-baseline", String(zero));
  }
}
