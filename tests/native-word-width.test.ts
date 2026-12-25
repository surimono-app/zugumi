import { expect, test } from "bun:test";
import type { MermaidInstance } from "../src/engines/types";
import { keepsNativeQuality } from "../src/native-paper";
import {
  brokenLabelWords,
  journeyCellWidth,
  keepNativeWords,
  longestWordWidth,
  type NativeWordLabels,
  nativeWordLabels,
} from "../src/native-word-width";

const measure = (text: string) => [...text].length * 8;
const cell = { width: 120, taskMargin: 25, leftMargin: 90, diagramMarginX: 20 };
const parsed = (db: object) =>
  ({
    mermaidAPI: { getDiagramFromText: async () => ({ db }) },
  }) as unknown as MermaidInstance;
const journey = (tasks: [section: string, task: string][], people = ["Anna"]) =>
  nativeWordLabels(
    parsed({
      getTasks: () =>
        tasks.map(([section, task]) => ({ section, task, people, score: 3.5 })),
    }),
    "journey",
    "journey",
  ) as Promise<NativeWordLabels>;

test("ジャーニー図の枠は、紙に入る範囲で最長の単語まで広げる", async () => {
  const labels = await journey([
    ["Entwurf", "Rechtschreibprüfung"],
    ["Entwurf", "title-check"],
  ]);
  expect(labels.tasks).toBe(2);
  expect(journeyCellWidth(labels, cell, 680, measure)).toBe(19 * 8 + 14);
  expect(journeyCellWidth(labels, cell, 467, measure)).toBe(166);
  // The word no longer fits, so the usual width remains.
  expect(journeyCellWidth(labels, cell, 465, measure)).toBe(120);
});

test("複数の枠にまたがる区分は、結合した幅で足りれば枠を広げない", async () => {
  const wide = await journey([
    ["Rechtschreibprüfung", "A"],
    ["Rechtschreibprüfung", "B"],
  ]);
  expect(wide.labels[1]).toEqual({ text: "Rechtschreibprüfung", cells: 2 });
  expect(journeyCellWidth(wide, cell, 680, measure)).toBe(120);
  const apart = await journey([
    ["Rechtschreibprüfung", "A"],
    ["B", "B"],
    ["Rechtschreibprüfung", "C"],
  ]);
  expect(journeyCellWidth(apart, cell, 900, measure)).toBe(166);
});

test("短い語と日本語だけのジャーニー図は枠を変えない", async () => {
  const labels = await journey([
    ["準備", "入稿したデータをひととおり確認する"],
    ["準備", "Draft"],
  ]);
  expect(journeyCellWidth(labels, cell, 680, measure)).toBe(120);
});

test("長い担当者名で右へずれる分を、枠の幅から除く", async () => {
  const tasks: [string, string][] = [
    ["A", "Rechtschreibprüfung"],
    ["A", "B"],
  ];
  const short = await journey(tasks, ["Anna"]),
    long = await journey(tasks, ["Internationalization"]);
  expect(journeyCellWidth(short, cell, 480, measure)).toBe(166);
  expect(journeyCellWidth(long, cell, 480, measure)).toBe(120);
});

const entities = (...list: [label: string, alias: string, fields: number][]) =>
  nativeWordLabels(
    parsed({
      getEntities: () =>
        new Map(
          list.map(([label, alias, fields]) => [
            label,
            { label, alias, attributes: Array(fields).fill({}) },
          ]),
        ),
    }),
    "erDiagram",
    "erDiagram",
  ) as Promise<NativeWordLabels>;

test("属性のない実体の表示名だけから、ER図の最長の単語を測る", async () => {
  const labels = await entities(
    ["Weiterverarbeitungsabteilung", "", 1],
    ["B", "Zweite Qualitätskontrolle", 0],
    ["Druckvorstufe", "", 0],
  );
  expect(longestWordWidth(labels, 680, measure)).toBe(18 * 8 + 1);
});

test("紙に入らない長さの単語には、ER図の幅を合わせない", async () => {
  const labels = await entities(["A".repeat(80), "", 0], ["Print", "", 0]);
  expect(longestWordWidth(labels, 446, measure)).toBe(41);
});

test("ER図の単語に合わせて、Mermaidの二つの幅を広げる", async () => {
  const config = {
    er: { entityPadding: 10 },
    flowchart: { wrappingWidth: 80, padding: 6 },
  };
  keepNativeWords(
    config,
    await entities(["Weiterverarbeitung", "", 0]),
    680,
    { family: "sans", size: 12 },
    measure,
  );
  expect(config).toEqual({
    er: { entityPadding: 10, minEntityWidth: 145 },
    flowchart: { wrappingWidth: 145, padding: 6 },
  } as typeof config);
});

test("解析結果の形が違えば、単語の幅を求めない", async () => {
  expect(
    await nativeWordLabels(parsed({}), "erDiagram", "erDiagram"),
  ).toBeUndefined();
  expect(
    await nativeWordLabels(
      parsed({ getTasks: () => [{ task: 1 }] }),
      "journey",
      "journey",
    ),
  ).toBeUndefined();
});

test("枠を広げた図は、文字が下限を割るか、ラベルが重なれば選ばない", () => {
  const drawn = (smallestTextPt: number, overlappingLabels = 0) => ({
    geometry: {
      outsideLabels: 0,
      overfullLabels: 0,
      overlappingLabels,
      textCount: 2,
      textKey: "a",
    },
    placement: { smallestTextPt },
  });
  expect(keepsNativeQuality(drawn(9), drawn(8), 8)).toBe(true);
  expect(keepsNativeQuality(drawn(9), drawn(7.9), 8)).toBe(false);
  expect(keepsNativeQuality(drawn(7), drawn(7), 8)).toBe(true);
  expect(keepsNativeQuality(drawn(9), drawn(9, 1), 8)).toBe(false);
});

test("ほかの文に同じ単語があっても、枠の中で切れた単語を数える", () => {
  const labels = [{ text: "Weiterverarbeitung und Druck", cells: 1 }];
  const whole = ["Weiterverarbeitung ", "und Druck"],
    cut = ["Weiterverarb", "eitung und Druck"];
  expect(brokenLabelWords([whole], labels)).toBe(0);
  expect(brokenLabelWords([["Weiterverarbeitung"], cut], labels)).toBe(1);
  expect(brokenLabelWords([["印刷"], ["の確認"]], labels)).toBe(0);
});

test("空白だけが違う名前は、空白の見える行から区別して数える", () => {
  const labels = [
    { text: "InternationalOrder", cells: 1 },
    { text: "Start", cells: 2 },
    { text: "International Order", cells: 1 },
  ];
  const narrow = [
    ["International", "Order"],
    ["Start"],
    ["International", " Order"],
  ];
  const wide = [["InternationalOrder"], ["Start"], ["International", "Order"]];
  for (const order of [labels, labels.toReversed()]) {
    expect(brokenLabelWords(narrow, order)).toBe(1);
    expect(brokenLabelWords(wide, order)).toBe(0);
    // Neither row shows its space, so the drawing cannot be judged.
    expect(
      brokenLabelWords(
        [
          ["International", "Order"],
          ["International", "Order"],
        ],
        order,
      ),
    ).toBeUndefined();
  }
});

test("解析したラベルより多く描かれた文字があれば、分断を数えない", () => {
  const labels = [{ text: "InternationalOrder", cells: 1 }];
  const cut = ["International", "Order"];
  expect(brokenLabelWords([cut], labels)).toBe(1);
  expect(brokenLabelWords([cut, cut], labels)).toBeUndefined();
  expect(brokenLabelWords([["InternationalOrder"], cut], labels)).toBe(
    undefined,
  );
});

const states = (...list: { label: string; shape?: string }[]) =>
  nativeWordLabels(
    parsed({
      getData: () => ({
        nodes: list.map(({ label, shape = "rect" }) => ({ label, shape })),
      }),
    }),
    "stateDiagram-v2",
    "stateDiagram-v2",
  ) as Promise<NativeWordLabels>;

test("状態図の箱は、状態名の最長の単語まで折り返し幅を広げる", async () => {
  const labels = await states(
    { label: "Rechtschreibprüfung" },
    { label: "Weiterverarbeitungsabteilung", shape: "note" },
    { label: "root_start", shape: "stateStart" },
  );
  expect(labels.labels).toEqual([{ text: "Rechtschreibprüfung", cells: 1 }]);
  const config = {
    state: { wrappingWidth: 110, padding: 7 },
    flowchart: { wrappingWidth: 80 },
  };
  const font = { family: "sans", size: 12 };
  keepNativeWords(config, labels, 680, font, measure);
  expect(config).toEqual({
    state: { wrappingWidth: 153, padding: 7 },
    flowchart: { wrappingWidth: 80 },
  });
  // A word wider than the paper does not widen its box.
  const narrow = { state: { wrappingWidth: 110 } };
  keepNativeWords(narrow, labels, 150, font, measure);
  expect(narrow.state.wrappingWidth).toBe(110);
});
