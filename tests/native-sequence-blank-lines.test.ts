import { expect, test } from "bun:test";
import {
  restoreSequenceBlankLineText,
  sequenceBlankLineCandidate,
} from "../src/native-sequence-blank-lines";

test("作者の連続改行を維持し、空行だけ計測可能な幅の空白にする", () => {
  const source =
    "sequenceDiagram\nparticipant A as 第一<br/><br/>窓口\nparticipant B as API\nNote over A,B: 注記<br/><br/>続き\nopt 条件<br /><BR/><br>続き\nA->>B: 開始<br/><br/>完了\nend";
  const candidate = sequenceBlankLineCandidate(source);
  expect(candidate).toContain("注記<br/>\u2060\u2007\u2060<br/>続き");
  expect(candidate).toContain(
    "条件<br />\u2060\u2007\u2060<BR/>\u2060\u2007\u2060<br>続き",
  );
  expect(candidate.replaceAll("\u2060\u2007\u2060", "")).toBe(source);
  expect(sequenceBlankLineCandidate(candidate)).toBe(candidate);
});

test("原稿中のFIGURE SPACEや同じ見た目の制御文字を置き換えない", () => {
  const source = "sequenceDiagram\nA->>A: A\u2007B<br/><br/>C";
  expect(sequenceBlankLineCandidate(source)).toContain("A\u2007B");
  expect(restoreSequenceBlankLineText("A\u2007B", source)).toBe("A\u2007B");
  expect(restoreSequenceBlankLineText("\u2007", source)).toBe("\u2007");
  expect(restoreSequenceBlankLineText("\u2060\u2007\u2060", source)).toBe(
    "\u200b",
  );
  const collision = `${source}\nNote over A: \u2060\u2007\u2060`;
  expect(restoreSequenceBlankLineText("\u2060\u2007\u2060", collision)).toBe(
    "\u2060\u2007\u2060",
  );
  expect(sequenceBlankLineCandidate(collision)).toContain(
    "<br/>\u2060\u2060\u2007\u2060<br/>",
  );
});

test("単一改行、既存空白、原稿コメントはそのまま保持する", () => {
  const source =
    "sequenceDiagram\n%% <br/><br/>\nparticipant A as 第一<br/>窓口\nA->>A: 前<br/> <br/>後\n";
  expect(sequenceBlankLineCandidate(source)).toBe(source);
});
