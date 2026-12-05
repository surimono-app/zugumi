/** Isolate CPU placement/routing/geometry verification from parsing, DOM and fonts. */

import { mkdir } from "node:fs/promises";
import { arch, cpus, platform } from "node:os";
import {
  makeMeasuredGraph,
  type OfficialGraph,
  PaperLayoutError,
  placeGraph,
} from "../src/layout";
import type { MeasuredGraph, PaperLayoutOptions } from "../src/layout/types";

const root = new URL("../", import.meta.url);
const fixture: { options: PaperLayoutOptions; measured: MeasuredGraph } =
  await Bun.file(new URL("fixtures/layout/field-notes-a5.json", root)).json();
function graph(size: number, kind: "chain" | "branches"): OfficialGraph {
  const nodes = Array.from({ length: size }, (_, i) => ({
    id: `n${i}`,
    label: `手順 ${i}`,
  }));
  const edges: OfficialGraph["edges"] = [];
  function link(a: number, b: number, label?: string) {
    edges.push({
      id: `e${a}-${b}`,
      start: nodes[a].id,
      end: nodes[b].id,
      arrowTypeEnd: "arrow_point",
      label,
    });
  }
  if (kind === "chain") {
    for (let i = 1; i < size; i++) link(i - 1, i);
  } else {
    for (let i = 0; i + 3 < size; i += 3) {
      link(i, i + 1);
      link(i, i + 2);
      link(i + 1, i + 3, i % 7 === 0 ? "確認" : undefined);
      link(i + 2, i + 3);
    }
  }
  return { direction: "TB", nodes, edges };
}
function trial(name: string, measured: MeasuredGraph) {
  const repetitions = 30,
    round = (n: number) => Number(n.toFixed(3));
  for (let i = 0; i < 5; i++) placeGraph(measured, fixture.options);
  const rawMs: number[] = [];
  for (let i = 0; i < repetitions; i++) {
    const start = performance.now();
    const placed = placeGraph(measured, fixture.options);
    const elapsed = performance.now() - start;
    if (placed.edges.length !== measured.edges.length)
      throw new Error("経路が欠落しました。");
    rawMs.push(round(elapsed));
  }
  const sorted = rawMs.toSorted((a, b) => a - b);
  return {
    name,
    nodes: measured.nodes.length,
    edges: measured.edges.length,
    rounds: repetitions,
    medianMs: round((sorted[14] + sorted[15]) / 2),
    p95Ms: sorted[Math.ceil(0.95 * sorted.length) - 1],
    rawMs,
  };
}
const records = [trial("field-notes", fixture.measured)];
for (const [kind, size] of [
  ["chain", 50],
  ["chain", 150],
  ["chain", 300],
  ["branches", 64],
  ["branches", 127],
  ["branches", 256],
] as const) {
  const measured = makeMeasuredGraph(
    graph(size, kind),
    fixture.options,
    (text, font) => Array.from(text).length * font.size,
  );
  records.push(trial(kind, measured));
}
// This deliberately dense two-rank fixture exercises the diagnostic path at
// the geometry edge limit. Its fixed labels are synthetic rather than browser measurements.
function denseLimit() {
  const side = 30,
    degree = 20;
  const nodes = Array.from({ length: side * 2 }, (_, i) => ({
    id: `v${i}`,
    label: `工程 ${i}`,
  }));
  const edges: OfficialGraph["edges"] = [];
  for (let i = 0; i < side; i++)
    for (let j = 0; j < degree; j++) {
      const target = side + ((i + Math.floor((j * side) / degree)) % side);
      edges.push({
        id: `e${i}-${target}`,
        start: nodes[i].id,
        end: nodes[target].id,
        arrowTypeEnd: "arrow_point",
        label: (i + j) % 7 === 0 ? "条件" : "",
      });
    }
  const measured = makeMeasuredGraph(
    { nodes, edges },
    fixture.options,
    (text, font) => text.length * font.size,
  );
  const samples = [];
  for (let i = 0; i < 7; i++) {
    const t = performance.now();
    let status = "placed";
    try {
      placeGraph(measured, fixture.options);
    } catch (e) {
      if (!(e instanceof PaperLayoutError)) throw e;
      status = e.code;
    }
    if (i > 0)
      samples.push({ ms: Number((performance.now() - t).toFixed(3)), status });
  }
  return {
    nodes: nodes.length,
    edges: edges.length,
    rounds: samples.length,
    description:
      "30個から20個ずつへ結ぶ二段の合成図。1回ウォームアップ後の6回。",
    samples,
  };
}
const limits = denseLimit();
const output = {
  bun: Bun.version,
  system: platform(),
  architecture: arch(),
  cpu: cpus()[0]?.model,
  description:
    "5回ウォームアップ後の30回。placeGraphの実時間に、グループ配置、配線、幾何検査を含む。代表図は固定したChromiumの日本語実測値、合成図は固定幅。構文解析・フォント計測・SVGの生成・描画は計測外。",
  records,
  limits,
};
console.table(
  records.map(({ name, nodes, edges, medianMs, p95Ms }) => ({
    name,
    nodes,
    edges,
    medianMs,
    p95Ms,
  })),
);
if (process.argv.includes("--write")) {
  const dir = new URL("evidence/", root);
  await mkdir(dir, { recursive: true });
  await Bun.write(
    new URL("layout-performance.json", dir),
    `${JSON.stringify(output, null, 2)}\n`,
  );
}
