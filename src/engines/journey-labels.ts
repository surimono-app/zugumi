import { breakLabel } from "../layout/measure";
import type { EngineTheme } from "./types";

const NS = "http://www.w3.org/2000/svg";

/** Wrap the existing SVG label within its own journey cell. A coloured marker
 * and its legend label keep the position Mermaid gave them. When a long actor
 * name needs more room the complete score plot moves together. */
export function fitJourneyLabels(
  svg: SVGSVGElement,
  theme: EngineTheme,
  /** Room to keep right of the ink. Mermaid counts its left margin twice. */
  rightMargin?: number,
) {
  fitLabels(svg, theme);
  if (rightMargin === undefined) return;
  const view = svg.viewBox.baseVal,
    ink = svg.getBBox();
  const width = Math.ceil(ink.x + ink.width + rightMargin - view.x);
  if (ink.width > 0 && width < view.width)
    svg.setAttribute("viewBox", [view.x, view.y, width, view.height].join(" "));
}

function fitLabels(svg: SVGSVGElement, theme: EngineTheme) {
  const canvas = document.createElement("canvas").getContext("2d");
  if (!canvas) return;
  for (const label of svg.querySelectorAll<SVGTextElement>(
    "text.journey-section,text.task",
  )) {
    const cell = label.parentElement?.querySelector<SVGRectElement>(
      "rect.journey-section,rect.task",
    );
    if (!cell) continue;
    const x = cell.x.baseVal.value + cell.width.baseVal.value / 2;
    const y = cell.y.baseVal.value + cell.height.baseVal.value / 2;
    const width = cell.width.baseVal.value - 12;
    if (width <= 0) continue;
    const cs = getComputedStyle(label);
    canvas.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const measure = (s: string) => canvas.measureText(s).width;
    for (const run of [label, ...label.querySelectorAll("tspan")])
      run.style.setProperty("fill", theme.ink, "important");
    cell.style.setProperty(
      "fill",
      cell.matches("rect.journey-section") ? theme.headerFill : theme.nodeFill,
      "important",
    );
    cell.style.setProperty("stroke", theme.stroke, "important");
    const all = [...label.querySelectorAll("tspan")];
    const original = (all.length ? all : [label]).map(
      (span) => span.textContent ?? "",
    );
    if (original.every((line) => measure(line) <= width)) continue;
    const lines = original.flatMap((line) =>
      breakLabel(
        line
          .replaceAll("&", "&amp;")
          .replaceAll("<", "&lt;")
          .replaceAll(">", "&gt;"),
        width,
        measure,
      ),
    );
    const leading = Number.parseFloat(cs.fontSize) * 1.15;
    label.replaceChildren();
    for (const [index, line] of lines.entries()) {
      const span = svg.ownerDocument.createElementNS(NS, "tspan");
      span.setAttribute("x", String(x));
      span.setAttribute(
        "y",
        String(y + (index - (lines.length - 1) / 2) * leading),
      );
      span.textContent = line;
      label.append(span);
    }
    if (lines.length * leading > cell.height.baseVal.value - 4)
      label.setAttribute("data-zg-overfull", "true");
  }
  const legends = [
    ...svg.querySelectorAll<SVGTextElement>(":scope > text.legend"),
  ];
  const cells = [
    ...svg.querySelectorAll<SVGRectElement>("rect.journey-section,rect.task"),
  ];
  if (!legends.length || !cells.length) return;
  const right = Math.max(
    ...legends.map((label) => {
      const box = label.getBBox();
      return box.x + box.width;
    }),
  );
  const left = Math.min(...cells.map((cell) => cell.x.baseVal.value));
  const shift = Math.max(0, Math.ceil(right + 10 - left));
  if (!shift) return;
  const plot = svg.ownerDocument.createElementNS(NS, "g");
  plot.setAttribute("transform", `translate(${shift},0)`);
  for (const child of [...svg.children])
    if (!child.matches("defs,style,title,desc,circle,text.legend"))
      plot.append(child);
  svg.append(plot);
  const view = svg.viewBox.baseVal;
  svg.setAttribute(
    "viewBox",
    [view.x, view.y, view.width + shift, view.height].join(" "),
  );
}
