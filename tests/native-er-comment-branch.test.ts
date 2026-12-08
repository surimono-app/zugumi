import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import {
  erRecordRelations,
  erThreeRecordRelations,
} from "../src/native-er-record-graph";

const source = readFileSync(
  new URL("../fixtures/rc36-er-cases/unbroken-lr.mmd", import.meta.url),
  "utf8",
);

test("two-edge ER record binding preserves ordered ends, glyphs and captions", () => {
  expect(erRecordRelations(source, 2)).toEqual([
    {
      from: "PURCHASE",
      to: "PAYMENT_ATTEMPT",
      start: "onlyOne",
      end: "zeroOrMore",
      dashed: false,
      label: "requests",
    },
    {
      from: "PURCHASE",
      to: "CUSTOMER",
      start: "zeroOrMore",
      end: "onlyOne",
      dashed: false,
      label: "belongs",
    },
  ]);
  expect(
    erRecordRelations(source.replace("||--o{", "|o..||"), 2)?.[0],
  ).toMatchObject({
    start: "zeroOrOne",
    end: "onlyOne",
    dashed: true,
  });
  expect(erThreeRecordRelations(source)).toBeUndefined();
});

test("record relations reject missing, extra and ambiguous source syntax", () => {
  for (const value of [
    source.replace("direction LR", "direction TB"),
    source.replace("direction LR", "direction LR\n direction LR"),
    source.replace(" : requests", " : <b>requests</b>"),
    source.replace("||--o{", "invalid"),
    `${source}\nCUSTOMER ||--o{ PAYMENT_ATTEMPT : authorizes`,
  ])
    expect(erRecordRelations(value, 2)).toBeUndefined();
  const three = `${source}\nCUSTOMER ||--o{ PAYMENT_ATTEMPT : authorizes`;
  expect(erRecordRelations(three, 3)).toEqual(erThreeRecordRelations(three));
  expect(erThreeRecordRelations(three)).toHaveLength(3);
});
