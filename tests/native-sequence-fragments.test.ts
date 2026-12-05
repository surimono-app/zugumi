import { expect, test } from "bun:test";
import {
  sequenceCandidate,
  sequencePaperColumns,
} from "../src/native-sequence";

test("英文条件は単語境界を表示用原稿に示し、識別子で縦の空白を増やさない", () => {
  const source =
    "sequenceDiagram\nparticipant A\nparticipant B\nparticipant C\nparticipant D\nopt AuthenticationService is ready\nA->>B: verify\nend";
  const result = sequenceCandidate(
    source,
    446,
    (value) => [...value].length * 6,
    "fragments",
  );
  expect(result).toContain("opt <br/><br/>AuthenticationService<br/> is ready");
  expect(result.replaceAll("<br/>", "")).toBe(source);
  expect(
    sequenceCandidate(
      source.replace("Service is", "Service<br/><br/>is"),
      446,
      (value) => [...value].length * 6,
      "fragments",
    ),
  ).toContain("Service<br/><br/>is");
});

const measure = (s: string) => [...s].length * 12.00001;
const actors = (count = 12) =>
  "sequenceDiagram\n" +
  Array.from({ length: count }, (_, i) => `participant P${i} as 受付窓口`).join(
    "\n",
  );
const source =
  actors() +
  "\nP0->>P1: 内容を確認する\nalt 内容が確認できる\nP1->>P2: 注文を登録\nP2-->>P1: 登録結果\nelse 再調査が必要\nP1-->>P0: 理由を通知\nend";

test("区間付きの密な図は二字の名前を保ち、短いメッセージへ幅を戻す", () => {
  const columns = sequencePaperColumns(source, 446, measure, "fragments");
  expect(columns?.actorTextWidth).toBeGreaterThanOrEqual(measure("担当"));
  expect(columns?.wrapPadding).toBe(2);
  expect(columns?.width).toBeCloseTo(measure("担当") + 4);
  expect(columns?.actorMargin).toBe(3);
  expect(columns?.messageTextWidth).toBeGreaterThanOrEqual(
    measure("内容を確認する"),
  );
  const candidate = sequenceCandidate(source, 446, measure, "fragments");
  expect(candidate).toContain("P0->>P1: 内容を確認する");
  expect(candidate).toContain("participant P0 as 受付<br/>窓口");
  expect(candidate.replaceAll("<br/>", "")).toBe(source);
});

test("区間のない図・上限超過・未知の端点には追加計画を作らない", () => {
  expect(
    sequencePaperColumns(
      actors() + "\nP0->>P1: 確認",
      446,
      measure,
      "fragments",
    ),
  ).toBeUndefined();
  expect(
    sequencePaperColumns(
      source.replace("P2-->>P1", "UNKNOWN-->>P1"),
      446,
      measure,
      "fragments",
    ),
  ).toBeUndefined();
  expect(
    sequencePaperColumns(
      actors(13) + "\nalt 条件\nP0->>P1: 確認\nend",
      446,
      measure,
      "fragments",
    ),
  ).toBeUndefined();
  expect(
    sequencePaperColumns(source.repeat(40), 446, measure, "fragments"),
  ).toBeUndefined();
  expect(
    sequencePaperColumns(source, Number.NaN, measure, "fragments"),
  ).toBeUndefined();
});

test("作者の改行・空行・英識別子・活性区間を保持する", () => {
  const original =
    source.replace("内容を確認する", "内容を<br/>確認する") +
    "\nactivate P2\nP2->>P3: AuthenticationService Repository\n\ndeactivate P2";
  const candidate = sequenceCandidate(original, 446, measure, "fragments");
  expect(candidate).toContain("P0->>P1: 内容を<br/>確認する");
  expect(candidate).toContain("P2->>P3: AuthenticationService Repository");
  expect(candidate).toContain("\n\ndeactivate P2");
  expect(candidate.replaceAll("<br/>", "")).toBe(
    original.replaceAll("<br/>", ""),
  );
});

test("追加計画は文字の実測と紙幅を検証する", () => {
  expect(
    sequencePaperColumns(source, 446, () => Number.NaN, "fragments"),
  ).toBeUndefined();
  expect(
    sequencePaperColumns(source, 30, measure, "fragments"),
  ).toBeUndefined();
});

test("短い条件区間には余った紙幅から間隔を戻す", () => {
  const original = `${actors(6)}\nP0->>+P1: 受付内容を確認\nP1->>+P1: 照合結果を整理\nP1-->>-P1: 整理結果\nopt 追加の確認が必要\nP1->>+P2: 調査を依頼\nP2-->>-P1: 調査結果\nend\nP1->>P5: 配送予定を通知\nP1-->>-P0: 完了を通知`;
  const columns = sequencePaperColumns(original, 446, measure, "fragments");
  expect(columns?.actorMargin).toBeGreaterThanOrEqual(28);
  expect(columns?.actorMargin).toBeLessThanOrEqual(measure("担当") + 4);
  const candidate = sequenceCandidate(original, 446, measure, "fragments");
  expect(candidate.replaceAll("<br/>", "")).toBe(original);
});

test("二者の条件区間も対象にし、標準列計画の対象は変えない", () => {
  const original = `${actors(2)}\nopt 追加の確認が必要\nP0->>P1: 照合\nend`;
  expect(sequencePaperColumns(original, 446, measure)).toBeUndefined();
  expect(
    sequencePaperColumns(original, 446, measure, "fragments")?.actorMargin,
  ).toBeGreaterThanOrEqual(28);
});

test("長いメッセージや狭い紙面では列間隔を増やしすぎない", () => {
  const original = `${actors(8)}\nopt 追加の確認が必要\n${Array.from({ length: 7 }, (_, i) => `P${i}->>P${i + 1}: AuthenticationService Repository`).join("\n")}\nend`;
  const columns = sequencePaperColumns(original, 446, measure, "fragments");
  expect(columns?.actorMargin).toBe(3);
  const narrow = sequencePaperColumns(source, 390, measure, "fragments");
  expect(narrow?.actorMargin).toBe(3);
});

test("全体注記が必要とする端の余白も紙幅へ含める", () => {
  const original = `${actors(8)}\nNote over P0,P7: この例の情報は架空の検証用データ\nopt 確認の継続が必要\nP1->>P2: 調査\nP2-->>P1: 回答\nend`;
  const columns = sequencePaperColumns(original, 446, measure, "fragments");
  expect(columns?.actorMargin).toBeLessThanOrEqual(25);
  expect(columns?.actorMargin).toBeGreaterThanOrEqual(3);
});

test("複数列を覆う注記はその列幅を使い、一列幅で縦長にしない", () => {
  const wideNote = "この例の情報は架空の検証用データ";
  const original = `${actors(10)}\nNote over P0,P9: ${wideNote}\nP0->>P1: 内容を確認\nNote over P0,P1: 元の記録を保持\n`;
  const candidate = sequenceCandidate(original, 446, measure);
  const note = candidate
    .split("\n")
    .find((line) => line.startsWith("Note over P0,P9:"));
  expect(note?.split("<br/>").length).toBeLessThanOrEqual(3);
  expect(candidate.replaceAll("<br/>", "")).toBe(original);
});

test("注記の明示改行、空行、片側指定を保持する", () => {
  const original = `${actors(10)}\nNote over P0,P9: この例の情報は<br/>架空の検証用データ\n\nNote right of P1: 明示した改行<br/>を保持する\n`;
  const candidate = sequenceCandidate(original, 446, measure);
  expect(candidate).toContain(
    "Note over P0,P9: この例の情報は<br/>架空の検証用データ\n\n",
  );
  expect(candidate).toContain("Note right of P1: 明示した改行<br/>を保持する");
});
