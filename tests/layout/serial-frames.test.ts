import { expect, test } from "bun:test";
import { geometryIssues } from "../../src/layout/geometry";
import { arrangeForPaper } from "../../src/layout/plugin";
import type {
  Direction,
  OfficialGraph,
  OfficialNode,
  PrintFont,
} from "../../src/layout/types";
import { paperPreset } from "../../src/paper";
import { settings } from "../../src/request";
import { builtinThemes, resolveTheme } from "../../src/theme";

// Two 14-step departments, each with an optional path. A second handoff
// bypasses both ordinary frame ports and carries its own printed label.
function manuscript(direction: Direction): OfficialGraph {
  const actions = [
    "申込内容を確認",
    "資料を整理",
    "見積りを作成",
    "原稿を点検",
    "写真を選ぶ",
    "条件を照合",
    "編集部に送付",
    "校了を記録",
    "配布部数を確認",
    "台帳に登録",
  ];
  const nodes: OfficialNode[] = [
    { id: "receipt", isGroup: true, label: "受付" },
    { id: "editor", isGroup: true, label: "編集部" },
  ];
  const edges: OfficialGraph["edges"] = [];
  function add(from: number, to: number, label?: string, dotted = false) {
    edges.push({
      id: `${from}-${to}`,
      start: `n${from}`,
      end: `n${to}`,
      label,
      pattern: dotted ? "dotted" : "solid",
      arrowTypeEnd: "arrow_point",
    });
  }
  for (let i = 0; i < 28; i++) {
    nodes.push({
      id: `n${i}`,
      label: `${String(i + 1).padStart(2, "0")} ${actions[i % actions.length]}`,
      parentId: i < 14 ? "receipt" : "editor",
      shape: [3, 22].includes(i) ? "diamond" : i % 6 === 0 ? "rounded" : "rect",
      cssStyles: [1, 25].includes(i) ? ["stroke-width:6px"] : [],
    });
    if (i === 3 || i === 22) {
      add(i, i + 1, "通常");
      add(i, i + 2, "再確認", true);
    } else if (i < 27) add(i, i + ([4, 23].includes(i) ? 2 : 1));
  }
  add(1, 26, "別便で送付", true);
  return { direction, nodes, edges };
}

const theme = resolveTheme(builtinThemes.benigara);
if (!theme.ok) throw new Error("弁柄テーマを解決できません。");
const fonts = {
  node: "Noto Serif CJK JP",
  edge: "Noto Serif CJK JP",
  group: "Noto Serif CJK JP",
};
const measure = (t: string, f: PrintFont) =>
  Array.from(t).reduce(
    (w, c) => w + (c === " " ? 0.25 : c < "\u2e80" ? 0.55 : 1) * f.size,
    0,
  );
for (const paper of ["A4", "A5"] as const) {
  test(`fold both linked departments to four same-direction rows on ${paper}`, () => {
    const graph = manuscript("RL");
    const opts = settings(theme.value, fonts, paperPreset(paper)).layout;
    const result = arrangeForPaper(
      graph,
      {
        ...opts,
        paperFold: "branches",
        paperFoldLanes: 4,
        paperFoldStyle: "return",
      },
      measure,
    );
    expect(result.fold).toMatchObject({
      axis: "rows",
      lanes: 4,
      style: "return",
    });
    expect(result.width).toBeLessThanOrEqual(opts.paperWidth);
    expect(result.height).toBeLessThanOrEqual(opts.paperHeight);
    expect(geometryIssues(result)).toEqual([]);
    expect(result.groups).toHaveLength(2);
    expect(result.nodes).toHaveLength(28);
    expect(result.edges.map((e) => [e.id, e.start, e.end])).toEqual(
      graph.edges.map((e) => [e.id, e.start ?? "", e.end ?? ""]),
    );
    expect(result.edges.at(-1)).toMatchObject({
      stroke: "dotted",
      end: "n26",
      label: { lines: ["別便で送付"] },
    });
    expect(
      result.nodes.every((n) => n.label.font.size === opts.node.size),
    ).toBe(true);
  });
}

for (const [direction, style, axis] of [
  ["LR", "return", "rows"],
  ["TB", "return", "columns"],
  ["BT", "return", "columns"],
  ["RL", "snake", "rows"],
] as const) {
  test(`${direction} preserves frame ownership and ${style} reading direction across four ${axis}`, () => {
    const graph = manuscript(direction);
    const opts = settings(theme.value, fonts, paperPreset("A4")).layout;
    const result = arrangeForPaper(
      graph,
      {
        ...opts,
        paperFold: "branches",
        paperFoldLanes: 4,
        paperFoldStyle: style,
      },
      measure,
    );
    expect(result.fold).toMatchObject({ axis, lanes: 4, style });
    expect(geometryIssues(result)).toEqual([]);
    expect(
      result.nodes.every((n) =>
        graph.nodes.some((src) => src.id === n.id && src.parentId === n.parent),
      ),
    ).toBe(true);
    const flat = axis === "rows";
    const pos = new Map(
      result.nodes.map((n) => [
        n.id,
        flat ? n.x + n.width / 2 : n.y + n.height / 2,
      ]),
    );
    const sign = direction === "RL" || direction === "BT" ? -1 : 1;
    // The head of the receipt department reads forward, as does the beginning
    // of the editorial department after the even number of receipt rows.
    for (const i of [0, 14])
      expect(
        sign * ((pos.get(`n${i + 1}`) ?? 0) - (pos.get(`n${i}`) ?? 0)),
      ).toBeGreaterThan(0);
    expect(result.edges.filter((e) => e.label)).toHaveLength(5);
  });
}

test("automatic folding chooses a printable candidate, and an unspecified direction resumes from the head", () => {
  const graph = manuscript("RL");
  const opts = settings(theme.value, fonts, paperPreset("A4")).layout;
  const layout = arrangeForPaper(
    graph,
    { ...opts, paperFold: "auto" },
    measure,
  );
  expect(layout.fold?.style).toBe("return");
  expect(layout.width).toBeLessThanOrEqual(opts.paperWidth);
  expect(layout.height).toBeLessThanOrEqual(opts.paperHeight);
  expect(geometryIssues(layout)).toEqual([]);
});

test("off, linear-only on a branching flow, and an impossible paper width preserve the ordinary result", () => {
  const graph = manuscript("RL");
  const opts = settings(theme.value, fonts, paperPreset("A5")).layout;
  for (const custom of [
    { paperFold: "off" },
    { paperFold: "linear", paperFoldLanes: 4 },
    { paperFold: "branches", paperFoldLanes: 4, paperWidth: 130 },
  ] as const) {
    const layout = arrangeForPaper(graph, { ...opts, ...custom }, measure);
    expect(layout.fold).toBeUndefined();
    expect(layout.nodes).toHaveLength(28);
    expect(layout.groups.map((g) => g.id).sort()).toEqual([
      "editor",
      "receipt",
    ]);
    expect(layout.edges).toHaveLength(30);
  }
});

function developmentPipeline(
  kind: "shortcut" | "review" | "nested",
): OfficialGraph {
  const count = kind === "shortcut" ? 28 : 17;
  const nodes: OfficialNode[] = Array.from({ length: count }, (_, i) => ({
    id: `s${i}`,
    label: `${i + 1} 仕様を確認`,
    shape: i % 4 === 0 ? "rounded" : "rect",
    ...(kind === "nested" && { parentId: "checks" }),
  }));
  if (kind === "nested")
    nodes.push(
      { id: "release", isGroup: true, label: "公開準備" },
      { id: "checks", isGroup: true, label: "検証", parentId: "release" },
    );
  const edges: OfficialGraph["edges"] = Array.from(
    { length: count - 1 },
    (_, i) => ({
      id: `e${i}`,
      start: `s${i}`,
      end: `s${i + 1}`,
      arrowTypeEnd: "arrow_point",
    }),
  );
  if (kind === "review")
    edges.push({
      id: "again",
      start: `s${count - 2}`,
      end: "s2",
      label: "再確認",
      pattern: "dotted",
      arrowTypeEnd: "arrow_point",
    });
  if (kind === "shortcut")
    for (let i = 0; i < count - 5; i += 5)
      edges.push({
        id: `fast${i}`,
        start: `s${i}`,
        end: `s${i + 5}`,
        label: "承認",
        thickness: "thick",
        arrowTypeEnd: "arrow_point",
      });
  return { direction: "RL", nodes, edges };
}

for (const kind of ["shortcut", "review", "nested"] as const) {
  test(`A5 can keep the ${kind} pipeline intact, and explicit no-fold suppresses the alternate geometry`, () => {
    const graph = developmentPipeline(kind);
    const opts = settings(theme.value, fonts, paperPreset("A5")).layout;
    const result = arrangeForPaper(
      graph,
      { ...opts, paperFold: "auto" },
      measure,
    );
    expect(result.fold?.style).toBe("return");
    expect(result.width).toBeLessThanOrEqual(opts.paperWidth);
    expect(result.height).toBeLessThanOrEqual(opts.paperHeight);
    expect(geometryIssues(result)).toEqual([]);
    for (const node of result.nodes) {
      const original = graph.nodes.find((n) => n.id === node.id);
      expect(node.label.lines.join("")).toBe(original?.label ?? "");
      expect(node.shape).toBe(
        original?.shape === "rounded" ? "rounded" : "rect",
      );
      expect(node.parent).toBe(original?.parentId ?? undefined);
    }
    expect(result.edges.map((e) => [e.id, e.start, e.end])).toEqual(
      graph.edges.map((e) => [e.id, e.start ?? "", e.end ?? ""]),
    );
    if (kind === "nested")
      expect(result.groups.find((g) => g.id === "checks")?.parent).toBe(
        "release",
      );
    if (kind === "review")
      expect(result.edges.at(-1)).toMatchObject({
        id: "again",
        stroke: "dotted",
        arrowEnd: "arrow_point",
      });
    const ordinary = arrangeForPaper(
      graph,
      { ...opts, paperFold: "off" },
      measure,
    );
    expect(ordinary.fold).toBeUndefined();
    expect(ordinary.nodes).toHaveLength(result.nodes.length);
  });
}

test("A4 keeps the labels on parallel verification edges without squeezing each node to single glyphs", () => {
  const base = manuscript("RL");
  const nodes = base.nodes
    .filter((n) => /^n(?:[0-9]|1[01])$/.test(n.id))
    .map((n) => ({ ...n, parentId: undefined, shape: "rect", cssStyles: [] }));
  const edges: OfficialGraph["edges"] = [];
  for (let i = 0; i < 11; i++)
    edges.push({
      id: `main${i}`,
      start: `n${i}`,
      end: `n${i + 1}`,
      arrowTypeEnd: "arrow_point",
    });
  for (const i of [1, 6]) {
    edges.push({
      id: `check${i}`,
      start: `n${i}`,
      end: `n${i + 1}`,
      label: "照合",
      arrowTypeStart: "arrow_circle",
      arrowTypeEnd: "arrow_circle",
    });
    edges.push({
      id: `audit${i}`,
      start: `n${i}`,
      end: `n${i + 2}`,
      label: "確認",
      arrowTypeStart: "arrow_cross",
      arrowTypeEnd: "arrow_cross",
    });
  }
  const opts = settings(theme.value, fonts, paperPreset("A4")).layout;
  const layout = arrangeForPaper(
    { direction: "RL", nodes, edges },
    { ...opts, paperFold: "auto" },
    measure,
  );
  expect(geometryIssues(layout)).toEqual([]);
  expect(layout.width).toBeLessThanOrEqual(opts.paperWidth);
  const cramped = layout.nodes.filter(
    (n) =>
      n.label.lines.length >= 3 &&
      n.label.lines.filter((s) => Array.from(s.trim()).length === 1).length >=
        n.label.lines.length / 2,
  );
  expect(cramped).toHaveLength(0);
  expect(
    layout.edges.filter(
      (e) =>
        e.arrowStart === "arrow_cross" && e.label?.lines.join("") === "確認",
    ),
  ).toHaveLength(2);
  expect(
    layout.edges.filter(
      (e) =>
        e.arrowStart === "arrow_circle" && e.label?.lines.join("") === "照合",
    ),
  ).toHaveLength(2);
});
