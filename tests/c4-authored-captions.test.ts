import { expect, test } from "bun:test";
import {
  c4AuthoredCandidateFits,
  c4AuthoredCaptionPlan,
  sameC4AuthoredDrawing,
} from "../src/c4-authored-captions";

const single = `C4Container
Container(api, "Order API", "Web", "Accept orders")
ContainerDb(db, "Order register", "SQL", "Keep orders")
Rel(api, db, "Save the whole order", "SQL")
UpdateRelStyle(api, db, $offsetX="12", $offsetY="-24")`;
const grouped = `C4Container
System_Boundary(search, "Search system") {
  ContainerDb(db, "Register", "SQL", "Keep records")
  Container(worker, "Indexer", "Worker", "Apply changes")
  ContainerDb(index, "Index", "Search", "Prepare records")
  Container(api, "Query API", "Web", "Accept queries")
}
Rel(db, worker, "Changes")
Rel(worker, index, "Update index")
Rel(api, index, "Search")
UpdateLayoutConfig($c4ShapeInRow="2", $c4BoundaryInRow="1")
UpdateRelStyle(db, worker, $offsetX="0", $offsetY="-36")`;

test("an unconfigured two-node diagram gets one bounded display-only column", () => {
  const plan = c4AuthoredCaptionPlan(single);
  expect(plan?.columns).toBe(1);
  expect(plan?.marginPx).toBe(42);
  expect(plan?.source).toBe(single);
  expect(plan?.displaySource).toBe(
    `${single}\nUpdateLayoutConfig($c4ShapeInRow="1", $c4BoundaryInRow="1")`,
  );
  expect(plan?.locked).toEqual({ index: 0, offsetX: 12, offsetY: -24 });
});

test("an authored two-column layout and caption offsets are retained literally", () => {
  const plan = c4AuthoredCaptionPlan(grouped);
  expect(plan?.columns).toBe(2);
  expect(plan?.marginPx).toBe(60);
  expect(plan?.displaySource).toBe(grouped);
  expect(plan?.boundary).toEqual({ alias: "search", name: "Search system" });
  expect(plan?.nodes.map((node) => node.alias)).toEqual([
    "db",
    "worker",
    "index",
    "api",
  ]);
  expect(plan?.locked).toEqual({ index: 0, offsetX: 0, offsetY: -36 });
});

test("source comments and Unicode names cannot become calls or grouping", () => {
  const source = grouped
    .replace('"Search system"', '"検索システム"')
    .replace('"Changes"', '"Changes %% Rel(x,y) { }"')
    .replace("Rel(worker,", "%% Unknown(x,y) { }\nRel(worker,");
  expect(c4AuthoredCaptionPlan(source)?.boundary?.name).toBe("検索システム");
  expect(c4AuthoredCaptionPlan(source)?.relations[0].label).toContain("%%");
});

test("unproved author controls and topologies do not receive a candidate", () => {
  const variants = [
    single.replace("C4Container", "C4Dynamic"),
    single.replace("ContainerDb", "Person"),
    single.replace("Rel(api", "BiRel(api"),
    single.replace('"Save the whole order"', '"Save<br/>order"'),
    single.replace('"Save the whole order"', '"Save &amp; order"'),
    single.replace('$offsetX="12"', "$offsetX=expression"),
    single.replace('$offsetY="-24"', '$offsetY="-400"'),
    single.replace('$offsetY="-24"', '$textColor="red"'),
    `${single}\nUpdateElStyle(api, $bgColor="red")`,
    `${single}\nRel(api, db, "Second")`,
    `${single}\nRel(db, api, "Return")`,
    `${single}\nUpdateLayoutConfig($c4ShapeInRow="2")`,
    single.replace('"Order register"', '"Order API"'),
    grouped.replace('$c4ShapeInRow="2"', '$c4ShapeInRow="1"'),
    grouped.replace('$c4BoundaryInRow="1"', '$c4BoundaryInRow="2"'),
    grouped.replace("System_Boundary", "Container_Boundary"),
    grouped.replace(
      'Container(api, "Query API", "Web", "Accept queries")\n}',
      '}\nContainer(api, "Query API", "Web", "Accept queries")',
    ),
    grouped.replace('"Changes"', '"Search"'),
    grouped.replace('Rel(api, index, "Search")', 'Rel(api, unknown, "Search")'),
    `${grouped}\nUpdateRelStyle(api, index, $offsetX="0", $offsetY="0")`,
    `${grouped}\ntitle Unproved title`,
  ];
  for (const source of variants)
    expect(c4AuthoredCaptionPlan(source), source).toBeUndefined();
});

test("a caption candidate must fit at the planned scale without reducing physical type", () => {
  const paper = { widthPt: 510, heightPt: 757, plannedScale: 1 };
  expect(c4AuthoredCandidateFits(8.61, 8.61, [0, 0, 570, 548], paper)).toBe(
    true,
  );
  expect(
    c4AuthoredCandidateFits(8.61, 8.61, [0, 0, 570, 548], {
      ...paper,
      widthPt: 334,
    }),
  ).toBe(false);
  expect(c4AuthoredCandidateFits(8.61, 8.6, [0, 0, 300, 300], paper)).toBe(
    false,
  );
  expect(
    c4AuthoredCandidateFits(8.61, 8.61, [0, 0, 300, 300], {
      ...paper,
      plannedScale: 0.8,
    }),
  ).toBe(false);
  expect(
    c4AuthoredCandidateFits(8.61, 11, [0, 0, 300, 300], {
      ...paper,
      plannedScale: 0.8,
    }),
  ).toBe(true);
  const reduced = { ...paper, plannedScale: 0.75 };
  expect(
    c4AuthoredCandidateFits(6.45, 8.61, [0, 0, 300, 300], reduced, 8),
  ).toBe(false);
  const custom = { ...paper, plannedScale: 0.875 };
  expect(c4AuthoredCandidateFits(7.53, 8.61, [0, 0, 300, 300], custom, 7)).toBe(
    true,
  );
  expect(c4AuthoredCandidateFits(7.53, 8.61, [0, 0, 300, 300], custom, 8)).toBe(
    false,
  );
  for (const value of [NaN, Infinity, -1, 0])
    expect(c4AuthoredCandidateFits(8.61, value, [0, 0, 300, 300], paper)).toBe(
      false,
    );
});

test("final native-offset checks retain all locked rows, shape geometry and endpoint owners", () => {
  const base = {
    signature: "source-bound shapes, groups and relations",
    rows: [["api"], ["db"]],
    nodes: [
      [0, 0, 155, 85],
      [0, 169, 155, 282],
    ],
    endpoints: [[77.5, 85, 77.5, 169]],
    locked: {
      signature: "text, coordinates, styles and native marker",
      relativeAnchors: [
        [12, -24],
        [12, -5],
      ],
    },
  };
  expect(sameC4AuthoredDrawing(base, structuredClone(base))).toBe(true);
  expect(sameC4AuthoredDrawing(base, undefined)).toBe(false);
  expect(sameC4AuthoredDrawing(undefined, base)).toBe(false);
  for (const value of [
    { ...base, signature: "missing relationship" },
    { ...base, rows: [["db"], ["api"]] },
    {
      ...base,
      nodes: [
        [1, 0, 156, 85],
        [0, 169, 155, 282],
      ],
    },
    { ...base, endpoints: [[77.5, 85, 78.5, 169]] },
    {
      ...base,
      locked: { ...base.locked, signature: "changed native caption style" },
    },
    {
      ...base,
      locked: {
        ...base.locked,
        relativeAnchors: [
          [12, -23],
          [12, -5],
        ],
      },
    },
  ])
    expect(sameC4AuthoredDrawing(base, value)).toBe(false);
});
