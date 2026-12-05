import { expect, test } from "bun:test";
import {
  assertC4RelationsPreserved,
  c4Calls,
  c4CompactSource,
} from "../src/c4-source";

test("C4 rejects a later relation that the upstream renderer overwrites", () => {
  const source = `C4Dynamic
Container(api, "API", "Web")
Container(stock, "在庫", "Service")
Rel(api, stock, "仮押さえ")
Rel(api, stock, "確定")`;
  expect(() => assertC4RelationsPreserved(source)).toThrow(
    "5行目の api → stock",
  );
});

test("C4 detects numbered and directional repetitions across multiple lines", () => {
  const source = `C4Dynamic
RelIndex(1, api, stock, "仮押さえ")
Rel_D(
 api,
 stock,
 "確定")`;
  expect(() => assertC4RelationsPreserved(source)).toThrow(
    "3行目の api → stock",
  );
});

test("C4 preserves distinct ordered endpoints and ignores comments and literal calls", () => {
  const source = `C4Container
Container(api, "Rel(api, stock, ignored)", "Web")
%% Rel(api, stock, "comment")
Rel(api, stock, "処理 (one, two)")
Rel(stock, api, "結果")
UpdateRelStyle(api, stock, $offsetX="10")`;
  expect(() => assertC4RelationsPreserved(source)).not.toThrow();
  expect(c4Calls(source).map((call) => call.name)).toEqual([
    "Container",
    "Rel",
    "Rel",
    "UpdateRelStyle",
  ]);
});

test("C4 reports a repeated bidirectional relation without confusing commas in labels", () => {
  expect(() =>
    assertC4RelationsPreserved(`C4Context
BiRel(a, b, "同期, 非同期")
Rel(a,b,"照会")`),
  ).toThrow("3行目の a → b");
});

test("C4 paper candidate preserves explicitly authored row counts", () => {
  const source = 'C4Container\nContainer(a, "A", "Web")';
  expect(c4CompactSource(source)).toContain('$c4ShapeInRow="2"');
  const fixed = `${source}\nUpdateLayoutConfig($c4ShapeInRow="2")`;
  expect(c4CompactSource(fixed)).toBe(fixed);
  expect(c4CompactSource(`${source}\n%% UpdateLayoutConfig(4,2)`)).toContain(
    '$c4ShapeInRow="2"',
  );
});

test("C4 also detects valid Japanese, quoted and commented relation aliases", () => {
  for (const source of [
    'C4Context\nRel(注文, 在庫, "first")\nRel(注文, 在庫, "second")',
    'C4Context\nRel("api", "stock", "first")\nRel("api", "stock", "second")',
    'C4Context\nRel(api, stock, "first")\nRel("api", "stock", "second")',
    'C4Context\nRel(api, stock, "first")\nRel(\n%% endpoints\napi, stock, "second")',
  ])
    expect(() => assertC4RelationsPreserved(source)).toThrow("始点・終点");
});
