import { expect, test } from "bun:test";
import { geometryIssues } from "../../src/layout/geometry";
import { arrangeForPaper } from "../../src/layout/plugin";
import type { OfficialGraph, PaperLayoutOptions } from "../../src/layout/types";
import { options } from "./settings";

const width = (text: string, font: { size: number }) =>
  [...text].reduce(
    (sum, c) => sum + (/[\p{Script=Latin}\p{N} ?]/u.test(c) ? 0.55 : 1),
    0,
  ) * font.size;
const paper = (paperWidth: number, more = {}): PaperLayoutOptions => ({
  ...options,
  paperWidth,
  paperHeight: 900,
  fitPolicy: {
    mode: "auto",
    ptPerPx: 0.75,
    minBodyPt: 8,
    minEdgePt: 7.5,
    lockPadding: false,
    paginateHeight: false,
  },
  ...more,
});
function chain(labels: string[], direction = "LR"): OfficialGraph {
  return {
    direction,
    nodes: labels.map((label, i) => ({ id: `n${i}`, label })),
    edges: labels.slice(1).map((_, i) => ({
      id: `e${i}`,
      start: `n${i}`,
      end: `n${i + 1}`,
      arrowTypeEnd: "arrow_point",
    })),
  };
}
const german = [
  "Entwurf",
  "Rechtschreibprüfung",
  "Seitenumbruch",
  "Druckvorstufe",
  "Qualitätskontrolle",
  "Weiterverarbeitung",
  "Auslieferung",
];
const lines = (result: ReturnType<typeof arrangeForPaper>) =>
  result.nodes.map((n) => n.label.lines);

test("横に並ぶ工程は、長い単語の箱を残して短い箱から幅を詰める", () => {
  const labels = ["Weiterverarbeitung", "Prüfung der Seiten im Satz", "Ende"];
  const result = arrangeForPaper(chain(labels), paper(330), width);
  expect(lines(result)[0]).toEqual(["Weiterverarbeitung"]);
  expect(result.printFit?.latinSplits).toBe(0);
  expect(result.width).toBeLessThanOrEqual(330);
  expect(geometryIssues(result)).toEqual([]);
});

test("一段に単語が入りきらなければ、分断より複数の段を選ぶ", () => {
  const result = arrangeForPaper(chain(german), paper(460), width);
  expect(lines(result)).toEqual(german.map((word) => [word]));
  expect(result.fold?.lanes).toBeGreaterThan(1);
  expect(result.printFit?.fits).toBe(true);
  expect(result.printFit?.bodyPt).toBeGreaterThanOrEqual(8);
  expect(result.edges).toHaveLength(german.length - 1);
  expect(geometryIssues(result)).toEqual([]);
});

test("単語の幅まで詰めた箱でも、語間の空白だけの行を作らない", () => {
  const labels = ["Borrador", "Corrección ortográfica", "Maquetación"];
  for (let paperWidth = 250; paperWidth < 420; paperWidth += 5) {
    const result = arrangeForPaper(chain(labels), paper(paperWidth), width);
    for (const line of lines(result).flat()) expect(line.trim()).not.toBe("");
  }
});

test("折り返しを断った図と和文だけの図は、一段のまま描く", () => {
  const refused = arrangeForPaper(
    chain(german),
    paper(460, { paperFold: "off" }),
    width,
  );
  expect(refused.fold).toBeUndefined();
  const japanese = arrangeForPaper(
    chain(["草稿", "校正の確認", "組版", "製版の準備", "品質検査", "製本"]),
    paper(460),
    width,
  );
  expect(japanese.fold).toBeUndefined();
  expect(japanese.printFit?.latinSplits).toBe(0);
});

test("縦の図の横並びでも、単語が入る列へ先に幅を渡す", () => {
  const labels = [
    "Internationalization",
    "Ship it to all",
    "Set in type",
    "Print",
  ];
  const result = arrangeForPaper(
    {
      direction: "TB",
      nodes: [
        { id: "root", label: "Start" },
        ...labels.map((label, i) => ({ id: `n${i}`, label })),
      ],
      edges: labels.map((_, i) => ({
        id: `e${i}`,
        start: "root",
        end: `n${i}`,
        arrowTypeEnd: "arrow_point",
      })),
    },
    paper(400),
    width,
  );
  expect(lines(result)[1]).toEqual(["Internationalization"]);
  expect(result.printFit?.latinSplits).toBe(0);
  expect(geometryIssues(result)).toEqual([]);
});

test("菱形の問いも、枠に入る単語は途中で折らない", () => {
  const graph = chain(["Entwurf", "Qualitätskontrolle?", "Auslieferung"]);
  graph.nodes[1].shape = "diamond";
  const result = arrangeForPaper(graph, paper(390), width);
  expect(lines(result)[1]).toEqual(["Qualitätskontrolle?"]);
  expect(result.printFit?.fits).toBe(true);
  expect(geometryIssues(result)).toEqual([]);
});

const fixed = {
  mode: "fixed",
  ptPerPx: 0.75,
  minBodyPt: 8,
  minEdgePt: 7.5,
  lockPadding: false,
  paginateHeight: false,
} as const;

test("固定配置では、単語が切れても従来の配分を変えない", () => {
  const labels = ["Weiterverarbeitung", "Prüfung der Seiten im Satz", "Ende"];
  const result = arrangeForPaper(
    chain(labels),
    paper(330, { fitPolicy: fixed }),
    width,
  );
  expect(lines(result)[0]).toEqual(["Weiterverarbeitun", "g"]);
  expect(result.printFit?.trials).toHaveLength(1);
});

test("和文だけの図と、単語が切れていない図は、従来の候補のまま描く", () => {
  const japanese: OfficialGraph = {
    direction: "LR",
    nodes: [
      { id: "A", label: "検査", shape: "circle" },
      { id: "B", label: "印" },
      { id: "C", label: "準備をする" },
      { id: "D", label: "完了" },
      { id: "E", label: "入稿" },
    ],
    edges: [
      ["A", "B", "その次の手順"],
      ["B", "C"],
      ["C", "D"],
      ["D", "E"],
    ].map(([start, end, label], i) => ({
      id: `e${i}`,
      start,
      end,
      label,
      arrowTypeEnd: "arrow_point",
    })),
  };
  const narrow = arrangeForPaper(
    japanese,
    paper(288, { paperHeight: 400 }),
    width,
  );
  expect(lines(narrow).slice(3)).toEqual([
    ["完", "了"],
    ["入", "稿"],
  ]);
  const whole = arrangeForPaper(
    chain(["Internationalization", "send it to print"]),
    paper(260),
    width,
  );
  expect(lines(whole)).toEqual([
    ["Internationalization"],
    ["send it to print"],
  ]);
  for (const { printFit } of [narrow, whole])
    expect(
      printFit?.trials.some(({ strategy }) => strategy.startsWith("whole")),
    ).toBe(false);
});

test("単語を守るために、線の交差や接触を増やした候補を選ばない", () => {
  const names = {
    A: "Rechtschreibprüfung",
    B: "is it printed?",
    C: "Qualitätskontrolle",
    D: "A B",
    E: "A B",
    F: "Entwurf",
    G: "Proof the lines in order",
  };
  const links = ["AB", "BC", "BD", "BE", "DF", "AG", "CD", "EF"];
  const result = arrangeForPaper(
    {
      direction: "LR",
      nodes: Object.entries(names).map(([id, label]) => ({ id, label })),
      edges: links.map(([start, end], i) => ({
        id: `e${i}`,
        start,
        end,
        label: i === 2 ? "In the next step" : undefined,
        arrowTypeEnd: "arrow_point",
      })),
    },
    paper(481, { paperHeight: 344 }),
    width,
  );
  const fit = result.printFit;
  expect(fit?.fits).toBe(true);
  const usual = fit?.trials.filter(
    ({ fits, strategy }) => fits && !strategy.startsWith("whole"),
  );
  expect(fit?.crossings).toBeLessThanOrEqual(
    Math.min(...(usual ?? []).map(({ crossings }) => crossings)),
  );
});
