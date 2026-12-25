import { expect, test } from "bun:test";
import { makeMeasuredGraph, placeGraph } from "../../src/layout";
import { nodeStrokeExtents } from "../../src/layout/rhythm";
import { options } from "./settings";

for (const direction of ["TB", "BT", "LR", "RL"] as const) {
  for (const shape of [
    "rect",
    "rounded",
    "stadium",
    "circle",
    "diamond",
    "hexagon",
  ] as const) {
    test(`${direction} / ${shape} の太い輪郭で両端の記号と進入距離が見える`, () => {
      const input = {
        direction,
        nodes: ["A", "B"].map((id) => ({
          id,
          label: "確認",
          shape,
          cssStyles: ["stroke-width:16px"],
        })),
        edges: [
          {
            id: "ab",
            start: "A",
            end: "B",
            arrowTypeStart: "arrow_circle",
            arrowTypeEnd: "arrow_point",
          },
        ],
      };
      const graph = makeMeasuredGraph(
        input,
        options,
        (s, f) => s.length * f.size,
      );
      const layout = placeGraph(graph, options);
      const edge = layout.edges[0];
      const flat = direction === "LR" || direction === "RL";
      const axis = flat ? "x" : "y";
      const sign = direction === "TB" || direction === "LR" ? 1 : -1;
      for (const start of [true, false]) {
        const node = layout.nodes.find((n) => n.id === (start ? "A" : "B"));
        if (!node) throw Error("接続先がありません");
        const outward = start ? sign : -sign;
        const length = flat ? node.width : node.height;
        const expected =
          node[axis] +
          length / 2 +
          outward * (length / 2 + nodeStrokeExtents(node)[axis]);
        const tip = start
          ? edge.points[0]
          : edge.points[edge.points.length - 1];
        expect(tip[axis]).toBeCloseTo(expected, 5);
      }
      expect(edge.points.length).toBe(2);
      const visible = Math.abs(edge.points[0][axis] - edge.points[1][axis]);
      expect(visible).toBeGreaterThanOrEqual(layout.markerSize * 2);
    });
  }
}

test("原稿で罫を太くした箱の中でも、罫の内側に日本語ラベルの余白が残る", () => {
  for (const shape of [
    "rect",
    "rounded",
    "stadium",
    "circle",
    "diamond",
  ] as const) {
    const {
      nodes: [n],
    } = makeMeasuredGraph(
      {
        nodes: [
          {
            id: "B",
            label: "確定する",
            shape,
            cssStyles: ["stroke-width:16px"],
          },
        ],
        edges: [],
      },
      options,
      (s, f) => s.length * f.size,
    );
    // Signed geometric distance from the furthest text-box corner to the
    // centreline of the shape's nearest boundary, before subtracting its ink.
    const x = n.label.width / 2,
      y = n.label.height / 2;
    let distance = Math.min(n.width / 2 - x, n.height / 2 - y);
    if (shape === "circle") distance = n.width / 2 - Math.hypot(x, y);
    if (shape === "diamond")
      distance =
        (1 - (2 * x) / n.width - (2 * y) / n.height) /
        Math.hypot(2 / n.width, 2 / n.height);
    if (shape === "stadium")
      distance =
        n.height / 2 - Math.hypot(Math.max(0, x - (n.width - n.height) / 2), y);
    expect(distance - n.paint.strokeWidth / 2).toBeGreaterThanOrEqual(2);
  }
});

test("戻り辺を出すノードの隣に16pxの箱が並んでも、両者の間を配線できる", () => {
  for (const direction of ["TB", "BT", "LR", "RL"]) {
    const pairs = [
      ["A", "B"],
      ["A", "C"],
      ["B", "D"],
      ["C", "D"],
      ["B", "A"],
    ];
    const graph = makeMeasuredGraph(
      {
        direction,
        nodes: ["A", "B", "C", "D"].map((id) => ({
          id,
          label: id === "C" ? "寸法検査" : "確認",
          cssStyles: id === "C" ? ["stroke-width:16px"] : [],
        })),
        edges: pairs.map(([start, end], i) => ({
          id: `e${i}`,
          start,
          end,
          arrowTypeEnd: "arrow_point",
        })),
      },
      options,
      (s, f) => s.length * f.size,
    );
    const layout = placeGraph(graph, options);
    expect(layout.edges.map((e) => [e.start, e.end])).toEqual(pairs);
    expect(layout.width).toBeLessThanOrEqual(options.paperWidth);
    expect(layout.height).toBeLessThanOrEqual(options.paperHeight);
  }
});

test("横長のひし形の斜辺では始端・終端の記号全体と接続線を残す", () => {
  for (const direction of ["LR", "RL"])
    for (const start of [true, false])
      for (const marker of [
        "arrow_point",
        "arrow_circle",
        "arrow_cross",
      ] as const) {
        const graph = makeMeasuredGraph(
          {
            direction,
            nodes: [
              { id: "gate", shape: "diamond", label: "受付を閉じる" },
              { id: "a" },
              { id: "b" },
            ],
            edges: ["a", "b"].map((id) => ({
              id,
              start: start ? "gate" : id,
              end: start ? id : "gate",
              arrowTypeStart: start ? marker : "none",
              arrowTypeEnd: start ? "none" : marker,
            })),
          },
          options,
          (s, f) => s.length * f.size,
        );
        const layout = placeGraph(graph, options);
        const gate = layout.nodes.find((n) => n.id === "gate");
        if (!gate) throw Error("判断ノードがありません");
        const { width, height } = gate;
        const cx = gate.x + width / 2,
          cy = gate.y + height / 2;
        function normalDistance(x: number, y: number) {
          return (
            ((2 * Math.abs(x - cx)) / width +
              (2 * Math.abs(y - cy)) / height -
              1) /
            Math.hypot(2 / width, 2 / height)
          );
        }
        for (const e of layout.edges) {
          const points = start ? e.points : [...e.points].reverse();
          const [tip, inner] = points,
            sign = Math.sign(inner.x - tip.x);
          const inset = (start ? e.startMarkerInset : e.endMarkerInset) ?? 0;
          expect(inset).toBeGreaterThan(0);
          expect(normalDistance(tip.x, tip.y)).toBeCloseTo(0, 6);
          expect(Math.abs(inner.x - tip.x) - inset).toBeGreaterThanOrEqual(
            layout.markerSize,
          );
          for (const t of [0.25, 0.5, 0.8, 0.95]) {
            const lateral =
              marker === "arrow_point"
                ? t / 2
                : marker === "arrow_circle"
                  ? Math.sqrt(t * (1 - t)) * 0.85
                  : Math.abs(0.5 - t) * 0.85;
            for (const side of [-1, 1])
              expect(
                normalDistance(
                  tip.x + sign * (inset + t * layout.markerSize),
                  tip.y + side * lateral * layout.markerSize,
                ),
              ).toBeGreaterThanOrEqual(gate.paint.strokeWidth / 2 - 0.01);
          }
        }
      }
});
