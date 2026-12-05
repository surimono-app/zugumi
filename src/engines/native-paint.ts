import { luminance } from "../theme/readability";
import type { EngineTheme } from "./types";

/** Theme validation normalizes all supplied colours to six hex digits. */
function channels(color: string) {
  return [1, 3, 5].map((i) => Number.parseInt(color.slice(i, i + 2), 16));
}
function rgb(values: number[]) {
  return `rgb(${values.map(Math.round).join(", ")})`;
}
function contrast(a: number, b: number) {
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

export function readableText(
  text: SVGElement,
  background: string,
  theme: EngineTheme,
) {
  const bg = luminance(background);
  const original = luminance(getComputedStyle(text).fill);
  if (
    bg === undefined ||
    original === undefined ||
    contrast(bg, original) >= 4.5
  )
    return;
  // Prefer the resolved theme's text/paper pair. Black or white also covers
  // a custom theme whose two supplied colours cannot contrast with this fill.
  const candidates = [theme.ink, theme.paper, "#000000", "#ffffff"];
  const color = candidates.find((c) => {
    const level = luminance(rgb(channels(c)));
    return level !== undefined && contrast(bg, level) >= 4.5;
  });
  if (color) text.style.setProperty("fill", color, "important");
}

function printPie(svg: SVGSVGElement, theme: EngineTheme) {
  const slices = Array.from(
    svg.querySelectorAll<SVGPathElement>("path.pieCircle"),
  );
  const legends = svg.querySelectorAll<SVGRectElement>("g.legend rect");
  const labels = svg.querySelectorAll<SVGTextElement>("text.slice");
  if (slices.length !== legends.length) return;
  const paper = channels(theme.paper);
  const ink = channels(theme.ink);
  // Alternate between the light and dark halves so adjacent slices remain
  // distinguishable in monochrome. The key uses the actual opaque slice paint.
  const half = Math.ceil(slices.length / 2);
  for (const [i, slice] of slices.entries()) {
    const index = i % 2 === 0 ? Math.floor(i / 2) : half + Math.floor(i / 2);
    const weight = 0.12 + 0.72 * (index / Math.max(1, slices.length - 1));
    const paint = rgb(paper.map((p, j) => p + (ink[j] - p) * weight));
    slice.style.setProperty("fill", paint, "important");
    slice.style.setProperty("opacity", "1", "important");
    legends[i].style.setProperty("fill", paint, "important");
    legends[i].style.setProperty("stroke", theme.stroke, "important");
    if (labels[i]) readableText(labels[i], paint, theme);
  }
}

export function improveNativePaint(svg: SVGSVGElement, theme: EngineTheme) {
  const kind = svg.getAttribute("aria-roledescription");
  if (kind === "pie") printPie(svg, theme);
  if (kind !== "c4") return;
  for (const node of svg.querySelectorAll<SVGGElement>(".c4-shape")) {
    const surface = node.querySelector<SVGGraphicsElement>(
      ":scope > .label-container",
    );
    const painted =
      surface?.localName === "g"
        ? surface.querySelector<SVGGraphicsElement>(
            "rect,path,ellipse,circle,polygon",
          )
        : surface;
    if (!painted) continue;
    const bg = getComputedStyle(painted).fill;
    for (const run of node.querySelectorAll<SVGElement>("text,tspan"))
      readableText(run, bg, theme);
  }
}
