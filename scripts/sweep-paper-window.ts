/** Pure layout worker for check_paper_window.py; SVG calibration comes from stdin. */
import assert from "node:assert/strict";
import { join } from "node:path";
import { geometryIssues, makeMeasuredGraph, placeGraph } from "../src/layout";
import { selfIntersects } from "../src/layout/geometry";
import type {
  PaperLayoutOptions,
  PrintFont,
  PrintLayout,
} from "../src/layout/types";
import { paperPreset } from "../src/paper";
import { settings } from "../src/request";
import { builtinThemes, resolveTheme } from "../src/theme";
import { positions } from "../tests/layout/browser-fixture";

import { fixture, source } from "./field-notes-manuscript";

interface Sample {
  family: string;
  fontSizePx: number;
  boxWidthPx: number;
  sampleText: string;
}
interface Calibration {
  samples: Record<"node" | "group" | "edge", Sample>;
  paths?: Record<string, string>;
}

const root = join(import.meta.dir, "..");
const captures = (await Bun.stdin.json()) as Record<
  "shiokaze" | "senmei",
  Calibration
>;
const extTheme = await Bun.file(
  join(root, "fixtures/themes/shiokaze.json"),
).json();
const percentages = Array.from({ length: 41 }, (_, i) => (i - 20) / 4);
const factor = (n: number) => 1 + n / 100;
const mmPerPx = 25.4 / 96;
const key = (f: PrintFont) => JSON.stringify([f.family, f.size]);

function fullwidthCount(text: string) {
  assert.ok(
    !/[^\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}？ー]/u.test(text),
    text,
  );
  return Array.from(text).length;
}
function storedAdvances() {
  const rates = new Map<string, number>();
  for (const obj of [
    ...fixture.measured.nodes,
    ...fixture.measured.groups,
    ...fixture.measured.edges,
  ]) {
    if (!obj.label) continue;
    const label = obj.label;
    const rate = label.width / Math.max(...label.lines.map(fullwidthCount));
    const id = key(label.font);
    if (rates.has(id)) assert.equal(rate, rates.get(id));
    rates.set(id, rate);
  }
  return rates;
}
function profile(name: "shiokaze" | "senmei") {
  const selected = resolveTheme(
    name === "shiokaze" ? extTheme : builtinThemes.senmei,
  );
  if (!selected.ok) throw Error("テーマを解決できません。");
  const { node, group, edge } = captures[name].samples;
  const opts = settings(
    selected.value,
    { node: node.family, group: group.family, edge: edge.family },
    paperPreset("A5"),
  ).layout;
  const rates = new Map<string, number>();
  for (const [sample, font, pad] of [
    [node, opts.node, opts.paddingX],
    [group, opts.heading, opts.paddingX],
    [edge, opts.edge, opts.edgePadding ?? 2],
  ] as const) {
    assert.equal(sample.fontSizePx, font.size);
    const advance =
      (sample.boxWidthPx - 2 * pad) / fullwidthCount(sample.sampleText);
    assert.ok(advance > 0);
    rates.set(key(font), advance);
  }
  return { opts, rates };
}
const authorNodes = new Map(source.nodes.map((n) => [n.id, n]));
const authorEdges = new Map(source.edges.map((e) => [e.id, e]));
const plain = (s: string) => s.replaceAll("<br/>", "");
function checkSemantics(chart: PrintLayout) {
  assert.equal(chart.nodes.length, 14);
  assert.equal(chart.edges.length, 14);
  assert.equal(chart.groups.length, 2);
  assert.equal(new Set(chart.nodes.map((n) => n.id)).size, 14);
  assert.equal(new Set(chart.edges.map((e) => e.id)).size, 14);
  for (const node of [...chart.nodes, ...chart.groups]) {
    const origin = authorNodes.get(node.id);
    assert.ok(origin?.label);
    assert.equal(node.parent, origin.parentId);
    assert.equal(node.label.lines.join(""), plain(origin.label));
    if ("shape" in node) assert.equal(node.shape, origin.shape);
  }
  for (const e of chart.edges) {
    const orig = authorEdges.get(e.id);
    assert.ok(orig);
    assert.deepEqual(
      [
        e.start,
        e.end,
        e.stroke,
        e.arrowStart,
        e.arrowEnd,
        e.label?.lines.join("") ?? "",
      ],
      [
        orig.start,
        orig.end,
        orig.stroke,
        orig.arrowTypeStart,
        orig.arrowTypeEnd,
        plain(orig.label ?? ""),
      ],
    );
    assert.ok(!selfIntersects(e.points), e.id);
  }
  assert.deepEqual(geometryIssues(chart), []);
}
function frameClearance(
  chart: PrintLayout,
  available: { width: number; height: number },
) {
  let closest = Infinity;
  for (const g of chart.groups) {
    const half = g.paint.strokeWidth / 2;
    closest = Math.min(
      closest,
      g.x - half,
      g.y - half,
      available.width - (g.x + g.width + half),
      available.height - (g.y + g.height + half),
    );
  }
  return closest;
}
function compareSvg(layout: PrintLayout, paths: Record<string, string>) {
  for (const e of layout.edges) {
    const points = Array.from(
      paths[e.id].matchAll(/[ML]([-+\d.]+) ([-+\d.]+)/g),
      (m) => [Number(m[1]), Number(m[2])],
    );
    assert.equal(points.length, e.points.length, e.id);
    for (const [i, p] of e.points.entries())
      assert.ok(
        Math.abs(p.x - points[i][0]) < 0.00051 &&
          Math.abs(p.y - points[i][1]) < 0.00051,
        e.id,
      );
  }
}

function sweep(
  name: string,
  opts: PaperLayoutOptions,
  rates: Map<string, number>,
) {
  const measure = (s: string, f: PrintFont) => {
    const advance = rates.get(key(f));
    assert.notEqual(advance, undefined);
    return fullwidthCount(s) * Number(advance);
  };
  const base = makeMeasuredGraph(source, opts, measure);
  const nominal = placeGraph(base, opts);
  if (name === "sumikei")
    assert.deepEqual(positions(nominal), fixture.positions);
  if (name === "shiokaze") {
    const paths = captures.shiokaze.paths;
    assert.ok(paths);
    compareSvg(nominal, paths);
  }
  const baseLabels = new Map(
    base.nodes.map((n) => [n.id, JSON.stringify(n.label.lines)]),
  );
  const matrix: boolean[][] = [];
  const envelope: {
    widthDeltaPct: number;
    minimumFitHeightDeltaPct: number | null;
    changedWraps: string[];
  }[] = [];
  let count = 0,
    minCanvasMargin = Infinity,
    minPaperMargin = Infinity;
  for (const w of percentages) {
    const optionsAtWidth = { ...opts, paperWidth: opts.paperWidth * factor(w) };
    const measured = makeMeasuredGraph(source, optionsAtWidth, measure);
    const row: boolean[] = [];
    for (const h of percentages) {
      const paper = {
        ...optionsAtWidth,
        paperHeight: opts.paperHeight * factor(h),
      };
      const chart = placeGraph(measured, paper);
      checkSemantics(chart);
      const gap = frameClearance(chart, chart);
      assert.ok(gap >= -0.001, `${name} (${w},${h}): outer frame clipped`);
      minCanvasMargin = Math.min(minCanvasMargin, gap);
      const fits =
        Math.fround(chart.width) <= paper.paperWidth &&
        Math.fround(chart.height) <= paper.paperHeight;
      if (fits) {
        count++;
        const paperGap = frameClearance(chart, {
          width: paper.paperWidth,
          height: paper.paperHeight,
        });
        assert.ok(paperGap >= -0.001);
        minPaperMargin = Math.min(minPaperMargin, paperGap);
      }
      // Previously observed fit envelopes may expand on a newer implementation.
      const accepted =
        name !== "senmei" || h >= 1.75 || (w >= -1.5 && h >= -0.75);
      if (accepted)
        assert.ok(fits, `${name} (${w},${h}) unexpectedly overflowed`);
      row.push(fits);
    }
    matrix.push(row);
    envelope.push({
      widthDeltaPct: w,
      minimumFitHeightDeltaPct: percentages[row.indexOf(true)] ?? null,
      changedWraps: measured.nodes
        .filter((n) => baseLabels.get(n.id) !== JSON.stringify(n.label.lines))
        .map((n) => n.id),
    });
  }
  let heightReversals = 0,
    widthReversals = 0;
  for (let i = 0; i < matrix.length; i++)
    for (let j = 0; j < matrix[i].length; j++) {
      if (!matrix[i][j]) continue;
      if (j + 1 < matrix[i].length && !matrix[i][j + 1]) heightReversals++;
      if (i + 1 < matrix.length && !matrix[i + 1][j]) widthReversals++;
    }
  assert.equal(heightReversals, 0, name);
  assert.equal(widthReversals, 0, name);
  return {
    advancesPxPerFullwidthCharacter: Object.fromEntries(rates),
    nominalBodyMm: [118, 180],
    nominalLayoutMm: [nominal.width * mmPerPx, nominal.height * mmPerPx],
    tested: percentages.length ** 2,
    fit: count,
    overflow: percentages.length ** 2 - count,
    heightReversals,
    widthReversals,
    minimumCanvasToFrameInkMm: minCanvasMargin * mmPerPx,
    minimumPaperToFrameInkMmAmongFits: minPaperMargin * mmPerPx,
    envelope,
  };
}

const themes: Record<string, ReturnType<typeof sweep>> = {
  sumikei: sweep("sumikei", fixture.options, storedAdvances()),
};
for (const name of ["shiokaze", "senmei"] as const) {
  const p = profile(name);
  themes[name] = sweep(name, p.opts, p.rates);
}
process.stdout.write(
  JSON.stringify({
    sourceSHA256: fixture.sourceSha256,
    fixtureEnvironment: fixture.environment,
    method:
      "A5の本文118×180mmの幅と高さを独立に変え、各幅で原稿の強制改行を復元して再計測し、各高さで再配置する。文字、罫、余白のテーマ指定は固定。日本語の全角字送りを保存済みの実測から復元し、ブラウザーを起動しない。ラテン字・混植・別のフォントへこの送り幅を転用しない。",
    acceptance:
      "各条件で14ノード・14辺・2グループの文言・所属・形状・接続・線種と矢頭を保持し、実インクの外枠と図全体が収まったときに適合。SVG単精度の幅・高さが用紙寸法を超えた場合は不適合。描けない条件、枠のクリッピング、幾何干渉、自己交差、隣接する広い条件での適合逆転は失敗とする。墨罫・潮風は全格子、鮮明は記録済みの最小寸法を満たす格子を適合条件とする。",
    widthHeightDeltaPercent: percentages,
    themes,
  }),
);
