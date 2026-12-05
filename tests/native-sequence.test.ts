import { expect, test } from "bun:test";
import {
  sequenceCandidate,
  sequencePaperColumns,
} from "../src/native-sequence";

const measure = (s: string) => [...s].length * 12;

test("A5の8参加者では箱と間隔を本文の幅予算に収める", () => {
  const source =
    "sequenceDiagram\n" +
    Array.from({ length: 8 }, (_, i) => `participant P${i} as 担当`).join("\n");
  const columns = sequencePaperColumns(source, 446);
  expect(columns).toBeDefined();
  if (!columns) return;
  expect(columns.width * 8 + columns.actorMargin * 7).toBeLessThanOrEqual(
    446 - 2 * columns.diagramMarginX,
  );
  expect(columns.actorTextWidth).toBeGreaterThanOrEqual(24);
});

test("A5の12参加者は文字幅を保って列の余白を詰める", () => {
  const source =
    "sequenceDiagram\n" +
    Array.from({ length: 12 }, (_, i) => `participant P${i} as 受付窓口`).join(
      "\n",
    );
  const columns = sequencePaperColumns(source, 446);
  expect(columns).toBeDefined();
  if (!columns) return;
  expect(
    columns.width * 12 + columns.actorMargin * 11 + 2 * columns.diagramMarginX,
  ).toBeLessThanOrEqual(446);
  expect(columns.actorTextWidth).toBeGreaterThanOrEqual(24);
  expect(columns.actorMargin).toBeGreaterThanOrEqual(3);
});

test("和文字幅が24pxを僅かに超えても12参加者の名前を一字ずつにしない", () => {
  const source =
    "sequenceDiagram\n" +
    Array.from({ length: 12 }, (_, i) => `participant P${i} as 受付窓口`).join(
      "\n",
    ) +
    "\nP0->>P1: 内容を確認する\nP1-->>P11: 結果を通知する";
  const actualMeasure = (text: string) => [...text].length * 12.00001;
  const wrapped = sequenceCandidate(source, 446, actualMeasure);
  expect(wrapped).toContain("participant P0 as 受付<br/>窓口");
  expect(wrapped).not.toContain("受<br/>付");
  expect(wrapped.replaceAll("<br/>", "")).toBe(source);
});

test("参加者が多い図の列幅を本文実寸から求め、探索範囲と最小幅を保つ", () => {
  const source =
    "sequenceDiagram\n" +
    Array.from({ length: 8 }, (_, i) => `participant P${i} as 担当`).join("\n");
  const narrow = sequencePaperColumns(source, 446);
  const wide = sequencePaperColumns(source, 680);
  expect(narrow).toMatchObject({
    width: 40.75,
    actorMargin: 8,
    diagramMarginX: 12,
  });
  expect(wide?.width).toBeGreaterThan(narrow?.width ?? 0);
  expect(
    sequencePaperColumns("sequenceDiagram\nA->>B: text", 446),
  ).toBeUndefined();
  expect(
    sequencePaperColumns(
      source +
        "\n" +
        Array.from({ length: 5 }, (_, i) => `participant X${i}`).join("\n"),
      446,
    ),
  ).toBeUndefined();
  expect(
    sequencePaperColumns(source + "\nX->>P0: 未宣言", 446),
  ).toBeUndefined();
});

test("列の縮小で英単語を分断せず、遠い参加者への説明は接続の幅を使う", () => {
  const base =
    "sequenceDiagram\n" +
    Array.from({ length: 5 }, (_, i) => `participant P${i} as 担当`).join("\n");
  const words = base + "\nP0->>P1: AuthenticationService Repository";
  expect(sequenceCandidate(words, 446, measure)).toContain(
    "P0->>P1: AuthenticationService Repository",
  );
  const label = "注文の確定結果と配送予定を表示";
  const source = base + `\nP0->>P1: ${label}\nP0->>P4: ${label}`;
  const result = sequenceCandidate(source, 446, measure);
  expect(result).toContain(`P0->>P4: ${label}`);
  expect(result).toContain("P0->>P1: 注文の確定<br/>");
  expect(result.replaceAll("<br/>", "")).toBe(source);
});

test("シーケンスの長い表示名とメッセージだけを改行し、接続と命令を保つ", () => {
  const source = [
    "sequenceDiagram",
    "participant A as 注文の内容を確認して購入する利用者",
    "participant B as 在庫引当を担当する注文受付API",
    "activate B",
    "A->>B: 購入する商品と配送先住所を指定して注文を確定する",
    "B-->>A: 注文番号を返却する",
    "deactivate B",
  ].join("\n");
  const wrapped = sequenceCandidate(source, 420, measure);
  expect(wrapped).toContain("<br/>");
  expect(wrapped.replaceAll("<br/>", "")).toBe(source);
  expect(wrapped).toContain("activate B\nA->>B:");
  expect(wrapped).toContain("\ndeactivate B");
});

test("作者の改行、エスケープと構文が曖昧な行はそのまま使う", () => {
  const source = [
    "sequenceDiagram",
    "%% very long authored comment must never become a label",
    "participant A as 注文画面<br/>確認と購入",
    "participant B as 保存サービス",
    "Note over A,B: 保存前に &lt;注文&gt; の内容を検証して確認する",
    "A->>B: a; B-->>A: b",
    "A->>B: <b>装飾文字を含む長いメッセージ</b>",
  ].join("\n");
  const wrapped = sequenceCandidate(source, 420, measure);
  expect(wrapped).toContain("participant A as 注文画面<br/>確認と購入");
  expect(wrapped).toContain("A->>B: a; B-->>A: b");
  expect(wrapped).toContain("A->>B: <b>装飾文字を含む長いメッセージ</b>");
  expect(wrapped).toContain("&lt;注文&gt;");
});

test("条件名に原文にはないハイフンが入ったときだけ復元する", async () => {
  const { restoreSequenceLineBreaks } = await import("../src/native-sequence");
  expect(
    restoreSequenceLineBreaks(
      ["[支払額が利用上限を超過し-", "ている]"],
      "[支払額が利用上限を超過している]",
    ),
  ).toEqual(["[支払額が利用上限を超過し", "ている]"]);
  expect(
    restoreSequenceLineBreaks(
      ["[state-", "of-the-", "art]"],
      "[state-of-the-art]",
    ),
  ).toEqual(["[state-", "of-the-", "art]"]);
  expect(
    restoreSequenceLineBreaks(["[別の条件-", "名]"], "[元の条件名]"),
  ).toBeUndefined();
  expect(
    restoreSequenceLineBreaks(["[支払い🔁再-", "試行]"], "[支払い🔁再試行]"),
  ).toEqual(["[支払い🔁再", "試行]"]);
});
