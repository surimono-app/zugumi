import { expect, test } from "bun:test";
import { erCommentCandidate } from "../src/native-er";

const measure = (s: string) => [...s].length * 12;

test("ERの属性コメントだけを折り返し、識別子・キー・方向・関係を保つ", () => {
  const source = `erDiagram
  direction RL
  ORDER ||--|{ ORDER_ITEM : "一つ以上の注文明細を保持する"
  ORDER {
    string paymentTransactionIdentifier FK, UK "外部決済サービスの取引識別子"
  }
`;
  const candidate = erCommentCandidate(source, 446, measure);
  expect(candidate).toContain("<br/>");
  expect(candidate.replaceAll("<br/>", "")).toBe(source);
  expect(candidate).toContain(
    'ORDER ||--|{ ORDER_ITEM : "一つ以上の注文明細を保持する"',
  );
  expect(candidate).toContain("direction RL");
  expect(candidate).toContain("paymentTransactionIdentifier FK, UK");
});

test("ERの作者指定改行・HTML・エスケープを含むコメントは変更しない", () => {
  const source = `erDiagram
  ORDER {
    string id PK "注文<br/>識別子"
    string text "意味を持つ &lt;entity&gt;"
    string note "<b>属性の説明</b>"
  }
`;
  expect(erCommentCandidate(source, 420, measure)).toBe(source);
});

test("狭い本文では説明列を3文字幅まで調整し、識別子の列を削らない", () => {
  const source =
    'erDiagram\n PAYMENT {\n string paymentAttemptIdentifier PK "決済を再照会するための受付番号"\n }';
  const candidate = erCommentCandidate(source, 446, measure);
  expect(candidate).toContain('paymentAttemptIdentifier PK "決済を<br/>');
  expect(candidate.replaceAll("<br/>", "")).toBe(source);
  expect(erCommentCandidate(source, 680, measure).split("<br/>")[0]).toContain(
    '"決済を再',
  );
});

const proportional = (s: string) =>
  [...s].reduce((width, ch) => width + (ch.charCodeAt(0) < 128 ? 6 : 12), 0);

test("一列のERでは属性列の実測幅を残し、説明を短い段落で読める幅にする", () => {
  const source = `erDiagram
  direction TB
  PAYMENT {
    string paymentAttemptIdentifier PK "決済を再照会するための受付番号"
    datetime authorizedAt "決済事業者で承認が完了した日時"
  }
`;
  const compact = erCommentCandidate(source, 446, proportional);
  const readable = erCommentCandidate(source, 446, proportional, "readable");
  expect(readable.replaceAll("<br/>", "")).toBe(source);
  expect(readable.split("<br/>").length).toBeLessThan(
    compact.split("<br/>").length,
  );
  const comment = /PK "([^"]+)"/u.exec(readable)?.[1] ?? "";
  expect(comment.split("<br/>")[0].length).toBeGreaterThanOrEqual(8);
});

test("ER分岐では横幅を共用する子と一列の親を区別する", () => {
  const source = `erDiagram
  direction TB
  PURCHASE ||--o{ PAYMENT_ATTEMPT : requests
  PURCHASE }o--|| CUSTOMER : belongs
  PURCHASE {
    string purchaseIdentifier PK "利用者に通知する注文の識別子"
    string paymentRequestIdentifier "外部決済サービスへ渡す要求識別子"
  }
  PAYMENT_ATTEMPT {
    string paymentAttemptIdentifier PK "決済を再照会するための受付番号"
  }
  CUSTOMER {
    string customerIdentifier PK "購入を行った利用者の識別子"
  }
`;
  const compact = erCommentCandidate(source, 446, proportional);
  const readable = erCommentCandidate(source, 446, proportional, "readable");
  expect(readable.replaceAll("<br/>", "")).toBe(source);
  expect(readable.split("<br/>").length).toBeLessThan(
    compact.split("<br/>").length,
  );
  expect(readable).toContain('paymentAttemptIdentifier PK "決済を<br/>');
  expect(readable).toContain('paymentRequestIdentifier "外部決済サービス');
});

test("ERの横向きと逆向きは同じ幅予算を使い、単純列より説明を細く保つ", () => {
  const source = `erDiagram
  direction LR
  ACCOUNT ||--o{ TRANSACTION : records
  ACCOUNT {
    string accountIdentifier PK "取引を集約する口座の識別子"
  }
  TRANSACTION {
    string transactionIdentifier PK "外部へ通知する取引の識別子"
  }
`;
  const horizontal = erCommentCandidate(source, 446, proportional, "readable");
  const vertical = erCommentCandidate(
    source.replace("LR", "TB"),
    446,
    proportional,
    "readable",
  );
  const reverse = erCommentCandidate(
    source.replace("LR", "RL"),
    446,
    proportional,
    "readable",
  );
  expect(horizontal.split("<br/>").length).toBeGreaterThan(
    vertical.split("<br/>").length,
  );
  expect(reverse.replace("RL", "LR")).toBe(horizontal);
});

test("ER説明の幅計画は循環、未対応の文、複数方向を推測せず細幅の退路を返す", () => {
  const body = `
  A ||--o{ B : relates
  A {\n string id PK "文の意味を保持したまま表示する"\n }
  B {\n string id PK "関係する要素の識別子を保持する"\n }
`;
  for (const source of [
    `erDiagram${body} B ||--o{ A : back`,
    `erDiagram${body} classDef emphasis fill:red`,
    `erDiagram\n direction TB\n direction LR${body}`,
    `erDiagram${body} A ||--o{ A : self`,
  ]) {
    expect(erCommentCandidate(source, 446, proportional, "readable")).toBe(
      erCommentCandidate(source, 446, proportional),
    );
  }
});

test("ERの明示改行・エンティティ別名・CRLFは読みやすい候補でも保つ", () => {
  const source = `erDiagram\r\n direction BT\r\n PURCHASE[注文情報] {\r\n string id PK "注文<br/>識別子"\r\n string memo "外部の担当者にも説明できる注記"\r\n }\r\n`;
  const readable = erCommentCandidate(source, 446, proportional, "readable");
  expect(readable).toContain('id PK "注文<br/>識別子"');
  expect(readable.replace(/<br\/>/gu, "")).toBe(source.replace(/<br\/>/gu, ""));
  expect(readable.split("\r\n").length).toBe(source.split("\r\n").length);
});
