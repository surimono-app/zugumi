import type { EngineTheme } from "./engines/types";
import { chartPaperConfig } from "./native-chart-profiles";
import type { PaperInput } from "./paper";
import type { StandardDiagramType } from "./standard-diagram";

/** Public Mermaid options only. The paper size is passed in print coordinates so
 * charts such as Gantt never derive their width from the browser viewport. */
export function familyPaperConfig(
  type: StandardDiagramType,
  paper: PaperInput,
  t: EngineTheme,
  compact: boolean,
  source = "",
) {
  const chart = chartPaperConfig(type, paper, t, compact, source);
  if (chart) return chart;
  const width = Math.max(
    160,
    Math.min(1800, Math.floor(paper.widthPt / (0.75 * paper.plannedScale))),
  );
  switch (type) {
    case "gantt":
      return {
        gantt: {
          useMaxWidth: false,
          useWidth: width,
          leftPadding: Math.max(60, Math.min(105, Math.round(width * 0.16))),
          rightPadding: Math.max(26, Math.min(65, Math.round(width * 0.1))),
          fontSize: t.nodeSizePx,
          sectionFontSize: t.headingSizePx,
          barHeight: Math.max(20, Math.ceil(t.nodeSizePx * 1.7)),
          barGap: 7,
        },
      };
    case "journey":
      return {
        journey: {
          useMaxWidth: false,
          taskFontFamily: t.nodeFont,
          taskFontSize: Math.max(14, t.nodeSizePx),
          leftMargin: compact ? 76 : 90,
          width: compact
            ? Math.max(60, Math.min(105, Math.floor(width * 0.14)))
            : 120,
          // Four wrapped lines use the same 1.15 leading as fitJourneyLabels.
          height: compact
            ? Math.ceil(Math.max(14, t.nodeSizePx) * 4.6 + 4)
            : 50,
          taskMargin: compact ? 10 : 25,
          diagramMarginX: compact ? 10 : 20,
        },
      };
    case "quadrantChart":
      return {
        quadrantChart: {
          useMaxWidth: false,
          chartWidth: Math.min(550, width),
          chartHeight: Math.min(550, width),
          xAxisLabelFontSize: t.nodeSizePx,
          yAxisLabelFontSize: t.nodeSizePx,
          quadrantLabelFontSize: t.nodeSizePx,
          pointLabelFontSize: t.nodeSizePx,
        },
      };
    case "pie":
      return {
        pie: {
          useMaxWidth: false,
          textPosition: 0.72,
          legendPosition: compact ? "bottom" : "right",
        },
      };
    case "mindmap":
      return {
        mindmap: {
          useMaxWidth: false,
          maxNodeWidth: compact ? 118 : 165,
          padding: compact ? 6 : 10,
        },
      };
    case "timeline":
      return { timeline: { useMaxWidth: false, leftMargin: 20 } };
    case "requirementDiagram":
      return {
        requirement: {
          useMaxWidth: false,
          rect_min_width: compact ? 122 : 162,
          rect_min_height: 72,
          fontSize: t.nodeSizePx,
          rect_padding: compact ? 6 : 10,
        },
      };
    default:
      return {};
  }
}

/** Use a declared Mermaid alternative only when the author left the direction
 * open. The complete manuscript returned to the caller is always the original. */
export function timelineCandidate(source: string) {
  return source.replace(/^([ \t]*)timeline([ \t]*)$/mu, "$1timeline TD$2");
}

/** Date formatting can produce the same date at every hour, or crowd adjacent
 * days on A5. For the automatic calendar axis keep a regular visible cadence
 * of distinct labels; all tick marks and all data-bearing task labels remain. */
export function spaceGanttTicks(svg: SVGSVGElement) {
  for (const grid of svg.querySelectorAll("g.grid")) {
    const ticks = [...grid.querySelectorAll<SVGTextElement>(".tick text")];
    let previous: string | undefined;
    const unique = ticks.filter((tick) => {
      const value = tick.textContent?.trim();
      const duplicate = value === previous;
      previous = value;
      if (duplicate) tick.remove();
      return !duplicate;
    });
    const boxes = unique.map((tick) => tick.getBoundingClientRect());
    let stride = 1;
    while (stride < unique.length) {
      let boundary = -Infinity,
        fits = true;
      for (let i = 0; i < boxes.length; i += stride) {
        const box = boxes[i];
        if (box.left < boundary + 3) {
          fits = false;
          break;
        }
        boundary = box.right;
      }
      if (fits) break;
      stride *= 2;
    }
    for (let i = 0; i < unique.length; i++)
      if (i % stride !== 0) unique[i].remove();
  }
}
