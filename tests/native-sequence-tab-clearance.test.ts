import { expect, test } from "bun:test";
import { sequenceTabClearanceAdmitted } from "../src/native-sequence-tab-clearance";
import type { SequenceTabInsets } from "../src/native-sequence-tabs";

const before = {
  signature: "one source-matched loop",
  count: 1,
  minimumInsetPx: -2.61,
  ink: { signature: "same events and enclosed lifelines", contacts: [] },
} satisfies SequenceTabInsets;
const after = { ...before, minimumInsetPx: 4 };

test("a measured keyword overhang can gain padding without changing its frame or events", () => {
  expect(sequenceTabClearanceAdmitted(before, after, 3.2)).toBe(true);
  expect(sequenceTabClearanceAdmitted(after, after, 3.2)).toBe(false);
  expect(sequenceTabClearanceAdmitted(before, before, 3.2)).toBe(false);
});

test("a larger tab cannot cover a new message, activation or marker", () => {
  for (const contact of ["message:i4", "activation:P1", "marker:i6"])
    expect(
      sequenceTabClearanceAdmitted(
        before,
        { ...after, ink: { ...after.ink, contacts: [contact] } },
        3.2,
      ),
    ).toBe(false);
  const retained = {
    ...before,
    ink: { ...before.ink, contacts: ["activation:P0"] },
  };
  expect(
    sequenceTabClearanceAdmitted(
      retained,
      { ...after, ink: retained.ink },
      3.2,
    ),
  ).toBe(true);
});

test("unknown ownership, incomplete geometry and multiple frames retain the original", () => {
  for (const changed of [
    { count: 2 },
    { signature: "another frame" },
    { ink: undefined },
    { ink: { signature: "changed frame membership", contacts: [] } },
    { minimumInsetPx: NaN },
    { minimumInsetPx: 3 },
  ])
    expect(
      sequenceTabClearanceAdmitted(before, { ...after, ...changed }, 3.2),
    ).toBe(false);
  expect(sequenceTabClearanceAdmitted(undefined, after, 3.2)).toBe(false);
  expect(sequenceTabClearanceAdmitted(before, undefined, 3.2)).toBe(false);
  expect(
    sequenceTabClearanceAdmitted({ ...before, ink: undefined }, after, 3.2),
  ).toBe(false);
  expect(
    sequenceTabClearanceAdmitted({ ...before, count: 2 }, after, 3.2),
  ).toBe(false);
});

test("unmeasured type never establishes a keyword padding target", () => {
  for (const inset of [NaN, Infinity, 0, -1])
    expect(sequenceTabClearanceAdmitted(before, after, inset)).toBe(false);
});
