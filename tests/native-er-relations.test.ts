import { expect, test } from "bun:test";
import { erRelationCandidate } from "../src/native-er";

const measure = (text: string) =>
  [...text].reduce((sum, c) => sum + (c.charCodeAt(0) < 128 ? 6 : 12), 0);

const source = `erDiagram
 direction LR
 CUSTOMER ||--o{ PURCHASE : "購入内容を受け付けて履歴として保存する"
 PURCHASE {
  string purchaseIdentifier PK "注文の識別子"
 }
 CUSTOMER {
  string id PK
 }
`;

test("ER関係名は表示用改行だけを加え、端点・多重度・識別子と属性は保つ", () => {
  const candidate = erRelationCandidate(source, 446, measure);
  expect(candidate).toContain("<br/>");
  expect(candidate.replaceAll("<br/>", "")).toBe(source);
  expect(candidate).toContain("CUSTOMER ||--o{ PURCHASE");
  expect(candidate).toContain('string purchaseIdentifier PK "注文の識別子"');
});

test("非識別関係、逆向き、空白とCRLFを保存する", () => {
  const text = source
    .replace("LR", "RL")
    .replace("||--o{", "}|..|{")
    .replaceAll("\n", "\r\n");
  const candidate = erRelationCandidate(text, 446, measure);
  expect(candidate).toContain("<br/>");
  expect(candidate.replaceAll("<br/>", "")).toBe(text);
});

test("和文の単語境界を優先し、英語の識別子を途中で切らない", () => {
  const text =
    'erDiagram\n A ||--o{ B : "外部の決済サービスが処理結果を通知する"\n B ||--o{ C : RequestTransactionIdentifier';
  const candidate = erRelationCandidate(text, 446, measure);
  expect(candidate).toContain("<br/>");
  expect(candidate).toContain("RequestTransactionIdentifier");
  expect(candidate).not.toContain("処<br/>理");
  expect(candidate.replaceAll("<br/>", "")).toBe(text);
});

test("明示改行、装飾、エスケープ、コメント、複数文は一切変更しない", () => {
  const texts = [
    'erDiagram\n A ||--o{ B : "注文<br/>を受け付ける"',
    'erDiagram\n A ||--o{ B : "<b>注文を受け付けて処理する</b>"',
    'erDiagram\n A ||--o{ B : "&lt;注文を受け付ける&gt;"',
    'erDiagram\n A ||--o{ B : "注文\\nを受け付ける"',
    'erDiagram\n A ||--o{ B : 受付; B ||--o{ C : "注文の処理を継続する"',
    'erDiagram\n %% A ||--o{ B : "注文の内容を受け付けて処理する"',
  ];
  for (const text of texts)
    expect(erRelationCandidate(text, 446, measure)).toBe(text);
});

test("短い原稿の関係名だけに限定し、不正寸法・長文・過密原稿は退避する", () => {
  for (const width of [0, -1, NaN, Infinity]) {
    expect(erRelationCandidate(source, width, measure)).toBe(source);
  }
  expect(erRelationCandidate(source, 446, () => NaN)).toBe(source);
  const long = source + "\n%% " + "x".repeat(8192);
  expect(erRelationCandidate(long, 446, measure)).toBe(long);
  const dense =
    "erDiagram\n" +
    Array.from(
      { length: 25 },
      (_, i) => ` A${i} ||--o{ B${i} : "外部の注文を処理して記録する"`,
    ).join("\n");
  expect(erRelationCandidate(dense, 446, measure)).toBe(dense);
});
