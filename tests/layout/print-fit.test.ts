import { expect, test } from "bun:test";
import { geometryIssues } from "../../src/layout/geometry";
import { arrangeForPaper } from "../../src/layout/plugin";
import { typePenalty } from "../../src/layout/print-fit";
import type { OfficialGraph, PaperLayoutOptions } from "../../src/layout/types";
import { options } from "./settings";

const charWidth = (text: string, font: { size: number }) =>
  Array.from(text).length * font.size * 0.72;
const graph: OfficialGraph = {
  direction: "TB",
  nodes: Array.from({ length: 12 }, (_, i) => ({
    id: `n${i}`,
    label: "工程" + (i + 1),
  })),
  edges: Array.from({ length: 11 }, (_, i) => ({
    id: `e${i}`,
    start: `n${i}`,
    end: `n${i + 1}`,
    arrowTypeEnd: "arrow_point",
  })),
};
const auto: PaperLayoutOptions = {
  ...options,
  fitPolicy: {
    mode: "auto",
    ptPerPx: 0.75,
    minBodyPt: 8,
    minEdgePt: 7.5,
    lockPadding: false,
    paginateHeight: false,
  },
};
test("physical type score has a comfortable middle and a steeper small-type penalty", () => {
  expect(typePenalty(6)).toBeGreaterThan(typePenalty(14));
  expect(typePenalty(14)).toBeGreaterThan(typePenalty(10));
  expect(typePenalty(9)).toBe(typePenalty(11));
});
test("both paper axes govern the selected size, with an early exit for a clean full-size drawing", () => {
  const original = arrangeForPaper(graph, auto, charWidth);
  expect(original.printFit?.candidates).toBe(1);
  const shorter = { ...auto, paperHeight: original.height * 0.92 };
  const fixed = arrangeForPaper(
    graph,
    { ...shorter, fitPolicy: { ...auto.fitPolicy!, mode: "fixed" } },
    charWidth,
  );
  const adapted = arrangeForPaper(graph, shorter, charWidth);
  expect(adapted.printFit?.fits).toBe(true);
  expect(adapted.height).toBeLessThanOrEqual(shorter.paperHeight);
  expect(adapted.printFit!.bodyPt).toBeGreaterThanOrEqual(8);
  expect(adapted.nodes.map((n) => n.id)).toEqual(fixed.nodes.map((n) => n.id));
  expect(geometryIssues(adapted)).toEqual([]);
});
test("large and small theme sizes can approach the reading band while fixed author sizes are preserved", () => {
  const raw = {
    nodes: [
      { id: "a", label: "原稿" },
      { id: "b", label: "確認", cssStyles: ["font-size:16px"] },
      { id: "c", label: "校正" },
    ],
    edges: [],
  };
  for (const size of [9, 24]) {
    const paper = { ...auto, node: { ...auto.node, size } };
    const fixed = arrangeForPaper(
      raw,
      { ...paper, fitPolicy: { ...auto.fitPolicy!, mode: "fixed" } },
      charWidth,
    );
    const best = arrangeForPaper(raw, paper, charWidth);
    expect(best.printFit!.score).toBeLessThan(fixed.printFit!.score);
    expect(best.printFit!.bodyPt).toBeCloseTo(10, 2);
    expect(best.nodes.find((n) => n.id === "b")?.label.font.size).toBe(16);
  }
});
test("host pagination and explicit paper-fit fixed keep the original geometry", () => {
  const small = { ...auto, paperHeight: 100 };
  const host = arrangeForPaper(
    graph,
    { ...small, fitPolicy: { ...auto.fitPolicy!, paginateHeight: true } },
    charWidth,
  );
  expect(host.printFit?.fits).toBe(false);
  expect(host.printFit?.candidates).toBe(1);
  expect(host.printFit?.bodyPt).toBe(9);
});

test("a printable upright chart still tries to honor its requested two columns", () => {
  const six = {
    direction: "TB",
    nodes: graph.nodes
      .slice(0, 6)
      .map((n, i) => ({ ...n, label: `工程 ${i}` })),
    edges: graph.edges.slice(0, 5),
  };
  const paper: PaperLayoutOptions = {
    ...auto,
    paperWidth: 112,
    paperHeight: 194,
    paperFold: "branches",
    paperFoldStyle: "return",
    paperFoldLanes: 2,
  };
  const fixed = arrangeForPaper(
    six,
    { ...paper, fitPolicy: { ...paper.fitPolicy!, mode: "fixed" } },
    charWidth,
  );
  expect(fixed.printFit?.fits).toBe(true);
  expect(fixed.fold).toBeUndefined();
  const chosen = arrangeForPaper(six, paper, charWidth);
  expect(chosen.fold?.lanes).toBe(2);
  expect(chosen.printFit?.fits).toBe(true);
  expect(geometryIssues(chosen)).toEqual([]);
});

test("auto can keep a long service identifier together; explicit breaks need no repair", () => {
  const name = "SynchronizeDistributedTransactionState";
  const paper: PaperLayoutOptions = {
    ...auto,
    paperWidth: 446,
    paperHeight: 680,
  };
  const identifier = { nodes: [{ id: "service", label: name }], edges: [] };
  const manual = arrangeForPaper(
    identifier,
    { ...paper, fitPolicy: { ...paper.fitPolicy!, mode: "fixed" } },
    charWidth,
  );
  expect(manual.nodes[0].label.lines.length).toBeGreaterThan(1);
  const better = arrangeForPaper(identifier, paper, charWidth);
  expect(better.nodes[0].label.lines).toEqual([name]);
  expect(better.printFit?.wordSplits).toBe(0);
  const fit = better.printFit!;
  expect(fit.trials.filter((t) => t.selected)).toHaveLength(1);
  expect(fit.trials.find((t) => t.selected)?.strategy).toBe(fit.strategy);
  expect(Object.values(fit.scoreParts).reduce((a, b) => a + b, 0)).toBeCloseTo(
    fit.score,
    6,
  );
  const breaks = arrangeForPaper(
    { nodes: [{ id: "signed", label: "A<br/>B<br/>C" }], edges: [] },
    paper,
    charWidth,
  );
  expect(breaks.printFit?.wordSplits).toBe(0);
  expect(breaks.printFit?.crampedNodes).toBe(0);
  expect(breaks.printFit?.candidates).toBe(1);
  expect(breaks.nodes[0].label.lines).toEqual(["A", "B", "C"]);
});

test("publisher-required font sizes survive automatic compact trials", () => {
  const paper: PaperLayoutOptions = {
    ...auto,
    node: { ...auto.node, size: 24 },
    fitPolicy: {
      ...auto.fitPolicy!,
      lockedFontSizes: { node: true, edge: false, heading: false },
    },
  };
  const result = arrangeForPaper(
    { nodes: [{ id: "a", label: "必須寸法" }], edges: [] },
    paper,
    charWidth,
  );
  expect(result.printFit?.bodyPt).toBeCloseTo(18, 4);
});

test("an edge label and a group heading may use spare paper width to keep identifiers intact", () => {
  const raw = {
    direction: "TB",
    nodes: [
      {
        id: "work",
        isGroup: true,
        label: "DistributedTransactionCheckpointService",
      },
      { id: "a", label: "受付", parentId: "work" },
      { id: "b", label: "応答", parentId: "work" },
    ],
    edges: [
      {
        id: "event",
        start: "a",
        end: "b",
        arrowTypeEnd: "arrow_point",
        label: "TransactionAlreadyAcknowledged",
      },
    ],
  };
  const fixed = arrangeForPaper(
    raw,
    { ...auto, fitPolicy: { ...auto.fitPolicy!, mode: "fixed" } },
    charWidth,
  );
  expect(fixed.printFit?.wordSplits).toBeGreaterThan(0);
  const chosen = arrangeForPaper(raw, auto, charWidth);
  expect(chosen.printFit?.fits).toBe(true);
  expect(chosen.printFit?.wordSplits).toBe(0);
  expect(chosen.groups[0].label.lines).toEqual([raw.nodes[0].label]);
  expect(chosen.edges[0].label?.lines).toEqual([raw.edges[0].label]);
  expect(geometryIssues(chosen)).toEqual([]);
});

test("independent services use spare height without a shared frame or a synthetic connection", () => {
  const data: OfficialGraph = {
    direction: "TB",
    nodes: Array.from({ length: 12 }, (_, i) => [
      { id: `q${i}`, label: `要求を受け付ける ${i}` },
      { id: `r${i}`, label: `応答を記録する ${i}` },
    ]).flat(),
    edges: Array.from({ length: 12 }, (_, i) => ({
      id: `e${i}`,
      start: `q${i}`,
      end: `r${i}`,
      arrowTypeEnd: "arrow_point",
    })),
  };
  const full = arrangeForPaper(data, { ...auto, paperFold: "off" }, charWidth);
  const chosen = arrangeForPaper(
    data,
    { ...auto, paperFold: "auto" },
    charWidth,
  );
  expect(chosen.printFit?.fits).toBe(true);
  expect(chosen.componentArrangement?.components).toBe(12);
  expect(chosen.printFit?.bodyPt).toBe(9);
  expect(chosen.nodes.map((n) => [n.id, n.label.lines.join("")])).toEqual(
    full.nodes.map((n) => [n.id, n.label.lines.join("")]),
  );
  expect(chosen.edges.map((e) => [e.id, e.start, e.end])).toEqual(
    full.edges.map((e) => [e.id, e.start, e.end]),
  );
  expect(geometryIssues(chosen)).toEqual([]);
  expect(full.componentArrangement).toBeUndefined();
  for (const { points } of chosen.edges)
    expect(points[0].y).toBeLessThan(points.at(-1)!.y);
});

test("limited height can compress the vertical inset and retain 9 pt type", () => {
  const data = {
    direction: "TB",
    nodes: Array.from({ length: 23 }, (_, i) => ({
      id: `n${i}`,
      label: `工程${i + 1}`,
    })),
    edges: Array.from({ length: 22 }, (_, i) => ({
      id: `q${i}`,
      start: `n${i}`,
      end: `n${i + 1}`,
      arrowTypeEnd: "arrow_point",
    })),
  };
  const result = arrangeForPaper(
    data,
    { ...auto, paperWidth: 446, paperHeight: 680, paperFold: "off" },
    charWidth,
  );
  expect(result.printFit?.fits).toBe(true);
  expect(result.printFit?.bodyPt).toBeCloseTo(9, 3);
  expect(result.fold).toBeUndefined();
  expect(geometryIssues(result)).toEqual([]);
});
