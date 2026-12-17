import { expect, test } from "bun:test";
import { architectureDownSources } from "../src/native-architecture-label-clearance";

const declarations = [
  "architecture-beta",
  "  group zone(cloud)[Zone]",
  "  service lower(disk)[Copies] in zone",
  "  service side(server)[Index] in zone",
  "  service upper(database)[Leader] in zone",
];
const start = { id: "upper", group: "zone", title: "Leader" };
const end = { id: "lower", group: "zone", title: "Copies" };
const counts = { serviceCount: 3, groupCount: 1, edgeCount: 2 };
const parse = (...edges: string[]) =>
  architectureDownSources([...declarations, ...edges].join("\n"));

test("keeps the directed result contract and authored arrow direction", () => {
  expect(parse("side:R --> L:upper", "upper:B --> T:lower")).toEqual({
    start,
    end,
    ...counts,
  });
  expect(parse("lower:T --> B:upper")).toBeUndefined();
});

test("binds the bottom dock independently of undirected source order", () => {
  for (const [edge, from, to] of [
    ["upper:B -- T:lower", "upper", "lower"],
    ["lower:T -- B:upper", "lower", "upper"],
  ]) {
    expect(parse(edge, "upper:R -- L:side")).toEqual({
      start,
      end,
      ...counts,
      undirected: { from, to },
    });
  }
});

test("retains a bottom dock between incoming and outgoing horizontal links", () => {
  const source = [
    ...declarations,
    "  service other(server)[Archive] in zone",
    "  side:R -- L:upper",
    "  upper:R -- L:other",
    "  upper:B -- T:lower",
  ].join("\n");
  expect(architectureDownSources(source)).toEqual({
    start,
    end,
    serviceCount: 4,
    groupCount: 1,
    edgeCount: 3,
    undirected: { from: "upper", to: "lower" },
  });
});

test("declines ambiguous or unsupported edge sets", () => {
  for (const extra of [
    "lower:T -- B:upper",
    "upper:B -- T:side",
    "upper:R --> L:side",
    "upper:R -- L:lower",
    "side:T -- B:unknown",
  ]) {
    expect(parse("upper:B -- T:lower", extra)).toBeUndefined();
  }
});
