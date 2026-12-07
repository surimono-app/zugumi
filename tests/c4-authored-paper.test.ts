import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import {
  c4AuthoredCandidateFits,
  c4AuthoredCaptionCandidates,
  planC4AuthoredBoundary,
} from "../src/c4-authored-captions";

const grouped = readFileSync(
  new URL(
    "../fixtures/c4-refinement-cases/c4-one-authored-caption.mmd",
    import.meta.url,
  ),
  "utf8",
);

test("an authored two-column diagram can trade node width for caption clearance", () => {
  const candidates = c4AuthoredCaptionCandidates(grouped);
  expect(candidates).toHaveLength(3);
  const [ordinary, narrow, compact] = candidates;
  expect(ordinary.marginPx).toBe(60);
  expect(narrow.widthPx).toBe(132);
  expect(compact.widthPx).toBe(120);
  expect(narrow.marginPx).toBe(60);
  expect(narrow.boundaryInsetPx).toBe(20);
  expect(narrow.columns).toBe(2);
  expect(narrow.displaySource).toBe(grouped);
  expect(narrow.source).toBe(grouped);
  expect(narrow.locked).toEqual(ordinary.locked);
  expect(narrow.nodes).toEqual(ordinary.nodes);
  expect(narrow.relations).toEqual(ordinary.relations);
  // The A5 alternative reserves a wider caption gap than the 44 px compact
  // baseline, while leaving enough width for two complete native node boxes.
  expect(2 * narrow.marginPx).toBeGreaterThan(44);
  expect(2 * (narrow.widthPx ?? NaN) + 2 * narrow.marginPx + 60).toBeLessThan(
    446,
  );
});

test("only unused horizontal boundary margins are reclaimed", () => {
  const frame = { left: 0, top: 0, right: 500, bottom: 560 };
  const children = [
    { left: 60, top: 80, right: 180, bottom: 180 },
    { left: 300, top: 80, right: 420, bottom: 180 },
    { left: 60, top: 300, right: 180, bottom: 400 },
    { left: 300, top: 300, right: 420, bottom: 400 },
  ];
  expect(planC4AuthoredBoundary(frame, children)).toEqual({
    left: 40,
    right: 440,
    top: 0,
    bottom: 560,
  });
  expect(planC4AuthoredBoundary(frame, children.slice(1))).toBeUndefined();
  expect(
    planC4AuthoredBoundary(frame, [
      { ...children[0], left: -1 },
      ...children.slice(1),
    ]),
  ).toBeUndefined();
  expect(
    planC4AuthoredBoundary({ ...frame, right: Infinity }, children),
  ).toBeUndefined();
  expect(
    planC4AuthoredBoundary({ ...frame, left: 42, right: 438 }, children),
  ).toBeUndefined();
});

test("a narrow candidate still has to fit without reducing the selected physical type", () => {
  const paper = { widthPt: 334, heightPt: 510, plannedScale: 1 };
  expect(c4AuthoredCandidateFits(8.61, 8.61, [0, 0, 570, 548], paper)).toBe(
    false,
  );
  expect(c4AuthoredCandidateFits(8.61, 8.61, [0, 0, 420, 548], paper)).toBe(
    true,
  );
  expect(c4AuthoredCandidateFits(8.61, 8.6, [0, 0, 420, 548], paper)).toBe(
    false,
  );
  expect(c4AuthoredCandidateFits(8.61, 8.61, [0, 0, 420, 700], paper)).toBe(
    false,
  );
});

test("an unconfigured pair and unproved source controls keep their bounded handling", () => {
  const pair = readFileSync(
    new URL("../fixtures/paper-cases/c4-author-position.mmd", import.meta.url),
    "utf8",
  );
  expect(c4AuthoredCaptionCandidates(pair)).toHaveLength(1);
  for (const source of [
    grouped.replace('$c4ShapeInRow="2"', '$c4ShapeInRow="1"'),
    `${grouped}\nUpdateElStyle(worker, $bgColor="red")`,
    grouped.replace("Container(worker", "Person(worker"),
  ])
    expect(c4AuthoredCaptionCandidates(source)).toEqual([]);
});
