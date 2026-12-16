import {
  breakLabel,
  canvasMeasure,
  explicitLines,
  wrappingMetrics,
} from "../layout/measure";
import type { PaperInput } from "../paper";
import { readableText } from "./native-paint";
import type { EngineTheme } from "./types";

const taskLabels =
  "text.taskText,text.taskTextOutsideLeft,text.taskTextOutsideRight";
const NS = "http://www.w3.org/2000/svg";
// Common is too broad: Arabic punctuation and tatweel can be strong RTL.
// Allow ordinary Latin/Japanese characters and specific neutral ranges only.
const outsideJapaneseTaskAlphabet =
  /[^\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Latin} \x21-\x7e\u00a0\u2010-\u2027\u3000-\u303f\u30fb\u30fc\uff01-\uff5e\uff61-\uff9f]/u;
const ordinaryCombiningMarks = /[\u0300-\u036f]|\u3099|\u309a/gu;
function literalText(label: SVGTextElement) {
  return (label.textContent ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}
export function ganttTaskLines(
  raw: string,
  width: number,
  measure: (text: string) => number,
): string[] {
  const existing = breakLabel(raw, width, measure);
  if (existing.length !== 2) return existing;
  const authored = explicitLines(raw);
  const plain = authored[0];
  // Only Japanese mixed with ordinary Latin text is in scope. Preserve
  // non-Japanese Han text and directional markup exactly as before.
  if (
    authored.length !== 1 ||
    !/[\p{Script=Hiragana}\p{Script=Katakana}]/u.test(plain) ||
    outsideJapaneseTaskAlphabet.test(
      plain.replace(ordinaryCombiningMarks, ""),
    ) ||
    /\p{Bidi_Control}/u.test(plain)
  )
    return existing;
  const baseline = wrappingMetrics(raw, existing, true);
  if (!baseline.wordSplits) return existing;
  const intact = breakLabel(raw, width, measure, true);
  // The compact row height was planned with the legacy breaker. Use a better
  // boundary only within that row budget and the existing task column.
  if (
    intact.length !== existing.length ||
    intact.some((line) => measure(line) > width)
  )
    return existing;
  const candidate = wrappingMetrics(raw, intact, true);
  return candidate.wordSplits < baseline.wordSplits &&
    candidate.singleGlyphLines <= baseline.singleGlyphLines
    ? intact
    : existing;
}

export interface GanttLabelPlan {
  sectionWidth: number;
  taskWidth: number;
  config: {
    leftPadding: number;
    rightPadding: number;
    barHeight: number;
    barGap: number;
  };
}

/** Derive the label column and row height from Mermaid's actual rendered tasks.
 * Date parsing, exclusions, dependencies and milestones stay in its renderer. */
export function planGanttLabels(
  svg: SVGSVGElement,
  paper: PaperInput,
  theme: EngineTheme,
): GanttLabelPlan | undefined {
  const tasks = [...svg.querySelectorAll<SVGTextElement>(taskLabels)];
  if (
    !tasks.length ||
    tasks.some((label) => label.classList.contains("vertText"))
  )
    return;
  const width = paper.widthPt / (0.75 * paper.plannedScale);
  const measure = canvasMeasure(svg.ownerDocument);
  const font = { family: theme.nodeFont, size: theme.nodeSizePx };
  const sections = [
    ...svg.querySelectorAll<SVGTextElement>("text.sectionTitle"),
  ];
  const sectionWidth = sections.length
    ? Math.max(
        40,
        Math.min(
          width * 0.22,
          Math.max(
            ...sections.map((label) => measure(label.textContent ?? "", font)),
          ),
        ),
      )
    : 0;
  const taskWidth = Math.max(100, Math.min(210, width * 0.35));
  const lines = tasks.map(
    (label) =>
      breakLabel(literalText(label), taskWidth, (text) => measure(text, font))
        .length,
  );
  return {
    sectionWidth,
    taskWidth,
    config: {
      leftPadding: Math.ceil(sectionWidth + taskWidth + 32),
      rightPadding: Math.max(32, theme.nodeSizePx * 3),
      barHeight: Math.max(
        22,
        Math.ceil(Math.max(...lines) * theme.nodeSizePx * 1.2 + 8),
      ),
      barGap: 8,
    },
  };
}

/** A dedicated label column prevents long task names from covering section names
 * or unrelated bars. Each label retains the vertical centre of its own task. */
export function fitGanttLabels(
  svg: SVGSVGElement,
  plan: GanttLabelPlan,
  theme: EngineTheme,
) {
  const measure = canvasMeasure(svg.ownerDocument);
  for (const label of svg.querySelectorAll<SVGTextElement>(
    `${taskLabels},text.sectionTitle`,
  )) {
    const section = label.classList.contains("sectionTitle");
    const box = section
      ? undefined
      : svg.querySelector<SVGRectElement>(
          `[id="${CSS.escape(label.id.replace(/-text$/u, ""))}"]`,
        );
    if (!section && !box) continue;
    const width = section ? plan.sectionWidth : plan.taskWidth;
    const cs = getComputedStyle(label);
    const size = Number.parseFloat(cs.fontSize);
    const measureLine = (text: string) =>
      measure(text, { family: theme.nodeFont, size });
    const taskBreaker =
      section ||
      label.classList.contains("milestoneText") ||
      cs.direction !== "ltr" ||
      cs.unicodeBidi !== "normal"
        ? breakLabel
        : ganttTaskLines;
    const lines = taskBreaker(literalText(label), width, measureLine);
    const x = section ? 10 : plan.sectionWidth + 20;
    const y = box
      ? box.y.baseVal.value + box.height.baseVal.value / 2
      : label.y.baseVal[0].value;
    label.replaceChildren();
    label.removeAttribute("dy");
    label.style.setProperty("text-anchor", "start", "important");
    readableText(label, theme.paper, theme);
    label.style.setProperty("dominant-baseline", "central", "important");
    for (const [index, line] of lines.entries()) {
      const span = svg.ownerDocument.createElementNS(NS, "tspan");
      span.setAttribute("x", String(x));
      span.setAttribute(
        "y",
        String(y + (index - (lines.length - 1) / 2) * size * 1.2),
      );
      span.textContent = line;
      label.append(span);
    }
    if (box && lines.length * size * 1.2 > box.height.baseVal.value - 2)
      label.setAttribute("data-zg-overfull", "true");
  }
}
