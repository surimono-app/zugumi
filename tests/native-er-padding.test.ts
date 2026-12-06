import { expect, test } from "bun:test";
import {
  plainErCellRecords,
  plainErCommentRecords,
} from "../src/native-er-comments";
import { stretchErPathY } from "../src/native-er-padding";

test("vertical ER spacing preserves every horizontal coordinate and endpoint order", () => {
  expect(
    stretchErPathY(
      "M10,20 L30,40 Q50,60 70,80 C90,100 110,120 130,140",
      1.5,
      10,
    ),
  ).toBe("M10,35 L30,65 Q50,95,70,125 C90,155,110,185,130,215");
  expect(stretchErPathY("M1,2L3,4", 1, 200)).toBe("M1,2 L3,4");
});

test("unknown or malformed ER route geometry remains native", () => {
  for (const path of [
    "m1,2l3,4",
    "M1,2H3",
    "M1,2A1,2,0,0,0,3,4",
    "M1,2Z",
    "M1,2",
    "M1,2L3",
    "M1,2 LNaN,4",
    "L1,2",
    "M1,2M3,4",
    "M1e99,2L3,4",
    "M1,2 suffix",
    "",
  ])
    expect(stretchErPathY(path, 1.1, 0)).toBeUndefined();
  for (const scale of [0, -1, 0.9, 2.1, Number.NaN, Number.POSITIVE_INFINITY])
    expect(stretchErPathY("M1,2L3,4", scale, 0)).toBeUndefined();
  expect(stretchErPathY("M1,2L3,4", 1.1, Number.NaN)).toBeUndefined();
  expect(stretchErPathY("M1,2L3,4", 1.1, Number.MAX_VALUE)).toBeUndefined();
});

test("spacing records bind complete plain tables without extending the old two-table contract", () => {
  const source =
    'erDiagram\nA {\n string itemIdentifier PK "Item description"\n}\nB {\n string recordIdentifier\n}\nC {\n int quantity\n}\nA ||--o{ B : records\nA ||--o{ C : contains';
  expect([...(plainErCellRecords(source)?.keys() ?? [])]).toEqual([
    "A",
    "B",
    "C",
  ]);
  expect(plainErCellRecords(source)?.get("A")).toEqual([
    {
      type: "string",
      name: "itemIdentifier",
      keys: "PK",
      comment: "Item description",
    },
  ]);
  expect(plainErCommentRecords(source)).toBeUndefined();
  for (const changed of [
    source.replace("Item description", "Item<br/>description"),
    source.replace("Item description", "<b>Item</b> description"),
    source.replace("A {", 'A["Displayed alias"] {'),
    `${source}\nA {\n string duplicate\n}`,
    `${source}\n%%${"x".repeat(8193)}`,
  ])
    expect(plainErCellRecords(changed)).toBeUndefined();
});
