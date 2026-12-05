import { expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  placeGraph,
} from "../../src/layout";
import { foldMeasuredGraph, foldToPaper } from "../../src/layout/folding";
import { fitHorizontalText } from "../../src/layout/horizontal-fit";
import type {
  Direction,
  OfficialGraph,
  PaperLayoutOptions,
} from "../../src/layout/types";
import { options } from "./settings";

function manuscript(direction: Direction, branch = false): OfficialGraph {
  const nodes = Array.from({ length: 18 }, (_, i) => ({
    id: String(i),
    label: String(i),
  }));
  const edges: OfficialGraph["edges"] = nodes.slice(1).map((n, i) => ({
    id: `e${i}`,
    start: String(i),
    end: n.id,
    arrowTypeEnd: "arrow_point",
  }));
  if (branch) {
    nodes.push({ id: "side", label: "Side" });
    edges.push({
      id: "fork",
      start: "7",
      end: "side",
      label: "yes",
      arrowTypeEnd: "arrow_cross",
    });
    edges.push({
      id: "rejoin",
      start: "side",
      end: "9",
      pattern: "dotted",
      arrowTypeEnd: "arrow_circle",
    });
  }
  return { direction, nodes, edges };
}

function run(raw: OfficialGraph, paper: PaperLayoutOptions) {
  const graph = makeMeasuredGraph(
    raw,
    paper,
    (text, font) => [...text].length * font.size * 0.7,
  );
  const original = placeGraph(graph, paper);
  return { original, chart: foldToPaper(original, paper) };
}

for (const direction of ["TB", "BT", "LR", "RL"] as const) {
  const flat = direction === "LR" || direction === "RL";
  const paper: PaperLayoutOptions = {
    ...options,
    paperWidth: flat ? 410 : 430,
    paperHeight: flat ? 390 : 325,
    paperFold: "linear",
  };
  test(`${direction} returns to the head of each new lane by default`, () => {
    const { chart } = run(manuscript(direction), paper);
    expect(chart.fold?.style).toBe("return");
    expect(geometryIssues(chart)).toEqual([]);
  });
  test(`${direction} folds a long chain into alternating lanes without scaling or crossing`, () => {
    const raw = manuscript(direction);
    const { chart, original } = run(raw, { ...paper, paperFoldStyle: "snake" });
    expect(chart.fold?.axis).toBe(flat ? "rows" : "columns");
    expect(chart.fold?.lanes).toBeGreaterThanOrEqual(2);
    expect(chart.width).toBeLessThanOrEqual(paper.paperWidth);
    expect(chart.height).toBeLessThanOrEqual(paper.paperHeight);
    expect(geometryIssues(chart)).toEqual([]);
    expect(
      chart.nodes.map((n) => [n.id, n.label, n.width, n.height, n.paint]),
    ).toEqual(
      original.nodes.map((n) => [n.id, n.label, n.width, n.height, n.paint]),
    );
    expect(chart.edges.map((e) => [e.id, e.start, e.end, e.arrowEnd])).toEqual(
      original.edges.map((e) => [e.id, e.start, e.end, e.arrowEnd]),
    );
    const first = chart.edges[0].points;
    const last = first[first.length - 1];
    expect(Math.sign(flat ? last.x - first[0].x : last.y - first[0].y)).toBe(
      direction === "LR" || direction === "TB" ? 1 : -1,
    );
    expect(chart.edges.every((e) => e.points.length === 2)).toBe(true);
    expect(foldToPaper(original, { ...paper, paperFold: "off" })).toBe(
      original,
    );
    expect(original.fold).toBeUndefined();
  });
  test(`${direction} permits a complete labelled fork only in branch mode`, () => {
    const raw = manuscript(direction, true);
    const { chart, original } = run(raw, { ...paper, paperFold: "branches" });
    expect(chart.fold?.branchBlocks).toBe(1);
    expect(geometryIssues(chart)).toEqual([]);
    expect(chart.edges.find((e) => e.id === "fork")).toMatchObject({
      start: "7",
      end: "side",
      arrowEnd: "arrow_cross",
      label: { lines: ["yes"] },
    });
    expect(chart.edges.find((e) => e.id === "rejoin")).toMatchObject({
      start: "side",
      end: "9",
      stroke: "dotted",
      arrowEnd: "arrow_circle",
    });
    expect(chart.edges.find((e) => e.id === "fork")?.labelBox).toBeDefined();
    expect(foldToPaper(original, paper)).toBe(original);
  });
}

test("a short graph, an unfit spread, a cycle, a disconnected graph or nested frames keeps its full original", () => {
  const raw = manuscript("LR");
  const big = { ...options, paperWidth: 1800, paperFold: "branches" as const };
  const tight = { ...big, paperWidth: 150, paperHeight: 25 };
  for (const { original, chart } of [
    run(raw, big),
    run(raw, tight),
    run(
      { ...raw, edges: [...raw.edges, { id: "back", start: "17", end: "1" }] },
      { ...big, paperWidth: 380 },
    ),
    run(
      { ...raw, nodes: [...raw.nodes, { id: "other" }] },
      { ...big, paperWidth: 380 },
    ),
    run(
      {
        ...raw,
        nodes: [
          ...raw.nodes.map((n) => ({ ...n, parentId: "frame" })),
          { id: "frame", isGroup: true, parentId: "outer" },
          { id: "outer", isGroup: true },
        ],
      },
      { ...big, paperWidth: 380 },
    ),
  ]) {
    expect(chart).toBe(original);
  }
});

test.each(["TB", "BT", "LR", "RL"] as const)(
  "%s enclosed fold keeps the complete header, frame membership and inside white space",
  (direction) => {
    const raw = manuscript(direction, true);
    raw.nodes = raw.nodes.map((n) => ({ ...n, parentId: "frame" }));
    raw.nodes.push({
      id: "frame",
      label: "Editing desk",
      dir: direction,
      isGroup: true,
      cssStyles: ["stroke-width:4px"],
    });
    // The local frame direction can differ from the manuscript's root.
    raw.direction = direction === "LR" ? "TB" : "LR";
    const flat = direction === "LR" || direction === "RL";
    const paper = {
      ...options,
      paperWidth: flat ? 480 : 510,
      paperHeight: flat ? 430 : 360,
      paperFold: "branches" as const,
    };
    const { chart, original } = run(raw, paper);
    expect(chart.fold?.axis).toBe(flat ? "rows" : "columns");
    expect(chart.direction).toBe(raw.direction as Direction);
    expect(chart.width).toBeLessThanOrEqual(paper.paperWidth);
    expect(chart.height).toBeLessThanOrEqual(paper.paperHeight);
    const frame = chart.groups[0],
      header = frame.headingBox;
    expect(frame.label).toEqual(original.groups[0].label);
    expect(frame.paint).toEqual(original.groups[0].paint);
    for (const n of chart.nodes) {
      const r = frame.paint.strokeWidth / 2 + n.paint.strokeWidth / 2;
      expect(n.parent).toBe("frame");
      expect(
        Math.min(
          n.x - frame.x - r,
          n.y - header.y - header.height - r,
          frame.x + frame.width - n.x - n.width - r,
          frame.y + frame.height - n.y - n.height - r,
        ),
      ).toBeGreaterThanOrEqual(1.25 * options.node.size - 0.01);
    }
    expect(geometryIssues(chart)).toEqual([]);
  },
);

test("folding spends spare paper on longer rank gaps without adding a lane or drawing ambiguity", () => {
  const raw = manuscript("TB");
  const paper = {
    ...options,
    paperWidth: 400,
    paperHeight: 430,
    paperFold: "linear" as const,
    paperFoldStyle: "snake" as const,
  };
  const measured = makeMeasuredGraph(
    raw,
    paper,
    (t, f) => t.length * f.size * 0.7,
  );
  const baseline = placeGraph(measured, paper);
  const compact = foldToPaper(baseline, paper);
  const relaxed = foldMeasuredGraph(baseline, measured, paper);
  expect(relaxed.fold?.lanes).toBe(compact.fold?.lanes);
  expect(relaxed.height).toBeGreaterThan(compact.height + 25);
  expect(relaxed.height).toBeLessThanOrEqual(paper.paperHeight);
  expect(geometryIssues(relaxed)).toEqual([]);
  expect(relaxed.edges.every((e) => e.points.length === 2)).toBe(true);
});

test.each(["TB", "BT", "LR", "RL"] as const)(
  "%s keeps an unequal diamond and a nested alternative on the same side of every fold",
  (direction) => {
    const raw = manuscript(direction);
    raw.nodes.push(
      ...["short", "long-a", "long-b", "inner"].map((id) => ({
        id,
        label: id === "short" ? "s" : "L",
      })),
    );
    const alternative = (id: string, start: string, end: string) => ({
      id,
      start,
      end,
      arrowTypeEnd: "arrow_circle",
      pattern: "dotted",
    });
    raw.edges.push(
      alternative("short-start", "7", "short"),
      alternative("short-end", "short", "10"),
      alternative("long-start", "7", "long-a"),
      alternative("long-mid", "long-a", "long-b"),
      alternative("long-end", "long-b", "10"),
      alternative("inner-start", "long-a", "inner"),
      alternative("inner-end", "inner", "10"),
    );
    const flat = direction === "LR" || direction === "RL";
    const paper = {
      ...options,
      paperWidth: flat ? 470 : 560,
      paperHeight: flat ? 500 : 380,
      paperFold: "branches" as const,
    };
    const { chart, original } = run(raw, paper);
    expect(chart.fold?.branchBlocks).toBe(1);
    const members = ["7", "8", "9", "10", "short", "long-a", "long-b", "inner"];
    const common = members.map((id) => ({
      old: original.nodes.find((n) => n.id === id),
      now: chart.nodes.find((n) => n.id === id),
    }));
    // Internal geometry can be reflected but every pairwise distance is preserved.
    for (const [i, { old, now }] of common.entries()) {
      if (!old || !now) throw Error("工程が欠落しています。");
      for (const b of common.slice(0, i)) {
        if (!b.old || !b.now) throw Error("工程が欠落しています。");
        const diff = (n: typeof old, m: typeof old) =>
          Math.hypot(
            n.x + n.width / 2 - m.x - m.width / 2,
            n.y + n.height / 2 - m.y - m.height / 2,
          );
        expect(diff(old, b.old)).toBeCloseTo(diff(now, b.now), 5);
      }
    }
    expect(geometryIssues(chart)).toEqual([]);
  },
);

test("a labelled cut keeps a dotted double terminal and enough white for the requested long arrow", () => {
  const raw = manuscript("TB");
  raw.nodes = raw.nodes.map((n) => ({
    ...n,
    shape: "rounded",
    cssStyles: ["stroke-width:3px"],
  }));
  raw.edges = raw.edges.map((e) => ({
    ...e,
    label: "ok",
    minlen: 2,
    pattern: "dotted",
    arrowTypeStart: "arrow_circle",
    arrowTypeEnd: "arrow_cross",
  }));
  const paper = {
    ...options,
    paperWidth: 650,
    paperHeight: 475,
    paperFold: "linear" as const,
    paperFoldStyle: "snake" as const,
  };
  const { chart } = run(raw, paper);
  const turns = chart.edges.filter(
    (e) => e.points[0].y === e.points[e.points.length - 1].y,
  );
  expect(chart.fold).toBeDefined();
  expect(turns.length).toBe((chart.fold?.lanes ?? 0) - 1);
  for (const e of turns) {
    expect(e.points).toHaveLength(2);
    expect(e.arrowStart).toBe("arrow_circle");
    expect(e.arrowEnd).toBe("arrow_cross");
    expect(e.stroke).toBe("dotted");
    const label = e.labelBox;
    if (!label) throw Error("折り返し位置のラベルがありません。");
    expect(label.x - e.points[0].x).toBeGreaterThan(2 * chart.markerSize);
    expect(e.points[1].x - label.x - label.width).toBeGreaterThan(
      2 * chart.markerSize,
    );
  }
});

test.each(["TB", "BT", "LR", "RL"] as const)(
  "%s opt-in elongated policy balances a fitting slender graph relative to its actual paper",
  (direction) => {
    const flat = direction === "LR" || direction === "RL";
    const paper = {
      ...options,
      paperWidth: flat ? 925 : 488,
      paperHeight: flat ? 610 : 675,
      paperFold: "linear" as const,
    };
    const { original, chart } = run(manuscript(direction), paper);
    expect(chart).toBe(original);
    expect(original.width).toBeLessThanOrEqual(paper.paperWidth);
    expect(original.height).toBeLessThanOrEqual(paper.paperHeight);
    const elective = foldToPaper(original, {
      ...paper,
      paperFoldWhen: "elongated",
    });
    const imbalance = (l: typeof chart) =>
      Math.abs(
        Math.log(l.width / paper.paperWidth / (l.height / paper.paperHeight)),
      );
    expect(elective.fold?.lanes).toBeGreaterThanOrEqual(2);
    expect(imbalance(original) - imbalance(elective)).toBeGreaterThan(
      Math.log(1.4),
    );
    expect(elective.width).toBeLessThanOrEqual(paper.paperWidth);
    expect(elective.height).toBeLessThanOrEqual(paper.paperHeight);
  },
);
test("elective folding keeps a short diagram, a sparsely filled sheet and an already proportionate strip", () => {
  const raw = manuscript("TB");
  for (const [document, width, height] of [
    [
      { ...raw, nodes: raw.nodes.slice(0, 5), edges: raw.edges.slice(0, 4) },
      350,
      167,
    ],
    [raw, 920, 3000],
    [raw, 57, 650],
  ] as const) {
    const { chart, original } = run(document, {
      ...options,
      paperWidth: width,
      paperHeight: height,
      paperFold: "linear",
      paperFoldWhen: "elongated",
    });
    expect(chart).toBe(original);
  }
});

test("a 250-stage strip that would require one stage per lane preserves its author's first reading direction", () => {
  const raw: OfficialGraph = { direction: "LR", nodes: [], edges: [] };
  for (let i = 0; i < 250; i++) {
    raw.nodes.push({ id: `n${i}`, label: "A" });
    if (i)
      raw.edges.push({
        id: `e${i}`,
        start: `n${i - 1}`,
        end: `n${i}`,
        arrowTypeEnd: "arrow_point",
      });
  }
  const paper = {
    ...options,
    paperWidth: 55,
    paperHeight: 16000,
    paperFold: "linear" as const,
  };
  const { chart, original } = run(raw, paper);
  expect(chart).toBe(original);
  expect(chart.edges).toHaveLength(249);
});

test.each(["TB", "BT", "LR", "RL"] as const)(
  "%s return rails preserve the reading direction of every lane on a three-lane sheet",
  (direction) => {
    const flat = direction === "LR" || direction === "RL";
    const along = flat ? "x" : "y",
      cross = flat ? "y" : "x";
    const sign = direction === "TB" || direction === "LR" ? 1 : -1;
    const paper: PaperLayoutOptions = {
      ...options,
      paperWidth: 1600,
      paperHeight: 1600,
      paperFold: "branches",
      paperFoldStyle: "return",
      paperFoldLanes: 3,
    };
    const raw = manuscript(direction);
    raw.edges = raw.edges.map((e) => ({
      ...e,
      label: "次",
      arrowTypeStart: "arrow_circle",
      arrowTypeEnd: "arrow_point",
      pattern: "dotted",
    }));
    const { chart, original } = run(raw, paper);
    expect(chart.fold).toMatchObject({
      lanes: 3,
      style: "return",
      axis: flat ? "rows" : "columns",
    });
    expect(geometryIssues(chart)).toEqual([]);
    expect(original.fold).toBeUndefined();
    const railEdges = chart.edges.filter((e) => e.points.length === 4);
    expect(railEdges).toHaveLength(2);
    for (const e of chart.edges) {
      const pts = e.points;
      if (pts.length === 2) {
        expect((pts[1][along] - pts[0][along]) * sign).toBeGreaterThan(0);
      } else {
        expect(pts[0][along]).toBeCloseTo(pts[1][along], 6);
        expect(pts[2][along]).toBeCloseTo(pts[3][along], 6);
        expect(pts[1][cross]).toBeCloseTo(pts[2][cross], 6);
        expect((pts[2][along] - pts[1][along]) * sign).toBeLessThan(0);
        expect(pts[1][cross] - pts[0][cross]).toBeGreaterThan(chart.markerSize);
        expect(pts[3][cross] - pts[2][cross]).toBeGreaterThan(chart.markerSize);
        expect(e.labelBox).toBeDefined();
      }
      expect(e.arrowStart).toBe("arrow_circle");
      expect(e.arrowEnd).toBe("arrow_point");
      expect(e.stroke).toBe("dotted");
    }
  },
);

test("manual lane count does not change silently, off suppresses folding, and auto avoids breaking a cycle", () => {
  const raw = manuscript("TB");
  const paper: PaperLayoutOptions = {
    ...options,
    paperWidth: 1600,
    paperHeight: 1600,
    paperFold: "auto",
    paperFoldStyle: "auto",
    paperFoldLanes: 3,
  };
  expect(run(raw, paper).chart.fold?.lanes).toBe(3);
  expect(run(raw, { ...paper, paperFoldLanes: 30 }).chart.fold).toBeUndefined();
  expect(run(raw, { ...paper, paperFold: "off" }).chart.fold).toBeUndefined();
  raw.edges.push({ id: "again", start: "17", end: "0" });
  expect(run(raw, paper).chart.fold).toBeUndefined();
});

test("automatic folding uses the full paper in either direction and keeps a small diagram in one lane", () => {
  for (const direction of ["TB", "LR"] as const) {
    const raw = manuscript(direction, true);
    const paper: PaperLayoutOptions = {
      ...options,
      paperWidth: 435,
      paperHeight: 365,
      paperFold: "auto",
    };
    const { chart } = run(raw, paper);
    expect(chart.fold?.branchBlocks).toBe(1);
    expect(chart.fold?.lanes).toBeGreaterThanOrEqual(2);
    expect(geometryIssues(chart)).toEqual([]);
    const small = {
      ...raw,
      nodes: raw.nodes.slice(0, 3),
      edges: raw.edges.slice(0, 2),
    };
    expect(run(small, paper).chart.fold).toBeUndefined();
  }
});

test.each(["LR", "RL"] as const)(
  "%s auto keeps Japanese labels intact when a single-row A5 fit would stack the characters",
  (direction) => {
    const cfg: PaperLayoutOptions = {
      ...options,
      paperWidth: 446,
      paperHeight: 680,
      paperFold: "auto",
    };
    const text = [
      "取材の日時を決める",
      "持参する道具を準備",
      "本日の取材先に向かう",
      "取材記録を整理する",
      "初回の校正を依頼する",
      "観察した内容を配る",
    ];
    const raw: OfficialGraph = {
      direction,
      nodes: text.map((label, i) => ({ id: String(i), label })),
      edges: text.slice(1).map((_, i) => ({
        id: `e${i}`,
        start: String(i),
        end: String(i + 1),
        arrowTypeEnd: "arrow_point",
      })),
    };
    const measure = (s: string, font: { size: number }) =>
      [...s].length * font.size;
    const measured = makeMeasuredGraph(raw, cfg, measure);
    const natural = placeGraph(measured, cfg);
    const oneRow = fitHorizontalText(raw, measured, natural, cfg, measure);
    expect(oneRow.width).toBeLessThanOrEqual(cfg.paperWidth);
    expect(oneRow.nodes.every((n) => n.label.lines.length >= 3)).toBe(true);
    const folded = foldMeasuredGraph(oneRow, measured, cfg, natural);
    expect(folded.fold?.axis).toBe("rows");
    expect(folded.nodes.map((n) => n.label)).toEqual(
      natural.nodes.map((n) => n.label),
    );
    expect(folded.width).toBeLessThanOrEqual(cfg.paperWidth);
    expect(folded.height).toBeLessThanOrEqual(cfg.paperHeight);
    expect(geometryIssues(folded)).toEqual([]);
  },
);

test.each(["TB", "BT", "LR", "RL"] as const)(
  "%s folds only outside a self-contained revision loop and preserves its internal paths",
  (direction) => {
    const raw = manuscript(direction);
    raw.edges.push({
      id: "revise",
      start: "8",
      end: "6",
      label: "再校",
      pattern: "dotted",
      arrowTypeEnd: "arrow_circle",
    });
    const flat = direction === "LR" || direction === "RL";
    const cfg: PaperLayoutOptions = {
      ...options,
      paperWidth: flat ? 525 : 500,
      paperHeight: flat ? 390 : 435,
      paperFold: "branches",
      paperFoldLanes: 3,
      paperFoldStyle: "return",
    };
    const { chart, original } = run(raw, cfg);
    expect(chart.fold).toMatchObject({
      lanes: 3,
      style: "return",
      cycleBlocks: 1,
    });
    expect(geometryIssues(chart)).toEqual([]);
    const ids = new Set(["6", "7", "8"]);
    const paths = (l: typeof chart) => {
      const n = l.nodes.find((n) => n.id === "6");
      if (!n) throw Error("循環内の工程がありません。");
      return l.edges
        .filter((e) => ids.has(e.start) && ids.has(e.end))
        .map((e) => [
          e.id,
          e.start,
          e.end,
          e.stroke,
          e.arrowEnd,
          e.points.map((p) => [
            Math.round((p.x - n.x) * 100),
            Math.round((p.y - n.y) * 100),
          ]),
        ]);
    };
    expect(paths(chart)).toEqual(paths(original));
    expect(chart.edges).toHaveLength(raw.edges.length);
    expect(
      foldToPaper(original, {
        ...cfg,
        paperFoldLanes: undefined,
        paperFoldStyle: undefined,
      }),
    ).toBe(original);
    expect(foldToPaper(original, { ...cfg, paperFold: "linear" })).toBe(
      original,
    );
  },
);

test("a revision cycle with multiple external ports remains in its original layout", () => {
  const raw = manuscript("TB");
  raw.edges.push({
    id: "revise",
    start: "8",
    end: "6",
    label: "再校",
    arrowTypeEnd: "arrow_point",
  });
  const paper: PaperLayoutOptions = {
    ...options,
    paperWidth: 800,
    paperHeight: 600,
    paperFold: "auto",
    paperFoldStyle: "return",
    paperFoldLanes: 3,
  };
  for (const [start, end] of [
    ["3", "7"],
    ["7", "13"],
  ]) {
    const { original, chart } = run(
      {
        ...raw,
        edges: [
          ...raw.edges,
          { id: "independent", start, end, arrowTypeEnd: "arrow_point" },
        ],
      },
      paper,
    );
    expect(chart).toBe(original);
    expect(chart.edges).toHaveLength(raw.edges.length + 1);
  }
});

test("a one-node self-loop stays attached when the surrounding proof chain moves to another lane", () => {
  const raw = manuscript("TB");
  raw.edges.push({
    id: "again",
    start: "7",
    end: "7",
    label: "再読",
    pattern: "dotted",
    arrowTypeEnd: "arrow_circle",
  });
  const cfg: PaperLayoutOptions = {
    ...options,
    paperWidth: 650,
    paperHeight: 470,
    paperFold: "auto",
    paperFoldLanes: 3,
    paperFoldStyle: "return",
  };
  const { chart, original } = run(raw, cfg);
  expect(chart.fold?.cycleBlocks).toBe(1);
  expect(geometryIssues(chart)).toEqual([]);
  const path = (l: typeof chart) => {
    const node = l.nodes.find((n) => n.id === "7"),
      edge = l.edges.find((e) => e.id === "again");
    if (!node || !edge) throw Error("自己ループが欠落しています。");
    return edge.points.map((p) => [
      Math.round((p.x - node.x) * 100),
      Math.round((p.y - node.y) * 100),
    ]);
  };
  expect(path(chart)).toEqual(path(original));
});
