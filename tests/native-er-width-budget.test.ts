import { expect, test } from "bun:test";
import {
  type ErWidthBudgetInput,
  makeErWidthBudget,
} from "../src/native-er-width-budget";

function input(): ErWidthBudgetInput {
  return {
    topology: "three-table-branch",
    source:
      "erDiagram\n direction LR\n HUB ||--o{ UPPER : owns\n HUB ||--o{ LOWER : owns\n HUB {\n string identifier PK\n }\n UPPER {\n string id PK\n }\n LOWER {\n string id PK\n }",
    plannedScale: 1,
    requestedMinFontSizePt: 8,
    measuredMinBodyPt: 9,
    tables: ["HUB", "UPPER", "LOWER"].map((name, index) => ({
      name,
      rank: index === 0 ? 0 : 1,
      minimumWidthPt: index === 0 ? 267 : 57,
      wholeWordMinimumPt: index === 0 ? 259 : 49,
      records: [
        {
          type: "string",
          name: index ? "id" : "identifier",
          keys: "PK",
          comment: "",
        },
      ],
      fonts: [
        {
          family: "Noto Sans CJK JP",
          sizePt: 9,
          weight: "400",
          style: "normal",
          role: "body" as const,
        },
      ],
    })),
    corridors: [
      {
        index: 0,
        minimumWidthPt: 90,
        policyMinimumPt: 66,
        captionMinimumPt: 90,
        markerMinimumPt: 72,
      },
    ],
    outerAllowancePt: 15.75,
    availableWidthPt: 334.488,
  };
}

test("a refused ER trial explains only its measured rank model", () => {
  const result = makeErWidthBudget(input());
  expect(result).toBeDefined();
  expect(result?.model).toBe("separate-horizontal-ranks");
  expect(result?.scope).toBe("refused-stacked-record-trial");
  expect(result?.ranks).toEqual([
    { index: 0, tableNames: ["HUB"], minimumWidthPt: 267 },
    { index: 1, tableNames: ["UPPER", "LOWER"], minimumWidthPt: 57 },
  ]);
  expect(result?.requiredWidthPt).toBeCloseTo(429.75);
  expect(result?.shortfallPt).toBeCloseTo(95.262);
  expect(result?.source).toBe(input().source);
});

test("a fitting or unmeasured budget does not create an overflow explanation", () => {
  const fitting = input();
  fitting.availableWidthPt = 430;
  expect(makeErWidthBudget(fitting)).toBeUndefined();
  for (const invalid of [NaN, Infinity, 0, -1]) {
    const changed = input();
    changed.tables[0].minimumWidthPt = invalid;
    expect(makeErWidthBudget(changed)).toBeUndefined();
  }
  const empty = input();
  empty.tables[0].fonts = [];
  expect(makeErWidthBudget(empty)).toBeUndefined();
});

test("the width explanation cannot certify measurements below the requested floor", () => {
  const changed = input();
  changed.requestedMinFontSizePt = 10;
  expect(makeErWidthBudget(changed)).toBeUndefined();
  changed.measuredMinBodyPt = 10;
  expect(makeErWidthBudget(changed)).toBeUndefined();
  for (const table of changed.tables) table.fonts[0].sizePt = 10;
  expect(makeErWidthBudget(changed)).toBeDefined();
});

test("rank ownership, source, font and corridor inputs must be complete", () => {
  for (const mutate of [
    (value: ErWidthBudgetInput) => {
      value.topology = "unknown" as ErWidthBudgetInput["topology"];
    },
    (value: ErWidthBudgetInput) => {
      value.source = "";
    },
    (value: ErWidthBudgetInput) => {
      value.tables[1].name = "HUB";
    },
    (value: ErWidthBudgetInput) => {
      value.tables[2].rank = 2;
    },
    (value: ErWidthBudgetInput) => {
      value.tables[0].records = [];
    },
    (value: ErWidthBudgetInput) => {
      value.tables[0].fonts[0].family = "";
    },
    (value: ErWidthBudgetInput) => {
      value.tables[0].wholeWordMinimumPt = 300;
    },
    (value: ErWidthBudgetInput) => {
      value.corridors[0].minimumWidthPt = 50;
    },
    (value: ErWidthBudgetInput) => {
      value.corridors = [];
    },
  ]) {
    const changed = input();
    mutate(changed);
    expect(makeErWidthBudget(changed)).toBeUndefined();
  }
});

test("a four-table continuation retains its third rank and both corridors", () => {
  const changed = input();
  changed.topology = "four-table-continuation";
  changed.tables.push({
    ...changed.tables[2],
    name: "FINAL",
    rank: 2,
    minimumWidthPt: 46,
    wholeWordMinimumPt: 38,
  });
  changed.corridors.push({
    index: 1,
    minimumWidthPt: 48,
    policyMinimumPt: 48,
    captionMinimumPt: 30,
    markerMinimumPt: 40,
  });
  const result = makeErWidthBudget(changed);
  expect(result?.ranks).toHaveLength(3);
  expect(result?.requiredWidthPt).toBeCloseTo(523.75);
  changed.tables[3].rank = 1;
  expect(makeErWidthBudget(changed)).toBeUndefined();
});

test("a returned record owns its data and refuses overflowing finite sums", () => {
  const changed = input();
  const result = makeErWidthBudget(changed);
  changed.tables[0].records[0].name = "changed";
  changed.tables[0].fonts[0].sizePt = 7;
  changed.corridors[0].minimumWidthPt = 1000;
  expect(result?.tables[0].records[0].name).toBe("identifier");
  expect(result?.tables[0].fonts[0].sizePt).toBe(9);
  expect(result?.corridors[0].minimumWidthPt).toBe(90);
  const extreme = input();
  extreme.tables.forEach((table) => {
    table.minimumWidthPt = 1e308;
  });
  expect(makeErWidthBudget(extreme)).toBeUndefined();
});
