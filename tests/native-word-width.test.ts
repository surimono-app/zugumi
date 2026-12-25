import { expect, test } from "bun:test";
import {
  erBareNameWidth,
  journeyCellWidth,
  keepNativeWords,
} from "../src/native-word-width";

const measure = (text: string) => [...text].length * 8;
const cell = { width: 120, taskMargin: 25, leftMargin: 90 };

test("ジャーニー図の枠は、紙に入る範囲で最長の単語まで広げる", () => {
  const source = `journey
title Veröffentlichungsfreigabe erteilen
section Entwurf
Rechtschreibprüfung: 4: Anna
Qualitätskontrolle: 3: Anna, Ben`;
  expect(journeyCellWidth(source, cell, 680, measure)).toBe(19 * 8 + 14);
  // Neither word fits here, so the usual width remains.
  expect(journeyCellWidth(source, cell, 380, measure)).toBe(120);
});

test("短い語と日本語だけのジャーニー図は枠を変えない", () => {
  const source = `journey
section 準備
入稿したデータをひととおり確認する: 4: 担当
Draft: 3: 担当`;
  expect(journeyCellWidth(source, cell, 680, measure)).toBe(120);
  expect(journeyCellWidth("journey\ntitle A", cell, 680, measure)).toBe(120);
});

test("長い担当者名で右へずれる分を、枠の幅から除く", () => {
  const source = (actor: string) =>
    `journey\nsection A\nRechtschreibprüfung: 4: ${actor}\nB: 3: ${actor}`;
  expect(journeyCellWidth(source("Anna"), cell, 480, measure)).toBe(166);
  expect(
    journeyCellWidth(source("Internationalization"), cell, 480, measure),
  ).toBe(120);
});

test("属性のない実体の名前だけから、ER図の最長の単語を測る", () => {
  const source = `erDiagram
%% Donaudampfschifffahrtsgesellschaft
A["Rechtschreibprüfung"] {
  string Weiterverarbeitungsabteilung
}
B["Zweite Qualitätskontrolle"]
A ||--o{ B : "Veröffentlichungsfreigabe"
B ||--|{ Druckvorstufe : hat`;
  expect(erBareNameWidth(source, measure)).toBe(18 * 8 + 1);
  expect(
    erBareNameWidth('erDiagram\nA["顧客の一覧"]\nA ||--o{ B : ""', measure),
  ).toBe(9);
});

test("名前が短いER図では、Mermaidの幅の設定を保つ", () => {
  const config = {
    er: { entityPadding: 10 },
    flowchart: { wrappingWidth: 80, padding: 6 },
  };
  const font = { family: "sans", size: 12 };
  keepNativeWords("erDiagram", config, "erDiagram\nA", 680, font, measure);
  expect(config).toEqual({
    er: { entityPadding: 10, minEntityWidth: 100 },
    flowchart: { wrappingWidth: 80, padding: 6 },
  } as typeof config);
  keepNativeWords(
    "erDiagram",
    config,
    'erDiagram\nA["Weiterverarbeitung"]',
    680,
    font,
    measure,
  );
  expect(config.flowchart.wrappingWidth).toBe(145);
});
