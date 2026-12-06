import { expect, test } from "bun:test";
import {
  planStateTerminals,
  stateTerminalSource,
} from "../src/native-state-terminals";

const source = `stateDiagram-v2
 direction LR
 state "AUTHENTICATIONSERVICEREGISTRATION" as A
 state "AUTHORIZATIONVALIDATIONSERVICE" as B
 [*] --> A
 A --> B : accepted
 B --> [*]`;

const input = {
  direction: "LR" as const,
  first: { width: 246.65625, height: 33 },
  last: { width: 223.796875, height: 33 },
  start: { width: 14, height: 14 },
  end: { width: 14.02, height: 14 },
  caption: { width: 54.72, height: 21 },
  availableWidth: 446,
  originalWidth: 629.2,
  ruleWidth: 2,
};

test("recognizes a source-bound two-state chain with one initial and final transition", () => {
  expect(stateTerminalSource(source)).toEqual({
    direction: "LR",
    first: { id: "A", label: "AUTHENTICATIONSERVICEREGISTRATION" },
    last: { id: "B", label: "AUTHORIZATIONVALIDATIONSERVICE" },
    caption: "accepted",
  });
  expect(stateTerminalSource(source.replace("LR", "RL"))?.direction).toBe("RL");
  expect(
    stateTerminalSource(source.replace("A --> B : accepted", "A --> B"))
      ?.caption,
  ).toBe("");
});

test("retains explicit label lines and independent source declaration order", () => {
  const multiline = source.replace(
    '"AUTHENTICATIONSERVICEREGISTRATION"',
    '"Authentication<br/>Registration"',
  );
  expect(stateTerminalSource(multiline)?.first.label).toBe(
    "Authentication<br/>Registration",
  );
  const reordered = source.split("\n");
  [reordered[2], reordered[3]] = [reordered[3], reordered[2]];
  expect(stateTerminalSource(reordered.join("\n"))).toEqual(
    stateTerminalSource(source),
  );
});

test("refuses ambiguous topology, authored styling and unfamiliar syntax", () => {
  for (const candidate of [
    `${source}\nA --> B : repeated`,
    `${source}\nB --> A : return`,
    `${source}\nA --> C`,
    source.replace("[*] --> A", "[*] --> A : enter"),
    source.replace("B --> [*]", "B --> [*] : done"),
    source.replace("B --> [*]", "A --> [*]"),
    source.replace("direction LR", "direction TB"),
    source.replace("direction LR", "direction LR\ndirection RL"),
    `${source}\nclassDef bright fill:#f00`,
    `${source}\nnote right of A : preserved`,
    source.replace(
      "stateDiagram-v2",
      'stateDiagram-v2\n%%{init: {"state":{"padding":20}}}%%',
    ),
    source.replace("stateDiagram-v2", "stateDiagram-v2\nstate Parent {"),
    source.replace(
      "AUTHORIZATIONVALIDATIONSERVICE",
      "AUTHENTICATIONSERVICEREGISTRATION",
    ),
    source.replace("accepted", "<b>accepted</b>"),
    `${source}\n%%${"x".repeat(8192)}`,
  ])
    expect(stateTerminalSource(candidate)).toBeUndefined();
});

test("reclaims terminal and caption ranks without changing either state width", () => {
  const plan = planStateTerminals(input);
  expect(plan).toBeDefined();
  if (!plan) return;
  expect(plan.first.width).toBe(input.first.width);
  expect(plan.last.width).toBe(input.last.width);
  expect(plan.first.y).toBe(plan.last.y);
  expect(plan.first.x + plan.first.width).toBeLessThan(plan.last.x);
  expect(plan.start.y + plan.start.height).toBeLessThan(plan.first.y);
  expect(plan.end.y).toBeGreaterThan(plan.last.y + plan.last.height);
  expect(plan.caption.y + plan.caption.height).toBeLessThan(plan.first.y);
  expect(plan.width).toBeCloseTo(494.453125, 4);
  expect((9 * input.availableWidth) / plan.width).toBeGreaterThan(8);
});

test("mirrors only horizontal positions for an authored RL chain", () => {
  const lr = planStateTerminals(input);
  const rl = planStateTerminals({ ...input, direction: "RL" });
  expect(lr).toBeDefined();
  expect(rl).toBeDefined();
  if (!lr || !rl) return;
  for (const key of ["first", "last", "start", "end", "caption"] as const) {
    expect(rl[key].x).toBeCloseTo(lr.width - lr[key].x - lr[key].width, 5);
    expect(rl[key].y).toBe(lr[key].y);
  }
  expect(rl.first.x).toBeGreaterThan(rl.last.x + rl.last.width);
});

test("preserves a healthy wider paper and refuses invalid measurements", () => {
  expect(planStateTerminals({ ...input, availableWidth: 680 })).toBeUndefined();
  for (const value of [0, -1, Number.NaN, Number.POSITIVE_INFINITY]) {
    expect(
      planStateTerminals({ ...input, availableWidth: value }),
    ).toBeUndefined();
    expect(
      planStateTerminals({ ...input, first: { ...input.first, width: value } }),
    ).toBeUndefined();
  }
  expect(planStateTerminals({ ...input, ruleWidth: 12 })).toBeUndefined();
});

test("refuses an oversized caption that would touch the initial symbol", () => {
  expect(
    planStateTerminals({
      ...input,
      caption: { ...input.caption, width: 400 },
    }),
  ).toBeUndefined();
  expect(
    planStateTerminals({
      ...input,
      caption: { width: 300, height: 4 },
    }),
  ).toBeUndefined();
});

test("includes a tall authored state even when the final symbol ends above it", () => {
  const plan = planStateTerminals({
    ...input,
    first: { ...input.first, height: 200 },
    last: { ...input.last, height: 20 },
  });
  expect(plan).toBeDefined();
  if (!plan) return;
  for (const key of ["first", "last", "start", "end", "caption"] as const) {
    const box = plan[key];
    expect(box.y).toBeGreaterThanOrEqual(4);
    expect(box.y + box.height).toBeLessThanOrEqual(plan.height - 4);
  }
});
