import type { MermaidInstance } from "./engines/types";
import type { PrintFont, TextMeasure } from "./layout/types";

/** A label of the diagram as Mermaid parsed it. Journey sections span several
 * cells; every other label has one box of its own. */
export interface NativeWordLabel {
  text: string;
  cells: number;
}
export interface NativeWordLabels {
  labels: NativeWordLabel[];
  /** Journey cells side by side. */
  tasks: number;
  actors: string[];
  /** The labels belong to state boxes, whose width has a setting of its own. */
  states?: true;
}
type Measure = (text: string) => number;

const latinWord = /[\p{Script=Latin}\p{N}_][\p{Script=Latin}\p{M}\p{N}_]*/gu;
const words = (text: string) => text.match(latinWord) ?? [];

function call(db: unknown, method: string): unknown {
  if (typeof db !== "object" || db === null) return;
  const get = Reflect.get(db, method);
  return typeof get === "function" ? get.call(db) : undefined;
}
const field = (value: unknown, key: string): unknown =>
  typeof value === "object" && value !== null
    ? Reflect.get(value, key)
    : undefined;

/** Read the labels whose boxes Mermaid sizes without regard to a long word:
 * journey cells, entities without attributes and plain states. Anything that the parser
 * does not report in the known form leaves the usual drawing alone. */
export async function nativeWordLabels(
  api: MermaidInstance,
  type: string,
  source: string,
): Promise<NativeWordLabels | undefined> {
  const parse = api.mermaidAPI?.getDiagramFromText;
  if (!parse || source.length > 8192) return;
  const db = field(await parse.call(api.mermaidAPI, source), "db");
  const labels: NativeWordLabel[] = [];
  if (type === "erDiagram") {
    const entities = call(db, "getEntities");
    if (!(entities instanceof Map)) return;
    for (const entity of entities.values()) {
      const attributes = field(entity, "attributes"),
        text = field(entity, "alias") || field(entity, "label");
      if (!Array.isArray(attributes) || typeof text !== "string") return;
      if (!attributes.length) labels.push({ text, cells: 1 });
    }
    return { labels, tasks: 0, actors: [] };
  }
  if (type.startsWith("stateDiagram")) {
    const nodes = field(call(db, "getData"), "nodes");
    if (!Array.isArray(nodes)) return;
    for (const node of nodes) {
      const text = field(node, "label");
      if (field(node, "shape") !== "rect" || field(node, "isGroup")) continue;
      if (typeof text !== "string") return;
      labels.push({ text, cells: 1 });
    }
    return { labels, tasks: 0, actors: [], states: true };
  }
  const tasks = call(db, "getTasks");
  if (!Array.isArray(tasks)) return;
  const actors = new Set<string>();
  let section: NativeWordLabel | undefined;
  for (const item of tasks) {
    const text = field(item, "task"),
      heading = field(item, "section"),
      people = field(item, "people");
    if (typeof text !== "string" || !Array.isArray(people)) return;
    labels.push({ text, cells: 1 });
    for (const actor of people) actors.add(String(actor));
    if (typeof heading !== "string") section = undefined;
    else if (section?.text === heading) section.cells++;
    else {
      section = { text: heading, cells: 1 };
      labels.push(section);
    }
  }
  return { labels, tasks: tasks.length, actors: [...actors] };
}

const compact = (text: string) => text.replace(/\s+/gu, "");

/** Which label each text element shows. Labels that differ only in their
 * spaces share a key: a wrapped line can lose its space, so such a drawing is
 * settled by the elements that show theirs, or not at all. */
function drawnLabels(
  drawn: readonly string[][],
  labels: readonly NativeWordLabel[],
) {
  const wanted = new Map<string, string[]>();
  for (const { text } of labels) {
    const key = compact(text);
    wanted.set(key, [...(wanted.get(key) ?? []), text]);
  }
  const found: { text: string; lines: string[] }[] = [];
  const open: { rest: string[]; lines: string[] }[] = [];
  for (const lines of drawn) {
    const shown = lines.join(""),
      rest = wanted.get(compact(shown));
    if (!rest) continue;
    const certain = lines.length === 1 || shown !== compact(shown);
    if (certain && rest.includes(shown)) {
      rest.splice(rest.indexOf(shown), 1);
      found.push({ text: shown, lines });
    } else open.push({ rest, lines });
  }
  for (const { rest, lines } of open) {
    const text = rest[0];
    if (rest.some((other) => other !== text)) return;
    if (rest.pop() === undefined) return;
    found.push({ text, lines });
  }
  return found;
}

/** Words that a drawn label spreads over several lines, or undefined if the
 * drawing does not tell which label is which. Each entry holds the lines of
 * one text element; other texts never stand in for a label. */
export function brokenLabelWords(
  drawn: readonly string[][],
  labels: readonly NativeWordLabel[],
) {
  let broken = 0;
  const found = drawnLabels(drawn, labels);
  if (!found) return;
  for (const { text, lines } of found) {
    const whole = lines.flatMap(words);
    for (const word of words(text)) {
      const at = whole.indexOf(word);
      if (at < 0) broken++;
      else whole.splice(at, 1);
    }
  }
  return broken;
}

/** The lines of every journey cell, state and bare entity: the innermost spans of its
 * text, or the text itself. A title or a legend can repeat a label. */
export function drawnLines(svg: Element) {
  const cells = [...svg.querySelectorAll("text")].filter((text) => {
    if (text.matches(".task, .journey-section")) return true;
    const entity = text.closest("g.node");
    return entity !== null && !entity.querySelector(".attribute-type");
  });
  return cells.map((text) => {
    const spans = [...text.querySelectorAll("tspan")].filter(
      (span) => !span.querySelector("tspan"),
    );
    return (spans.length ? spans : [text]).map((el) => el.textContent ?? "");
  });
}

/** The narrowest journey cell that holds every word which the paper can hold. */
export function journeyCellWidth(
  { labels, tasks, actors }: NativeWordLabels,
  cell: {
    width: number;
    taskMargin: number;
    leftMargin: number;
    diagramMarginX: number;
  },
  paperWidthPx: number,
  measure: Measure,
) {
  // The legend's text starts 40px from the left and pushes the cells right.
  const legend = Math.max(0, ...actors.map(measure));
  const left = Math.max(cell.leftMargin, 40 + legend + 10);
  const available =
    (paperWidthPx - left - 20 - (tasks - 1) * cell.taskMargin) / tasks;
  // fitJourneyLabels leaves 6px on either side of the text.
  const needed = labels.flatMap(({ text, cells }) =>
    words(text).map((word) =>
      Math.ceil(
        (measure(word) + 14 - (cells - 1) * cell.diagramMarginX) / cells,
      ),
    ),
  );
  return Math.max(cell.width, ...needed.filter((width) => width <= available));
}

/** The longest word of an entity name or a state that fits the paper. */
export function longestWordWidth(
  { labels }: NativeWordLabels,
  paperWidthPx: number,
  measure: Measure,
) {
  const widths = labels.flatMap(({ text }) =>
    words(text).map((word) => Math.ceil(measure(word)) + 1),
  );
  return Math.max(0, ...widths.filter((width) => width <= paperWidthPx));
}

/** Replaces the widths at which Mermaid would otherwise break a word. */
export function keepNativeWords(
  config: object,
  labels: NativeWordLabels,
  paperWidthPx: number,
  font: { family: string; size: number },
  measure: TextMeasure,
) {
  const text = (size: number) => (value: string) =>
    measure(value, { family: font.family, size } as PrintFont);
  if (!labels.tasks) {
    const width = longestWordWidth(labels, paperWidthPx, text(font.size));
    if (labels.states) {
      const state = Reflect.get(config, "state");
      Object.assign(config, {
        state: {
          ...state,
          wrappingWidth: Math.max(state?.wrappingWidth ?? 120, width),
        },
      });
      return;
    }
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
    return;
  }
  const journey = Reflect.get(config, "journey");
  Object.assign(config, {
    journey: {
      ...journey,
      width: journeyCellWidth(
        labels,
        journey,
        paperWidthPx,
        text(journey.taskFontSize),
      ),
    },
  });
}
