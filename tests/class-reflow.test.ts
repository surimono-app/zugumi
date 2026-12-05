import { expect, test } from "bun:test";
import { classColumnWidths, classSoftLines } from "../src/engines/class-reflow";

test("class labels prefer acronym, snake-case and hyphen boundaries", () => {
  expect(
    classSoftLines("HTTPRequestState", 8, (value) => value.length),
  ).toEqual(["HTTP", "Request", "State"]);
  expect(
    classSoftLines("purchase_order_identifier", 11, (value) => value.length),
  ).toEqual(["purchase_", "order_", "identifier"]);
  expect(
    classSoftLines("HTTP2RequestFactory", 8, (value) => value.length),
  ).toEqual(["HTTP2", "Request", "Factory"]);
  expect(classSoftLines("request-result", 9, (value) => value.length)).toEqual([
    "request-",
    "result",
  ]);
});

test("a short leading word is kept whole when the next word does not fit", () => {
  expect(
    classSoftLines("getAuthorization", 13, (value) => value.length),
  ).toEqual(["get", "Authorization"]);
  const text = "依頼HTTPRequest2結果";
  const lines = classSoftLines(text, 8, (value) => value.length);
  expect(lines?.join("")).toBe(text);
  expect(lines?.some((line) => line.includes("HTTP"))).toBe(true);
});

test("class column space goes to whole words without making other columns narrower", () => {
  const columns = [
    { used: 70, preferred: 82 },
    { used: 60, preferred: 70 },
    { used: 80, preferred: 90 },
  ];
  expect(classColumnWidths(250, columns)).toEqual([82, 70, 90]);
  expect(classColumnWidths(220, columns)).toEqual([70, 70, 80]);
  expect(classColumnWidths(210, columns)).toEqual([70, 60, 80]);
  expect(
    classColumnWidths(250, columns).reduce((a, b) => a + b, 0),
  ).toBeLessThanOrEqual(250);
});

test("class soft lines retain an entire signature and prefer its syntax boundaries", () => {
  const text =
    "+submitOrderWithIdempotencyKey(customerIdentifier, shippingAddress) : OrderConfirmation";
  const lines = classSoftLines(text, 32, (value) => value.length);
  expect(lines).toBeDefined();
  expect(lines?.join("")).toBe(text);
  expect(lines?.every((line) => line.length <= 32)).toBe(true);
  expect(lines?.some((line) => line.endsWith("("))).toBe(true);
  expect(lines?.some((line) => line.endsWith(", "))).toBe(true);
});

test("class soft lines retain Japanese, spaces, combining characters and emoji", () => {
  const text = "+確認する(名前, cafe\u0301, 👨‍👩‍👧) : 結果";
  const lines = classSoftLines(text, 9, (value) => Array.from(value).length);
  expect(lines?.join("")).toBe(text);
  expect(lines?.some((line) => line.includes("e\u0301"))).toBe(true);
  expect(lines?.some((line) => line.includes("👨‍👩‍👧"))).toBe(true);
});

test("a return type keeps its array brackets together when a syntax break fits", () => {
  expect(
    classSoftLines("lookup(customer) : Order[]", 25, (value) => value.length),
  ).toEqual(["lookup(customer) : ", "Order[]"]);
});

test("class soft wrapping has explicit work and line limits", () => {
  expect(classSoftLines("abc", 8, (value) => value.length)).toEqual(["abc"]);
  expect(classSoftLines("X", 2, () => 3)).toBeUndefined();
  expect(
    classSoftLines("X".repeat(513), 100, (value) => value.length),
  ).toBeUndefined();
  expect(
    classSoftLines("X".repeat(100), 10, (value) => value.length),
  ).toBeUndefined();
});
