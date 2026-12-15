import { expect, test } from "bun:test";
import {
  architectureClearsShaft,
  architectureDownSources,
} from "../src/native-architecture-label-clearance";

const stock = [
  "architecture-beta",
  "  group bundle(database)[Illustration]",
  "  service replica(database)[Copies] in bundle",
  "  service origin(database)[Leader] in bundle",
  "  origin:B --> T:replica",
].join("\n");

test("binds exact source identifiers, independently of labels or declaration order", () => {
  expect(architectureDownSources(stock)).toEqual({
    start: { id: "origin", group: "bundle", title: "Leader" },
    end: { id: "replica", group: "bundle", title: "Copies" },
    groupCount: 1,
    serviceCount: 2,
    edgeCount: 1,
  });
  expect(
    architectureDownSources(stock.replace("[Leader]", "[Copies]"))?.start.id,
  ).toBe("origin");
});
test("declines unsupported or ambiguous architecture before inspecting DOM", () => {
  for (const authored of [
    "%%{init:{}}%%\n" + stock,
    stock.replace("origin:B --> T:replica", "origin:R --> L:replica"),
    stock.replace("origin:B --> T:replica", "origin:B --> T:unknown"),
    stock.replace("[Leader]", "[<b>Leader</b>]"),
    stock + "\n  origin:B --> T:replica",
    stock + "\n  origin:R --> L:replica",
    stock.replace(
      "service origin(database)[Leader] in bundle",
      "service origin(database)[Leader] in other",
    ) + "\n  group other(database)[Another]",
    stock + "\n  junction auth in bundle",
  ])
    expect(architectureDownSources(authored)).toBeUndefined();
});

test("rejects a 0.001px near-clearance miss beyond the furthest projected shaft vertex", () => {
  const vertices = [12, 4, 12.039, 45, 12, 86];
  const transform = { a: 2, c: 0, e: 100 };
  const stroke = 2;
  // Gap from first vertex: 3.079px; from rightmost raw vertex: 3.001px.
  // The 0.001 user-unit CSS precision costs another 0.002 screen px.
  expect(
    architectureClearsShaft(129.079, vertices, transform, stroke),
  ).toBeFalse();
  expect(
    architectureClearsShaft(129.081, vertices, transform, stroke),
  ).toBeTrue();
});
