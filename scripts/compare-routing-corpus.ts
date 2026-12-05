// Compare identical, fixed-seed measured graphs against an unpacked release.
// bun scripts/compare-routing-corpus.ts <path-to-rc3-source> [output.json]
import { createHash } from "node:crypto";
import { readdir, readFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { selfIntersects } from "../src/layout/geometry";
import type {
  OfficialGraph,
  OfficialNode,
  PaperLayoutOptions,
  Point,
  PrintLayout,
} from "../src/layout/types";
import { options } from "../tests/layout/settings";

const suites = {
  standard: { seed: 272, samples: 360 },
  boundaries: { seed: 235790, samples: 900 },
};
type Suite = keyof typeof suites;
const boundaryPapers = [
  [446, 446],
  [446, 680],
  [680, 446],
  [215, 215],
  [310, 580],
  [680, 1010],
  [386.51, 583.513],
  [1200, 850],
  [270, 270],
];
function settings(suite: Suite, sample: number): PaperLayoutOptions {
  if (suite === "standard") return options;
  const [paperWidth, paperHeight] =
    boundaryPapers[sample % boundaryPapers.length];
  const strokeWidth = [0.4, 0.666667, 0.95, 1.8, 2.8][
    Math.floor(sample / 9) % 5
  ];
  const headerStyle = (["band", "outline", "tab"] as const)[sample % 3];
  return { ...options, paperWidth, paperHeight, strokeWidth, headerStyle };
}
const directions = ["TB", "BT", "LR", "RL"] as const;
const labels = [
  "発注を受ける",
  "署名",
  "判定",
  "調整して引き渡す",
  "棚に戻す",
  "記録を読む",
  "精算",
  "最終的に決定する",
];

export function* generateRoutingCases(suite: Suite) {
  const { seed, samples } = suites[suite];
  let state = seed;
  const random = () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 2 ** 32;
  };
  for (let sample = 0; sample < samples; sample++) {
    const grouped = random() < (suite === "boundaries" ? 0.67 : 0.55);
    const count = 4 + Math.floor(random() * 10);
    const nodes: OfficialNode[] = Array.from({ length: count }, (_, i) => ({
      id: `n${i}`,
      label: labels[Math.floor(random() * labels.length)],
      ...(grouped ? { parentId: i < Math.ceil(count / 2) ? "a" : "b" } : {}),
      shape: random() < 0.18 ? "diamond" : "squareRect",
    }));
    if (grouped)
      nodes.push(
        { id: "a", label: "取材", isGroup: true },
        { id: "b", label: "配布", isGroup: true },
      );
    const pairs = new Set<string>();
    for (let i = 1; i < count; i++) {
      pairs.add(`${Math.floor(random() * i)}:${i}`);
      if (i > 1 && random() < 0.22)
        pairs.add(`${Math.floor(random() * i)}:${i}`);
    }
    if (random() < 0.2)
      pairs.add(`${count - 1}:${Math.floor(random() * count)}`);
    if (suite === "boundaries" && grouped) {
      for (const node of nodes.filter((n) => n.isGroup))
        if (random() < 0.36) node.dir = directions[Math.floor(random() * 4)];
    }
    const input: OfficialGraph = {
      direction: directions[sample % directions.length],
      nodes,
      edges: [...pairs].map((pair, i) => {
        const [start, end] = pair.split(":");
        return {
          id: `e${i}`,
          start: `n${start}`,
          end: `n${end}`,
          arrowTypeEnd: "arrow_point",
          label: random() < 0.22 ? "確認" : "",
        };
      }),
    };
    yield { input, options: settings(suite, sample), sample };
  }
}

/** Exercise the same manuscript against the entire paper/direction matrix.
 * The boundary suite samples those dimensions independently on other graphs. */
function* orientationGrid() {
  for (const item of generateRoutingCases("boundaries")) {
    if (item.sample >= 128) break;
    let index = item.sample * directions.length * boundaryPapers.length;
    for (const direction of directions)
      for (const [paperWidth, paperHeight] of boundaryPapers) {
        yield {
          input: { ...item.input, direction },
          options: { ...item.options, paperWidth, paperHeight },
          sample: index++,
        };
      }
  }
}
async function load(root: string) {
  const source = join(root, "src", "layout");
  const graph: typeof import("../src/layout/graph") = await import(
    pathToFileURL(join(source, "graph.ts")).href
  );
  const layout: typeof import("../src/layout/place") = await import(
    pathToFileURL(join(source, "place.ts")).href
  );
  const hash = createHash("sha256");
  for (const name of (await readdir(source))
    .filter((n) => n.endsWith(".ts"))
    .sort()) {
    hash
      .update(name)
      .update("\0")
      .update(await readFile(join(source, name)))
      .update("\0");
  }
  return {
    layoutSourceSha256: hash.digest("hex"),
    run(input: OfficialGraph, options: PaperLayoutOptions) {
      const measured = graph.makeMeasuredGraph(
        input,
        options,
        (text, font) => text.length * font.size,
      );
      return layout.placeGraph(measured, options);
    },
  };
}

/** Independent pairwise inspection of full orthogonal segments, after the
 * SVG exporter's three-decimal rounding. Do not reuse the candidate's scorer. */
function intersections(layout: PrintLayout) {
  const prior: { edge: string; a: Point; b: Point; horizontal: boolean }[] = [];
  let crossings = 0,
    contacts = 0;
  for (const edge of layout.edges) {
    const points = edge.points.map((p) => ({
      x: Number(p.x.toFixed(3)),
      y: Number(p.y.toFixed(3)),
    }));
    for (let j = 1; j < points.length; j++) {
      const a = points[j - 1],
        b = points[j],
        horizontal = a.y === b.y;
      for (const other of prior) {
        if (other.edge === edge.id || other.horizontal === horizontal) continue;
        const [h, v] = horizontal
          ? [
              [a, b],
              [other.a, other.b],
            ]
          : [
              [other.a, other.b],
              [a, b],
            ];
        const x = v[0].x,
          y = h[0].y;
        const clearance = Math.min(
          x - Math.min(h[0].x, h[1].x),
          Math.max(h[0].x, h[1].x) - x,
          y - Math.min(v[0].y, v[1].y),
          Math.max(v[0].y, v[1].y) - y,
        );
        if (clearance > 0.001) crossings++;
        else if (clearance >= -0.001) contacts++;
      }
      prior.push({ a, b, edge: edge.id, horizontal });
    }
  }
  return { crossings, contacts };
}
function inspect(layout: PrintLayout, options: PaperLayoutOptions) {
  let bends = 0,
    shortArrowApproaches = 0,
    selfIntersectingEdges = 0;
  for (const edge of layout.edges) {
    bends += edge.points.length - 2;
    const [penultimate, tip] = edge.points.slice(-2);
    if (
      edge.arrowEnd !== "none" &&
      edge.points.length > 2 &&
      Math.abs(tip.x - penultimate.x) + Math.abs(tip.y - penultimate.y) < 7
    )
      shortArrowApproaches++;
    if (selfIntersects(edge.points)) selfIntersectingEdges++;
  }
  return {
    fit:
      layout.width <= options.paperWidth + 0.01 &&
      layout.height <= options.paperHeight + 0.01,
    width: layout.width,
    height: layout.height,
    bends,
    shortArrowApproaches,
    selfIntersectingEdges,
    ...intersections(layout),
  };
}

async function main() {
  const [baseline, output, which = "standard"] = process.argv.slice(2);
  if (
    which !== "standard" &&
    which !== "boundaries" &&
    which !== "orientation-grid"
  )
    throw new Error(
      "比較集は standard、boundaries、orientation-grid から選んでください。",
    );
  const { seed, samples } =
    which === "orientation-grid"
      ? {
          seed: suites.boundaries.seed,
          samples: 128 * directions.length * boundaryPapers.length,
        }
      : suites[which];
  if (!baseline)
    throw new Error(
      "使い方: bun scripts/compare-routing-corpus.ts <比較元のソースディレクトリ> [出力 JSON]",
    );
  const repo = fileURLToPath(new URL("../", import.meta.url));
  const sources = await Promise.all([load(resolve(baseline)), load(repo)]);
  const totals = sources.map(({ layoutSourceSha256 }) => ({
    layoutSourceSha256,
    layouts: 0,
    fit: 0,
    bends: 0,
    crossings: 0,
    contacts: 0,
    shortArrowApproaches: 0,
    selfIntersectingEdges: 0,
  }));
  const regressions: { sample: number; direction?: string; reason: string }[] =
    [];
  const improvements: { sample: number; direction?: string; reason: string }[] =
    [];
  const corpusHash = createHash("sha256");
  const examples = [];
  const pairedGeometry = [];
  const placement = { both: 0, baselineOnly: 0, candidateOnly: 0, neither: 0 };
  const paperFit = { both: 0, baselineOnly: 0, candidateOnly: 0, neither: 0 };
  function paired(a: boolean, b: boolean) {
    return a ? (b ? "both" : "baselineOnly") : b ? "candidateOnly" : "neither";
  }
  const cases =
    which === "orientation-grid"
      ? orientationGrid()
      : generateRoutingCases(which);
  for (const { input, options: paper, sample: index } of cases) {
    corpusHash.update(JSON.stringify(input)).update("\n");
    if (which !== "standard")
      corpusHash.update(JSON.stringify(paper)).update("\n");
    const results = sources.map((source, i) => {
      try {
        const stats = inspect(source.run(input, paper), paper);
        const total = totals[i];
        total.layouts++;
        total.fit += Number(stats.fit);
        total.bends += stats.bends;
        total.crossings += stats.crossings;
        total.contacts += stats.contacts;
        total.shortArrowApproaches += stats.shortArrowApproaches;
        total.selfIntersectingEdges += stats.selfIntersectingEdges;
        return { stats };
      } catch (error) {
        if (!(error instanceof Error) || error.name !== "PaperLayoutError")
          throw error;
        return { error: error.message };
      }
    });
    const [before, after] = results;
    placement[paired(!!before.stats, !!after.stats)]++;
    paperFit[paired(!!before.stats?.fit, !!after.stats?.fit)]++;
    if (before.stats && after.stats)
      pairedGeometry.push({
        sample: index,
        direction: input.direction,
        paper: [paper.paperWidth, paper.paperHeight],
        before: before.stats,
        after: after.stats,
      });
    if (before.stats && !after.stats)
      regressions.push({
        sample: index,
        direction: input.direction,
        reason: after.error ?? "placement failed",
      });
    else if (after.stats && !before.stats)
      improvements.push({
        sample: index,
        direction: input.direction,
        reason: "layout placed",
      });
    else if (before.stats && after.stats) {
      if (before.stats.fit && !after.stats.fit)
        regressions.push({
          sample: index,
          direction: input.direction,
          reason: "page overflow",
        });
      if (!before.stats.fit && after.stats.fit)
        improvements.push({
          sample: index,
          direction: input.direction,
          reason: "page fit",
        });
    }
    if (which === "boundaries" && [332, 813, 868].includes(index))
      examples.push({
        sample: index,
        paperCssPx: [paper.paperWidth, paper.paperHeight],
        before,
        after,
      });
  }
  const evidence = {
    command: `bun scripts/compare-routing-corpus.ts <baseline source directory> [output.json] ${which}`,
    seed,
    samples,
    corpusSha256: corpusHash.digest("hex"),
    paperCssPx:
      which !== "standard"
        ? boundaryPapers
        : [options.paperWidth, options.paperHeight],
    ...(which === "boundaries" ? { samplesWithPastRegressions: examples } : {}),
    paperToleranceCssPx: 0.01,
    measure:
      "Text length in UTF-16 units multiplied by font size. Synthetic geometry, independent of browser fonts.",
    definitions: {
      crossings:
        "Intersections strictly inside both printed segments of distinct edges, with a 0.001px tolerance.",
      contacts:
        "Perpendicular segment pairs of distinct edges touching a bend or endpoint, with the same tolerance.",
      fit: "SVG width and height including painted extents fit the requested paper dimensions.",
      bends:
        "Interior vertices after collinear-point simplification, summed over every placed edge.",
      shortArrowApproaches:
        "Edges with at least one bend and an end marker whose final straight segment is shorter than 7 CSS px.",
      selfIntersectingEdges:
        "Edges with overlapping consecutive segments (reversal), or any contact between non-adjacent segments (crossing, touching or overlap). Compared in both releases at 0.001 CSS px tolerance.",
    },
    generatorSHA256: createHash("sha256")
      .update(await readFile(fileURLToPath(import.meta.url)))
      .digest("hex"),
    baseOptions: options,
    placement,
    paperFit,
    baseline: totals[0],
    candidate: totals[1],
    regressions,
    improvements,
    pairedGeometry,
  };
  const json = `${JSON.stringify(evidence, null, 2)}\n`;
  if (output) await Bun.write(output, json);
  else process.stdout.write(json);
  if (regressions.length || totals[1].selfIntersectingEdges > 0)
    process.exitCode = 1;
}
if (import.meta.main) await main();
