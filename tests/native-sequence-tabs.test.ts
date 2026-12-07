import { expect, test } from "bun:test";
import { preferSequenceTabCandidate } from "../src/native-sequence-tabs";

const reading = {
  complete: true,
  measuredLabels: 4,
  unmeasuredLabels: 0,
  wordSplitLabels: 0,
  wordSplits: 0,
  stackedLabels: 0,
  signature: "complete source labels and authored rows",
  details: [],
  reasons: [],
};
const before = {
  textKey: "the same ordered text",
  textCount: 24,
  outsideLabels: 0,
  overfullLabels: 0,
  overlappingLabels: 0,
  readability: reading,
  smallestTextPt: 9,
  scale: 1,
  tabs: {
    signature: "critical,loop",
    count: 2,
    minimumInsetPx: -2.9,
    ink: {
      signature: "source-bound messages, activations and marker ends",
      contacts: ['["i8","activation","i1","P1"]'],
    },
  },
};
const after = {
  ...before,
  tabs: { ...before.tabs, minimumInsetPx: 3 },
};

test("a separate tab candidate can improve clearance without replacing the original fragment trial", () => {
  expect(preferSequenceTabCandidate(before, after)).toBe(true);
  expect(preferSequenceTabCandidate(after, after)).toBe(false);
  expect(preferSequenceTabCandidate(before, before)).toBe(false);
});

test("tab padding cannot trade away text size, source rows or measured geometry", () => {
  for (const changed of [
    { smallestTextPt: 8.99 },
    { smallestTextPt: undefined },
    { smallestTextPt: NaN },
    { scale: NaN },
    { scale: 0 },
    { textKey: "missing condition" },
    { textCount: 201 },
    { outsideLabels: 1 },
    { overfullLabels: 1 },
    { overlappingLabels: 1 },
    { overlappingLabels: null },
    { readability: { ...reading, complete: false } },
    { readability: { ...reading, signature: "changed row" } },
    { readability: { ...reading, wordSplits: 1 } },
    { readability: { ...reading, stackedLabels: 1 } },
    { tabs: undefined },
    { tabs: { ...after.tabs, signature: "critical" } },
    { tabs: { ...after.tabs, count: 1 } },
    { tabs: { ...after.tabs, minimumInsetPx: 1 } },
    { tabs: { ...after.tabs, minimumInsetPx: NaN } },
  ])
    expect(preferSequenceTabCandidate(before, { ...after, ...changed })).toBe(
      false,
    );
});

test("unknown baseline measurements do not authorize a tab candidate", () => {
  for (const changed of [
    { readability: undefined },
    { readability: { ...reading, complete: false } },
    { overlappingLabels: null },
    { tabs: undefined },
    { smallestTextPt: NaN },
    { smallestTextPt: 0 },
  ])
    expect(preferSequenceTabCandidate({ ...before, ...changed }, after)).toBe(
      false,
    );
});

test("tab clearance is compared in final physical units", () => {
  expect(
    preferSequenceTabCandidate(before, {
      ...after,
      scale: 0.5,
      tabs: { ...after.tabs, minimumInsetPx: 6 },
    }),
  ).toBe(true);
  expect(preferSequenceTabCandidate(before, { ...after, scale: 0.5 })).toBe(
    false,
  );
});

test("larger tabs cannot introduce a contact with a different event or marker", () => {
  const existing = before.tabs.ink.contacts;
  for (const contact of [
    '["i8","activation","i2","P2"]',
    '["i8","message","i3","P1","P2"]',
    '["i8","marker-end","i3","P1","P2"]',
  ]) {
    for (const contacts of [[...existing, contact], [contact]])
      expect(
        preferSequenceTabCandidate(before, {
          ...after,
          tabs: { ...after.tabs, ink: { ...after.tabs.ink, contacts } },
        }),
      ).toBe(false);
  }
  expect(
    preferSequenceTabCandidate(before, {
      ...after,
      tabs: { ...after.tabs, ink: { ...after.tabs.ink, contacts: [] } },
    }),
  ).toBe(true);
});

test("unknown or changed event ownership retains the preceding candidate", () => {
  for (const ink of [
    undefined,
    { ...after.tabs.ink, signature: "a different activation owner" },
  ])
    expect(
      preferSequenceTabCandidate(before, {
        ...after,
        tabs: { ...after.tabs, ink },
      }),
    ).toBe(false);
  expect(
    preferSequenceTabCandidate(
      { ...before, tabs: { ...before.tabs, ink: undefined } },
      after,
    ),
  ).toBe(false);
});

test("tab-only improvements cannot change which lifelines a frame encloses", () => {
  const candidate = (members: string[]) => ({
    ...after,
    tabs: {
      ...after.tabs,
      ink: {
        ...after.tabs.ink,
        signature: JSON.stringify({ frameMembers: [["i8", members]] }),
      },
    },
  });
  const preceding = {
    ...candidate(["P0", "P1", "P2"]),
    tabs: {
      ...candidate(["P0", "P1", "P2"]).tabs,
      minimumInsetPx: before.tabs.minimumInsetPx,
    },
  };
  expect(
    preferSequenceTabCandidate(preceding, candidate(["P0", "P1", "P2"])),
  ).toBe(true);
  expect(preferSequenceTabCandidate(preceding, candidate(["P1", "P2"]))).toBe(
    false,
  );
  expect(
    preferSequenceTabCandidate(preceding, candidate(["P0", "P1", "P2", "P3"])),
  ).toBe(false);
});
