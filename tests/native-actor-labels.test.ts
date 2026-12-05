import { expect, test } from "bun:test";
import { sameNativeLabel } from "../src/native-paper";

function text(group: object, actor = true, y = "22.5") {
  return {
    matches: () => actor,
    closest: () => group,
    getAttribute: (name: string) =>
      ({ x: "56", y, transform: null })[name as "x" | "y" | "transform"] ??
      null,
  } as unknown as SVGTextElement;
}

test("同じ参加者名の作者改行を別ラベルの衝突と数えない", () => {
  const participant = {};
  expect(
    sameNativeLabel(text(participant), text(participant), "sequenceDiagram"),
  ).toBe(true);
});

test("異なる参加者・メッセージ本文・下側の別ラベルの衝突は除外しない", () => {
  const participant = {};
  expect(sameNativeLabel(text({}), text({}), "sequenceDiagram")).toBe(false);
  expect(
    sameNativeLabel(
      text(participant, false),
      text(participant, false),
      "sequenceDiagram",
    ),
  ).toBe(false);
  expect(
    sameNativeLabel(
      text(participant),
      text(participant, true, "400"),
      "sequenceDiagram",
    ),
  ).toBe(false);
  expect(
    sameNativeLabel(text(participant), text(participant), "classDiagram"),
  ).toBe(false);
});
