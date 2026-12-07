import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { erCommentCandidate } from "../src/native-er";

const source = readFileSync(
  new URL(
    "../fixtures/rc37-er-single-table-cases/audit-table.mmd",
    import.meta.url,
  ),
  "utf8",
);
const measure = (text: string) =>
  [...text].reduce(
    (width, char) => width + (char.charCodeAt(0) < 128 ? 6 : 12),
    0,
  );
const candidate = (text = source, width = 446, measureText = measure): string =>
  erCommentCandidate(text, width, measureText, "single-table");
const comments = (text: string) =>
  [...text.matchAll(/"([^"\n]*)"/gu)].map((match) => match[1]);

test("an isolated ER table can use spare A5 width without discarding its existing readable candidate", () => {
  const preceding = erCommentCandidate(source, 446, measure, "readable");
  const proposed = candidate();
  expect(proposed.replaceAll("<br/>", "")).toBe(source);
  expect(comments(proposed)).toHaveLength(8);
  for (const comment of comments(proposed)) {
    expect(comment.split("<br/>")).toHaveLength(2);
    expect(
      Math.max(...comment.split("<br/>").map(measure)),
    ).toBeLessThanOrEqual(302);
  }
  expect(proposed.split("<br/>").length).toBeLessThanOrEqual(
    preceding.split("<br/>").length,
  );
  expect(
    Math.max(...comments(proposed)[0].split("<br/>").map(measure)),
  ).toBeGreaterThan(
    Math.max(...comments(preceding)[0].split("<br/>").map(measure)) + 14,
  );
  expect(erCommentCandidate(source, 446, measure, "readable")).toBe(preceding);
});

test("single-table width does not authorize connected, multiple, styled, aliased or authored-row layouts", () => {
  for (const changed of [
    `${source} AUDIT ||--o{ OTHER : records\n`,
    `${source} OTHER {\n string id\n }\n`,
    source.replace("AUDIT {", 'AUDIT["Authored name"] {'),
    `${source} classDef custom fill:red\n`,
    `%%{init: {"theme":"dark"}}%%\n${source}`,
    source.replace("属性番号0", "属性<br/>番号0"),
    source.replace("属性番号0", "<b>属性</b>番号0"),
    source.replace("属性番号0", "属性&amp;番号0"),
    source.replace("direction TB", "direction TB\n direction LR"),
    source.replace("string attribute0", "unknown quoted field attribute0"),
  ])
    expect(candidate(changed)).toBe(changed);
});

test("uncertain measurement and insufficient paper width leave a single-table source untouched", () => {
  for (const width of [0, -1, 80, Number.NaN, Number.POSITIVE_INFINITY])
    expect(candidate(source, width)).toBe(source);
  for (const value of [Number.NaN, Number.POSITIVE_INFINITY, -1])
    expect(candidate(source, 446, () => value)).toBe(source);
  expect(
    candidate(source, 446, () => {
      throw Error("measure failed");
    }),
  ).toBe(source);
});

test("single-table comments preserve CRLF, direction, record order and long indivisible words", () => {
  const original = source
    .replaceAll("\n", "\r\n")
    .replace("direction TB", "direction RL");
  expect(candidate(original).replaceAll("<br/>", "")).toBe(original);
  const unbroken = source.replace(
    /"[^"\n]*"/gu,
    `"${"identifier".repeat(15)}"`,
  );
  expect(candidate(unbroken)).toBe(unbroken);
});
