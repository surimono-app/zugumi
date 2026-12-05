// bun scripts/check-body-height.ts <unpacked RC4 project> [output.json]
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, readdir, readFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { geometryIssues, makeMeasuredGraph, placeGraph } from "../src/layout";
import { nodeStrokeExtents } from "../src/layout/rhythm";
import type {
  MeasuredEdge,
  MeasuredNode,
  PaperLayoutOptions,
  PrintFont,
  PrintLayout,
} from "../src/layout/types";
import { paperPreset } from "../src/paper";
import { settings } from "../src/request";
import { resolveTheme } from "../src/theme";
import { generateRoutingCases } from "./compare-routing-corpus";
import { fixture, source } from "./field-notes-manuscript";

const root = join(import.meta.dir, "..");
const [previous, out = join(root, "evidence/rc5/body-height.json")] =
  process.argv.slice(2);
if (!previous)
  throw Error("比較するRC4の展開済みプロジェクトを指定してください。");
const mmPerPx = 25.4 / 96;
const roundedMm = (v: number) => Number((v * mmPerPx).toFixed(4));
async function sourceHash(project: string) {
  const folder = join(project, "src/layout");
  const sha = createHash("sha256");
  for (const file of (await readdir(folder))
    .filter((f) => f.endsWith(".ts"))
    .sort()) {
    sha
      .update(file)
      .update("\0")
      .update(await readFile(join(folder, file)))
      .update("\0");
  }
  return sha.digest("hex");
}
const reference = resolve(previous);
const before = (await import(
  pathToFileURL(join(reference, "src/layout/place.ts")).href
)) as typeof import("../src/layout/place");
const baselineHash = await sourceHash(reference);
const previousCorpus = await Bun.file(
  join(root, "evidence/rc4/routing-corpus.json"),
).json();
assert.equal(baselineHash, previousCorpus.candidate.layoutSourceSha256);
const oldWindow = await Bun.file(
  join(root, "evidence/rc4/paper-window.json"),
).json();
const theme = resolveTheme(
  await Bun.file(join(root, "fixtures/themes/shiokaze.json")).json(),
);
assert.ok(theme.ok);
const rates = oldWindow.themes.shiokaze
  .advancesPxPerFullwidthCharacter as Record<string, number>;
const faces = oldWindow.svgCalibration.shiokaze.samples;
const fonts = {
  node: faces.node.family,
  edge: faces.edge.family,
  group: faces.group.family,
};
const measure = (text: string, font: PrintFont) => {
  // These particular manuscript lines contain only fullwidth Japanese glyphs.
  assert.match(
    text,
    /^[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}？ー]*$/u,
  );
  const width = rates[JSON.stringify([font.family, font.size])];
  assert.ok(width > 0);
  return Array.from(text).length * width;
};
const fits = (chart: PrintLayout, paper: PaperLayoutOptions) =>
  Math.fround(chart.width) <= paper.paperWidth &&
  Math.fround(chart.height) <= paper.paperHeight;
function fieldMetrics(chart: PrintLayout) {
  const box = chart.nodes.find((n) => n.id === "record");
  const frame = chart.groups.find((g) => g.id === "publish");
  const coast = chart.edges.find(
    (e) => e.start === "coast" && e.end === "outline",
  );
  const excerpt = chart.edges.find(
    (e) => e.start === "excerpt" && e.end === "outline",
  );
  assert.ok(box && frame && coast && excerpt);
  const transverse = (edge: typeof coast) => {
    let longest = 0,
      level: number | undefined;
    for (let i = 1; i < edge.points.length; i++) {
      const a = edge.points[i - 1],
        b = edge.points[i];
      if (a.y === b.y && Math.abs(a.x - b.x) > longest) {
        longest = Math.abs(a.x - b.x);
        level = a.y;
      }
    }
    assert.ok(level !== undefined);
    return level;
  };
  return {
    drawnHeightMm: roundedMm(chart.height),
    terminalInkGapMm: roundedMm(
      frame.y +
        frame.height -
        frame.paint.strokeWidth / 2 -
        box.y -
        box.height -
        nodeStrokeExtents(box).y,
    ),
    mergeElbowDifferenceMm: roundedMm(
      Math.abs(transverse(coast) - transverse(excerpt)),
    ),
  };
}
function nodeContent(nodes: MeasuredNode[]) {
  return new Map(
    nodes.map((n) => [
      n.id,
      [n.parent, n.shape, n.paint, n.label, n.height, n.width],
    ]),
  );
}
function edgeContent(edges: MeasuredEdge[]) {
  return new Map(
    edges.map((e) => [
      e.id,
      [e.start, e.end, e.stroke, e.arrowStart, e.arrowEnd, e.label],
    ]),
  );
}
const methodNames = ["rc4", "auto", "manual"] as const;
type Variant = (typeof methodNames)[number];
function sweep(preset: "A4" | "A5") {
  assert.ok(theme.ok);
  const base = settings(theme.value, fonts, paperPreset(preset)).layout;
  const measured = makeMeasuredGraph(source, base, measure);
  const states = { rc4: false, auto: false, manual: false };
  const firstFit: Record<Variant, number | null> = {
    rc4: null,
    auto: null,
    manual: null,
  };
  const samples = [];
  const changedReadings = [];
  for (let h = 100; h <= 267; h++) {
    const opts = { ...base, paperHeight: h / mmPerPx };
    const layouts = {
      rc4: before.placeGraph(measured, opts),
      auto: placeGraph(measured, opts),
      manual: placeGraph(measured, { ...opts, fillPaperHeight: true }),
    };
    const results = {} as Record<
      Variant,
      ReturnType<typeof fieldMetrics> & { fits: boolean }
    >;
    for (const which of methodNames) {
      const chart = layouts[which];
      assert.deepEqual(geometryIssues(chart), [], `${preset} ${h} ${which}`);
      assert.deepEqual(nodeContent(chart.nodes), nodeContent(measured.nodes));
      assert.deepEqual(edgeContent(chart.edges), edgeContent(measured.edges));
      const fit = fits(chart, opts);
      assert.ok(
        !states[which] || fit,
        `${preset} fit reverses at ${h} ${which}`,
      );
      if (fit && firstFit[which] === null) firstFit[which] = h;
      states[which] = fit;
      results[which] = { ...fieldMetrics(chart), fits: fit };
    }
    assert.ok(
      !results.rc4.fits || (results.auto.fits && results.manual.fits),
      `${preset} lost fit at ${h}`,
    );
    if (
      results.auto.fits &&
      (results.auto.mergeElbowDifferenceMm > 0.01 ||
        results.manual.mergeElbowDifferenceMm > 0.01)
    )
      changedReadings.push(h);
    if (results.manual.fits)
      assert.ok(
        Math.abs(h - results.manual.drawnHeightMm) < 0.1,
        `${preset} manual height ${h}`,
      );
    samples.push({ heightMm: h, ...results });
  }
  assert.deepEqual(
    changedReadings,
    [],
    `${preset} merge elbows at different levels`,
  );
  return {
    bodyWidthMm: roundedMm(base.paperWidth),
    firstFitHeightMm: firstFit,
    minHeightMm: 100,
    maxHeightMm: 267,
    incrementMm: 1,
    heightsWithUnalignedUsableElbows: changedReadings,
    samples,
  };
}
function ruleCases() {
  assert.ok(theme.ok);
  const base = settings(theme.value, fonts, paperPreset("A4")).layout;
  const cases = [];
  for (const direction of ["TB", "BT", "LR", "RL"] as const) {
    for (const rule of [2 / 3, 4, 8, 12]) {
      const opts = { ...base, headerStyle: "tab" as const };
      const style = { cssStyles: [`stroke-width:${rule}px`] };
      const measured = makeMeasuredGraph(
        {
          direction,
          nodes: [
            { id: "groupA", label: "前工程", isGroup: true, ...style },
            { id: "groupB", label: "後工程", isGroup: true, ...style },
            { id: "a", parentId: "groupA", label: "編集" },
            {
              id: "b",
              parentId: "groupB",
              label: "配る",
              shape: "diam",
              ...style,
            },
          ],
          edges: [
            { id: "e", start: "a", end: "b", arrowTypeEnd: "arrow_point" },
          ],
        },
        opts,
        measure,
      );
      const chart = placeGraph(measured, opts);
      const frame = chart.groups.find((g) => g.id === "groupB");
      const end = chart.nodes.find((n) => n.id === "b");
      assert.ok(frame && end);
      const ink = nodeStrokeExtents(end);
      const heading = frame.headingBox;
      const blank =
        direction === "TB"
          ? frame.y + frame.height - end.y - end.height - rule / 2 - ink.y
          : direction === "BT"
            ? end.y - heading.y - heading.height - opts.strokeWidth / 2 - ink.y
            : direction === "LR"
              ? frame.x + frame.width - end.x - end.width - rule / 2 - ink.x
              : end.x - frame.x - rule / 2 - ink.x;
      assert.ok(
        blank >= 1.25 * opts.node.size - 0.001,
        [direction, rule, blank].join(" "),
      );
      assert.ok(fits(chart, opts));
      assert.deepEqual(geometryIssues(chart), []);
      cases.push({
        direction,
        ruleWidthPx: rule,
        inkGapMm: roundedMm(blank),
        fontSizeMm: roundedMm(opts.node.size),
      });
    }
  }
  return cases;
}
function compareManualMode(suite: "standard" | "boundaries") {
  let total = 0,
    previousDiagnostics = 0,
    enlarged = 0;
  for (const { input, options, sample } of generateRoutingCases(suite)) {
    total++;
    const measured = makeMeasuredGraph(
      input,
      options,
      (text, font) => text.length * font.size,
    );
    let standard: PrintLayout;
    try {
      standard = placeGraph(measured, options);
    } catch (error) {
      if (!(error instanceof Error) || error.name !== "PaperLayoutError")
        throw error;
      previousDiagnostics++;
      continue;
    }
    const manual = placeGraph(measured, { ...options, fillPaperHeight: true });
    const id = `${suite} ${sample}`;
    assert.deepEqual(geometryIssues(manual), [], id);
    assert.ok(!fits(standard, options) || fits(manual, options), id);
    if (input.direction === "LR" || input.direction === "RL")
      assert.deepEqual(manual, standard, id);
    assert.ok(manual.height >= standard.height - 0.001, id);
    if (manual.height > standard.height + 0.001) enlarged++;
  }
  return {
    total,
    previousDiagnostics,
    accepted: total - previousDiagnostics,
    enlarged,
  };
}
const data = {
  command: "bun scripts/check-body-height.ts <unpacked RC4 project>",
  sourceSha256: fixture.sourceSha256,
  rc4LayoutSha256: baselineHash,
  currentLayoutSha256: await sourceHash(root),
  packageCoreSha256: createHash("sha256")
    .update(await readFile(join(root, "dist/zugumi.js")))
    .digest("hex"),
  bun: Bun.version,
  theme: "shiokaze",
  method:
    "印刷見本で実測済みの日本語全角字送りを使い、本文幅ごとに元原稿を測り直す。100〜267mmを1mmずつ与え、RC4、自動、手動拡張で配置する。用紙寸法はSVG単精度に丸め、文字・所属・辺・罫・幾何干渉・用紙サイズを検査する。A5の180mm超は配置APIだけを試す。",
  terminalClearance:
    "最終ノードとグループ外枠の罫の内縁間。見出しが上にあるBTでは見出しの罫を使う。",
  widthPresets: { A5: sweep("A5"), A4: sweep("A4") },
  thickRules: ruleCases(),
  manualOnGeneratedGraphs: {
    standard: compareManualMode("standard"),
    boundaries: compareManualMode("boundaries"),
  },
};
await mkdir(dirname(out), { recursive: true });
await Bun.write(out, `${JSON.stringify(data, null, 2)}\n`);
for (const [name, s] of Object.entries(data.widthPresets))
  console.log(
    name,
    s.firstFitHeightMm,
    "unaligned",
    s.heightsWithUnalignedUsableElbows.length,
  );
console.log("thick rules", data.thickRules.length, "accepted");
