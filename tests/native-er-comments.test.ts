import { describe, expect, test } from "bun:test";
import { plainErCommentRecords } from "../src/native-er-comments";

const source = `erDiagram
 direction LR
 ACCOUNT ||--o{ LEDGER : creates
 ACCOUNT }o..|| LEDGER : reviews
 ACCOUNT {
  string accountIdentifier PK "口座の識別番号"
  string organizationIdentifier FK
 }
 LEDGER {
  string ledgerIdentifier PK, UK "台帳の識別番号"
  datetime reconciledAt "照合の完了日時"
 }
`;

describe("plain source comments for parallel ER table layout", () => {
  test("identifies the original ordered attribute and its whole comment", () => {
    const records = plainErCommentRecords(source);
    expect(records?.get("ACCOUNT")).toEqual([
      {
        type: "string",
        name: "accountIdentifier",
        keys: "PK",
        comment: "口座の識別番号",
      },
      {
        type: "string",
        name: "organizationIdentifier",
        keys: "FK",
        comment: "",
      },
    ]);
    expect(records?.get("LEDGER")?.[0].keys).toBe("PK,UK");
    expect(records?.get("LEDGER")?.[1].comment).toBe("照合の完了日時");
  });
  test("author line breaks, markup and escaped comments never become joined text", () => {
    for (const value of [
      "前半<br/>後半",
      "<b>口座</b>",
      "口座 & 台帳",
      "口座\\n番号",
    ])
      expect(
        plainErCommentRecords(source.replace("口座の識別番号", value)),
      ).toBeUndefined();
  });
  test("ambiguous or unsupported declarations refuse recovery", () => {
    for (const value of [
      source.replace("LEDGER {", "ACCOUNT {"),
      source.replace("ACCOUNT {", 'ACCOUNT["利用者口座"] {'),
      source.replace("  datetime reconciledAt", "  nonsense unexpected ???"),
      source.replace(/\n \}\n$/u, "\n"),
      `${source} THIRD {\n string id\n }\n`,
      source + "x".repeat(8193),
    ])
      expect(plainErCommentRecords(value)).toBeUndefined();
  });
});
