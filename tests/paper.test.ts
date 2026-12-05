import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  inspectPlacement,
  mmToPt,
  paperPreset,
  resolvePaper,
} from "../src/paper/index.ts";

const minimums = { edgePt: 7.5, rulePt: 0.5 };
const intrinsic = { widthPt: 200, heightPt: 250 };
const samples = [
  { path: "edges.比較", kind: "edge" as const, pt: 9.375 },
  { path: "edges.罫", kind: "rule" as const, pt: 0.625 },
];

describe("紙面と配置後の実寸（ZG-02）", () => {
  it("15mm余白のA4・A5の本文領域と任意の本文寸法を受ける", () => {
    for (const [size, width, height] of [
      ["A4", 180, 267],
      ["A5", 118, 180],
    ] as const) {
      assert.deepEqual(paperPreset(size), {
        widthPt: mmToPt(width),
        heightPt: mmToPt(height),
        plannedScale: 1,
      });
    }
    assert.deepEqual(
      resolvePaper({ widthPt: 320.25, heightPt: 494, plannedScale: 0.8 }),
      {
        ok: true,
        value: { widthPt: 320.25, heightPt: 494, plannedScale: 0.8 },
      },
    );
    assert.throws(() => paperPreset("A5", 74), RangeError);
    assert.throws(() => paperPreset("A4", -1), RangeError);
  });
  it("0.8の予定倍率で、9.375ptと0.625ptを原寸7.5pt、0.5ptにする", () => {
    const result = inspectPlacement(
      paperPreset("A5", 15, 0.8),
      intrinsic,
      samples,
      minimums,
    );
    assert.ok(result.ok);
    assert.deepEqual(result.value.before, intrinsic);
    assert.deepEqual(result.value.after, { widthPt: 160, heightPt: 200 });
    assert.equal(result.value.plannedScale, 0.8);
    assert.equal(result.value.totalScale, 0.8);
    assert.deepEqual(
      result.value.samples.map((s) => s.effectivePt),
      [7.5, 0.5],
    );
  });
  it("追加で90%に縮小したとき下限未達の全箇所を診断する", () => {
    const result = inspectPlacement(
      paperPreset("A5", 15, 0.8),
      intrinsic,
      samples,
      minimums,
      0.9,
    );
    assert.ok(!result.ok);
    assert.deepEqual(
      result.diagnostics.map((d) => d.path),
      samples.map((s) => s.path),
    );
    assert.equal(result.diagnostics[0].expected, 7.5);
    assert.ok(Math.abs(Number(result.diagnostics[0].actual) - 6.75) < 1e-10);
  });
  it("幅・高さのはみ出しを個別に診断し、必要な最終寸法を返す", () => {
    const result = inspectPlacement(
      { widthPt: 150, heightPt: 190, plannedScale: 0.8 },
      intrinsic,
      samples,
      minimums,
    );
    assert.ok(!result.ok);
    assert.deepEqual(
      result.diagnostics.map((d) => [d.path, d.expected, d.actual]),
      [
        ["paper.widthPt", 150, 160],
        ["paper.heightPt", 190, 200],
      ],
    );
  });
  it("ゼロ、負数、非有限値、桁あふれを合格にしない", () => {
    for (const n of [0, -1, Number.NaN, Number.POSITIVE_INFINITY]) {
      assert.ok(
        !resolvePaper({ widthPt: n, heightPt: 10, plannedScale: 1 }).ok,
      );
      assert.ok(
        !inspectPlacement(paperPreset("A4"), intrinsic, samples, minimums, n)
          .ok,
      );
      assert.ok(
        !inspectPlacement(
          paperPreset("A4"),
          intrinsic,
          [{ ...samples[0], pt: n }],
          minimums,
        ).ok,
      );
    }
    assert.ok(
      !inspectPlacement(
        paperPreset("A4", 15, 1e300),
        intrinsic,
        samples,
        minimums,
        1e300,
      ).ok,
    );
    assert.ok(
      !inspectPlacement(
        paperPreset("A4"),
        { widthPt: Number.NaN, heightPt: 2 },
        [],
        minimums,
      ).ok,
    );
  });
});
