import { expect, test } from "bun:test";
import { stateIdentifierWidth, stateLabelCandidate } from "../src/native-state";

const measure = (text: string) => [...text].length * 12;
const source = `stateDiagram-v2
 direction LR
 state "編集内容を確認中" as Review
 state "公開の承認待ち" as Approval
 [*] --> Review
 Review --> Approval : 内容の確認が完了
 Approval --> Review : 修正箇所を差し戻す`;

test("状態の表示名と条件だけを折り返し、向き・識別子・接続を保つ", () => {
  const candidate = stateLabelCandidate(source, 446, measure);
  expect(candidate).toContain("<br/>");
  expect(candidate.replaceAll("<br/>", "")).toBe(source);
  expect(candidate).toContain("direction LR");
  expect(candidate).toContain(" as Review");
  expect(candidate).toContain("Approval --> Review : ");
});

test("作者の改行、装飾、エンティティ、区切り文、コメントは保つ", () => {
  for (const line of [
    'state "編集内容<br/>確認中" as A',
    'state "<b>長い装飾された名前</b>" as A',
    'state "受付 &amp; 確認の段階" as A',
    "A --> B : 確認; B --> C : 完了",
    "%% A --> B : 長いコメント本文を変えない",
    "note right of A : 元の注記をそのまま残す",
    'state "escaped \\"quoted\\" name" as A',
  ]) {
    const input = `stateDiagram-v2\n${line}`;
    expect(stateLabelCandidate(input, 446, measure)).toBe(input);
  }
});

test("英単語を割る候補と過大な入力、無効な幅は作らない", () => {
  const input = 'stateDiagram-v2\nstate "AuthenticationService" as A';
  expect(stateLabelCandidate(input, 446, measure)).toBe(input);
  for (const width of [0, -1, Number.NaN, Number.POSITIVE_INFINITY])
    expect(stateLabelCandidate(source, width, measure)).toBe(source);
  const large = `${source}\n%%${"x".repeat(8192)}`;
  expect(stateLabelCandidate(large, 446, measure)).toBe(large);
});

test("横の三状態ではDagreの余白予算を表示文字に使い、単語と原文を保つ", () => {
  const manuscript = `${source}\nstate "公開済みの原稿" as Published\nApproval --> Published : 担当者が承認\nPublished --> [*]`;
  const current = stateLabelCandidate(manuscript, 446, measure);
  const wider = stateLabelCandidate(manuscript, 446, measure, "dagre");
  expect(wider.replaceAll("<br/>", "")).toBe(manuscript);
  expect(wider.split("<br/>").length).toBeLessThan(
    current.split("<br/>").length,
  );
});

test("Mermaid自身の暗黙改行も識別子の実測幅より広く確保する", async () => {
  const { stateIdentifierWidth } = await import("../src/native-state");
  const input =
    'stateDiagram-v2\nstate "AuthenticationService" as A\nA --> B : AccountValidator';
  expect(stateIdentifierWidth(input, measure)).toBeGreaterThan(
    measure("AuthenticationService"),
  );
  expect(
    stateIdentifierWidth(
      'stateDiagram-v2\n%% AuthenticationService\nstate "Auth<br/>Service" as A',
      measure,
    ),
  ).toBe(110);
});

test("状態説明と別名のない可視IDを識別子幅に含め、不可視のIDを含めない", () => {
  for (const input of [
    "stateDiagram-v2\nA : AuthenticationService\nA --> B",
    "stateDiagram-v2\nAuthenticationService --> TokenValidator",
    "stateDiagram-v2\nstate AuthenticationService\n[*] --> AuthenticationService",
    'stateDiagram-v2\nstate "AuthenticationService" as Parent {\n[*] --> Child\n}',
  ]) {
    expect(stateIdentifierWidth(input, measure)).toBeGreaterThan(
      measure("AuthenticationService"),
    );
  }
  const hidden = `stateDiagram-v2
  state "受付" as InvisibleAuthenticationServiceIdentifier
  InvisibleAuthenticationServiceIdentifier --> B
  B : 完了`;
  expect(stateIdentifierWidth(hidden, measure)).toBe(110);
});

test("状態幅の計測は注記・コメント・装飾を解釈せず、作者の改行単位を守る", () => {
  const input = `stateDiagram-v2
  %% InvisibleAuthenticationServiceIdentifier
  note right of A
    AuthenticationService: LongerAuthenticationService
  end note
  A : Auth<br/>Service
  state "<b>AuthenticationService</b>" as B
  A --> B : Auth<br/>Service`;
  expect(stateIdentifierWidth(input, measure)).toBe(110);
  for (const measureInvalid of [
    () => Number.NaN,
    () => Number.POSITIVE_INFINITY,
  ])
    expect(
      stateIdentifierWidth(
        "stateDiagram-v2\nA : AuthenticationService",
        measureInvalid,
      ),
    ).toBe(110);
});

test("方向を守るDagre候補だけ、長い識別子を自然な語の境界で折り返す", () => {
  const input = `stateDiagram-v2
 direction RL
 state "AuthenticationServiceAccountRegistration" as Auth
 state "HTTPResponseValidator" as Verify
 [*] --> Auth
 Auth --> Verify : AccountTokenValidation
 Verify --> [*]`;
  const candidate = stateLabelCandidate(input, 446, measure, "dagre");
  expect(candidate).toContain(
    '"Authentication<br/>Service<br/>Account<br/>Registration"',
  );
  expect(candidate).toContain('"HTTP<br/>Response<br/>Validator"');
  expect(candidate).toContain("Account<br/>Token<br/>Validation");
  expect(candidate.replaceAll("<br/>", "")).toBe(input);
  expect(candidate).toContain("direction RL");
  expect(stateLabelCandidate(input, 446, measure)).toBe(input);
});

test("Dagreの識別子候補は単語内部、作者改行、装飾、長すぎる識別子を崩さない", () => {
  for (const label of [
    "Authentication",
    "AUTHENTICATION",
    "Authentication<br/>Service",
    "<b>AuthenticationService</b>",
    "Auth&amp;Service",
    "AuthenticationService".repeat(30),
  ]) {
    const input = `stateDiagram-v2\n direction LR\n state "${label}" as A`;
    expect(stateLabelCandidate(input, 446, measure, "dagre")).toBe(input);
  }
});

test("識別子の区切り文字を残し、幅に収まる連続した語は同じ行に保つ", () => {
  const input = `stateDiagram-v2\n direction LR\n state "HTTPResponseValidator" as A\n state "user_account_identifier" as B\n A --> B`;
  const proportional = (s: string) => s.length * 5;
  const candidate = stateLabelCandidate(input, 446, proportional, "dagre");
  expect(candidate).toContain('"HTTPResponse<br/>Validator"');
  expect(candidate.replaceAll("<br/>", "")).toBe(input);
});

test("平坦な縦の三状態では和文を小さな列にせず、使える横幅を戻す", () => {
  const input = `stateDiagram-v2
 direction TB
 state "AuthenticationService" as A
 state "TokenValidator" as B
 state "認証結果を記録" as C
 [*] --> A
 A --> B : token received
 B --> A : invalid token
 B --> C : token verified
 C --> [*]`;
  for (const direction of ["TB", "BT"]) {
    const candidate = stateLabelCandidate(
      input.replace("TB", direction),
      446,
      measure,
    );
    expect(candidate).toContain('"認証結果を記録" as C');
    expect(candidate.replaceAll("<br/>", "")).toBe(
      input.replace("TB", direction),
    );
  }
  // Four or more states and composite declarations retain the established width.
  const dense = `${input}\nstate "公開の手順を確認" as D\nC --> D`;
  expect(stateLabelCandidate(dense, 446, measure)).not.toContain(
    '"認証結果を記録"',
  );
  const nested = input.replace(
    'state "認証結果を記録" as C',
    'state "認証結果を記録" as C {\n [*] --> X\n}',
  );
  expect(stateLabelCandidate(nested, 446, measure)).not.toContain(
    '"認証結果を記録"',
  );
});

test("状態説明の表示名もDagre候補で自然な単語境界に折り返す", () => {
  const input = `stateDiagram-v2
 direction LR
 Auth : AuthenticationServiceAccountRegistration
 Check : AccountTokenValidation
 [*] --> Auth
 Auth --> Check
 Check --> [*]`;
  const candidate = stateLabelCandidate(input, 446, measure, "dagre");
  expect(candidate).toContain(
    "Auth : Authentication<br/>Service<br/>Account<br/>Registration",
  );
  expect(candidate).toContain("Check : Account<br/>Token<br/>Validation");
  expect(candidate.replaceAll("<br/>", "")).toBe(input);
  expect(stateLabelCandidate(input, 446, measure)).toBe(input);
});

test("暗黙の状態IDには表示コピーだけ別名を足し、遷移とIDを変えない", () => {
  const input = `stateDiagram-v2
 direction RL
 [*] --> AuthenticationServiceAccountRegistration
 AuthenticationServiceAccountRegistration --> AccountTokenValidation
 AccountTokenValidation --> [*]`;
  const candidate = stateLabelCandidate(input, 446, measure, "dagre");
  expect(candidate.startsWith(input)).toBe(true);
  expect(candidate).toContain(
    'state "Authentication<br/>Service<br/>Account<br/>Registration" as AuthenticationServiceAccountRegistration',
  );
  expect(candidate).toContain(
    'state "Account<br/>Token<br/>Validation" as AccountTokenValidation',
  );
  expect(candidate.match(/-->/gu)?.length).toBe(3);
  expect(stateLabelCandidate(input, 446, measure)).toBe(input);
});

test("明示したID宣言も残して末尾に別名を足し、登録順と遷移を変えない", () => {
  const input = `stateDiagram-v2
 direction LR
 state AuthenticationServiceAccountRegistration
 state AccountTokenValidation
 [*] --> AuthenticationServiceAccountRegistration
 AuthenticationServiceAccountRegistration --> AccountTokenValidation
 AccountTokenValidation --> [*]`;
  const candidate = stateLabelCandidate(input, 446, measure, "dagre");
  expect(candidate).toContain(
    'state "Authentication<br/>Service<br/>Account<br/>Registration" as AuthenticationServiceAccountRegistration',
  );
  expect(candidate).toContain(
    'state "Account<br/>Token<br/>Validation" as AccountTokenValidation',
  );
  expect(candidate.startsWith(input)).toBe(true);
  expect(candidate.match(/-->/gu)?.length).toBe(3);
  expect(candidate.match(/ as /gu)?.length).toBe(2);
});

test("別名や説明で隠れている長いIDを表示名へ戻さない", () => {
  const input = `stateDiagram-v2
 direction LR
 state "受付" as AuthenticationServiceAccountRegistration
 AccountTokenValidation : 完了
 AuthenticationServiceAccountRegistration --> AccountTokenValidation`;
  expect(stateLabelCandidate(input, 446, measure, "dagre")).toBe(input);
});

test("新しいID別名と説明の変換は複合・注記・重複名・未知の構造を推測しない", () => {
  const body =
    "AuthenticationServiceAccountRegistration --> AccountTokenValidation";
  for (const extra of [
    `state Parent {\n${body}\n}`,
    `${body}\nnote right of AccountTokenValidation : 注記`,
    `${body}\nAccountTokenValidation : Short\nAccountTokenValidation : Long`,
    body +
      '\nstate "Short" as AccountTokenValidation\nAccountTokenValidation : Long',
    `${body}\nunknown public extension`,
    `${body}\ndirection LR\ndirection RL`,
  ]) {
    const input = `stateDiagram-v2\n${extra}`;
    expect(stateLabelCandidate(input, 446, measure, "dagre")).toBe(input);
  }
});

test("CRLFと作者改行を持つ説明はそのまま残し、同じIDへ別名を補わない", () => {
  const input =
    "stateDiagram-v2\r\n direction LR\r\n state Auth\r\n Auth : Authentication<br/>Service\r\n Auth --> AccountTokenValidation\r\n";
  const candidate = stateLabelCandidate(input, 446, measure, "dagre");
  expect(candidate.startsWith(input)).toBe(true);
  expect(candidate).toContain(
    'state "Account<br/>Token<br/>Validation" as AccountTokenValidation',
  );
  expect(candidate).not.toContain("as Auth\r\n");
  expect(
    candidate
      .split("\n")
      .slice(0, -1)
      .every((line) => line.endsWith("\r")),
  ).toBe(true);
});

test("IDの表示用別名生成にも文字数・状態数・遷移数の上限を適用する", () => {
  for (const body of [
    `${"a".repeat(520)}Service --> B`,
    Array.from(
      { length: 13 },
      (_, i) => `state AuthenticationService${i}`,
    ).join("\n"),
    Array.from(
      { length: 33 },
      () => "AuthenticationService --> AccountTokenValidation",
    ).join("\n"),
  ]) {
    const input = `stateDiagram-v2\n direction LR\n${body}`;
    expect(stateLabelCandidate(input, 446, measure, "dagre")).toBe(input);
  }
});
