import { expect, test } from "bun:test";
import {
  betterClassWords,
  canTryWholeClassWords,
  countClassWordSplits,
} from "../src/native-class-whole-words";
import { paperPreset } from "../src/paper";
import { defaults } from "../src/theme/presets";

test("Count fractured words but not camel case, acronym or punctuation boundaries", () => {
  expect(countClassWordSplits(["Accounting", "Entry"])).toBe(0);
  expect(countClassWordSplits(["HTTP", "Response", "2", "Value"])).toBe(1);
  expect(countClassWordSplits(["+String ", "correctio", "nReason"])).toBe(1);
  expect(countClassWordSplits(["+postTo", "Ledger() :", " Boolean"])).toBe(0);
  expect(countClassWordSplits(["a_", "b", "cd"])).toBe(1);
});

test("Restrict alternate insets to stock paper and unstyled horizontal class syntax", () => {
  const source = `classDiagram
 direction LR
 class Order {
   +Integer amount
   +read() Boolean
 }
 Order "1" o-- "0..*" Product : names
 Product "1" --> "1" Invoice : billed`;
  const a5 = paperPreset("A5");
  expect(canTryWholeClassWords(source, a5, defaults)).toBe(true);
  for (const other of [
    source.replace("LR", "BT"),
    `${source}\n style Order stroke:red`,
    source.replace("Order {", 'Order["Order<br/>log"] {'),
    `%%{init:{}}%%\n${source}`,
    `${source}\n class Product foo`,
  ]) {
    expect(canTryWholeClassWords(other, a5, defaults)).toBe(false);
  }
  for (const paper of [
    paperPreset("A4"),
    paperPreset("A5", 15, 0.75),
    paperPreset("A5", 16),
  ]) {
    expect(canTryWholeClassWords(source, paper, defaults)).toBe(false);
  }
  expect(
    canTryWholeClassWords(source, a5, {
      ...defaults,
      requiredProperties: ["sizes.paddingPt"],
    }),
  ).toBe(false);
});

test("Require intact words, unchanged semantics and rigid lanes", () => {
  const before = { key: "first", splits: 2, lanes: [51, 10] };
  const improved = { ...before, splits: 0, lanes: [51, 10.001] };
  expect(betterClassWords(before, improved)).toBe(true);
  for (const candidate of [
    undefined,
    { ...improved, splits: 1 },
    { ...improved, key: "changed" },
    { ...improved, lanes: [51] },
    { ...improved, lanes: [51, 10.2] },
  ])
    expect(betterClassWords(before, candidate)).toBeFalsy();
  expect(betterClassWords(improved, improved)).toBeFalsy();
});
