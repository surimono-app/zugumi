/** Measure the optional fold after ordinary placement using deterministic
 * synthetic text metrics. This does not measure font loading or browser DOM. */
import { parseArgs } from "node:util";
import { geometryIssues, makeMeasuredGraph, placeGraph } from "../src/layout";
import { routingQuality } from "../src/layout/bypass-lanes";
import { foldMeasuredGraph } from "../src/layout/folding";
import {
  type OfficialGraph,
  PaperLayoutError,
  type PaperLayoutOptions,
} from "../src/layout/types";
import { options } from "../tests/layout/settings";

const { values } = parseArgs({
  args: process.argv.slice(2),
  options: {
    output: { type: "string" },
    auto: { type: "boolean", default: false },
  },
});
const kinds = [
  "body",
  "single-step-strip",
  "wide-branches",
  "many-captions",
  "elongated",
  ...(values.auto ? (["revision-loops", "unbroken-cycle"] as const) : []),
] as const;
type Kind = (typeof kinds)[number];

function input(count: number, kind: Kind): OfficialGraph {
  const chart: OfficialGraph = { direction: "LR", nodes: [], edges: [] };
  const side = kind === "wide-branches" ? Math.floor(count / 18) : 0;
  const main = count - side;
  for (let i = 0; i < main; i++) {
    const label =
      kind === "single-step-strip" ? "A" : i % 9 ? `N${i}` : `Longer step ${i}`;
    chart.nodes.push({ id: `N${i}`, label });
    if (i)
      chart.edges.push({
        id: `E${i}`,
        start: `N${i - 1}`,
        end: `N${i}`,
        label: kind === "many-captions" ? "校正済みの原稿" : undefined,
        arrowTypeStart: i % 6 ? "none" : "arrow_circle",
        arrowTypeEnd: i % 9 ? "arrow_point" : "arrow_cross",
      });
  }
  for (let i = 0; i < side; i++) {
    const start = 2 + 16 * i,
      id = `B${i}`;
    chart.nodes.push({ id, label: `Alternative ${i}`, shape: "rounded" });
    chart.edges.push(
      {
        id: `b${i}`,
        start: `N${start}`,
        end: id,
        label: "Yes",
        arrowTypeEnd: "arrow_point",
      },
      {
        id: `r${i}`,
        start: id,
        end: `N${start + 2}`,
        stroke: "dotted",
        arrowTypeEnd: "arrow_circle",
      },
    );
  }
  if (kind === "revision-loops") {
    for (let stage = 5; stage < main - 2; stage += 18)
      chart.edges.push({
        id: `review${stage}`,
        start: `N${stage}`,
        end: `N${stage - 2}`,
        label: "再校",
        stroke: "dotted",
        arrowTypeEnd: "arrow_point",
      });
  }
  if (kind === "unbroken-cycle")
    chart.edges.push({
      id: "repeat",
      start: `N${main - 1}`,
      end: "N0",
      arrowTypeEnd: "arrow_point",
    });
  return chart;
}
function paper(count: number, kind: Kind): PaperLayoutOptions {
  const sizes: Record<Kind, [number, number]> = {
    body: [446, 680],
    "single-step-strip": [55, 25000],
    "wide-branches": [1500, 3500],
    "many-captions": [145, 40000],
    elongated: [count * 74, 3000],
    "revision-loops": [1500, 3500],
    "unbroken-cycle": [1500, 3500],
  };
  const [paperWidth, paperHeight] = sizes[kind];
  return {
    ...options,
    paperWidth,
    paperHeight,
    paperFold: values.auto ? "auto" : "branches",
    paperFoldWhen: "elongated",
  };
}
const round = (n: number) => Math.round(n * 100) / 100;
function sample(count: number, kind: Kind) {
  const raw = input(count, kind),
    settings = paper(count, kind);
  let measures = 0;
  const start = performance.now();
  try {
    const graph = makeMeasuredGraph(raw, settings, (s, f) => {
      measures++;
      return [...s].length * f.size * 0.7;
    });
    const base = placeGraph(graph, settings);
    const initialMs = round(performance.now() - start);
    const quality = routingQuality(base.edges);
    const run = () => foldMeasuredGraph(base, graph, settings);
    const result = run();
    const after = routingQuality(result.edges);
    const issues = geometryIssues(result);
    if (
      issues.length ||
      after.crossings > quality.crossings ||
      after.contacts > quality.contacts
    )
      throw new Error(
        `${count}工程の${kind}で交差${quality.crossings}→${after.crossings}、接触${quality.contacts}→${after.contacts}、配線${JSON.stringify([...after.crowded.keys()].slice(0, 6))}、幾何違反${JSON.stringify(issues.slice(0, 3))}。`,
      );
    if (
      result.fold &&
      (result.width > settings.paperWidth ||
        result.height > settings.paperHeight)
    )
      throw new Error("折り返した図が紙面を超えました。");
    if (!result.fold && result !== base)
      throw new Error("元の配置を保持できませんでした。");
    if (kind === "single-step-strip" && result.fold)
      throw new Error("1工程ずつに分解しました。");
    const times: number[] = [];
    for (let i = 0; i < 7; i++) {
      const start = performance.now();
      const trial = run();
      times.push(performance.now() - start);
      if (
        trial.width !== result.width ||
        trial.height !== result.height ||
        trial.fold?.lanes !== result.fold?.lanes
      )
        throw new Error("同一入力で折り返しが変化しました。");
    }
    times.sort((a, b) => a - b);
    return {
      count,
      kind,
      paper: [settings.paperWidth, settings.paperHeight],
      edges: raw.edges.length,
      measures,
      initialMs,
      foldMedianMs: round(times[3]),
      foldMaxMs: round(times[6]),
      lanes: result.fold?.lanes ?? 0,
      style: result.fold?.style ?? null,
      cycleBlocks: result.fold?.cycleBlocks ?? 0,
      fits:
        result.width <= settings.paperWidth &&
        result.height <= settings.paperHeight,
      width: round(result.width),
      height: round(result.height),
      crossings: after.crossings,
      cornerContacts: after.contacts,
    };
  } catch (error) {
    if (
      count <= 300 ||
      !(error instanceof PaperLayoutError) ||
      error.code !== "layout-budget" ||
      measures
    )
      throw error;
    return {
      count,
      kind,
      edges: raw.edges.length,
      diagnostic: error.code,
      measures,
      elapsedMs: round(performance.now() - start),
    };
  }
}
const rows = [100, 250, 300, 500].flatMap((count) =>
  kinds.map((k) => sample(count, k)),
);
const json = `${JSON.stringify(
  {
    bun: Bun.version,
    policy: values.auto ? "auto" : "branches",
    arch: process.arch,
    platform: process.platform,
    scope:
      "Pure measured layout; seven timed repetitions after one warm-up. Sizes are CSS pixels.",
    records: rows,
  },
  null,
  2,
)}\n`;
if (values.output) await Bun.write(values.output, json);
else process.stdout.write(json);
