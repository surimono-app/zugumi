import { expect, test } from "bun:test";
import { sequenceParticipantTextSize } from "../src/native-sequence-participants";

const theme = { nodeSizePx: 12, edgeSizePx: 12, headingSizePx: 12 };
const source = `sequenceDiagram
participant P0 as 受付窓口
participant P1 as 認証基盤
participant P2 as 注文受付
critical HTTPRequestReady<br/><br/>is valid
P0->>P1: check
P1->>P2: reserve
end`;

test("retain native type for participant wrapping without reducing a fitted A4 minimum", () => {
  expect(sequenceParticipantTextSize(source, 12, 1, theme)).toBe(16);
  expect(sequenceParticipantTextSize(source, 11.577, 1, theme)).toBe(16);
  expect(sequenceParticipantTextSize(source, 9, 1, theme)).toBeUndefined();
  expect(sequenceParticipantTextSize(source, 9, 0.75, theme)).toBe(16);
  expect(sequenceParticipantTextSize(source, 12.15, 1.25, theme)).toBe(13);
  expect(
    sequenceParticipantTextSize(source, 18, 1, { ...theme, nodeSizePx: 20 }),
  ).toBe(24);
});

test("authored participant presentation and native configuration keep the previous candidate", () => {
  for (const manuscript of [
    source.replace("as 受付窓口", "as 受付<br/>窓口"),
    source.replace("participant P0", "actor P0"),
    source.replace("participant P0", "create participant P0"),
    source.replace("participant P0 as", 'participant P0@{type:"database"} as'),
    source.replace("as 受付窓口", "as 受付 &amp; 窓口"),
    source.replace("participant P1", "participant P0"),
    source.replace("participant P0 as 受付窓口", "participant P0"),
    `%%{init: {"sequence": {"actorFontSize": 20}}}%%\n${source}`,
    `---\nconfig:\n  fontSize: 20\n---\n${source}`,
  ]) {
    expect(
      sequenceParticipantTextSize(manuscript, 12, 1, theme),
    ).toBeUndefined();
  }
});

test("incomplete or non-finite size budgets do not create a candidate", () => {
  expect(
    sequenceParticipantTextSize(source, undefined, 1, theme),
  ).toBeUndefined();
  expect(sequenceParticipantTextSize(source, NaN, 1, theme)).toBeUndefined();
  expect(sequenceParticipantTextSize(source, 12, 0, theme)).toBeUndefined();
  expect(
    sequenceParticipantTextSize(source, 12, Number.MIN_VALUE, theme),
  ).toBeUndefined();
  expect(
    sequenceParticipantTextSize(source, 12, Infinity, theme),
  ).toBeUndefined();
  expect(
    sequenceParticipantTextSize(source, 12, 1, { ...theme, edgeSizePx: NaN }),
  ).toBeUndefined();
  expect(
    sequenceParticipantTextSize(
      `${source}\n%%${"x".repeat(8192)}`,
      12,
      1,
      theme,
    ),
  ).toBeUndefined();
});
