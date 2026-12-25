import { describe, expect, test } from "bun:test";
import { parseMermaid } from "beautiful-mermaid";
import { officialParseError } from "../src/engines/official";
import {
  extractSourceStyles,
  inspectBeautiful,
  validateSource,
} from "../src/engines/source";

describe("1.1.3 の構文互換性", () => {
  test("同じ2辺のセミコロン版は欠落のため拒否し、改行版は通す", () => {
    const joined = "flowchart TD\nA --> B; B --> C";
    const lines = "flowchart TD\nA --> B\nB --> C";
    expect(parseMermaid(joined).edges).toHaveLength(1);
    expect(parseMermaid(lines).edges).toHaveLength(2);
    expect(() => inspectBeautiful(joined)).toThrow();
    expect(
      inspectBeautiful(lines).edges.map((edge) => [edge.source, edge.target]),
    ).toEqual([
      ["A", "B"],
      ["B", "C"],
    ]);
  });
  test("分岐・合流・明示改行を含む代表図を照合する", async () => {
    const s = await Bun.file(
      new URL("../fixtures/field-notes.mmd", import.meta.url),
    ).text();
    const graph = inspectBeautiful(s);
    expect(graph.nodes.size).toBe(14);
    expect(graph.edges).toHaveLength(14);
    expect(graph.subgraphs).toHaveLength(2);
    expect(graph.nodes.get("outline")?.label).toBe("特集の構成を\n決める");
  });
  test("公式12.2.0の予約語 call をノードIDとして採用しない", () => {
    expect(() =>
      inspectBeautiful("flowchart TD\ncall(観察)\ncall --> B"),
    ).toThrow();
    expect(
      inspectBeautiful("flowchart TD\nA[call] --> B").nodes.get("A")?.label,
    ).toBe("call");
  });
  test("公式のトークン名とローカル書体宣言に合わない互換入力を拒否", () => {
    for (const id of ["interpolate", "graph", "_blank"])
      expect(() => inspectBeautiful(`flowchart LR\nA --> ${id}`)).toThrow();
    expect(() =>
      inspectBeautiful(
        'flowchart LR\nA --> B\nstyle A font-family:"Noto Serif CJK JP"',
      ),
    ).toThrow();
    expect(inspectBeautiful("flowchart LR\nA --> CALL").nodes.has("CALL")).toBe(
      true,
    );
  });
  test("テンプレートや不足した構文を黙って図から外さない", () => {
    for (const text of [
      "A --> B\nB nonsense",
      "A o--o B",
      "A & B --> C",
      "A --> B\nlinkStyle 0 stroke:#fab",
    ]) {
      expect(() => inspectBeautiful(`flowchart TD\n${text}`)).toThrow();
    }
  });
});

describe("原文のスタイル", () => {
  test("クラス定義と直接指定を解決し、ラベル中の記号を命令とみなさない", () => {
    const s =
      'flowchart TD\nA["a; b:::wrong"]:::warm --> B\nclassDef warm fill:#ffc,stroke:#abc;\nstyle A fill:#aaf';
    expect(
      extractSourceStyles(s).map(({ target, property, value }) => [
        target,
        property,
        value,
      ]),
    ).toEqual([
      ["A", "fill", "#ffc"],
      ["A", "stroke", "#abc"],
      ["A", "fill", "#aaf"],
    ]);
  });
  test("ノード一覧へのクラス割当、先に書いた明示スタイルも優先", () => {
    const s =
      "flowchart LR\nA --> B\nstyle A stroke:#333\nclass A,B hi\nclassDef hi stroke:#aaa";
    expect(
      extractSourceStyles(s).map(({ target, property, value }) => [
        target,
        property,
        value,
      ]),
    ).toEqual([
      ["A", "stroke", "#aaa"],
      ["B", "stroke", "#aaa"],
      ["A", "stroke", "#333"],
    ]);
  });
  test("複数ノードの style は行付き診断にし、class の一覧割り当ては維持する", () => {
    const s = "flowchart TD\nA[原稿] --> B[校正]\nstyle A,B fill:yellow";
    expect(() => validateSource(s)).toThrow(
      expect.objectContaining({
        code: "source-unsupported",
        path: "source.line[3]",
      }),
    );
    expect(
      validateSource(
        "flowchart TD\nA --> B\nclassDef hot fill:yellow\nclass A,B hot",
      ).styles.map((s) => s.target),
    ).toEqual(["A", "B"]);
  });
  test("テーマと同じ色・ローカル書体名を原文でも解決する", () => {
    const s =
      'flowchart TD\nA --> B\nstyle A fill:yellow,font-family:"Noto Serif CJK JP"';
    expect(extractSourceStyles(s).map((v) => v.value)).toEqual([
      "yellow",
      "Noto Serif CJK JP",
    ]);
  });
  test("原文の空行や注釈を含めた位置を返す", () => {
    const s =
      "\n\n%% 見出し\r\nflowchart TD\r\nA --> B\r\nstyle A fill:#123456";
    expect(extractSourceStyles(s)[0].location).toBe("source.line[6]");
  });
  test("グループの作者指定を見出しの必須書体と比較できる", () => {
    const s =
      "flowchart TD\nsubgraph S[編集部]\nA --> B\nend\nstyle S font-family:Noto Serif CJK JP";
    expect(extractSourceStyles(s)[0]).toMatchObject({
      target: "S",
      targetRole: "group",
      property: "font-family",
    });
  });
  test("ローカル静的描画の範囲にある入力だけをエンジンに渡す", () => {
    for (const text of [
      "%%{init: {}}%%",
      'click A href "https://example.com"',
      "style A fill:url(https://example.com)",
      "A[<strong>強調</strong>]",
      'A@{shape: image, img: "https://example.com"}',
    ]) {
      expect(() => validateSource(`flowchart TD\nA --> B\n${text}`)).toThrow();
    }
    expect(() =>
      validateSource("flowchart TD\nA[誌面<br/>組版] -.-> B"),
    ).not.toThrow();
  });
  // The line of the refusal, or none where the source is admitted.
  const admission: [string, number?][] = [
    // Without the attribute, "%%" is read as before.
    ["A -- 50%% done --> B"],
    ["A -- 50%% | ETA --> B & C"],
    ["A -- 50%% | ETA --> B & C; linkStyle 0 interpolate stepBefore"],
    ["A -- 50%% | ETA --> B & C\nlinkStyle 0 interpolate stepBefore", 3],
    ["A -- 50%% | ETA --> B & C\n%% A@{ shape: cyl }"],
    ["A -- 50%% (ETA --> B & C\n%% A@{ shape: cyl }"],
    ["A -- 50%% done {ETA --> B & C\nB --> D\n%% A@{ shape: cyl }"],
    ["A -- 50%% | ETA --> B & C\r\n%% A@{ shape: cyl }"],
    ["A e1@--> B\nA -- 50%% done --> C\ne1@{ curve: stepBefore }", 4],
    // A hexagon is admitted beside comments that take a whole line.
    ["A@{ shape: hex } --> B"],
    ["A@{ shape: hex } --> B\n \t%% 50%% <b>; click A x\nB --> C"],
    ["A@{ shape: hex } --> B\r\n%% A@{ shape: cyl }\r\nB --> C"],
    ["A@{ shape: hex } --> B\nA@{ shape: cyl }", 3],
    // Any other "%%" refuses it, in quotes too.
    ["A@{ shape: hex } -- 50%% done --> B", 2],
    ["A --> B\nA@{ shape: hex } == 50%% done ==> C", 3],
    ["A@{ shape: hex } -. 50%% done .-> B", 2],
    ["A@{ shape: hex } -->|50%% done| B", 2],
    ['A@{ shape: hex }\nA --> B["50%% done"]', 2],
    ["A --> B %% note\nA@{ shape: hex }", 3],
    [
      "A e1@--> B\nA@{ shape: hex } -- 50%% done --> C; e1@{ curve: stepBefore }",
      3,
    ],
    [
      "A@{ shape: hex } -- 50%% | ETA --> B & C; linkStyle 0 interpolate stepBefore",
      2,
    ],
    // So does a directive, which other text in an edge label could hide.
    ["A@{ shape: hex } -- a | b --> B; linkStyle 0 interpolate basis", 2],
    ["A@{ shape: hex } -- a | b --> B\nlinkStyle 0 interpolate basis", 2],
    ["A@{ shape: hex } -- a (b --> B\r\n  click A callback", 2],
    [
      "subgraph S\nA@{ shape: hex } --> B & C\nend linkStyle 0 interpolate stepBefore",
      3,
    ],
    ["A@{ shape: hex } --> B[Click here]", 2],
  ];
  for (const [body, line] of admission)
    test(`${line ? `${line}行目で断る` : "通す"}: ${JSON.stringify(body)}`, () => {
      const check = () => validateSource(`flowchart LR\n${body}`);
      if (line === undefined) expect(check).not.toThrow();
      else
        expect(check).toThrow(
          expect.objectContaining({
            code: "source-unsupported",
            path: `source.line[${line}]`,
          }),
        );
    });
});

test("公式パーサーが辺数超過を報告したときだけ、観測できた上限を日本語で示す", () => {
  const known = officialParseError(
    new Error(
      "Edge limit exceeded. 37 edges found, but the limit is 37.\n\nInitialize mermaid with maxEdges...",
    ),
  );
  expect(known.code).toBe("source-edge-limit");
  expect(known.path).toBe("source.edges");
  expect(known.message).toContain("37本");
  expect(officialParseError({ message: "Edge limit exceeded." }).code).toBe(
    "source-edge-limit",
  );
  const unknown = officialParseError("Edge limit exceeded.");
  expect(unknown.code).toBe("source-edge-limit");
  expect(unknown.message).not.toMatch(/\d/);
  for (const message of [
    "Parse error on line 2:\nEdge limit exceeded. 37 edges found, but the limit is 37.",
    "Unexpected token: maxEdges",
    "Edge limit exceeded elsewhere",
  ]) {
    expect(officialParseError(new Error(message)).diagnostic).toEqual({
      code: "syntax-error",
      path: "source",
      message,
    });
  }
});
