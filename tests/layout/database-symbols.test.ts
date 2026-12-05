import { expect, test } from "bun:test";
import { geometryIssues } from "../../src/layout/geometry";
import { arrangeForPaper } from "../../src/layout/plugin";
import type { Direction } from "../../src/layout/types";
import { options } from "./settings";

const measure = (s: string, f: { size: number }) =>
  Array.from(s).length * f.size;
for (const direction of ["TB", "BT", "LR", "RL"] as const) {
  test(`database caps and predefined process rails leave the label and attachment points clear in ${direction}`, () => {
    const pairs = [
      ["inA", "db"],
      ["inB", "db"],
      ["db", "compute"],
      ["db", "out"],
    ];
    const graph = {
      direction: direction as Direction,
      nodes: [
        { id: "inA" },
        { id: "inB" },
        {
          id: "db",
          shape: "cylinder",
          label: "長い売上台帳の項目名<br/>版別に記録",
        },
        { id: "compute", shape: "subroutine", label: "日次を集計" },
        { id: "out" },
      ],
      edges: pairs.map(([start, end], i) => ({
        id: `r${i}`,
        start,
        end,
        arrowTypeEnd: "arrow_point",
      })),
    };
    const chart = arrangeForPaper(graph, options, measure);
    expect(geometryIssues(chart)).toEqual([]);
    const db = chart.nodes.find((n) => n.id === "db"),
      proc = chart.nodes.find((n) => n.id === "compute");
    if (!db || !proc) throw Error("図形がありません");
    expect(db.shape).toBe("cylinder");
    expect(proc.shape).toBe("subroutine");
    expect(db.label.lines).toContain("版別に記録");
    expect(db.height - db.label.height).toBeGreaterThan(
      3 * db.label.font.size * 0.48,
    );
    expect(proc.width - proc.label.width).toBeGreaterThan(
      2 * options.paddingX + 6,
    );
    const cx = db.x + db.width / 2,
      cy = db.y + db.height / 2,
      cap = db.label.font.size * 0.48;
    for (const edge of chart.edges) {
      const p =
        edge.start === "db"
          ? edge.points[0]
          : edge.points[edge.points.length - 1];
      if (direction === "TB" || direction === "BT") {
        const dy =
          db.height / 2 -
          cap +
          cap * Math.sqrt(1 - ((p.x - cx) / (db.width / 2)) ** 2);
        expect(Math.abs(p.y - cy)).toBeCloseTo(dy, 4);
      } else expect(Math.abs(p.x - cx)).toBeCloseTo(db.width / 2, 4);
    }
  });
}

test("a heavy database rule still leaves a visible lid and a full line of text", () => {
  const chart = arrangeForPaper(
    {
      nodes: [
        {
          id: "db",
          shape: "cylinder",
          label: "台帳",
          cssStyles: ["stroke-width:16px"],
        },
      ],
      edges: [],
    },
    options,
    measure,
  );
  const n = chart.nodes[0],
    cap = 16 * 0.85;
  expect(n.height - n.label.height).toBeGreaterThanOrEqual(3 * cap + 16);
  expect(2 * cap - 16).toBeGreaterThan(0);
  expect(geometryIssues(chart)).toEqual([]);
});
