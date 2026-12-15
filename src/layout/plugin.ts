import { routingQuality } from "./bypass-lanes";
import { arrangeComponents } from "./component-layout";
import { foldConnectedFrames } from "./connected-frames";
import { separateFoldedBranchCaption } from "./folded-branch-caption";
import { foldMeasuredGraph, foldToPaper } from "./folding";
import { type DecisionMeasure, makeMeasuredGraph } from "./graph";
import { svgBudget } from "./hierarchy";
import { fitHorizontalText } from "./horizontal-fit";
import { arrangeIndependentFrames } from "./independent-frames";
import { canvasMeasure, wrappingMetrics } from "./measure";
import { placeGraph } from "./place";
import { fitPrintedPage } from "./print-fit";
import { foldSerialFrames } from "./serial-frames";
import { drawPaperSvg } from "./svg";
import {
  horizontal,
  type MeasuredGraph,
  type OfficialGraph,
  PaperLayoutError,
  type PaperLayoutOptions,
  type PrintLayout,
  type TextMeasure,
} from "./types";
export const paperLayoutName = "zugumi-print";
interface Selection {
  node(): SVGElement | null;
}
export interface LayoutRegistration {
  name: string;
  loader(): Promise<{
    render(data: OfficialGraph, selection: Selection): Promise<void>;
  }>;
}
interface Context {
  options: PaperLayoutOptions;
  result?: PrintLayout;
}
const requests = new Map<string, Context>();
const registered = new WeakSet<object>();

/** A requested horizontal fold has several runs of paper width available.
 * Compare one text fit at that combined width before retaining labels that
 * were compressed for a single run. The real sheet still gates the fold. */
function preserveWordsAcrossRuns(
  data: OfficialGraph,
  measured: MeasuredGraph,
  natural: PrintLayout,
  current: PrintLayout,
  paper: PaperLayoutOptions,
  measure: TextMeasure,
  decisionMode: DecisionMeasure,
) {
  const lanes = paper.paperFoldLanes;
  if (
    paper.fitPolicy?.mode !== "auto" ||
    !paper.keepWords ||
    !lanes ||
    lanes < 2 ||
    lanes > 8 ||
    current.fold?.lanes !== lanes ||
    !horizontal(measured.direction) ||
    measured.groups.length ||
    measured.nodes.length > 48 ||
    measured.edges.length > 80
  )
    return current;
  const labels = new Map(
    data.nodes.map((node) => [node.id, node.label ?? node.id]),
  );
  const splits = (layout: PrintLayout) =>
    layout.nodes.reduce(
      (sum, node) =>
        sum +
        wrappingMetrics(labels.get(node.id) ?? node.id, node.label.lines, true)
          .wordSplits,
      0,
    );
  const beforeSplits = splits(current);
  if (!beforeSplits) return current;
  try {
    const wider = fitHorizontalText(
      data,
      measured,
      natural,
      { ...paper, paperWidth: paper.paperWidth * lanes },
      measure,
      decisionMode,
    );
    const candidate = foldToPaper(wider, paper);
    if (
      !candidate.fold ||
      candidate.fold.lanes !== lanes ||
      candidate.width > svgBudget(paper.paperWidth) ||
      candidate.height > svgBudget(paper.paperHeight) ||
      splits(candidate) >= beforeSplits
    )
      return current;
    const before = routingQuality(current.edges),
      after = routingQuality(candidate.edges);
    return after.crossings <= before.crossings &&
      after.contacts <= before.contacts &&
      after.bends <= before.bends
      ? candidate
      : current;
  } catch (error) {
    if (!(error instanceof PaperLayoutError)) throw error;
    return current;
  }
}

/** Compare other decision shapes only after a page overflow or an actual
 * crossing in horizontal frames. Accept only a printable whole diagram. */
function arrangeDiagram(
  data: OfficialGraph,
  paper: PaperLayoutOptions,
  measure: TextMeasure,
) {
  function arrange(decisionMode: DecisionMeasure) {
    const measured = makeMeasuredGraph(
      data,
      paper,
      measure,
      undefined,
      undefined,
      decisionMode,
    );
    const original = placeGraph(measured, paper);
    const unfolded = fitHorizontalText(
      data,
      measured,
      original,
      paper,
      measure,
      decisionMode,
    );
    const folded = foldMeasuredGraph(unfolded, measured, paper, original);
    const readable = preserveWordsAcrossRuns(
      data,
      measured,
      original,
      folded,
      paper,
      measure,
      decisionMode,
    );
    return arrangeIndependentFrames(readable, paper);
  }
  const usual = arrange("balanced");
  const width = svgBudget(paper.paperWidth),
    height = svgBudget(paper.paperHeight);
  if (usual.height > height) return usual;
  const decisions = usual.nodes.filter((node) => node.shape === "diamond");
  if (!decisions.length) return usual;
  const overWidth = usual.width > width;
  const horizontalRanks =
    horizontal(usual.direction) ||
    usual.groups.some((group) => horizontal(group.direction));
  // Only revisit an already printable diagram when lines cross in connected
  // horizontal frames. Simpler drawings and successful folds keep their rows.
  const existingCrossings =
    !overWidth && horizontalRanks && usual.groups.length && !usual.fold
      ? routingQuality(usual.edges).crossings
      : 0;
  if (!overWidth && !existingCrossings) return usual;
  const trials: DecisionMeasure[] = [];
  if (overWidth && decisions.some((node) => node.label.lines.length > 1))
    trials.push("constrained");
  // A horizontal fit can wrap an initially one-line decision. Equal-width
  // rows may make room for adjacent frames or avoid a crossing at their exit.
  if (horizontalRanks) trials.push("uniform");
  for (const mode of trials) {
    try {
      const alternate = arrange(mode);
      if (alternate.width > width || alternate.height > height) continue;
      if (
        overWidth ||
        routingQuality(alternate.edges).crossings < existingCrossings
      )
        return alternate;
    } catch (error) {
      if (!(error instanceof PaperLayoutError)) throw error;
    }
  }
  return usual;
}
function composePage(
  data: OfficialGraph,
  paper: PaperLayoutOptions,
  measure: TextMeasure,
) {
  const normal = arrangeDiagram(data, paper, measure);
  try {
    const framed = foldConnectedFrames(normal, data, paper, measure);
    const folded = foldSerialFrames(framed, data, paper, measure);
    return arrangeComponents(folded, data, paper, measure, arrangeDiagram);
  } catch (error) {
    // An optional remeasurement can fail for a particular string or font.
    // Keep the verified normal layout and its original overflow diagnostic.
    if (!(error instanceof PaperLayoutError)) throw error;
    return normal;
  }
}
export function arrangeForPaper(
  data: OfficialGraph,
  paper: PaperLayoutOptions,
  measure: TextMeasure,
) {
  return separateFoldedBranchCaption(
    fitPrintedPage(data, paper, measure, composePage),
    paper,
  );
}
export function registerPaperLayout(mermaid: {
  registerLayoutLoaders: (loaders: LayoutRegistration[]) => unknown;
}) {
  if (registered.has(mermaid)) return;
  mermaid.registerLayoutLoaders([
    {
      name: paperLayoutName,
      loader: async () => ({
        render: async (data, selection) => {
          const id = data.diagramId;
          const request = id ? requests.get(id) : undefined;
          if (!request || !id)
            throw new PaperLayoutError(
              "unbound-layout",
              "engine",
              "この描画の紙面設定を受け取れませんでした。",
            );
          const root = selection.node();
          if (!root)
            throw new PaperLayoutError(
              "missing-svg",
              "engine",
              "SVGの描画先がありません。",
            );
          await root.ownerDocument.fonts.ready;
          const measure = canvasMeasure(root.ownerDocument);
          const layout = arrangeForPaper(data, request.options, measure);
          drawPaperSvg(root, id, layout, request.options);
          request.result = layout;
        },
      }),
    },
  ]);
  registered.add(mermaid);
}
export async function withPaperLayout<T>(
  id: string,
  options: PaperLayoutOptions,
  render: () => Promise<T>,
): Promise<{ result: T; layout: PrintLayout }> {
  if (requests.has(id))
    throw new PaperLayoutError(
      "duplicate-diagram-id",
      "id",
      "同じ識別子での描画が進行中です。",
    );
  const context: Context = { options };
  requests.set(id, context);
  try {
    const result = await render();
    if (!context.result)
      throw new PaperLayoutError(
        "layout-unavailable",
        "engine",
        "公式エンジンが印刷向けレイアウトを呼び出しませんでした。",
      );
    return { result, layout: context.result };
  } finally {
    requests.delete(id);
  }
}
