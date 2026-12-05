import { makeMeasuredGraph } from "../../src/layout/graph";
import { canvasMeasure } from "../../src/layout/measure";
import { placeGraph } from "../../src/layout/place";
import type { LayoutRegistration } from "../../src/layout/plugin";
import type {
  MeasuredGraph,
  PaperLayoutOptions,
  PrintLayout,
} from "../../src/layout/types";
import { paperPreset } from "../../src/paper";
import { settings } from "../../src/request";
import { builtinThemes, resolveTheme } from "../../src/theme";
export function positions(chart: PrintLayout) {
  const { width, height, nodes, groups, edges } = chart;
  return {
    width,
    height,
    nodes: nodes.map(({ id, x, y, width, height }) => ({
      id,
      x,
      y,
      width,
      height,
    })),
    groups: groups.map(({ id, x, y, width, height, headingBox }) => ({
      id,
      x,
      y,
      width,
      height,
      headingBox,
    })),
    edges: edges.map(({ id, points, labelBox }) => ({
      id,
      points,
      ...(labelBox ? { labelBox } : {}),
    })),
  };
}
interface ProbeMermaid {
  initialize(config: object): void;
  registerLayoutLoaders(loaders: LayoutRegistration[]): void;
  render(id: string, source: string): Promise<unknown>;
}
interface Snapshot {
  options: PaperLayoutOptions;
  measured: MeasuredGraph;
  positions: ReturnType<typeof positions>;
}
/** Dev-only browser entry. The public JS bundle does not import this file. */
async function capture(mermaid: ProbeMermaid, source: string) {
  const theme = resolveTheme(builtinThemes.sumikei);
  if (!theme.ok) throw new Error("組み込みテーマを解決できませんでした。");
  const family = "Noto Sans CJK JP";
  const opts = settings(
    theme.value,
    { node: family, edge: family, group: family },
    paperPreset("A5"),
  ).layout;
  let snapshot: Snapshot | undefined;
  const name = "zugumi-measure-fixture";
  mermaid.registerLayoutLoaders([
    {
      name,
      loader: async () => ({
        render: async (data, selection) => {
          const root = selection.node();
          if (!root) throw new Error("missing SVG");
          await root.ownerDocument.fonts.ready;
          const measured = makeMeasuredGraph(
            data,
            opts,
            canvasMeasure(root.ownerDocument),
          );
          snapshot = {
            options: opts,
            measured,
            positions: positions(placeGraph(measured, opts)),
          };
          // Give the official renderer a positive extent after capturing its layoutData.
          const rect = root.ownerDocument.createElementNS(
            root.namespaceURI,
            "rect",
          );
          rect.setAttribute("width", "1");
          rect.setAttribute("height", "1");
          root.append(rect);
        },
      }),
    },
  ]);
  mermaid.initialize({
    layout: name,
    startOnLoad: false,
    securityLevel: "strict",
    flowchart: { htmlLabels: false, diagramPadding: 0 },
  });
  await mermaid.render("measurement-fixture", source);
  if (!snapshot)
    throw new Error("公式のレイアウト拡張が呼び出されませんでした。");
  return snapshot;
}
if (typeof window !== "undefined")
  Object.assign(window, { captureZugumiMeasurements: capture });
