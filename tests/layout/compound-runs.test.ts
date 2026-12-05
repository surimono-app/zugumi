import { expect, test } from "bun:test";
import { routingQuality } from "../../src/layout/bypass-lanes";
import { crossesMarker } from "../../src/layout/connected-frames";
import { geometryIssues } from "../../src/layout/geometry";
import { printedInkBounds } from "../../src/layout/place";
import { arrangeForPaper } from "../../src/layout/plugin";
import { serialCombinations } from "../../src/layout/serial-combinations";
import type {
  Direction,
  OfficialGraph,
  OfficialNode,
  PrintFont,
} from "../../src/layout/types";
import { options } from "./settings";

const measure = (s: string, f: PrintFont) =>
  [...s].reduce((n, c) => n + (c.charCodeAt(0) < 128 ? 0.55 : 1) * f.size, 0);

function pipeline(direction: Direction, outside: boolean): OfficialGraph {
  const groups: OfficialNode[] = [
    { id: "pipeline", label: "リリース工程", isGroup: true },
    { id: "ci", label: "変更の検証", parentId: "pipeline", isGroup: true },
    { id: "cd", label: "本番への反映", parentId: "pipeline", isGroup: true },
  ];
  const actions = [
    "変更を取得",
    "依存を解決",
    "形式を確認",
    "静的解析",
    "単体検証",
    "結合検証",
    "署名検査",
    "成果物を保存",
    "対象を選択",
    "設定を照合",
    "移行を承認",
    "段階配信",
    "エラー監視",
    "結果を記録",
    "配信完了",
    "タグを公開",
  ];
  const nodes: OfficialNode[] = actions.map((a, i) => ({
    id: `s${i}`,
    label: `${i + 1} ${a}`,
    parentId: i < 8 ? "ci" : "cd",
  }));
  if (outside)
    nodes.push(
      { id: "webhook", label: "PRを作成" },
      { id: "report", label: "レビューへ通知" },
    );
  const edges: OfficialGraph["edges"] = actions.slice(1).map((_, i) => ({
    id: `e${i}`,
    start: `s${i}`,
    end: `s${i + 1}`,
    arrowTypeEnd: "arrow_point",
  }));
  edges.push({
    id: "reuse",
    start: "s1",
    end: "s14",
    pattern: "dotted",
    label: "署名済",
    arrowTypeEnd: "arrow_point",
  });
  if (outside)
    edges.push(
      { id: "in", start: "webhook", end: "s0", arrowTypeEnd: "arrow_point" },
      { id: "out", start: "s15", end: "report", arrowTypeEnd: "arrow_point" },
    );
  return { direction, nodes: [...groups, ...nodes], edges };
}

function verify(
  result: ReturnType<typeof arrangeForPaper>,
  raw: OfficialGraph,
  width: number,
  height: number,
) {
  expect(geometryIssues(result)).toEqual([]);
  expect(crossesMarker(result, options.strokeWidth)).toBe(false);
  expect(result.width).toBeLessThanOrEqual(width);
  expect(result.height).toBeLessThanOrEqual(height);
  const ink = printedInkBounds(result, options);
  expect(ink.left).toBeGreaterThanOrEqual(-0.001);
  expect(ink.top).toBeGreaterThanOrEqual(-0.001);
  expect(ink.right).toBeLessThanOrEqual(result.width + 0.001);
  expect(ink.bottom).toBeLessThanOrEqual(result.height + 0.001);
  const frames = new Map(result.groups.map((g) => [g.id, g]));
  expect(frames.size).toBe(raw.nodes.filter((n) => n.isGroup).length);
  for (const node of [...result.nodes, ...result.groups]) {
    expect(node.parent).toBe(
      raw.nodes.find((n) => n.id === node.id)?.parentId ?? undefined,
    );
    if (!node.parent) continue;
    const parent = frames.get(node.parent);
    if (!parent) throw Error("親枠がありません");
    expect(node.x).toBeGreaterThan(parent.x);
    expect(node.y).toBeGreaterThan(parent.y);
    expect(node.x + node.width).toBeLessThan(parent.x + parent.width);
    expect(node.y + node.height).toBeLessThan(parent.y + parent.height);
  }
  const common = frames.get("pipeline");
  if (!common) throw Error("リリース枠がありません。");
  for (const edge of result.edges) {
    if (edge.start === "webhook" || edge.end === "report") continue;
    for (const point of edge.points) {
      expect(point.x).toBeGreaterThan(common.x);
      expect(point.x).toBeLessThan(common.x + common.width);
      expect(point.y).toBeGreaterThan(common.y);
      expect(point.y).toBeLessThan(common.y + common.height);
    }
  }
  expect(result.edges.map((e) => [e.id, e.start, e.end, e.arrowEnd])).toEqual(
    raw.edges.map((e) => [
      e.id,
      e.start ?? "",
      e.end ?? "",
      e.arrowTypeEnd ?? "none",
    ]),
  );
  expect(result.edges.find((e) => e.id === "reuse")).toMatchObject({
    stroke: "dotted",
    label: { lines: ["署名済"] },
  });
}

for (const d of ["LR", "RL", "TB", "BT"] as const) {
  test(`${d} nested siblings retain both department frames and one common ancestor in a four-lane proof`, () => {
    const raw = pipeline(d, false);
    const result = arrangeForPaper(
      raw,
      {
        ...options,
        paperWidth: 680,
        paperHeight: 1008,
        paperFold: "branches",
        paperFoldLanes: 4,
      },
      measure,
    );
    expect(result.fold).toMatchObject({ lanes: 4, style: "return" });
    verify(result, raw, 680, 1008);
  });
}

test("unframed PR and notification nodes stay outside the delivery frame", () => {
  const raw = pipeline("RL", true);
  const result = arrangeForPaper(
    raw,
    {
      ...options,
      paperWidth: 680,
      paperHeight: 1008,
      paperFold: "branches",
      paperFoldLanes: 6,
    },
    measure,
  );
  expect(result.fold).toMatchObject({ lanes: 6, style: "return" });
  verify(result, raw, 680, 1008);
});

for (const root of ["TB", "BT", "LR", "RL"] as const) {
  test(`a ${root} frame stacks its two departments in manuscript order, preserving their local reading axis`, () => {
    const flat = root === "TB" || root === "BT";
    const inner = flat ? "RL" : "TB";
    const raw = pipeline(root, false);
    for (const n of raw.nodes)
      if (n.id === "ci" || n.id === "cd") n.dir = inner;
    const result = arrangeForPaper(
      raw,
      {
        ...options,
        paperWidth: 680,
        paperHeight: 1008,
        paperFold: "branches",
        paperFoldLanes: 4,
      },
      measure,
    );
    expect(result.fold).toMatchObject({
      lanes: 4,
      style: "return",
      axis: flat ? "rows" : "columns",
    });
    verify(result, raw, 680, 1008);
    const frames = new Map(result.groups.map((g) => [g.id, g]));
    const ci = frames.get("ci"),
      cd = frames.get("cd");
    if (!ci || !cd) throw Error("部署の枠がありません。");
    if (root === "TB") expect(ci.y + ci.height).toBeLessThan(cd.y);
    if (root === "BT") expect(cd.y + cd.height).toBeLessThan(ci.y);
    if (root === "LR") expect(ci.x + ci.width).toBeLessThan(cd.x);
    if (root === "RL") expect(cd.x + cd.width).toBeLessThan(ci.x);
    // Some valid partitions give the first node a lane of its own. Check
    // every same-lane link, including the first one in each department.
    const byId = new Map(result.nodes.map((n) => [n.id, n]));
    let checked = 0;
    const along = flat ? "x" : "y";
    const cross = flat ? "y" : "x";
    const breadth = flat ? "height" : "width";
    for (const edge of raw.edges) {
      const a = byId.get(edge.start ?? ""),
        b = byId.get(edge.end ?? "");
      if (!a || !b || a.parent !== b.parent) continue;
      if (
        Math.abs(a[cross] + a[breadth] / 2 - b[cross] - b[breadth] / 2) > 0.01
      )
        continue;
      if (flat) expect(a[along]).toBeGreaterThan(b[along]);
      else expect(a[along]).toBeLessThan(b[along]);
      checked++;
    }
    expect(checked).toBeGreaterThanOrEqual(10);
  });
}

test("an exact lane request with many nested release stages prunes partial allocations before routing", () => {
  const groupOptions = Array.from({ length: 16 }, () =>
    [1, 2, 3, 4].map((count) => ({
      ranks: [],
      direction: "LR" as const,
      wrappers: [],
      rows: Array.from({ length: count }, (_, i) => ({
        start: i,
        end: i + 1,
        length: 120 / count,
        breadth: 25,
      })),
    })),
  );
  const candidates = serialCombinations(groupOptions, 40, true, 900, 2000);
  expect(candidates.length).toBeGreaterThan(0);
  expect(candidates.length).toBeLessThanOrEqual(8);
  for (const chosen of candidates)
    expect(chosen.reduce((n, p) => n + p.rows.length, 0)).toBe(40);
  // Smaller products preserve every feasible solution for exact ranking.
  const two = serialCombinations(groupOptions.slice(0, 2), 4, true, 900, 2000);
  expect(
    two.map((rows) => rows.map((r) => r.rows.length).join(",")).sort(),
  ).toEqual(["1,3", "2,2", "3,1"]);
});

test("a circle or cross at the departure port needs a full straight approach too", () => {
  const edge = {
    id: "mark",
    start: "a",
    end: "b",
    stroke: "normal" as const,
    arrowStart: "arrow_cross" as const,
    arrowEnd: "arrow_circle" as const,
    minLength: 1,
    startMarkerInset: 1,
    points: [
      { x: 0, y: 0 },
      { x: 5, y: 0 },
      { x: 5, y: 20 },
      { x: 25, y: 20 },
    ],
  };
  expect(routingQuality([edge], 5).shortApproaches).toBe(1);
  expect(
    routingQuality([{ ...edge, arrowStart: "none" }], 5).shortApproaches,
  ).toBe(0);
});

test("outer enclosures keep their full painted rule within the SVG on a folded sheet", () => {
  const raw = pipeline("RL", false);
  const outer = raw.nodes.find((n) => n.id === "pipeline");
  if (!outer) throw Error("外枠がありません。");
  outer.cssStyles = ["stroke-width:24px"];
  const result = arrangeForPaper(
    raw,
    {
      ...options,
      paperWidth: 680,
      paperHeight: 1008,
      paperFold: "branches",
      paperFoldLanes: 4,
    },
    measure,
  );
  expect(result.fold?.lanes).toBe(4);
  verify(result, raw, 680, 1008);
});
