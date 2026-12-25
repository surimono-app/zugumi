import { expect, test } from "bun:test";
import { geometryIssues } from "../../src/layout/geometry";
import { arrangeForPaper } from "../../src/layout/plugin";
import type { OfficialGraph, PaperLayoutOptions } from "../../src/layout/types";
import { options } from "./settings";

const width = (text: string, font: { size: number }) =>
  [...text].reduce(
    (sum, c) => sum + (/[\p{Script=Latin}\p{N} ?]/u.test(c) ? 0.55 : 1),
    0,
  ) * font.size;
const paper = (paperWidth: number, more = {}): PaperLayoutOptions => ({
  ...options,
  paperWidth,
  paperHeight: 900,
  paperFold: "auto",
  fitPolicy: {
    mode: "auto",
    ptPerPx: 0.75,
    minBodyPt: 8,
    minEdgePt: 7.5,
    lockPadding: false,
    paginateHeight: false,
  },
  ...more,
});
const steps = {
  de: "Entwurf Rechtschreibprüfung Seitenumbruch Druckvorstufe Qualitätskontrolle Weiterverarbeitung Auslieferung Rechnungsstellung",
};
function graph(
  labels: string[],
  links: string[],
  direction: string,
): OfficialGraph {
  return {
    direction,
    nodes: labels.map((label, i) => ({ id: `n${i}`, label })),
    edges: links.map((link, i) => ({
      id: `e${i}`,
      start: `n${link[0]}`,
      end: `n${link[1]}`,
      arrowTypeEnd: "arrow_point",
    })),
  };
}

function frames(direction: string) {
  const words = steps.de.split(" ").slice(0, 6);
  const source = graph(words, ["01", "12", "23", "34", "45"], direction);
  for (const [i, node] of source.nodes.entries())
    node.parentId = i < 3 ? "first" : "second";
  source.nodes.unshift(
    { id: "first", label: "Redaktion", isGroup: true },
    { id: "second", label: "Druckerei", isGroup: true },
  );
  return { words, source };
}
for (const [direction, paperFold] of [
  ["LR", "auto"],
  ["RL", "auto"],
  ["LR", undefined],
  ["RL", undefined],
] as const)
  test(`${direction} の枠どうしの並びも、語が切れるなら枠を縦に積む（折り返しは${paperFold ?? "未指定"}）`, () => {
    const { words, source } = frames(direction);
    const result = arrangeForPaper(source, paper(490, { paperFold }), width);
    for (const [i, word] of words.entries())
      expect(result.nodes.find((n) => n.id === `n${i}`)?.label.lines).toEqual([
        word,
      ]);
    expect(result.printFit?.fits).toBe(true);
    const [first, second] = ["first", "second"].map((id) => {
      const frame = result.groups.find((g) => g.id === id);
      if (!frame) throw new Error(`missing ${id}`);
      return frame;
    });
    expect(second.y).toBeGreaterThanOrEqual(first.y + first.height);
    expect(geometryIssues(result)).toEqual([]);
  });

test("折り返しを断った図の枠は、語が切れても積まない", () => {
  const { source } = frames("LR");
  const result = arrangeForPaper(
    source,
    paper(490, { paperFold: "off" }),
    width,
  );
  expect(result.printFit?.trials.map((t) => t.strategy)).not.toContain(
    "whole-word-frames",
  );
  const [first, second] = ["first", "second"].map((id) => {
    const frame = result.groups.find((g) => g.id === id);
    if (!frame) throw new Error(`missing ${id}`);
    return frame;
  });
  expect(second.x).toBeGreaterThanOrEqual(first.x + first.width);
});

for (const mode of ["auto", "fixed"] as const)
  test(`あふれた図だけを折り返す指定では、収まっている枠を積まない（${mode}）`, () => {
    const source = graph(
      Array.from({ length: 4 }, () => "Internationalization"),
      ["01", "23", "12"],
      "LR",
    );
    for (const [i, node] of source.nodes.entries())
      node.parentId = i < 2 ? "first" : "second";
    source.nodes.unshift(
      { id: "first", label: "S", isGroup: true },
      { id: "second", label: "T", isGroup: true },
    );
    const { fitPolicy } = paper(460);
    if (!fitPolicy) throw new Error("expected a policy");
    const arrange = (paperFoldWhen?: "overflow") =>
      arrangeForPaper(
        source,
        paper(460, { paperFoldWhen, fitPolicy: { ...fitPolicy, mode } }),
        width,
      );
    const kept = arrange("overflow");
    expect(kept.printFit?.fits).toBe(true);
    expect(kept.printFit?.trials.map((t) => t.strategy)).not.toContain(
      "whole-word-frames",
    );
    expect(kept.groups[1].x).toBeGreaterThan(kept.groups[0].x);
    expect(kept.groups[1].y).toBe(kept.groups[0].y);
    if (mode === "auto")
      expect(arrange().printFit?.strategy).toBe("whole-word-frames");
  });
