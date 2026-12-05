import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import specimen from "../fixtures/layout/nested-font-width.json";
import { geometryIssues, makeMeasuredGraph, placeGraph } from "../src/layout";
import { segments, selfIntersects } from "../src/layout/geometry";
import { fitHorizontalText } from "../src/layout/horizontal-fit";
import type {
  OfficialGraph,
  PrintFont,
  PrintLayout,
} from "../src/layout/types";
import { paperPreset } from "../src/paper";
import { settings } from "../src/request";
import { builtinThemes, resolveTheme } from "../src/theme";

const source = specimen as OfficialGraph;
// Intersections are counted between the three-decimal coordinates used by
// stand-alone SVGs; this is independent of the router's scoring predicate.
function countPaths(layout: PrintLayout) {
  const lines = layout.edges.flatMap((e) =>
    segments(
      e.points.map((p) => ({
        x: Number(p.x.toFixed(3)),
        y: Number(p.y.toFixed(3)),
      })),
    ).map(([a, b]) => ({ id: e.id, a, b })),
  );
  let crossings = 0;
  for (const h of lines.filter((s) => s.a.y === s.b.y && s.a.x !== s.b.x)) {
    for (const v of lines.filter((s) => s.a.x === s.b.x && s.a.y !== s.b.y)) {
      if (
        h.id !== v.id &&
        v.a.x > Math.min(h.a.x, h.b.x) + 0.001 &&
        v.a.x < Math.max(h.a.x, h.b.x) - 0.001 &&
        h.a.y > Math.min(v.a.y, v.b.y) + 0.001 &&
        h.a.y < Math.max(v.a.y, v.b.y) - 0.001
      )
        crossings++;
    }
  }
  const bends = layout.edges.reduce(
    (total, e) => total + e.points.length - 2,
    0,
  );
  const selfIntersectingEdges = layout.edges.filter((e) =>
    selfIntersects(e.points),
  ).length;
  const shortArrowApproaches = layout.edges.filter((e) => {
    const [a, b] = e.points.slice(-2);
    return (
      e.arrowEnd !== "none" &&
      e.points.length > 2 &&
      Math.hypot(a.x - b.x, a.y - b.y) < 7
    );
  }).length;
  return { crossings, bends, selfIntersectingEdges, shortArrowApproaches };
}

export function measureRoutes() {
  const theme = resolveTheme(builtinThemes.chohyo);
  if (!theme.ok) throw Error("帳票テーマを解決できません。");
  const family = "Noto Sans CJK JP";
  const fonts = { node: family, edge: family, group: family };
  const rows = [];
  for (const paper of ["A5", "A4"] as const) {
    for (const direction of ["LR", "RL"] as const) {
      const input = { ...source, direction };
      for (const paddingPt of [3, 5, 6]) {
        const resolved = {
          ...theme.value,
          sizes: { ...theme.value.sizes, paddingPt },
        };
        const options = settings(resolved, fonts, paperPreset(paper)).layout;
        // Only the measured advance changes. Actual font sizes and paper dimensions
        // pass through the same physical-unit conversion as renderDiagram.
        for (const advancePx of [
          11.999908447265625, 12, 12.000045776367188, 12.000091552734375,
          12.00018310546875,
        ]) {
          const width = (text: string, font: PrintFont) =>
            Array.from(text).length * advancePx * (font.size / 12);
          const graph = makeMeasuredGraph(input, options, width);
          const natural = placeGraph(graph, options);
          const layout = fitHorizontalText(
            input,
            graph,
            natural,
            options,
            width,
          );
          const score = countPaths(layout);
          const shapes = [...layout.nodes, ...layout.groups];
          const exactContent =
            input.nodes.length === shapes.length &&
            input.nodes.every((n) => {
              const found = shapes.find((item) => item.id === n.id);
              return (
                found &&
                found.parent === (n.parentId ?? undefined) &&
                found.label.lines.join("") === n.label &&
                found.label.font.size === 12 &&
                ("shape" in found
                  ? found.shape === n.shape
                  : found.direction === n.dir)
              );
            });
          const sourceEdges =
            input.edges.length === layout.edges.length &&
            input.edges.every((e, ix) => {
              const found = layout.edges[ix];
              return (
                found.id === e.id &&
                found.start === e.start &&
                found.end === e.end &&
                found.stroke === e.pattern &&
                found.arrowStart === e.arrowTypeStart &&
                found.arrowEnd === e.arrowTypeEnd
              );
            });
          const edge = layout.edges.find(
            (e) => e.start === "N2" && e.end === "N3",
          );
          if (!edge) throw Error("枠をまたぐ接続が失われました。");
          rows.push({
            paper,
            direction,
            paddingPt,
            advancePx,
            crossings: score.crossings,
            bends: score.bends,
            widthPx: layout.width,
            heightPx: layout.height,
            fullSize:
              layout.width <= options.paperWidth &&
              layout.height <= options.paperHeight,
            contentPreserved: !!exactContent && sourceEdges,
            longestLabelLines: Math.max(
              ...shapes.map((item) => item.label.lines.length),
            ),
            textRefit: natural !== layout,
            safetyIssues:
              geometryIssues(layout).length + score.selfIntersectingEdges,
            shortArrowApproaches: score.shortArrowApproaches,
            ...(paper === "A5" &&
            direction === "LR" &&
            paddingPt === 5 &&
            [12, 12.000091552734375].includes(advancePx)
              ? {
                  connector: {
                    id: edge.id,
                    points: edge.points.map((p) => [
                      Number(p.x.toFixed(3)),
                      Number(p.y.toFixed(3)),
                    ]),
                  },
                }
              : {}),
          });
        }
      }
    }
  }
  return rows;
}

if (import.meta.main) {
  const core = readFileSync(new URL("../dist/zugumi.js", import.meta.url));
  const rows = measureRoutes();
  const report = {
    schemaVersion: 1,
    basis:
      "Controlled measurement, not a preference for a system face. The same 6-node, 3-group, 6-edge graph uses five fullwidth-character advances at 12 CSS px. A5/A4, outer LR/RL, and 3/5/6 pt inner padding all use placement scale 1.",
    manuscript: "nested-exit-LR-01",
    reproduction: "bun scripts/check-font-width-routes.ts",
    coreSha256: createHash("sha256").update(core).digest("hex"),
    observations: rows.length,
    rows,
  };
  process.stdout.write(`${JSON.stringify(report, null, 2)}\n`);
}
