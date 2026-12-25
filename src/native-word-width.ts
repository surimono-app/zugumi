import type { PrintFont, TextMeasure } from "./layout/types";

type Measure = (text: string) => number;

const latinWord = /[\p{Script=Latin}\p{N}_][\p{Script=Latin}\p{M}\p{N}_]*/gu;

function longestWord(label: string, measure: Measure) {
  return Math.max(0, ...(label.match(latinWord) ?? []).map(measure));
}

/** Mermaid gives every journey cell one width and breaks a longer word inside
 * it. Take the width of the longest word that the paper can still hold. */
export function journeyCellWidth(
  source: string,
  cell: { width: number; taskMargin: number; leftMargin: number },
  paperWidthPx: number,
  measure: Measure,
) {
  if (source.length > 8192) return cell.width;
  const labels: string[] = [];
  let tasks = 0,
    legend = 0;
  for (const line of source.split(/\r?\n/u)) {
    if (/^\s*(?:%%|title\b|accTitle\b|accDescr\b|journey\b)/u.test(line))
      continue;
    const section = /^\s*section\s+(.+)$/u.exec(line);
    if (section) {
      labels.push(section[1]);
      continue;
    }
    const task = /^\s*([^:]+):\s*\d+\s*(?::(.*))?$/u.exec(line);
    if (!task) continue;
    tasks++;
    labels.push(task[1]);
    for (const actor of (task[2] ?? "").split(","))
      legend = Math.max(legend, measure(actor.trim()));
  }
  if (!tasks) return cell.width;
  // The legend's text starts 40px from the left and pushes the cells right.
  const left = Math.max(cell.leftMargin, 40 + legend + 10);
  const available =
    (paperWidthPx - left - 20 - (tasks - 1) * cell.taskMargin) / tasks;
  // fitJourneyLabels leaves 6px on either side of the text.
  const needed = labels
    .map((label) => Math.ceil(longestWord(label, measure)) + 14)
    .filter((width) => width <= available);
  return Math.max(cell.width, ...needed);
}

/** The longest word that names an entity without attributes. Mermaid wraps such
 * a name at a fixed width, whereas a table grows with its title. */
export function erBareNameWidth(source: string, measure: Measure) {
  if (source.length > 8192) return 0;
  const names = new Map<string, string>();
  const tables = new Set<string>();
  const name = String.raw`([\p{L}_][\p{L}\p{N}_-]*)(?:\s*\[\s*"?([^"\]\r\n]+)"?\s*\])?`;
  const relation = new RegExp(
    String.raw`^\s*${name}\s+[|o}{]{1,2}(?:--|\.\.)[|o}{]{1,2}\s+${name}\s*:`,
    "u",
  );
  const entity = new RegExp(String.raw`^\s*${name}\s*(\{)?\s*(\})?\s*$`, "u");
  const add = (id: string, alias?: string) => {
    if (alias || !names.has(id)) names.set(id, alias ?? id);
  };
  let inside = false;
  for (const line of source.split(/\r?\n/u)) {
    if (/^\s*(?:%%|erDiagram\b)/u.test(line)) continue;
    if (inside) {
      if (/^\s*\}/u.test(line)) inside = false;
      continue;
    }
    const edge = relation.exec(line);
    if (edge) {
      add(edge[1], edge[2]);
      add(edge[3], edge[4]);
      continue;
    }
    const box = entity.exec(line);
    if (!box) continue;
    add(box[1], box[2]);
    if (box[3] && !box[4]) {
      tables.add(box[1]);
      inside = true;
    }
  }
  return Math.max(
    0,
    ...[...names]
      .filter(([id]) => !tables.has(id))
      .map(([, label]) => Math.ceil(longestWord(label, measure)) + 1),
  );
}

/** Replaces the widths that Mermaid would otherwise use to break a word. */
export function keepNativeWords(
  type: string,
  config: object,
  source: string,
  paperWidthPx: number,
  font: { family: string; size: number },
  measure: TextMeasure,
) {
  const text = (size: number) => (value: string) =>
    measure(value, { family: font.family, size } as PrintFont);
  if (type === "erDiagram") {
    const width = erBareNameWidth(source, text(font.size));
    // A name that Mermaid estimates below the least entity width wraps there.
    // Every other name wraps at the width that Mermaid shares with flowcharts.
    const flowchart = Reflect.get(config, "flowchart");
    Object.assign(config, {
      er: {
        ...Reflect.get(config, "er"),
        minEntityWidth: Math.max(100, width),
      },
      flowchart: {
        ...flowchart,
        wrappingWidth: Math.max(flowchart.wrappingWidth, width),
      },
    });
  }
  const journey = Reflect.get(config, "journey");
  if (type === "journey" && journey)
    Object.assign(config, {
      journey: {
        ...journey,
        width: journeyCellWidth(
          source,
          journey,
          paperWidthPx,
          text(journey.taskFontSize),
        ),
      },
    });
}
