import { describe, expect, test } from "bun:test";
import { authoredClassTitleRows } from "../src/native-class-title";

describe("Authored class headings", () => {
  test("keeps explicit English and Japanese rows without changing whitespace", () => {
    const source = [
      "classDiagram",
      'class Port["Access<br/>Request"]',
      'class Account["利用者<br>口座"] {',
      "+String customerIdentifier",
      "}",
    ].join("\n");
    expect(authoredClassTitleRows(source)).toEqual(
      new Map([
        ["Port", ["Access", "Request"]],
        ["Account", ["利用者", "口座"]],
      ]),
    );
  });

  test("does not authorize a declaration inside a comment", () => {
    expect(
      authoredClassTitleRows('%% class Port["Access<br/>Request"]'),
    ).toEqual(new Map());
  });

  test.each([
    ["blank", "Access<br/><br/>Request"],
    ["markup", "Access<br/><b>Request</b>"],
    ["entity", "Access<br/>Request &amp; Policy"],
    ["escape", "Access<br/>Request\\nPolicy"],
    ["one-row", "AccessRequest"],
    ["too-many-rows", Array(9).fill("Access").join("<br/>")],
    ["long-title", `Access<br/>${"x".repeat(512)}`],
  ])("leaves a %s heading to the renderer", (_name, value) => {
    expect(authoredClassTitleRows(`class Port["${value}"]`)).toEqual(new Map());
  });

  test("requires an unambiguous displayed title across declarations", () => {
    expect(
      authoredClassTitleRows(
        'class A["Access<br/>Request"]\nclass B["AccessR<br/>equest"]',
      ),
    ).toBeUndefined();
  });

  test("bounds the source before attempting to match headings", () => {
    expect(
      authoredClassTitleRows(
        `class Port["Access<br/>Request"]\n%%${"x".repeat(8193)}`,
      ),
    ).toBeUndefined();
  });

  test("does not authorize duplicate class identifiers", () => {
    expect(
      authoredClassTitleRows(
        'class Port["Access<br/>Request"]\nclass Port["Other<br/>Heading"]',
      ),
    ).toBeUndefined();
  });
});
