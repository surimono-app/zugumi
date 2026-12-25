import { expect, test } from "bun:test";
import { separateFoldedBranchCaption } from "../../src/layout/folded-branch-caption";
import type {
  PaperLayoutOptions,
  PlacedEdge,
  PlacedNode,
  PrintLayout,
} from "../../src/layout/types";
import { options } from "./settings";

const paper: PaperLayoutOptions = {
  ...options,
  paperFold: "auto",
  fitPolicy: {
    mode: "auto",
    ptPerPx: 0.75,
    minBodyPt: 8,
    minEdgePt: 7,
    lockPadding: false,
    paginateHeight: false,
  },
};

function placedNode(
  id: string,
  x: number,
  y: number,
  width: number,
  height: number,
  shape: PlacedNode["shape"] = "rect",
): PlacedNode {
  return {
    id,
    x,
    y,
    width,
    height,
    shape,
    label: {
      lines: [id],
      width: 12,
      height: 12,
      lineHeight: 12,
      font: options.node,
    },
    paint: {
      fill: "#fff",
      color: "#111",
      stroke: "#222",
      strokeWidth: options.strokeWidth,
    },
  };
}

function layout(): PrintLayout {
  const nodes = [
    placedNode("choice", 0, 0, 70, 20, "diamond"),
    placedNode("submit", 17, 90, 38, 22),
    placedNode("revise", 38, 64, 36, 14),
  ];
  const [solid, dotted]: PlacedEdge[] = [
    {
      id: "yes",
      start: "choice",
      end: "submit",
      stroke: "normal",
      arrowStart: "none",
      arrowEnd: "arrow_point",
      minLength: 1,
      label: {
        lines: ["Go ahead"],
        width: 12,
        height: 12,
        lineHeight: 12,
        font: options.edge,
      },
      labelBox: { x: 5, y: 43, width: 14, height: 15 },
      points: [
        { x: 26, y: 17.4 },
        { x: 26, y: 35 },
        { x: 12, y: 35 },
        { x: 12, y: 82 },
        { x: 26, y: 82 },
        { x: 26, y: 90 },
      ],
    },
    {
      id: "rework",
      start: "choice",
      end: "revise",
      stroke: "dotted",
      arrowStart: "none",
      arrowEnd: "arrow_point",
      minLength: 1,
      label: {
        lines: ["Revise"],
        width: 40,
        height: 12,
        lineHeight: 12,
        font: options.edge,
      },
      labelBox: { x: 25, y: 37.6, width: 53, height: 15 },
      points: [
        { x: 52, y: 15.1 },
        { x: 52, y: 64 },
      ],
    },
  ];
  return {
    direction: "TB",
    height: 140,
    width: 180,
    markerSize: 5,
    groups: [],
    fold: {
      axis: "columns",
      style: "return",
      lanes: 2,
      branchBlocks: 1,
      cycleBlocks: 0,
    },
    printFit: {
      strategy: "original",
      fits: true,
      candidates: 1,
      trials: [],
      bodyPt: 9,
      score: 0,
      crossings: 0,
      contacts: 0,
      bends: 4,
      detours: 0,
      lanes: 2,
      wordSplits: 0,
      latinSplits: 0,
      smallestTextPt: 7.5,
      crampedNodes: 0,
      singleGlyphLines: 0,
      overviewScale: 1,
      shortApproaches: 0,
      scoreParts: {
        overflow: 0,
        typography: 0,
        wrapping: 0,
        routing: 0,
        proportions: 0,
        turns: 0,
      },
    },
    nodes,
    edges: [solid, dotted],
  };
}
test("moves only the unoccupied interior elbow and leaves input intact", () => {
  const start = layout();
  const before = structuredClone(start);
  const after = separateFoldedBranchCaption(start, paper);
  const expected = structuredClone(start);
  expected.edges[0].points[1].y -= 3;
  expected.edges[0].points[2].y -= 3;
  expect(after).toEqual(expected);
  expect(start).toEqual(before);
  expect(after.edges[1]).toBe(start.edges[1]);
});
test("keeps the old curve when an unrelated node has ink in the swept strip", () => {
  const start = layout();
  start.nodes.push(placedNode("unrelated", 16, 32.1, 4, 0.8));
  expect(separateFoldedBranchCaption(start, paper)).toBe(start);
});
test("keeps the route when an unrelated shaft is in the swept strip", () => {
  const start = layout();
  start.edges.push({
    id: "unrelated",
    start: "aux01",
    end: "aux02",
    stroke: "thick",
    points: [
      { x: 16, y: 32.1 },
      { x: 20, y: 32.1 },
    ],
    minLength: 1,
    arrowStart: "none",
    arrowEnd: "none",
  });
  expect(separateFoldedBranchCaption(start, paper)).toBe(start);
});
test("does not shorten an already short departure or change a labelled sibling", () => {
  const start = layout();
  start.edges[0].points[0].y = 29;
  expect(separateFoldedBranchCaption(start, paper)).toBe(start);
  const next = layout();
  const caption = next.edges[1].labelBox;
  if (!caption) throw new Error("Missing test caption");
  caption.y = 40;
  expect(separateFoldedBranchCaption(next, paper)).toBe(next);
});
test("preserves explicit lane counts and fixed fit", () => {
  const start = layout();
  expect(
    separateFoldedBranchCaption(start, { ...paper, paperFoldLanes: 2 }),
  ).toBe(start);
  if (!paper.fitPolicy) throw new Error("Missing fit test policy");
  expect(
    separateFoldedBranchCaption(start, {
      ...paper,
      fitPolicy: { ...paper.fitPolicy, mode: "fixed" },
    }),
  ).toBe(start);
});

test.each([
  ["old stroke reaches inside the sibling caption", 24.65],
  ["old stroke touches the sibling caption", 24.5],
  ["unchanged side leg remains the actual closest ink", 23.8],
] as const)("keeps the route when the %s", (_reason, railX) => {
  const start = layout();
  start.markerSize = 5.5;
  start.edges[0].points[2].x = railX;
  start.edges[0].points[3].x = railX;
  const before = structuredClone(start);
  const original = separateFoldedBranchCaption(start, {
    ...paper,
    strokeWidth: 1,
  });
  expect(original).toBe(start);
  expect(start).toEqual(before);
});

test("leaves a near-orthogonal shaft alone instead of assuming its axis", () => {
  const start = layout();
  start.edges[0].points[2].y += 0.0005;
  expect(separateFoldedBranchCaption(start, paper)).toBe(start);
});
