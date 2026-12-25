import { describe, expect, test } from "bun:test";
import {
  geometryIssues,
  makeMeasuredGraph,
  type OfficialGraph,
  placeGraph,
} from "../../src/layout/index";
import { options } from "./settings";

const size = (text: string, font: { size: number }) =>
  Array.from(text).length * font.size;
const sample: OfficialGraph = {
  direction: "TB",
  nodes: [
    { id: "A", label: "採取" },
    { id: "B", label: "北岸の観察" },
    { id: "C", label: "山地の観察" },
    { id: "Z", label: "記録を<br/>まとめる", shape: "diam" },
  ],
  edges: ["A", "B", "C"].map((start, index) => ({
    id: `edge${index}`,
    start,
    end: "Z",
    label: index === 2 ? "記録がある場合" : "",
    stroke: index === 2 ? "dotted" : "normal",
    arrowTypeEnd: "arrow_point",
  })),
};
describe("公式解析結果から紙面への配置", () => {
  test("三つの矢頭が異なる位置で菱形に達し、測定済みデータだけで再現できる", () => {
    const measured = makeMeasuredGraph(sample, options, size);
    const layout = placeGraph(measured, options);
    expect(layout).toEqual(
      placeGraph(JSON.parse(JSON.stringify(measured)), options),
    );
    expect(layout.width).toBeLessThanOrEqual(options.paperWidth);
    expect(layout.nodes.map((n) => n.id).sort()).toEqual(["A", "B", "C", "Z"]);
    expect(
      new Set(layout.edges.map((e) => JSON.stringify(e.points.at(-1)))).size,
    ).toBe(3);
    expect(geometryIssues(layout)).toEqual([]);
    expect(layout.edges.find((e) => e.id === "edge2")?.stroke).toBe("dotted");
  });
  test.each(["TB", "BT", "LR", "RL"] as const)(
    "%s の方向と端点が一致する",
    (dir) => {
      const g = {
        direction: dir,
        nodes: [{ id: "A" }, { id: "B" }],
        edges: [
          { id: "join", start: "A", end: "B", arrowTypeEnd: "arrow_point" },
        ],
      };
      const placed = placeGraph(makeMeasuredGraph(g, options, size), options);
      const [a, b] = [...placed.nodes].sort((left, right) =>
        left.id.localeCompare(right.id),
      );
      expect(
        dir === "TB"
          ? b.y - a.y
          : dir === "BT"
            ? a.y - b.y
            : dir === "LR"
              ? b.x - a.x
              : a.x - b.x,
      ).toBeGreaterThan(0);
      expect(geometryIssues(placed)).toEqual([]);
    },
  );
  test("意味のある未対応形状やリンクを診断し、部分図を返さない", () => {
    for (const node of [
      { shape: "trapezoid" },
      { link: "https://example.invalid/" },
      { label: "<b>分類</b>" },
    ]) {
      expect(() =>
        makeMeasuredGraph(
          { ...sample, nodes: [...sample.nodes, { id: "N", ...node }] },
          options,
          size,
        ),
      ).toThrow();
    }
  });
});

test("同じ段の短い項目が使わない幅を長い項目へ渡して手動改行を守る", () => {
  const g: OfficialGraph = {
    nodes: [
      { id: "a", label: "短" },
      { id: "b", label: "短" },
      { id: "c", label: "季節の比較記事を探す" },
    ],
    edges: [],
  };
  const settings = { ...options, paperWidth: 260 };
  const measured = makeMeasuredGraph(g, settings, size);
  expect(measured.nodes.find((n) => n.id === "c")?.label.lines).toEqual([
    "季節の比較記事を探す",
  ]);
  expect(placeGraph(measured, settings).width).toBeLessThanOrEqual(260);
});

test("割付け幅をSVGの単精度寸法に変換しても紙幅を超えない", () => {
  const g: OfficialGraph = {
    nodes: [
      { id: "g", label: "編集と資料部会", isGroup: true },
      { id: "a", label: "届いた記録を整理する", parentId: "g" },
    ],
    edges: [],
  };
  const settings = { ...options, paperWidth: 190.123456 };
  const placed = placeGraph(makeMeasuredGraph(g, settings, size), settings);
  expect(Math.fround(placed.width)).toBeLessThanOrEqual(settings.paperWidth);
});

test("縦方向の不足を罫や文字の縮小なしで段間の再配置により補う", () => {
  const g: OfficialGraph = {
    nodes: Array.from({ length: 12 }, (_, i) => ({
      id: `n${i}`,
      label: "校正",
    })),
    edges: Array.from({ length: 11 }, (_, i) => ({
      id: `e${i}`,
      start: `n${i}`,
      end: `n${i + 1}`,
      arrowTypeEnd: "arrow_point",
    })),
  };
  const measured = makeMeasuredGraph(g, options, size);
  const roomy = placeGraph(measured, options);
  const usable = roomy.height - 12;
  const compact = placeGraph(measured, { ...options, paperHeight: usable });
  expect(compact.height).toBeLessThanOrEqual(usable);
  expect(compact.nodes[0].label).toEqual(roomy.nodes[0].label);
  expect(compact.nodes[0].paint.strokeWidth).toBe(options.strokeWidth);
  expect(geometryIssues(compact)).toEqual([]);
});

test("原文の pt と px を配置前の寸法へ変換し、小数点始まりの罫幅を保持する", () => {
  const raw = {
    nodes: [
      {
        id: "a",
        label: "明示指定",
        cssStyles: ["stroke-width:.5pt", "font-size:9PT", "fill:#ffeedd"],
      },
    ],
    edges: [],
  };
  const node = makeMeasuredGraph(raw, options, size).nodes[0];
  expect(node.paint.strokeWidth).toBeCloseTo(2 / 3);
  expect(node.label.font.size).toBe(12);
  expect(node.paint.fill).toBe("#ffeedd");
});

test("単精度 SVG が表せない紙面寸法と罫幅は割り付け前に診断する", () => {
  for (const change of [
    { paperWidth: Infinity },
    { strokeWidth: 1e308 },
    { paperHeight: 0 },
  ]) {
    expect(() =>
      makeMeasuredGraph(sample, { ...options, ...change }, size),
    ).toThrow();
  }
});

test("並行する二つの辺の異なる条件を、隣り合う独立したラベルで示す", () => {
  const raw: OfficialGraph = {
    nodes: [
      { id: "a", label: "作成" },
      { id: "b", label: "着手" },
    ],
    edges: ["通常", "任意"].map((label, i) => ({
      id: `e${i}`,
      start: "a",
      end: "b",
      label,
      pattern: i === 0 ? "normal" : "dotted",
      arrowTypeEnd: "arrow_point",
    })),
  };
  const l = placeGraph(makeMeasuredGraph(raw, options, size), options);
  expect(l.edges.map((e) => e.label?.lines.join(""))).toEqual(["通常", "任意"]);
  expect(l.edges.map((e) => e.stroke)).toEqual(["normal", "dotted"]);
  expect(geometryIssues(l)).toEqual([]);
});

test("十分な幅がある短い円形ラベルを不要に二行にしない", () => {
  const data = makeMeasuredGraph(
    { nodes: [{ id: "done", shape: "circle", label: "完了" }], edges: [] },
    options,
    size,
  );
  expect(data.nodes[0].label.lines).toEqual(["完了"]);
});

test("独立した二列の後段が逆順に宣言されても、不要な交差を生じない", () => {
  const raw = {
    nodes: ["left", "right", "y", "x"].map((id) => ({ id, label: "確認" })),
    edges: [
      { id: "l", start: "left", end: "x" },
      { id: "r", start: "right", end: "y" },
    ],
  };
  const chart = placeGraph(makeMeasuredGraph(raw, options, size), options);
  for (const edge of chart.edges)
    expect(edge.points.every((p) => p.x === edge.points[0].x)).toBe(true);
});

test("識別子が重複する二本の辺を取り違えず、入口で診断する", () => {
  const nodes = ["a", "b", "c"].map((id) => ({ id }));
  const edges = [
    { id: "key", start: "a", end: "b" },
    { id: "key", start: "b", end: "c" },
  ];
  expect(() => makeMeasuredGraph({ nodes, edges }, options, size)).toThrow(
    /識別子/,
  );
});

test("未定義の形状名を一般矩形へ読み替えず位置付き診断にする", () => {
  expect(() =>
    makeMeasuredGraph(
      { nodes: [{ id: "n", shape: "toString" }], edges: [] },
      options,
      size,
    ),
  ).toThrow(/形状/);
});

test("印刷向けの個数上限で処理を抑え、対象外の図で文字計測を開始しない", () => {
  let measured = 0;
  const width = () => {
    measured++;
    return 10;
  };
  const nodes = Array.from({ length: 301 }, (_, i) => ({ id: `n${i}` }));
  expect(() => makeMeasuredGraph({ nodes, edges: [] }, options, width)).toThrow(
    /300/,
  );
  const edges = Array.from({ length: 601 }, (_, i) => ({
    id: `k${i}`,
    start: "n0",
    end: "n1",
  }));
  expect(() =>
    makeMeasuredGraph({ nodes: nodes.slice(0, 2), edges }, options, width),
  ).toThrow(/600/);
  expect(measured).toBe(0);
});

test("明示5行のスタジアム形は端の文字と左右の余白を円弧の内側に保つ", () => {
  const input = {
    nodes: [
      {
        id: "step",
        shape: "stadium",
        label: "処理開始<br/>受付終了<br/>引渡完了<br/>記録完了<br/>保管完了",
      },
    ],
    edges: [],
  };
  const node = makeMeasuredGraph(
    input,
    options,
    (s, font) => s.length * font.size,
  ).nodes[0];
  const radius = node.height / 2;
  const inset = radius - Math.sqrt(radius ** 2 - (node.label.height / 2) ** 2);
  expect(node.width).toBeGreaterThanOrEqual(node.height);
  expect(node.width - 2 * inset + 0.001).toBeGreaterThanOrEqual(
    node.label.width + 2 * options.paddingX,
  );
});

test("原文CSSの大文字小文字とローカル書体名を全方式と同じ規則で解決する", () => {
  const input = {
    nodes: [
      {
        id: "node",
        cssStyles: [
          "FILL:Red",
          "StRoKe:#ABC",
          'font-family:"A.B Font"',
          "FONT-SIZE:9PT",
        ],
      },
    ],
    edges: [],
  };
  const node = makeMeasuredGraph(input, options, size).nodes[0];
  expect(node.paint.fill).toBe("#ff0000");
  expect(node.paint.stroke).toBe("#aabbcc");
  expect(node.label.font).toEqual({ family: "A.B Font", size: 12 });
});
