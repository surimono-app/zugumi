/** Compare timed placement against the preceding release in one Bun process. */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readdir, readFile } from "node:fs/promises";
import { arch, cpus, platform } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { makeMeasuredGraph } from "../src/layout/graph";
import type {
  MeasuredGraph,
  OfficialGraph,
  PaperLayoutOptions,
  PrintFont,
  PrintLayout,
} from "../src/layout/types";
import { paperPreset } from "../src/paper";
import { settings } from "../src/request";
import { builtinThemes, resolveTheme } from "../src/theme";
import {
  source as editorialGraph,
  document as editorialSource,
} from "./field-notes-manuscript";

const root = resolve(import.meta.dir, "..");
const [previous, destination] = process.argv.slice(2);
if (!previous)
  throw Error("比較元の展開済みプロジェクトディレクトリを指定してください。");
const version = (await Bun.file(join(root, "package.json")).json()).version;
const release = /^0\.1\.0-rc\.([456])$/.exec(version);
if (!release) throw Error("RC4〜RC6 の固定済みの比較結果が必要です。");
const currentName = `rc${release[1]}`;
const previousName = `rc${Number(release[1]) - 1}`;
const isRc5 = currentName === "rc5";
const isRc6 = currentName === "rc6";
const evidence = `evidence/${currentName}`;
const output = destination ?? join(root, evidence, "placement-timing.json");
const publicReport = `${evidence}/${isRc6 ? "timing-paired-chromium" : "timing-webkit"}.json`;
const digest = (bytes: string | Buffer) =>
  createHash("sha256").update(bytes).digest("hex");
async function load(path: string) {
  const dir = resolve(path, "src/layout");
  const hash = createHash("sha256");
  for (const file of (await readdir(dir))
    .filter((f) => f.endsWith(".ts"))
    .sort())
    hash
      .update(file)
      .update("\0")
      .update(await readFile(join(dir, file)))
      .update("\0");
  const { placeGraph } = (await import(
    pathToFileURL(join(dir, "place.ts")).href
  )) as typeof import("../src/layout/place");
  return { placeGraph, sha: hash.digest("hex") };
}
const [old, current] = await Promise.all([load(previous), load(root)]);
// The RC6 pressure sweep and timing runs are independent. Anchor the old
// source to the published RC5 receipt, and record the new source hash here so
// the packaging gate can compare both measurements after they finish.
const routingReport = isRc6
  ? "evidence/rc5/routing-standard.json"
  : `${evidence}/${isRc5 ? "routing-standard" : "routing-corpus"}.json`;
const recorded = await Bun.file(join(root, routingReport)).json();
assert.equal(
  old.sha,
  isRc6
    ? recorded.candidate.layoutSourceSha256
    : recorded.baseline.layoutSourceSha256,
);
if (!isRc6) assert.equal(current.sha, recorded.candidate.layoutSourceSha256);
const windowResult = await Bun.file(
  join(root, "evidence/rc4/paper-window.json"),
).json();
const theme = resolveTheme(
  await Bun.file(join(root, "fixtures/themes/shiokaze.json")).json(),
);
assert.ok(theme.ok);
const fonts = {
  node: "Noto Sans CJK JP",
  edge: "Noto Sans CJK JP",
  group: "Noto Serif CJK JP",
};
const advances = windowResult.themes.shiokaze
  .advancesPxPerFullwidthCharacter as Record<string, number>;
const measure = (s: string, f: PrintFont) => {
  const em = advances[JSON.stringify([f.family, f.size])];
  assert.ok(em);
  // Pinned NotoSansCJKjp-Regular hmtx: 1000 units/em, digits 555, space 224.
  return [...s].reduce(
    (total, c) => total + (c === " " ? 0.224 : /\d/.test(c) ? 0.555 : 1) * em,
    0,
  );
};
function synthetic(count: number, cycling: boolean) {
  const nodes: OfficialGraph["nodes"] = [],
    edges: OfficialGraph["edges"] = [];
  const lines = ["flowchart TD"];
  const label = (i: number) =>
    (cycling ? "工程 " : "採録 ") + String(i).padStart(cycling ? 2 : 3, "0");
  for (let i = 0; i < count; i++)
    nodes.push({ id: `n${i}`, label: label(i), shape: "squareRect" });
  function append(start: number, end: number, caption = "", dotted = false) {
    const a = `n${start}`,
      b = `n${end}`;
    edges.push({
      id: `L_${a}_${b}_0`,
      start: a,
      end: b,
      label: caption,
      arrowTypeEnd: "arrow_point",
      stroke: dotted ? "dotted" : "normal",
    });
    if (caption) lines.push(`${a} ${dotted ? "-.->" : "-->"}|${caption}| ${b}`);
    else lines.push(`${a}[${label(start)}] --> ${b}[${label(end)}]`);
  }
  for (let i = 1; i < count; i++) append(i - 1, i);
  if (cycling) {
    for (let i = 5; i < count; i += 7) append(i, i - 3, "再確認", true);
    for (let i = 10; i < count; i += 13) append(i, i, "再読");
  }
  return { text: lines.join("\n"), graph: { direction: "TB", nodes, edges } };
}
const endToEnd = await Bun.file(join(root, publicReport)).json();
const coreSHA256 = digest(await readFile(join(root, "dist/zugumi.js")));
assert.equal(
  isRc6 ? endToEnd.packageCoreSHA256 : endToEnd.coreSHA256,
  coreSHA256,
);
if (isRc5)
  assert.equal(endToEnd.previousArchiveSHA256, recorded.previousArchiveSHA256);
const specs = [
  {
    id: "field-notes-A5",
    paper: "A5",
    text: editorialSource,
    graph: editorialGraph,
  },
  ...(isRc6
    ? [{ id: "chain-4", paper: "A5" as const, ...synthetic(4, false) }]
    : []),
  { id: "retry-48", paper: "A5", ...synthetic(48, true) },
  { id: "chain-120", paper: "A4", ...synthetic(120, false) },
] as const;
function measuredCase(
  id: string,
  paper: "A4" | "A5",
  source: string,
  opts: PaperLayoutOptions,
  measured: MeasuredGraph,
) {
  const sourceSHA256 = digest(source);
  const publicRows = isRc6
    ? [previousName, currentName].map((version) => ({
        version,
        sourceSHA256: endToEnd.results[id].sourceSHA256,
        summary: endToEnd.results[id][version],
      }))
    : endToEnd.rows.filter((row: { scenario: string }) => row.scenario === id);
  assert.equal(publicRows.length, 2);
  for (const row of publicRows) assert.equal(row.sourceSHA256, sourceSHA256);
  return {
    id,
    paper,
    opts,
    measured,
    sourceSHA256,
    measuredSHA256: digest(JSON.stringify({ opts, measured })),
    publicRows,
  };
}
const cases = specs.map((s) => {
  const opts = settings(theme.value, fonts, paperPreset(s.paper)).layout;
  return measuredCase(
    s.id,
    s.paper,
    s.text,
    opts,
    makeMeasuredGraph(s.graph, opts, measure),
  );
});
if (isRc6) {
  const id = "museum-seal-review-A5";
  const measured: MeasuredGraph = endToEnd.results[id].rc5MeasuredGraph;
  const edgeFont = measured.edges.find((e) => e.label)?.label?.font.family;
  const museumTheme = resolveTheme(builtinThemes.senmei);
  assert.ok(edgeFont && museumTheme.ok);
  const museumFonts = {
    node: measured.nodes[0].label.font.family,
    edge: edgeFont,
    group: measured.groups[0].label.font.family,
  };
  const opts = settings(
    museumTheme.value,
    museumFonts,
    paperPreset("A5"),
  ).layout;
  const reference = old.placeGraph(measured, opts);
  assert.deepEqual(
    [reference.width, reference.height],
    endToEnd.results[id].rc5ExtentPx,
  );
  const source = await readFile(
    join(root, "fixtures/coverage/museum-seal-review.mmd"),
    "utf8",
  );
  cases.push(measuredCase(id, "A5", source, opts, measured));
}
const rounds = 8,
  pairs = 16,
  warmups = 16;
const raw = cases.map(() =>
  Array.from({ length: rounds }, () => ({
    previous: [] as number[],
    current: [] as number[],
  })),
);
function timed(index: number, version: 0 | 1) {
  const c = cases[index];
  const method = version === 0 ? old : current;
  const begin = performance.now();
  const placed: PrintLayout = method.placeGraph(c.measured, c.opts);
  const elapsed = performance.now() - begin;
  assert.equal(placed.nodes.length, c.measured.nodes.length);
  assert.equal(placed.edges.length, c.measured.edges.length);
  if (c.id === "museum-seal-review-A5") {
    assert.ok(
      placed.width <= c.opts.paperWidth && placed.height <= c.opts.paperHeight,
    );
  }
  return elapsed;
}
// Alternate both versions inside each pair, reversing their order on the next
// pair. Rotate scenarios by block so one input never owns a fixed time window.
for (let p = 0; p < warmups; p++)
  for (let c = 0; c < cases.length; c++)
    for (const version of (p % 2 ? [0, 1] : [1, 0]) as (0 | 1)[])
      timed(c, version);
for (let r = 0; r < rounds; r++)
  for (let k = 0; k < cases.length; k++) {
    const c = (r + k) % cases.length;
    for (let p = 0; p < pairs; p++)
      for (const v of ((p + r) % 2 ? [0, 1] : [1, 0]) as (0 | 1)[]) {
        raw[c][r][v === 0 ? "previous" : "current"].push(timed(c, v));
      }
  }
function median(a: number[]) {
  const s = a.toSorted((x, y) => x - y);
  return (s[(s.length - 1) >> 1] + s[s.length >> 1]) / 2;
}
const round = (v: number) => +v.toFixed(3);
function stats(a: number[]) {
  const ordered = a.toSorted((x, y) => x - y);
  return {
    p50Ms: round(median(a)),
    p95Ms: round(ordered[Math.ceil(a.length * 0.95) - 1]),
    minMs: round(ordered[0]),
    maxMs: round(ordered.at(-1) ?? 0),
  };
}
const scenarios = cases.map((c, i) => {
  const blocks = raw[i],
    a = blocks.flatMap((r) => r.previous),
    b = blocks.flatMap((r) => r.current);
  const deltas = b.map((v, j) => v - a[j]);
  const blockDiff = blocks.map((b) =>
    round(median(b.current) - median(b.previous)),
  );
  assert.equal(
    c.measuredSHA256,
    digest(JSON.stringify({ opts: c.opts, measured: c.measured })),
  );
  return {
    scenario: c.id,
    paper: c.paper,
    sourceSHA256: c.sourceSHA256,
    measuredInputSHA256: c.measuredSHA256,
    nodes: c.measured.nodes.length,
    edges: c.measured.edges.length,
    [previousName]: stats(a),
    [currentName]: stats(b),
    pairedDeltaMs: stats(deltas),
    blockMedianDeltaMs: blockDiff,
    [`${currentName}FasterPairs`]: deltas.filter((t) => t < 0).length,
    [isRc6 ? "chromiumRenderDiagram" : "webkitRenderDiagram"]: c.publicRows.map(
      (r: { version: string; summary: object }) => ({
        version: r.version,
        ...r.summary,
      }),
    ),
    rawMs: blocks.map((b) => ({
      [previousName]: b.previous.map(round),
      [currentName]: b.current.map(round),
    })),
  };
});
const result = {
  command: `bun scripts/profile-place-revision.ts <${previousName.toUpperCase()} project directory> [output.json]`,
  method:
    "同一の測定済みオブジェクトを両版のplaceGraphに渡し、段配置・配線・クリッピング確認・意味を保つ幾何検査の終了までを単調時計で計時する。パース、文字の測定、DOM、SVG生成、ホストの判定は計時しない。初回を含むウォームアップを除外し、各ペアで実行順を交互に反転、ブロックごとにシナリオを循環する。中央値と最近順位P95を記録し、ブロック別中央値差を併記する。",
  measurementAssumptions:
    "潮風出版の日本語の全角送り幅はA5印刷SVGから復元した。数字・空白は固定フォントのhmtx単位（555/1000、224/1000）で近似する。字送りに依存するノード寸法は両版で完全に共通。" +
    (isRc6
      ? "所蔵印の原稿ではRC5公開APIを実行したChromiumの図形・条件文の計測値を直接使う。"
      : "") +
    "ブラウザーでの公開API計測とはランタイム・負荷が異なり、差し引いて工程別の時間を推定できない。",
  bun: Bun.version,
  os: platform(),
  arch: arch(),
  cpu: cpus()[0]?.model,
  rounds,
  pairsPerRound: pairs,
  warmupPerVersionPerCase: warmups,
  warmSamplesPerVersionPerCase: rounds * pairs,
  sourceSHA256: { [previousName]: old.sha, [currentName]: current.sha },
  packageCoreSHA256: coreSHA256,
  ...(isRc5 || isRc6
    ? { previousArchiveSHA256: endToEnd.previousArchiveSHA256 }
    : {}),
  inputFilesSHA256: Object.fromEntries(
    await Promise.all(
      [
        "scripts/profile-place-revision.ts",
        "scripts/field-notes-manuscript.ts",
        "fixtures/themes/shiokaze.json",
        "evidence/rc4/paper-window.json",
        publicReport,
        ...(isRc5 || isRc6 ? [routingReport] : []),
        ...(isRc6 ? ["fixtures/coverage/museum-seal-review.mmd"] : []),
      ].map(async (file) => [file, digest(await readFile(join(root, file)))]),
    ),
  ),
  scenarios,
};
await Bun.write(output, `${JSON.stringify(result, null, 2)}\n`);
for (const c of scenarios)
  console.log(
    c.scenario,
    c[previousName],
    c[currentName],
    "paired",
    c.pairedDeltaMs,
    "blocks",
    c.blockMedianDeltaMs,
  );
