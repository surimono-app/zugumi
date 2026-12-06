import { expect, test } from "bun:test";
import {
  erFourTableBranch,
  erFourTableRelations,
} from "../src/native-er-four-table";

const boxes = [
  { x: 0, y: 60, width: 90, height: 80 },
  { x: 180, y: 0, width: 90, height: 100 },
  { x: 180, y: 160, width: 80, height: 70 },
  { x: 360, y: 20, width: 70, height: 60 },
];
const edges: Array<[number, number]> = [
  [0, 1],
  [0, 2],
  [1, 3],
];

test("a four-table branch retains its three ranks and middle-row order", () => {
  expect(erFourTableBranch(boxes, edges, 1)).toEqual({
    hub: 0,
    branches: [1, 2],
    through: 1,
    end: 3,
    side: 1,
  });
  expect(
    erFourTableBranch(
      boxes.map((b) => ({ ...b, x: -b.x - b.width })),
      edges,
      -1,
    ),
  ).toEqual({ hub: 0, branches: [1, 2], through: 1, end: 3, side: -1 });
  expect(
    erFourTableBranch(
      boxes,
      [
        [1, 0],
        [2, 0],
        [3, 2],
      ],
      1,
    ),
  ).toEqual({ hub: 0, branches: [1, 2], through: 2, end: 3, side: 1 });
});

test("cycles, stars, parallel edges, same-rank continuation and extra nodes refuse", () => {
  for (const changed of [
    [
      [0, 1],
      [1, 2],
      [2, 0],
    ],
    [
      [0, 1],
      [0, 2],
      [0, 3],
    ],
    [
      [0, 1],
      [0, 2],
      [0, 1],
    ],
    [
      [0, 1],
      [0, 2],
      [1, 4],
    ],
    [
      [0, 1],
      [0, 2],
      [1, -1],
    ],
    [
      [0, 1],
      [0, 2],
      [1, 1.5],
    ],
  ] as Array<Array<[number, number]>>)
    expect(erFourTableBranch(boxes, changed, 1)).toBeUndefined();
  for (const changed of [
    [...boxes, boxes[0]],
    boxes.map((b, i) => (i === 3 ? { ...b, x: 185 } : b)),
    boxes.map((b, i) => (i === 2 ? { ...b, y: 80 } : b)),
    boxes.map((b, i) => (i === 0 ? { ...b, width: 0 } : b)),
    boxes.map((b, i) => (i === 0 ? { ...b, y: Infinity } : b)),
  ])
    expect(erFourTableBranch(changed, edges, 1)).toBeUndefined();
  expect(erFourTableBranch(boxes, edges, -1)).toBeUndefined();
});

const source = `erDiagram
 direction LR
 ACCOUNT ||--o{ LEDGER : records
 ACCOUNT }|..o| ARCHIVE : "copies"
 LEDGER }o--|| REVIEW : reviewed
 ACCOUNT {
 string accountIdentifier PK "Account record"
 }
 LEDGER {
 string ledgerIdentifier PK, FK
 }
 ARCHIVE {
 string archiveIdentifier PK
 }
 REVIEW {
 string reviewIdentifier PK
 }
 classDef accent fill:#eee,stroke:#222
 class ACCOUNT accent
`;

test("each ordered relation binds its label, cardinality and identifying pattern", () => {
  expect(erFourTableRelations(source)).toEqual([
    {
      from: "ACCOUNT",
      to: "LEDGER",
      start: "onlyOne",
      end: "zeroOrMore",
      dashed: false,
      label: "records",
    },
    {
      from: "ACCOUNT",
      to: "ARCHIVE",
      start: "oneOrMore",
      end: "zeroOrOne",
      dashed: true,
      label: "copies",
    },
    {
      from: "LEDGER",
      to: "REVIEW",
      start: "zeroOrMore",
      end: "onlyOne",
      dashed: false,
      label: "reviewed",
    },
  ]);
});

test("unknown relation syntax and authored caption markup never authorize reflow", () => {
  for (const changed of [
    source.replace("direction LR", "direction TB"),
    source.replace("direction LR", "direction LR\n direction RL"),
    source.replace("ACCOUNT ||--o{ LEDGER", "ACCOUNT ||--|| LEDGER[Ledger]"),
    source.replace('"copies"', '"copy<br/>record"'),
    source.replace(": reviewed", ': "review & verify"'),
    source.replace("LEDGER }o--|| REVIEW : reviewed", ""),
    `${source} ACCOUNT ||--o{ REVIEW : repeats\n`,
    `${source} unknown declaration\n`,
    source + "x".repeat(8193),
  ])
    expect(erFourTableRelations(changed)).toBeUndefined();
});
