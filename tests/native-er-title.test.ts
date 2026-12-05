import { describe, expect, test } from "bun:test";
import { authoredErTitleRows } from "../src/native-er-title";

describe("authored ER heading rows", () => {
  test("keeps explicit rows and exact whitespace in simple quoted aliases", () => {
    const source = `erDiagram
      CUSTOMER["Customer<br/>Account"] {
        string customerIdentifier PK
      }
      台帳["利用者<br />台帳"] {
        string id
      }
      LOG["Audit <br>Log"] {
        string id
      }`;
    const titles = authoredErTitleRows(source);
    expect(titles?.get("CustomerAccount")).toEqual(["Customer", "Account"]);
    expect(titles?.get("利用者台帳")).toEqual(["利用者", "台帳"]);
    expect(titles?.get("Audit Log")).toEqual(["Audit ", "Log"]);
  });
  test("does not authorize markup, entities, blank rows, escapes or ordinary titles", () => {
    for (const title of [
      "Plain",
      "A<br/><b>B</b>",
      "A<br/>&amp;B",
      "A<br/><br/>B",
      "A<br/>B\\nC",
      Array(9).fill("A").join("<br/>"),
    ]) {
      expect(
        authoredErTitleRows(`erDiagram\n A["${title}"] {\n string id\n }`)
          ?.size,
      ).toBe(0);
    }
  });
  test("rejects ambiguous display identities and oversized source", () => {
    expect(
      authoredErTitleRows(
        'erDiagram\n A["A<br/>BC"] {\n }\n B["AB<br/>C"] {\n }',
      ),
    ).toBeUndefined();
    expect(authoredErTitleRows("x".repeat(8193))).toBeUndefined();
  });
  test("ignores commented-out declarations", () => {
    expect(authoredErTitleRows('erDiagram\n %% A["A<br/>B"] {')?.size).toBe(0);
  });
});
