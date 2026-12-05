/** Reproduce cyclic layout cost from fixed advances, with the same checks as the browser. */
import { arch, cpus, platform } from "node:os";
import {
  makeMeasuredGraph,
  type OfficialGraph,
  placeGraph,
} from "../src/layout";
import { options } from "../tests/layout/settings";

function sample(name: string, count: number, loopEvery = 0) {
  const nodes = Array.from({ length: count }, (_, i) => ({
    id: `n${i}`,
    label: `工程${i + 1}`,
  }));
  const edges: OfficialGraph["edges"] = [];
  function connect(from: number, to: number, label = "", stroke = "normal") {
    edges.push({
      id: `e${edges.length}`,
      start: nodes[from].id,
      end: nodes[to].id,
      label,
      stroke,
      arrowTypeEnd: "arrow_point",
    });
  }
  for (let i = 0; i < count - 1; i++) connect(i, i + 1);
  connect(count - 1, 0, "全工程を再確認", "dotted");
  if (loopEvery)
    for (let i = loopEvery - 1; i < count; i += loopEvery) {
      connect(i, i - loopEvery + 1, "差し戻す", "dotted");
      connect(i, i, "再読");
    }
  const raw = { nodes, edges, direction: "TB" };
  const graph = makeMeasuredGraph(
    raw,
    options,
    (t, f) => Array.from(t).length * f.size,
  );
  for (let i = 0; i < 5; i++) placeGraph(graph, options);
  const rawMs = [];
  for (let i = 0; i < 30; i++) {
    const start = performance.now();
    const layout = placeGraph(graph, options);
    rawMs.push(Number((performance.now() - start).toFixed(3)));
    if (layout.edges.length !== edges.length) throw new Error(name);
  }
  const sorted = rawMs.toSorted((a, b) => a - b);
  return {
    name,
    nodes: count,
    edges: edges.length,
    rawMs,
    medianMs: Number(((sorted[14] + sorted[15]) / 2).toFixed(3)),
    p95Ms: sorted[Math.ceil(sorted.length * 0.95) - 1],
  };
}
function edgeLimit() {
  const raw: OfficialGraph = {
    nodes: [{ id: "a", label: "照合" }],
    edges: Array.from({ length: 600 }, (_, i) => ({
      id: `e${i}`,
      start: "a",
      end: "a",
      label: "閉路内で再確認する",
      arrowTypeEnd: "arrow_point",
    })),
  };
  const graph = makeMeasuredGraph(raw, options, (s, f) => s.length * f.size);
  placeGraph(graph, options);
  const samples = [];
  for (let i = 0; i < 3; i++) {
    const t = performance.now();
    const placed = placeGraph(graph, options);
    const ms = Number((performance.now() - t).toFixed(3));
    if (
      placed.edges.length !== 600 ||
      placed.edges.some(
        (e, j) =>
          e.id !== `e${j}` ||
          e.label?.lines.join("") !== "閉路内で再確認する" ||
          e.points.length < 4,
      )
    )
      throw new Error("上限負荷を与えた際に自己ループか条件が欠落しました。");
    samples.push({
      ms,
      edgeCount: placed.edges.length,
      widthPx: placed.width,
      heightPx: placed.height,
    });
  }
  return {
    description:
      "一つのノードに条件付き自己ループ600本を接続。公式パーサーとSVG生成を通さず、測定済みデータを配置する。1回のウォームアップと3回の計測。",
    samples,
  };
}
const records = [
  sample("校正工程の差し戻しと再読", 8, 4),
  sample("50ノードの環", 50),
  sample("150ノードの環", 150),
  sample("300ノードの環", 300),
  sample("150ノード、30の部分循環、30の自己ループ", 150, 5),
];
const output = new URL(
  "../evidence/rc3/cycles-performance.json",
  import.meta.url,
);
await Bun.write(
  output,
  `${JSON.stringify(
    {
      bun: Bun.version,
      os: platform(),
      arch: arch(),
      cpu: cpus()[0]?.model,
      measurement:
        "固定文字幅を使う測定済み入力から配置・配線・幾何検査まで。5回ウォームアップ後の30回。パース、文字計測、SVG生成、ブラウザーの描画とホストの収まり判定を含まない。大規模な標本は配置負荷の測定用で、単一紙面への収容を意味しない。",
      records,
      edgeLimit: edgeLimit(),
    },
    null,
    2,
  )}\n`,
);
for (const r of records)
  console.log(r.name, r.nodes, r.edges, r.medianMs, r.p95Ms);
