import { expect, test } from "bun:test";
import { validateSource } from "../../src/engines/source";
import { center, geometryIssues } from "../../src/layout/geometry";
import { arrangeForPaper } from "../../src/layout/plugin";
import type { OfficialGraph, PlacedNode, Point } from "../../src/layout/types";
import { options } from "./settings";

const measure = (s: string, f: { size: number }) =>
  Array.from(s).length * f.size * 0.6;
const directions = ["TB", "BT", "LR", "RL"] as const;

function outline(n: PlacedNode): Point[] {
  const slant = Math.min(n.height / 4, n.width / 6),
    middle = n.y + n.height / 2,
    right = n.x + n.width,
    bottom = n.y + n.height;
  return [
    { x: n.x + slant, y: n.y },
    { x: right - slant, y: n.y },
    { x: right, y: middle },
    { x: right - slant, y: bottom },
    { x: n.x + slant, y: bottom },
    { x: n.x, y: middle },
  ];
}
function distanceToOutline(p: Point, n: PlacedNode) {
  const corners = outline(n);
  return Math.min(
    ...corners.map((a, i) => {
      const b = corners[(i + 1) % corners.length],
        dx = b.x - a.x,
        dy = b.y - a.y;
      const t = ((p.x - a.x) * dx + (p.y - a.y) * dy) / (dx * dx + dy * dy);
      const along = Math.max(0, Math.min(1, t));
      return Math.hypot(p.x - a.x - along * dx, p.y - a.y - along * dy);
    }),
  );
}
function inside(p: Point, n: PlacedNode) {
  const c = center(n),
    slant = Math.min(n.height / 4, n.width / 6);
  const y = Math.abs(p.y - c.y);
  return (
    y <= n.height / 2 &&
    Math.abs(p.x - c.x) <= n.width / 2 - (slant * y) / (n.height / 2)
  );
}
function around(incoming: number, outgoing: number, returning = 0) {
  const peers = (prefix: string, count: number) =>
    Array.from({ length: count }, (_, i) => `${prefix}${i}`);
  const before = peers("in", incoming),
    after = peers("out", outgoing);
  const pairs = [
    ...before.map((id) => [id, "hex"]),
    ...after.map((id) => ["hex", id]),
    ...after.slice(0, returning).map((id) => [id, "hex"]),
  ];
  return {
    nodes: [
      ...before.map((id) => ({ id })),
      { id: "hex", shape: "hexagon", label: "Prepare the pages" },
      ...after.map((id) => ({ id })),
    ],
    edges: pairs.map(([start, end], i) => ({
      id: `e${i}`,
      start,
      end,
      arrowTypeEnd: "arrow_point",
    })),
  };
}

for (const direction of directions)
  test(`${direction}: a hexagon takes up to six edges on its own outline`, () => {
    for (const [incoming, outgoing, returning] of [
      [0, 0, 0],
      [1, 1, 0],
      [0, 3, 0],
      [3, 0, 0],
      [1, 2, 0],
      [2, 2, 0],
      [1, 3, 1],
      [2, 3, 0],
      [3, 3, 0],
      [0, 6, 0],
      [6, 0, 0],
      [1, 3, 2],
    ]) {
      const chart = arrangeForPaper(
        { direction, ...around(incoming, outgoing, returning) },
        options,
        measure,
      );
      expect(geometryIssues(chart)).toEqual([]);
      const hex = chart.nodes.find((n) => n.id === "hex");
      if (!hex) throw Error("hexagon missing");
      expect(hex.shape).toBe("hexagon");
      expect(chart.edges).toHaveLength(incoming + outgoing + returning);
      const ends = chart.edges.map((edge) =>
        edge.start === "hex" ? edge.points[0] : edge.points.at(-1),
      );
      for (const [i, end] of ends.entries()) {
        if (!end) throw Error("edge without points");
        expect(distanceToOutline(end, hex)).toBeLessThan(0.001);
        for (const other of ends.slice(0, i))
          expect(
            Math.hypot(end.x - (other?.x ?? 0), end.y - (other?.y ?? 0)),
          ).toBeGreaterThanOrEqual(chart.markerSize);
      }
      for (const edge of chart.edges)
        for (const p of edge.points.slice(1, -1))
          expect(inside(p, hex)).toBe(false);
    }
  });

test("every label row stays inside the slanted sides, however it wraps", () => {
  for (const label of [
    "OK",
    "Prepare the pages for the printer",
    "One<br/>Two<br/>Three<br/>Four<br/>Five",
    "校正の確認<br/>版の準備",
  ])
    for (const paperWidth of [60, 110, 200, 446]) {
      const [hex] = arrangeForPaper(
        { nodes: [{ id: "hex", shape: "hexagon", label }], edges: [] },
        { ...options, paperWidth },
        measure,
      ).nodes;
      expect(hex.width).toBeLessThanOrEqual(paperWidth);
      const c = center(hex);
      const corner = {
        x: c.x + hex.label.width / 2 + options.paddingX - 0.001,
        y: c.y + hex.label.height / 2,
      };
      expect(inside(corner, hex)).toBe(true);
    }
});

test("a hexagon with a heavy rule keeps markers outside its paint", () => {
  for (const direction of directions) {
    const graph = around(2, 3);
    const chart = arrangeForPaper(
      {
        direction,
        nodes: graph.nodes.map((n) =>
          n.id === "hex" ? { ...n, cssStyles: ["stroke-width:8px"] } : n,
        ),
        edges: graph.edges.map((edge) => ({
          ...edge,
          arrowTypeStart: "arrow_circle",
        })),
      },
      options,
      measure,
    );
    expect(geometryIssues(chart)).toEqual([]);
    const hex = chart.nodes.find((n) => n.id === "hex");
    if (!hex) throw Error("hexagon missing");
    for (const edge of chart.edges) {
      const end = edge.start === "hex" ? edge.points[0] : edge.points.at(-1);
      if (!end) throw Error("edge without points");
      expect(inside(end, hex)).toBe(false);
      // Half the rule beside a slanted side, its miter at the point.
      expect(distanceToOutline(end, hex)).toBeGreaterThan(3.999);
      expect(distanceToOutline(end, hex)).toBeLessThan(4.5);
    }
  }
});

/** The parser of the bundled Mermaid, kept away from the globals of the other
 * tests. */
async function bundledMermaid() {
  const url = new URL(
    "../../comparison/vendor/mermaid-12.2.0.min.js",
    import.meta.url,
  );
  const code = await Bun.file(url).text(),
    name = "__esbuild_esm_mermaid_nm";
  const scope = Object.create(globalThis);
  new Function(
    "globalThis",
    code.replace(`var ${name};`, `var ${name} = globalThis.${name} = {};`),
  )(scope);
  scope.mermaid.initialize({ startOnLoad: false });
  return async (source: string): Promise<OfficialGraph> => {
    const diagram = await scope.mermaid.mermaidAPI.getDiagramFromText(source);
    return { ...diagram.db.getData(), direction: diagram.db.getDirection() };
  };
}

test("六角形は、Mermaidのどの名前で書いても同じ形になる", async () => {
  const parse = await bundledMermaid();
  const drawn = [];
  for (const name of ["hexagon", "hex", "prepare"]) {
    const source = `flowchart LR\n  A@{ shape: ${name} } --> B`;
    expect(() => validateSource(source)).not.toThrow();
    const graph = await parse(source);
    expect(graph.nodes[0].shape).toBe(name);
    const { nodes, edges } = arrangeForPaper(graph, options, measure);
    expect(nodes[0].shape).toBe("hexagon");
    drawn.push({ nodes, points: edges.map((edge) => edge.points) });
  }
  expect(drawn[1]).toEqual(drawn[0]);
  expect(drawn[2]).toEqual(drawn[0]);
});

test("六角形のほかの属性付きノードは、原稿の検査で断る", () => {
  for (const data of [
    "shape: trapezoid",
    'shape: hex, label: "**A**"',
    'shape: "hex"',
    // Mermaid draws a rectangle for these, or cannot read them.
    "shape:hex",
    "shape:\u00a0hex",
    "shape:<br/> hex",
    "shape: he<br/>x",
    'shape: hex, img: "https://example.com"',
    "shape: hexa",
    "animate: true",
  ])
    expect(() =>
      validateSource(`flowchart LR\n  A@{ ${data} } --> B`),
    ).toThrow();
});
