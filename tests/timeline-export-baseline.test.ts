import { expect, test } from "bun:test";
import {
  plainTimelineCardLine,
  plainTimelineForPortableBaseline,
} from "../src/engines/timeline-labels";

test("known plain timeline manuscripts are eligible including wrapped titles", () => {
  expect(
    plainTimelineForPortableBaseline(
      "timeline\n  title 障害対応\n  10時 : 監視",
    ),
  ).toBe(true);
  expect(
    plainTimelineForPortableBaseline("timeline\n  %% caption\n  1 : step"),
  ).toBe(true);
});

test("does not enable the compatibility hint for authored styling or markup", () => {
  for (const input of [
    "---\nconfig:\n  theme: base\n---\ntimeline\n  Q1 : action",
    '%%{init: {"theme":"base"}}%%\ntimeline\n  Q1 : action',
    "timeline\n  1 : item<br/>custom",
    "timeline\n  CSSClass item accented",
    "timeline\n  style item fill:#ff9",
    "timeline\n  classDef styled stroke:#555",
    "timeline\n  linkStyle 0 stroke:#555",
    `timeline\n  1 : ${"長".repeat(8192)}`,
  ]) {
    expect(plainTimelineForPortableBaseline(input)).toBe(false);
  }
});

test("a single DOM text run is not necessarily a single line", () => {
  expect(plainTimelineCardLine("通知が遅延")).toBe(true);
  for (const value of [
    "通知が\n遅延",
    "続\rき",
    "続\u0085き",
    "続\u2028き",
    "続\u2029き",
    " ",
    "",
  ]) {
    expect(plainTimelineCardLine(value)).toBe(false);
  }
});
