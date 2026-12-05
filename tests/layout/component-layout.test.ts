import { expect, test } from "bun:test";
import { geometryIssues } from "../../src/layout/geometry";
import { arrangeForPaper } from "../../src/layout/plugin";
import type { Direction, OfficialGraph } from "../../src/layout/types";
import { options } from "./settings";

const width = (text: string, face: { size: number }) =>
  text.length * face.size * 0.72;
const paper = {
  ...options,
  paperWidth: 446,
  paperHeight: 400,
  paperFold: "auto" as const,
};
function manuscript(direction: Direction): OfficialGraph {
  return {
    direction,
    nodes: [
      { id: "root", isGroup: true, label: "本部" },
      { id: "child", isGroup: true, parentId: "root", label: "受注" },
      { id: "in", label: "入力", parentId: "child" },
      { id: "out", label: "出力", parentId: "child" },
      { id: "client", label: "外部入口" },
      ...Array.from({ length: 14 }, (_, i) => ({
        id: `d${i}`,
        label: `独立部門${i}`,
      })),
    ],
    edges: [
      { id: "a", start: "client", end: "in", arrowTypeEnd: "arrow_point" },
      { id: "b", start: "in", end: "out", arrowTypeEnd: "arrow_point" },
    ],
  };
}
for (const direction of ["TB", "BT", "LR", "RL"] as const) {
  test(`disconnected ${direction} components retain every parent and cross-frame edge in both reading styles`, () => {
    const data = manuscript(direction);
    const result = arrangeForPaper(data, paper, width);
    const alternate = arrangeForPaper(
      data,
      { ...paper, paperFoldStyle: "snake" },
      width,
    );
    for (const [index, layout] of [result, alternate].entries()) {
      expect(layout.componentArrangement).toMatchObject({
        components: 15,
        style: index ? "snake" : "return",
      });
      expect(layout.width).toBeLessThanOrEqual(paper.paperWidth);
      expect(layout.height).toBeLessThanOrEqual(paper.paperHeight);
      expect(geometryIssues(layout)).toEqual([]);
      expect(layout.groups.find((g) => g.id === "child")?.parent).toBe("root");
      expect(layout.nodes.find((n) => n.id === "in")?.parent).toBe("child");
      expect(
        layout.nodes.find((n) => n.id === "client")?.parent,
      ).toBeUndefined();
      expect(
        data.edges.map((e) => [e.id, e.start, e.end, e.arrowTypeEnd]),
      ).toEqual(layout.edges.map((e) => [e.id, e.start, e.end, e.arrowEnd]));
    }
    const secondLaneOrder = (layout: typeof result) => {
      const a = layout.nodes.find((n) => n.id === "d0");
      const b = layout.nodes.find((n) => n.id === "d1");
      if (!a || !b) throw Error("独立した部門が欠落しています");
      return Math.sign(
        layout.componentArrangement?.axis === "columns" ? b.y - a.y : b.x - a.x,
      );
    };
    expect(secondLaneOrder(result)).not.toBe(0);
    expect(secondLaneOrder(alternate)).toBe(-secondLaneOrder(result));
  });
}
