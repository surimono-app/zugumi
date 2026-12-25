import { expect, test } from "bun:test";
import { crossesMarker } from "../../src/layout/connected-frames";
import { geometryIssues } from "../../src/layout/geometry";
import { evenParts } from "../../src/layout/peer-rows";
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
  es: "Borrador Rectificación Maquetación Preimpresión Autorización Encuadernación Distribución Almacenamiento",
  fr: "Brouillon Vérification Imposition Préimpression Autorisation Assemblage Approvisionnement Commercialisation",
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
const fan = ["01", "02", "03", "04", "05", "06", "07"];

for (const [language, words] of Object.entries(steps))
  for (const direction of ["TB", "BT"])
    test(`${language} ${direction} の一段に入らない横並びは、語を切らずに複数の段へ分ける`, () => {
      const source = graph(words.split(" "), fan, direction);
      const result = arrangeForPaper(source, paper(460), width);
      expect(result.nodes.map((n) => n.label.lines)).toEqual(
        words.split(" ").map((word) => [word]),
      );
      expect(result.printFit?.strategy).toBe("peer-rows");
      expect(result.printFit?.fits).toBe(true);
      expect(result.printFit?.bodyPt).toBeGreaterThanOrEqual(8);
      expect(result.printFit?.crossings).toBe(0);
      expect(result.printFit?.contacts).toBe(0);
      expect(geometryIssues(result)).toEqual([]);
      const rows = new Set(
        result.nodes.slice(1).map((n) => Math.round(n.y + n.height / 2)),
      );
      expect(rows.size).toBeGreaterThan(1);
      // The room kept for the passing edges is not part of the drawing.
      expect(
        result.edges.map(({ id, start, end }) => [id, start, end]),
      ).toEqual(
        source.edges.map(({ id, start, end }) => [id, start, end] as never),
      );
      const root = result.nodes[0];
      for (const node of result.nodes.slice(1))
        if (direction === "TB")
          expect(node.y).toBeGreaterThanOrEqual(root.y + root.height);
        else expect(node.y + node.height).toBeLessThanOrEqual(root.y);
    });

test("一段に入る横並びと、折り返しを断った図は分けない", () => {
  const short = graph("A B C D".split(" "), ["01", "02", "03"], "TB");
  expect(arrangeForPaper(short, paper(460), width).printFit?.strategy).not.toBe(
    "peer-rows",
  );
  const refused = arrangeForPaper(
    graph(steps.de.split(" "), fan, "TB"),
    paper(460, { paperFold: "off" }),
    width,
  );
  expect(refused.printFit?.trials.map((t) => t.strategy)).not.toContain(
    "peer-rows",
  );
});

const long = "Internationalization";
for (const mode of ["auto", "fixed"] as const)
  test(`あふれた図だけを折り返す指定では、収まっている段を分けない（${mode}）`, () => {
    const source = graph(["A", long, long, long, long], fan.slice(0, 4), "TB");
    const arrange = (paperWidth: number, paperFoldWhen?: "overflow") => {
      const { fitPolicy } = paper(paperWidth);
      if (!fitPolicy) throw new Error("expected a policy");
      return arrangeForPaper(
        source,
        paper(paperWidth, { paperFoldWhen, fitPolicy: { ...fitPolicy, mode } }),
        width,
      );
    };
    const kept = arrange(460, "overflow");
    expect(kept.printFit?.fits).toBe(true);
    expect(kept.printFit?.trials.map((t) => t.strategy)).not.toContain(
      "peer-rows",
    );
    expect(new Set(kept.nodes.slice(1).map((n) => n.y)).size).toBe(1);
    if (mode === "auto")
      expect(arrange(460).printFit?.strategy).toBe("peer-rows");
  });

test("あふれた図だけを折り返す指定でも、あふれた段は分ける", () => {
  const source = graph(["A", ...fan.map(() => long)], fan, "TB");
  const result = arrangeForPaper(
    source,
    paper(280, { paperFoldWhen: "overflow" }),
    width,
  );
  expect(result.printFit?.trials[0].fits).toBe(false);
  expect(result.printFit?.strategy).toBe("peer-rows");
  expect(result.printFit?.fits).toBe(true);
});

test("分けた段を通る太い線が、ほかの辺の矢印に触れる配置は選ばない", () => {
  const peers = Array.from({ length: 8 }, (_, i) => i + 1);
  const source = graph(
    ["Entwurf", ...peers.map(() => long), "Z"],
    [...peers.map((i) => `0${i}`), ...peers.map((i) => `${i}9`)],
    "TB",
  );
  for (const edge of source.edges.slice(8)) edge.stroke = "thick";
  for (const strokeWidth of [0.5, 2 / 3, 1]) {
    const result = arrangeForPaper(source, paper(360, { strokeWidth }), width);
    expect(result.printFit?.trials.map((t) => t.strategy)).toContain(
      "peer-rows",
    );
    expect(crossesMarker(result, strokeWidth)).toBe(false);
  }
});

test("段を通す余白の名前は、原稿のIDと重ならない", () => {
  const source = graph(steps.de.split(" "), fan, "TB");
  for (const id of ["zugumi-passage", "zugumi-passage2-0"]) {
    const renamed = structuredClone(source);
    renamed.nodes[0].id = id;
    renamed.nodes[1].id = "zugumi-passage-0";
    for (const edge of renamed.edges) {
      edge.start = id;
      if (edge.end === "n1") edge.end = "zugumi-passage-0";
    }
    const result = arrangeForPaper(renamed, paper(460), width);
    expect(result.printFit?.strategy).toBe("peer-rows");
    expect(result.printFit?.latinSplits).toBe(0);
    expect(result.nodes.map((n) => n.id)).toEqual(
      renamed.nodes.map((n) => n.id),
    );
    expect(result.edges).toHaveLength(fan.length);
  }
});

test("横並びは、入る中で最も少なく、幅のそろった段に分ける", () => {
  const boxes = [5, 3, 8, 2, 7, 4, 6, 1];
  const widthOf = (from: number, to: number) =>
    boxes.slice(from, to).reduce((sum, box) => sum + box, 0) + from;
  const divisions = (from: number): number[][] =>
    from === boxes.length
      ? [[]]
      : boxes.flatMap((_, to) =>
          to < from ? [] : divisions(to + 1).map((rest) => [from, ...rest]),
        );
  const widest = (starts: number[]) =>
    Math.max(
      ...starts.map((from, i) => widthOf(from, starts[i + 1] ?? boxes.length)),
    );
  const all = divisions(0);
  for (const available of [13, 15, 20, 24]) {
    const fitting = all.filter((starts) => widest(starts) <= available);
    const count = Math.min(...fitting.map((starts) => starts.length));
    const result = evenParts(boxes.length, available, widthOf);
    if (!result) throw new Error("expected a division");
    expect(result).toHaveLength(count);
    expect(widest(result)).toBe(
      Math.min(...fitting.filter((s) => s.length === count).map(widest)),
    );
  }
  expect(evenParts(boxes.length, 7, widthOf)).toBeUndefined();
});

test("上限に近い数の横並びでも、幅を調べる回数は限られる", () => {
  const size = 299;
  let calls = 0;
  const search = (available: number, passing: number) => {
    calls = 0;
    return evenParts(size, available, (from, to) => {
      calls++;
      return to - from + passing * (size - to);
    });
  };
  // One look at every part shows that no division fits.
  expect(search(100, 1)).toBeUndefined();
  expect(calls).toBeLessThanOrEqual((size * (size + 1)) / 2);
  expect(search(100, 0)).toHaveLength(3);
  expect(calls).toBeLessThanOrEqual((3 * size * (size + 1)) / 2);
});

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
