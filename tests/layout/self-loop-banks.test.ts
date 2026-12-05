import { expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { routingQuality } from "../../src/layout/bypass-lanes";
import { selfLoopCrowding } from "../../src/layout/self-loop-layout";
import type {
  Direction,
  OfficialGraph,
  PaperLayoutOptions,
  PlacedEdge,
  PrintLayout,
} from "../../src/layout/types";
import { options } from "./settings";

const measure = (text: string, font: { size: number }) =>
  Array.from(text).length * font.size;
const fitPolicy: NonNullable<PaperLayoutOptions["fitPolicy"]> = {
  mode: "auto",
  ptPerPx: 0.75,
  minBodyPt: 9,
  minEdgePt: 7.5,
  lockPadding: false,
  paginateHeight: false,
};
const automatic: PaperLayoutOptions = {
  ...options,
  fitPolicy,
};

function manuscript(direction: Direction, count = 2): OfficialGraph {
  return {
    direction,
    nodes: [
      { id: "begin", label: "受付" },
      { id: "review", label: "確認" },
      { id: "done", label: "完了" },
    ],
    edges: [
      {
        id: "enter",
        start: "begin",
        end: "review",
        arrowTypeEnd: "arrow_point",
      },
      ...Array.from({ length: count }, (_, i) => ({
        id: `loop-${i}`,
        start: "review",
        end: "review",
        label: i % 2 ? "再照会" : "再読",
        stroke: i % 2 ? "dotted" : "normal",
        arrowTypeEnd: "arrow_point",
      })),
      {
        id: "leave",
        start: "review",
        end: "done",
        arrowTypeEnd: "arrow_point",
      },
    ],
  };
}

function face(edge: PlacedEdge) {
  const [a, b] = edge.points;
  return Math.abs(a.x - b.x) > 0.001
    ? b.x > a.x
      ? "right"
      : "left"
    : b.y > a.y
      ? "bottom"
      : "top";
}

function preserved(
  before: PrintLayout,
  after: PrintLayout,
  paper = automatic,
  naturalReturns: string[] = [],
) {
  expect(geometryIssues(after)).toEqual([]);
  expect(after.width).toBeLessThanOrEqual(paper.paperWidth);
  expect(after.height).toBeLessThanOrEqual(paper.paperHeight);
  const signature = (layout: PrintLayout) =>
    layout.edges.map((e) => [
      e.id,
      e.start,
      e.end,
      e.label?.lines,
      e.stroke,
      e.arrowStart,
      e.arrowEnd,
    ]);
  expect(signature(after)).toEqual(signature(before));
  const prior = new Map(before.edges.map((e) => [e.id, e]));
  for (const edge of after.edges) {
    const priorEdge = prior.get(edge.id);
    if (!priorEdge) throw Error("接続の識別子が変わりました");
    expect(edge.points.length).toBeLessThanOrEqual(
      priorEdge.points.length + (naturalReturns.includes(edge.id) ? 1 : 0),
    );
  }
  const old = routingQuality(before.edges),
    current = routingQuality(after.edges);
  expect(current.crossings).toBeLessThanOrEqual(old.crossings);
  expect(current.contacts).toBeLessThanOrEqual(old.contacts);
}

for (const direction of ["TB", "BT", "LR", "RL"] as const) {
  test(`${direction}: 二つの自己ループを反対側へ分け、通常の接続と条件を保つ`, () => {
    const graph = makeMeasuredGraph(manuscript(direction), options, measure);
    const before = placeGraph(graph, options),
      after = placeGraph(graph, automatic);
    expect(
      new Set(after.edges.filter((e) => e.start === e.end).map(face)).size,
    ).toBe(2);
    preserved(before, after);
  });
}

test("固定組版と計測値の再生は従来どおり同じ面にループを置く", () => {
  const graph = makeMeasuredGraph(manuscript("LR"), options, measure);
  const fixed = placeGraph(graph, options);
  expect(
    new Set(fixed.edges.filter((e) => e.start === e.end).map(face)).size,
  ).toBe(1);
  expect(
    placeGraph(JSON.parse(JSON.stringify(graph)), {
      ...automatic,
      fitPolicy: { ...fitPolicy, mode: "fixed" },
    }),
  ).toEqual(fixed);
  expect(placeGraph(JSON.parse(JSON.stringify(graph)), automatic)).toEqual(
    placeGraph(graph, automatic),
  );
});

test("単一の自己ループの出射面を変更しない", () => {
  const graph = makeMeasuredGraph(manuscript("LR", 1), options, measure);
  expect(placeGraph(graph, automatic)).toEqual(placeGraph(graph, options));
});

test("既存の自己ループ原稿で、外周の差し戻しと条件ラベルを保つ", () => {
  const source = manuscript("LR");
  source.edges.push({
    id: "return",
    start: "done",
    end: "begin",
    label: "やり直し",
    arrowTypeEnd: "arrow_point",
  });
  const graph = makeMeasuredGraph(source, options, measure);
  const before = placeGraph(graph, options),
    after = placeGraph(graph, automatic);
  expect(
    new Set(after.edges.filter((e) => e.start === e.end).map(face)).size,
  ).toBe(2);
  // RC16 already adds one bend to this outer return so it leaves the reading-end face.
  expect(after.edges.find((edge) => edge.id === "return")?.points).toHaveLength(
    5,
  );
  preserved(before, after, automatic, ["return"]);
});

test("三つの自己ループを二つの面へ配分し、ラベルを省略しない", () => {
  const graph = makeMeasuredGraph(manuscript("TB", 3), options, measure);
  const before = placeGraph(graph, options),
    after = placeGraph(graph, automatic);
  expect(selfLoopCrowding(before)).toBe(3);
  expect(selfLoopCrowding(after)).toBe(1);
  preserved(before, after);
});

for (const [direction, local] of [
  ["LR", "BT"],
  ["TB", "RL"],
] as const) {
  test(`${direction}の外枠と${local}の局所方向で、枠の見出しと接続を保つ`, () => {
    const source = manuscript(direction);
    source.nodes = [
      { id: "group", isGroup: true, label: "再確認", dir: local },
      ...source.nodes.map((node) => ({ ...node, parentId: "group" })),
    ];
    const graph = makeMeasuredGraph(source, options, measure);
    const before = placeGraph(graph, options),
      after = placeGraph(graph, automatic);
    expect(
      new Set(after.edges.filter((e) => e.start === e.end).map(face)).size,
    ).toBe(2);
    expect(after.nodes.map((node) => node.parent)).toEqual(
      before.nodes.map((node) => node.parent),
    );
    preserved(before, after);
  });
}

test("上限を超える自己ループと明示した高さの割付は追加探索しない", () => {
  const graph = makeMeasuredGraph(manuscript("LR", 9), options, measure);
  expect(placeGraph(graph, automatic)).toEqual(placeGraph(graph, options));
  const small = makeMeasuredGraph(manuscript("TB"), options, measure);
  const fill = { ...options, fillPaperHeight: true };
  expect(placeGraph(small, { ...automatic, fillPaperHeight: true })).toEqual(
    placeGraph(small, fill),
  );
});

for (const shape of ["rounded", "stadium", "circle", "diamond"] as const) {
  test(`${shape}の太い輪郭でも、異なる線種と始端の丸印を両側に保つ`, () => {
    const source = manuscript("LR");
    source.nodes[1] = {
      ...source.nodes[1],
      shape,
      cssStyles: ["stroke-width:4px"],
    };
    source.edges[1] = {
      ...source.edges[1],
      arrowTypeStart: "arrow_circle",
      stroke: "thick",
    };
    const graph = makeMeasuredGraph(source, options, measure);
    const before = placeGraph(graph, options),
      after = placeGraph(graph, automatic);
    expect(selfLoopCrowding(after)).toBe(0);
    expect(
      after.nodes.find((node) => node.id === "review")?.paint.strokeWidth,
    ).toBe(4);
    preserved(before, after);
  });
}

test("入れ子の見出しを避け、内側の局所方向で二つの面を使う", () => {
  const source = manuscript("LR");
  source.nodes = [
    { id: "outer", isGroup: true, label: "運用", dir: "TB" },
    {
      id: "inner",
      isGroup: true,
      label: "再確認窓口",
      parentId: "outer",
      dir: "BT",
    },
    ...source.nodes.map((node) => ({ ...node, parentId: "inner" })),
  ];
  const graph = makeMeasuredGraph(source, options, measure);
  const before = placeGraph(graph, options),
    after = placeGraph(graph, automatic);
  expect(selfLoopCrowding(after)).toBe(0);
  expect(
    after.groups.map((group) => [group.id, group.parent, group.label.lines]),
  ).toEqual(
    before.groups.map((group) => [group.id, group.parent, group.label.lines]),
  );
  preserved(before, after);
});

test("枠の左右に空きがある場合は、近側の自己ループもノードのそばへ短縮する", () => {
  const source = manuscript("LR");
  source.nodes = [
    { id: "frame", isGroup: true, label: "再確認窓口", dir: "BT" },
    ...source.nodes.map((node) => ({ ...node, parentId: "frame" })),
  ];
  const graph = makeMeasuredGraph(source, options, measure);
  const after = placeGraph(graph, automatic);
  const lengths = after.edges
    .filter((edge) => edge.start === edge.end)
    .map((edge) => {
      const [a, b] = edge.points;
      return Math.hypot(a.x - b.x, a.y - b.y);
    });
  expect(Math.max(...lengths)).toBeLessThanOrEqual(Math.min(...lengths) + 3);
  expect(geometryIssues(after)).toEqual([]);
});

test("同じ箱から分かれる通常の分岐を直線で保ち、自己ループだけを両側へ分ける", () => {
  const source = manuscript("TB");
  source.nodes[1].label = "確認と再試行の窓口";
  source.nodes.push(
    { id: "worker", label: "通知処理" },
    { id: "sent", label: "送信済み" },
  );
  source.edges.push(
    {
      id: "notify",
      start: "review",
      end: "worker",
      arrowTypeEnd: "arrow_point",
    },
    { id: "sent", start: "worker", end: "sent", arrowTypeEnd: "arrow_point" },
  );
  const graph = makeMeasuredGraph(source, options, measure);
  const before = placeGraph(graph, options),
    after = placeGraph(graph, automatic);
  expect(selfLoopCrowding(after)).toBe(0);
  expect(
    after.edges
      .filter((edge) => ["leave", "notify", "sent"].includes(edge.id))
      .every((edge) => edge.points.length === 2),
  ).toBe(true);
  preserved(before, after);
});
