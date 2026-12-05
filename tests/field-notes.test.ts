import { describe, expect, test } from "bun:test";
import { parseMermaid } from "beautiful-mermaid";

const input = await Bun.file(
  new URL("../fixtures/field-notes.mmd", import.meta.url),
).text();
const graph = parseMermaid(input);

describe("自然観察通信の参照図", () => {
  test("14ノードの表示名・形状・明示改行を保つ", () => {
    expect(graph.direction).toBe("TD");
    const nodes = Object.fromEntries(
      [...graph.nodes].map(([id, node]) => [id, [node.label, node.shape]]),
    );
    expect(nodes).toEqual({
      invite: ["観察記録を募る", "rounded"],
      collect: ["届いた記録を整理する", "rectangle"],
      subject: ["観察した場所は？", "diamond"],
      coast: ["海辺の記録を選ぶ", "rectangle"],
      woods: ["林の記録を選ぶ", "rectangle"],
      archive: ["過去の通信を開く", "rounded"],
      excerpt: ["季節の比較記事を探す", "rectangle"],
      outline: ["特集の構成を\n決める", "rectangle"],
      layout: ["誌面を組む", "rectangle"],
      proof: ["図と本文を校正する", "rectangle"],
      cover: ["表紙を添える", "rectangle"],
      bind: ["冊子を綴じる", "rectangle"],
      deliver: ["観察会で配る", "rectangle"],
      record: ["配布部数を記録する", "rounded"],
    });
  });

  test("14辺の接続・矢頭・線種・ラベルと、構成案への3本の合流を保つ", () => {
    const connections = graph.edges.map(({ source, target, label, style }) => [
      source,
      target,
      label ?? null,
      style,
    ]);
    expect(connections).toEqual([
      ["invite", "collect", null, "solid"],
      ["collect", "subject", null, "solid"],
      ["subject", "coast", "海辺", "solid"],
      ["subject", "woods", "林", "solid"],
      ["archive", "excerpt", null, "solid"],
      ["coast", "outline", null, "solid"],
      ["woods", "outline", null, "solid"],
      ["excerpt", "outline", "比較できる過去記事がある場合", "dotted"],
      ["outline", "layout", null, "solid"],
      ["layout", "proof", null, "solid"],
      ["proof", "cover", null, "solid"],
      ["cover", "bind", null, "solid"],
      ["bind", "deliver", null, "solid"],
      ["deliver", "record", null, "solid"],
    ]);
    for (const edge of graph.edges) {
      expect(edge.hasArrowStart).toBe(false);
      expect(edge.hasArrowEnd).toBe(true);
    }
  });

  test("2グループの見出しと所属を保つ", () => {
    expect(graph.subgraphs).toEqual([
      {
        id: "gather",
        label: "取材と資料集め",
        children: [],
        nodeIds: [
          "invite",
          "collect",
          "subject",
          "coast",
          "woods",
          "archive",
          "excerpt",
        ],
      },
      {
        id: "publish",
        label: "編集と配布",
        children: [],
        nodeIds: [
          "outline",
          "layout",
          "proof",
          "cover",
          "bind",
          "deliver",
          "record",
        ],
      },
    ]);
  });
});
