import { describe, expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { pack } from "../../src/layout/packing";
import type { Direction, OfficialGraph } from "../../src/layout/types";
import { paperPreset } from "../../src/paper";
import { settings } from "../../src/request";
import { builtinThemes, resolveTheme } from "../../src/theme";
import { options } from "./settings";

const measure = (text: string, font: { size: number }) =>
  text.length * font.size;
function consecutiveGroups(
  direction: Direction,
  strokeWidth = 0.7,
): OfficialGraph {
  return {
    direction,
    nodes: [
      {
        id: "one",
        label: "入稿",
        isGroup: true,
        cssStyles: [`stroke-width:${strokeWidth}px`],
      },
      {
        id: "two",
        label: "照合",
        isGroup: true,
        cssStyles: [`stroke-width:${strokeWidth}px`],
      },
      { id: "a", label: "出発", parentId: "one" },
      { id: "b", label: "確認", parentId: "two" },
    ],
    edges: [{ id: "step", start: "a", end: "b", arrowTypeEnd: "arrow_point" }],
  };
}
describe("見出しと枠の仕上がり余白", () => {
  test.each(["band", "tab", "outline"] as const)(
    "%s は原稿指定の太い外枠を避ける",
    (headerStyle) => {
      const opts = { ...options, headerStyle, strokeWidth: 3 };
      const graph = consecutiveGroups("TB", 8);
      const layout = placeGraph(makeMeasuredGraph(graph, opts, measure), opts);
      for (const g of layout.groups) {
        const h = g.headingBox;
        const borderAndHeading =
          (g.paint.strokeWidth +
            (headerStyle === "band" ? 0 : opts.strokeWidth)) /
          2;
        const leftInkGap = h.x - g.x - borderAndHeading;
        const topInkGap = h.y - g.y - borderAndHeading;
        expect(Math.min(leftInkGap, topInkGap)).toBeGreaterThanOrEqual(
          g.label.font.size * 0.35,
        );
        expect(
          g.x + g.width - (h.x + h.width) - borderAndHeading,
        ).toBeGreaterThanOrEqual(g.label.font.size * 0.35);
        const child = layout.nodes.find((n) => n.parent === g.id);
        expect(child).toBeDefined();
        if (child)
          expect(
            child.y -
              (h.y + h.height) -
              (headerStyle === "band" ? 0 : opts.strokeWidth / 2),
          ).toBeGreaterThanOrEqual(4);
      }
      expect(geometryIssues(layout)).toEqual([]);
    },
  );
});
test.each(["TB", "BT", "LR", "RL"] as const)(
  "%s で連続するグループの外罫には通常の段間より広い空きを取る",
  (dir) => {
    const graph = consecutiveGroups(dir, 4);
    const layout = placeGraph(
      makeMeasuredGraph(graph, options, measure),
      options,
    );
    const horizontal = dir === "LR" || dir === "RL";
    const [first, last] = [...layout.groups].sort((a, b) =>
      horizontal ? a.x - b.x : a.y - b.y,
    );
    const gap = horizontal
      ? last.x - (first.x + first.width)
      : last.y - (first.y + first.height);
    expect(
      gap - (first.paint.strokeWidth + last.paint.strokeWidth) / 2,
    ).toBeGreaterThanOrEqual(2.3 * options.node.size);
    expect(geometryIssues(layout)).toEqual([]);
  },
);
test("用紙の高さに応じて圧縮できる段間と、縮小しない見出しの余白を区別する", () => {
  const input = makeMeasuredGraph(consecutiveGroups("TB"), options, measure);
  const compact = pack(input, options, 0),
    comfortable = pack(input, options, 1);
  expect(comfortable.height - compact.height).toBeGreaterThan(
    options.node.size,
  );
  expect(comfortable.groups[0].headingBox).toEqual(
    compact.groups[0].headingBox,
  );
});

test("原稿の外枠が用紙の余白より太くても、外側半分を欠かずに書き出す", () => {
  const graph = makeMeasuredGraph(
    consecutiveGroups("TB", 24),
    options,
    measure,
  );
  const layout = placeGraph(graph, options);
  for (const g of layout.groups) {
    const outer = g.paint.strokeWidth / 2;
    expect(Math.min(g.x, g.y)).toBeGreaterThanOrEqual(outer);
    expect(layout.width - g.x - g.width).toBeGreaterThanOrEqual(outer - 0.001);
    expect(layout.height - g.y - g.height).toBeGreaterThanOrEqual(
      outer - 0.001,
    );
  }
});

test("太いひし形の鋭角をSVGのマイター結合の先端まで収める", () => {
  const graph = makeMeasuredGraph(
    {
      nodes: [
        {
          id: "q",
          label: "確認",
          shape: "diam",
          cssStyles: ["stroke-width:24px"],
        },
      ],
      edges: [],
    },
    options,
    measure,
  );
  Object.assign(graph.nodes[0], { width: 80, height: 60 });
  const layout = placeGraph(graph, options);
  const [diamond] = layout.nodes;
  expect(diamond.x).toBeGreaterThanOrEqual(20);
  expect(diamond.y).toBeGreaterThanOrEqual(15);
  expect(layout.width - diamond.x - diamond.width).toBeGreaterThanOrEqual(20);
  expect(layout.height - diamond.y - diamond.height).toBeGreaterThanOrEqual(15);
});

test("最小段間でも不足する用紙では、全ての罫の空きを保って枠の内余白を詰める", () => {
  const measured = makeMeasuredGraph(consecutiveGroups("TB"), options, measure);
  const original = pack(measured, options, 0);
  const tight = { ...options, paperHeight: original.height - 14 };
  const chart = placeGraph(measured, tight);
  expect(chart.height).toBeLessThanOrEqual(tight.paperHeight);
  for (const n of chart.nodes) {
    const g = chart.groups.find((group) => group.id === n.parent);
    if (!g) throw Error("所属枠がありません。");
    const min =
      (n.paint.strokeWidth + g.paint.strokeWidth) / 2 +
      options.node.size * 0.25;
    expect(g.y + g.height - n.y - n.height).toBeGreaterThanOrEqual(min - 0.001);
  }
  expect(chart.nodes.map((n) => n.label)).toEqual(
    original.nodes.map((n) => n.label),
  );
  expect(geometryIssues(chart)).toEqual([]);
});

test.each(["TB", "BT", "LR", "RL"] as const)(
  "%s の最終工程は、進行方向の罫から1.25文字分の白地を取る",
  (direction) => {
    const opts = { ...options, headerStyle: "tab" as const };
    const graph = makeMeasuredGraph(
      consecutiveGroups(direction, 4),
      opts,
      measure,
    );
    const chart = placeGraph(graph, opts);
    const frame = chart.groups.find((g) => g.id === "two");
    const leaf = chart.nodes.find((n) => n.id === "b");
    if (!frame || !leaf) throw Error("最終工程またはその枠がありません。");
    const heading = frame.headingBox;
    const inset =
      direction === "TB"
        ? frame.y + frame.height - (leaf.y + leaf.height)
        : direction === "BT"
          ? leaf.y - (heading.y + heading.height)
          : direction === "LR"
            ? frame.x + frame.width - (leaf.x + leaf.width)
            : leaf.x - frame.x;
    const rule =
      direction === "BT" ? opts.strokeWidth : frame.paint.strokeWidth;
    expect(inset - (rule + leaf.paint.strokeWidth) / 2).toBeGreaterThanOrEqual(
      1.25 * opts.node.size - 0.001,
    );
    expect(geometryIssues(chart)).toEqual([]);
  },
);

test.each(["TB", "BT", "LR", "RL"] as const)(
  "%s は次のグループへ出る工程にも同じ罫間の白地を確保する",
  (direction) => {
    const opts = { ...options, headerStyle: "tab" as const };
    const chart = placeGraph(
      makeMeasuredGraph(consecutiveGroups(direction, 4), opts, measure),
      opts,
    );
    for (const node of chart.nodes) {
      const frame = chart.groups.find((g) => g.id === node.parent);
      if (!frame) throw Error("工程の枠がありません。");
      const lastInk = node.paint.strokeWidth / 2;
      const frameInk = frame.paint.strokeWidth / 2;
      const clear =
        direction === "TB"
          ? frame.y + frame.height - frameInk - node.y - node.height - lastInk
          : direction === "LR"
            ? frame.x + frame.width - frameInk - node.x - node.width - lastInk
            : direction === "BT"
              ? node.y -
                lastInk -
                frame.headingBox.y -
                frame.headingBox.height -
                opts.strokeWidth / 2
              : node.x - lastInk - frame.x - frameInk;
      expect(clear, node.id).toBeGreaterThanOrEqual(
        1.25 * opts.node.size - 0.001,
      );
    }
    expect(geometryIssues(chart)).toEqual([]);
  },
);

test("手前の枠内で最後に並ぶ分岐出口と戻り辺の始点にも白地を配る", () => {
  const graph: OfficialGraph = {
    direction: "TB",
    nodes: [
      { id: "intake", label: "受入", isGroup: true },
      { id: "review", label: "照合", isGroup: true, parentId: "intake" },
      { id: "p", label: "検査", parentId: "review" },
      { id: "q", label: "確認", parentId: "review" },
      { id: "r", label: "差戻", parentId: "review" },
      { id: "next", label: "配布" },
    ],
    edges: [
      { id: "pq", start: "p", end: "q" },
      { id: "pr", start: "p", end: "r" },
      { id: "rp", start: "r", end: "p" },
      { id: "qn", start: "q", end: "next" },
    ],
  };
  const chart = placeGraph(makeMeasuredGraph(graph, options, measure), options);
  const inner = chart.groups.find((f) => f.id === "review");
  const outer = chart.groups.find((f) => f.id === "intake");
  if (!inner || !outer) throw Error("枠がありません。");
  for (const node of chart.nodes.filter((n) => n.id === "q" || n.id === "r")) {
    expect(
      inner.y +
        inner.height -
        node.y -
        node.height -
        (inner.paint.strokeWidth + node.paint.strokeWidth) / 2,
    ).toBeGreaterThanOrEqual(options.node.size * 1.25 - 0.001);
  }
  expect(outer.y + outer.height - inner.y - inner.height).toBeLessThan(
    options.node.size,
  );
  expect(chart.edges.map((e) => e.id)).toEqual(["pq", "pr", "rp", "qn"]);
  expect(geometryIssues(chart)).toEqual([]);
});

test("最終の箱を囲む入れ子では、外側の枠まで同じ白地を重ねない", () => {
  const graph: OfficialGraph = {
    nodes: [
      { id: "outer", isGroup: true, label: "冊子" },
      { id: "inner", isGroup: true, parentId: "outer", label: "編集" },
      { id: "leaf", parentId: "inner", label: "配る" },
    ],
    edges: [],
  };
  const chart = placeGraph(makeMeasuredGraph(graph, options, measure), options);
  const [outer, inner] = chart.groups;
  const [leaf] = chart.nodes;
  const blankAfterLeaf = inner.y + inner.height - (leaf.y + leaf.height);
  const blankBetweenFrames = outer.y + outer.height - (inner.y + inner.height);
  expect(blankAfterLeaf - blankBetweenFrames).toBeGreaterThan(
    options.node.size / 2,
  );
  expect(geometryIssues(chart)).toEqual([]);
});

test("最小段間に達しても、わずかな高さ不足で終端の白地をまとめて失わない", () => {
  const measured = makeMeasuredGraph(consecutiveGroups("TB"), options, measure);
  const natural = pack(measured, options, 0);
  // The diagram's ordinary outer margins absorb the first 11 pixels; the
  // next pixels must come from its frames. There are no rank gaps left to use.
  const budgets = [12, 15, 18, 23].map((used) => natural.height - used);
  const insets = budgets.map((paperHeight) => {
    const layout = placeGraph(measured, { ...options, paperHeight });
    expect(layout.height).toBeLessThanOrEqual(paperHeight);
    expect(geometryIssues(layout)).toEqual([]);
    const frame = layout.groups.find((g) => g.id === "two");
    const leaf = layout.nodes.find((n) => n.id === "b");
    if (!frame || !leaf) throw Error("最終工程またはその枠がありません。");
    return frame.y + frame.height - (leaf.y + leaf.height);
  });
  expect(insets[0]).toBeGreaterThan(options.node.size);
  expect(insets[0]).toBeGreaterThan(insets[1]);
  expect(insets[1]).toBeGreaterThan(insets[2]);
  expect(insets[2]).toBeGreaterThan(insets[3]);
});

test("高さの厳しい異方向の枠では、条件文の曲がりに必要な段間を枠余白から確保する", () => {
  const paper = { ...options, paperHeight: 446, strokeWidth: 0.4 };
  const graph: OfficialGraph = {
    direction: "TB",
    nodes: [
      { id: "a", label: "取材", isGroup: true },
      { id: "b", label: "配布", isGroup: true, dir: "RL" },
      { id: "n0", label: "精算", parentId: "a" },
      { id: "n1", label: "最終的に決定する", parentId: "a" },
      { id: "n2", label: "判定", parentId: "a" },
      { id: "n3", label: "記録を読む", parentId: "a" },
      { id: "n4", label: "調整して引き渡す", parentId: "b", shape: "diamond" },
      { id: "n5", label: "精算", parentId: "b" },
      { id: "n6", label: "署名", parentId: "b" },
      { id: "n7", label: "発注を受ける", parentId: "b" },
    ],
    edges: [
      { id: "a0", start: "n0", end: "n1", arrowTypeEnd: "arrow_point" },
      {
        id: "a1",
        start: "n1",
        end: "n2",
        label: "確認",
        arrowTypeEnd: "arrow_point",
      },
      {
        id: "a2",
        start: "n0",
        end: "n2",
        label: "確認",
        arrowTypeEnd: "arrow_point",
      },
      { id: "a3", start: "n2", end: "n3", arrowTypeEnd: "arrow_point" },
      {
        id: "out",
        start: "n3",
        end: "n6",
        label: "確認",
        arrowTypeEnd: "arrow_point",
      },
    ],
  };
  const chart = placeGraph(makeMeasuredGraph(graph, paper, measure), paper);
  expect(chart.height).toBeLessThanOrEqual(paper.paperHeight);
  expect(chart.width).toBeLessThanOrEqual(paper.paperWidth);
  expect(chart.edges).toHaveLength(5);
  expect(geometryIssues(chart)).toEqual([]);
});

test("同じ段に背の高い子枠があれば、短い工程のために親枠を二重に広げない", () => {
  const graph: OfficialGraph = {
    direction: "TB",
    nodes: [
      { id: "outer", isGroup: true, label: "工程" },
      { id: "inner", isGroup: true, parentId: "outer", label: "詳細" },
      { id: "a", label: "記録", parentId: "inner" },
      { id: "b", label: "照合", parentId: "inner" },
      { id: "stub", label: "待機", parentId: "outer" },
    ],
    edges: [{ id: "ab", start: "a", end: "b", arrowTypeEnd: "arrow_point" }],
  };
  const chart = placeGraph(makeMeasuredGraph(graph, options, measure), options);
  const [outer, inner] = chart.groups;
  const stub = chart.nodes.find((n) => n.id === "stub");
  if (!stub) throw Error("並列の待機工程がありません。");
  const outerInk = outer.y + outer.height - outer.paint.strokeWidth / 2;
  expect(
    outerInk - stub.y - stub.height - stub.paint.strokeWidth / 2,
  ).toBeGreaterThan(options.node.size * 1.25);
  expect(
    outerInk - inner.y - inner.height - inner.paint.strokeWidth / 2,
  ).toBeLessThan(options.node.size);
  expect(geometryIssues(chart)).toEqual([]);
});

test.each(["TB", "BT", "LR", "RL"] as const)(
  "%s の大きな文字で組んだ出口は、局所書体サイズに見合う白地を持つ",
  (direction) => {
    const paper = { ...options, paperWidth: 800, paperHeight: 800 };
    const input = consecutiveGroups(direction);
    const [a, b] = input.nodes.filter((n) => !n.isGroup);
    a.cssStyles = ["font-size:30px"];
    b.cssStyles = ["font-size:8px"];
    const chart = placeGraph(makeMeasuredGraph(input, paper, measure), paper);
    for (const node of chart.nodes) {
      const frame = chart.groups.find((g) => g.id === node.parent);
      if (!frame) throw Error("親枠がありません。");
      const ink = node.paint.strokeWidth / 2;
      const frameInk = frame.paint.strokeWidth / 2;
      const gap =
        direction === "TB"
          ? frame.y + frame.height - frameInk - node.y - node.height - ink
          : direction === "BT"
            ? node.y - ink - frame.headingBox.y - frame.headingBox.height
            : direction === "LR"
              ? frame.x + frame.width - frameInk - node.x - node.width - ink
              : node.x - ink - frame.x - frameInk;
      expect(gap).toBeCloseTo(
        1.25 * Math.max(paper.node.size, node.label.font.size),
        3,
      );
    }
    expect(geometryIssues(chart)).toEqual([]);
  },
);

test("大きな見出し級の工程が一つでも、従来収まる狭い紙面には実寸で配置する", () => {
  const paper = { ...options, paperWidth: 570, paperHeight: 220 };
  const input: OfficialGraph = {
    direction: "TB",
    nodes: [
      { id: "frame", isGroup: true, label: "採録" },
      {
        id: "end",
        parentId: "frame",
        label: "了",
        cssStyles: ["font-size:96px"],
      },
    ],
    edges: [],
  };
  const chart = placeGraph(makeMeasuredGraph(input, paper, measure), paper);
  expect(chart.height).toBeLessThanOrEqual(paper.paperHeight);
  expect(chart.nodes[0].label.font.size).toBe(96);
  const frame = chart.groups[0],
    end = chart.nodes[0];
  const gap =
    frame.y +
    frame.height -
    end.y -
    end.height -
    (frame.paint.strokeWidth + end.paint.strokeWidth) / 2;
  expect(gap).toBeGreaterThanOrEqual(paper.node.size * 0.25 - 0.001);
  expect(geometryIssues(chart)).toEqual([]);
});

test("異なる方向が重なる細長い紙面で、見出し周りの空きを維持したまま出口を圧縮する", () => {
  const paper = {
    ...options,
    paperWidth: 860,
    paperHeight: 349,
    strokeWidth: 2.4,
    headerStyle: "tab" as const,
  };
  // Fullwidth runs keep the wrap points of the reported manuscript reproducible.
  const box = (
    id: string,
    parentId: string,
    length: number,
    size = 12,
    shape = "rect",
  ) => ({
    id,
    parentId,
    label: "字".repeat(length),
    shape,
    cssStyles: [`font-size:${size}px`],
  });
  const link = (start: string, end: string, label = "") => ({
    id: `${start}-${end}`,
    start,
    end,
    label,
    arrowTypeEnd: "arrow_point",
  });
  const input: OfficialGraph = {
    direction: "BT",
    nodes: [
      { id: "g0", isGroup: true, label: "取材の準備" },
      { id: "g1", isGroup: true, label: "編集部", dir: "RL" },
      {
        id: "g2",
        isGroup: true,
        label: "掲載記録の比較検証",
        parentId: "g1",
        dir: "BT",
      },
      box("n0", "g0", 7),
      box("n1", "g1", 11, 18),
      box("n2", "g2", 4),
      box("n3", "g1", 4),
      box("n4", "g0", 11, 18, "diamond"),
      box("n5", "g1", 1, 12, "diamond"),
      box("n6", "g1", 2),
      box("n7", "g1", 5, 48),
    ],
    edges: [
      link("n1", "n2", "要再確認"),
      link("n0", "n3"),
      link("n3", "n6"),
      link("n1", "n7", "確定"),
      link("n7", "n5"),
    ],
  };
  const chart = placeGraph(makeMeasuredGraph(input, paper, measure), paper);
  expect(chart.width).toBeLessThanOrEqual(paper.paperWidth);
  expect(chart.height).toBeLessThanOrEqual(paper.paperHeight);
  expect(geometryIssues(chart)).toEqual([]);
});

test("隣の枠へ向かう二本の長い条件文を、A5の余った高さに段を広げて組む", () => {
  const theme = resolveTheme(builtinThemes.senmei);
  if (!theme.ok) throw Error("鮮明テーマがありません。");
  const fonts = {
    node: options.node.family,
    edge: options.edge.family,
    group: options.heading.family,
  };
  const paper = settings(theme.value, fonts, paperPreset("A5")).layout;
  const input: OfficialGraph = {
    direction: "TB",
    nodes: [
      { id: "file", isGroup: true, label: "目録" },
      { id: "accept", isGroup: true, label: "寄託を受ける" },
      { id: "receive", parentId: "accept", label: "台帳を開く" },
      {
        id: "match",
        parentId: "accept",
        label: "印は合う？",
        shape: "diamond",
      },
      { id: "register", parentId: "file", label: "登録する" },
      { id: "shelve", parentId: "file", label: "収蔵する" },
    ],
    edges: [
      {
        id: "verify",
        start: "receive",
        end: "match",
        arrowTypeEnd: "arrow_point",
      },
      {
        id: "register",
        start: "match",
        end: "register",
        arrowTypeEnd: "arrow_point",
        label:
          "旧台帳の「所蔵印」（昭和四十年度受入分）と現物を照合できた場合に限る。",
      },
      {
        id: "check",
        start: "match",
        end: "shelve",
        arrowTypeEnd: "arrow_point",
        stroke: "dotted",
        label: "資料名には一致するが、押印位置・文字の向きが異なる場合は再点検",
      },
      {
        id: "store",
        start: "register",
        end: "shelve",
        arrowTypeEnd: "arrow_point",
      },
    ],
  };
  const chart = placeGraph(makeMeasuredGraph(input, paper, measure), paper);
  expect(chart.width).toBeLessThanOrEqual(paper.paperWidth);
  expect(chart.height).toBeLessThanOrEqual(paper.paperHeight);
  expect(chart.edges.filter((e) => e.labelBox)).toHaveLength(2);
  for (const frame of chart.groups) {
    const child = chart.nodes
      .filter((n) => n.parent === frame.id)
      .sort((a, b) => b.y + b.height - a.y - a.height)[0];
    const gap =
      frame.y +
      frame.height -
      child.y -
      child.height -
      (child.paint.strokeWidth + frame.paint.strokeWidth) / 2;
    expect(gap).toBeGreaterThanOrEqual(paper.node.size * 1.25 - 0.001);
  }
  expect(geometryIssues(chart)).toEqual([]);
});
