import { expect, test } from "bun:test";
import {
  allowedFrozenClassRowAttribute,
  conflictingClassWhitespace,
} from "../src/engines/class-labels";

test("accept the default baseline spelling frozen by WebKit on the reflowed A5 field row", () => {
  for (const [name, value] of [
    ["class", "text-outer-tspan row"],
    ["x", "0"],
    ["y", "0"],
    ["data-zg-native-scale", "1"],
    ["baseline-shift", "baseline"],
  ])
    expect(allowedFrozenClassRowAttribute(name, value)).toBe(true);
  for (const value of ["super", "sub", "0px", "2px", "inherit", "BASELINE", ""])
    expect(allowedFrozenClassRowAttribute("baseline-shift", value)).toBe(false);
  expect(allowedFrozenClassRowAttribute("dy", "0")).toBe(false);
});

test("allow only the original uniform print family on a frozen field row", () => {
  expect(allowedFrozenClassRowAttribute("font-family", "serif", "serif")).toBe(
    true,
  );
  expect(allowedFrozenClassRowAttribute("font-family", "serif")).toBe(false);
  expect(
    allowedFrozenClassRowAttribute("font-family", "sans-serif", "serif"),
  ).toBe(false);
});

test("inspect the original CSSOM whitespace shorthand and partial longhands", () => {
  const protectedStyle = (properties: Record<string, string>) =>
    conflictingClassWhitespace({
      getPropertyValue: (name) => properties[name] ?? "",
    });
  for (const value of [
    "pre",
    "pre-wrap",
    "pre-line",
    "break-spaces",
    "inherit",
    "var(--space)",
  ])
    expect(protectedStyle({ "white-space": value })).toBe(true);
  expect(protectedStyle({ "white-space-collapse": "preserve" })).toBe(true);
  expect(
    protectedStyle({ "white-space": "nowrap", "text-wrap-mode": "nowrap" }),
  ).toBe(false);
  expect(protectedStyle({ "white-space": "normal" })).toBe(false);
  expect(protectedStyle({ "font-family": "serif" })).toBe(false);
});
