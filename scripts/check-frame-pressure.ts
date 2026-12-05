// bun scripts/check-frame-pressure.ts <unpacked RC5 source> [output.json]
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readdir, readFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { geometryIssues } from "../src/layout";
import type {
  OfficialGraph,
  PaperLayoutOptions,
  PrintLayout,
} from "../src/layout/types";
import { generateRoutingCases } from "./compare-routing-corpus";
import { nestedFrameCases, nestedSeed } from "./nested-frame-cases";

const [previous, output = "evidence/rc6/frame-pressure.json"] =
  process.argv.slice(2);
if (!previous) throw Error("比較するRC5の展開済みソースを指定してください。");
const root = resolve(import.meta.dir, "..");

async function loadLayout(project: string) {
  const dir = join(project, "src/layout");
  const hash = createHash("sha256");
  for (const file of (await readdir(dir))
    .filter((n) => n.endsWith(".ts"))
    .sort()) {
    hash
      .update(file)
      .update("\0")
      .update(await readFile(join(dir, file)))
      .update("\0");
  }
  const graph: typeof import("../src/layout/graph") = await import(
    pathToFileURL(join(dir, "graph.ts")).href
  );
  const layout: typeof import("../src/layout/place") = await import(
    pathToFileURL(join(dir, "place.ts")).href
  );
  return {
    hash: hash.digest("hex"),
    tryLayout(input: OfficialGraph, options: PaperLayoutOptions) {
      try {
        const measured = graph.makeMeasuredGraph(
          input,
          options,
          (text, font) => text.length * font.size,
        );
        return layout.placeGraph(measured, options);
      } catch (error) {
        if (error instanceof Error && error.name === "PaperLayoutError")
          return null;
        throw error;
      }
    },
  };
}

const baseline = await loadLayout(resolve(previous));
const candidate = await loadLayout(root);
const historical = await Bun.file(
  join(root, "evidence/rc5/routing-boundaries.json"),
).json();
assert.equal(baseline.hash, historical.candidate.layoutSourceSha256);

const deltas = [
  [0, 0],
  [-12, 0],
  [0, -12],
  [-12, -12],
  [-20, -20],
  [12, 12],
];
const naturalPage = { paperWidth: 850, paperHeight: 1050 };
const tolerance = 0.001;
function inspect(layout: PrintLayout | null, paper: PaperLayoutOptions) {
  if (!layout) return { fits: false, result: "diagnostic" };
  assert.deepEqual(geometryIssues(layout), []);
  return {
    fits:
      layout.width <= paper.paperWidth + tolerance &&
      layout.height <= paper.paperHeight + tolerance,
    width: Number(layout.width.toFixed(3)),
    height: Number(layout.height.toFixed(3)),
  };
}

function sweep(
  cases: Iterable<{
    input: OfficialGraph;
    options: PaperLayoutOptions;
    sample: number;
  }>,
  naturalPage: { paperWidth: number; paperHeight: number },
  deltas: number[][],
) {
  const counts = {
    generated: 0,
    grouped: 0,
    baselineRoutable: 0,
    paperWindows: 0,
    rc5Fits: 0,
    candidateFits: 0,
  };
  const regressions = [];
  const improvements = [];

  for (const { input, options, sample } of cases) {
    counts.generated++;
    if (!input.nodes.some((n) => n.isGroup)) continue;
    counts.grouped++;
    const normal = baseline.tryLayout(input, { ...options, ...naturalPage });
    if (!normal) continue;
    counts.baselineRoutable++;
    for (const [dx, dy] of deltas) {
      const paper = {
        ...options,
        paperWidth: Math.floor(normal.width + dx),
        paperHeight: Math.floor(normal.height + dy),
      };
      const before = inspect(baseline.tryLayout(input, paper), paper);
      const after = inspect(candidate.tryLayout(input, paper), paper);
      counts.paperWindows++;
      counts.rc5Fits += Number(before.fits);
      counts.candidateFits += Number(after.fits);
      if (before.fits === after.fits) continue;
      const changed = {
        sample,
        direction: input.direction,
        deltaPx: [dx, dy],
        paperPx: [paper.paperWidth, paper.paperHeight],
        before,
        after,
      };
      if (before.fits) regressions.push(changed);
      else improvements.push(changed);
    }
  }
  return {
    naturalPagePx: naturalPage,
    deltasPx: deltas,
    counts,
    regressions,
    improvements,
  };
}
const standard = sweep(generateRoutingCases("boundaries"), naturalPage, deltas);
const nested = sweep(
  nestedFrameCases(),
  { paperWidth: 860, paperHeight: 1000 },
  [
    [0, 0],
    [-12, 0],
    [0, -12],
    [-22, -22],
    [15, 15],
  ],
);

const evidence = {
  command:
    "bun scripts/check-frame-pressure.ts <unpacked RC5 source> [output.json]",
  seed: historical.seed,
  generatorSha256: createHash("sha256")
    .update(await readFile(join(root, "scripts/compare-routing-corpus.ts")))
    .digest("hex"),
  rc5LayoutSha256: baseline.hash,
  candidateLayoutSha256: candidate.hash,
  method:
    "固定シードの生成図のうち枠を含むものを選び、RC5で初期用紙に配置できた各図の実寸を基準にする。幅と高さに差分を加え整数に切り下げた複数の紙面で、各版を測定から再実行する。収まりはSVGの幅と高さで判定し、全配置結果の図形干渉を併せて確認する。文字幅にはUTF-16長とフォントサイズの積を使う。",
  paperTolerancePx: tolerance,
  ...standard,
  nested: {
    seed: nestedSeed,
    generatorSha256: createHash("sha256")
      .update(await readFile(join(root, "scripts/nested-frame-cases.ts")))
      .digest("hex"),
    ...nested,
  },
};
await Bun.write(output, `${JSON.stringify(evidence, null, 2)}\n`);
console.log("standard", standard.counts, "nested", nested.counts);
assert.deepEqual(standard.regressions, []);
assert.deepEqual(nested.regressions, []);
