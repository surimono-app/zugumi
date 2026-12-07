import { expect, test } from "bun:test";
import * as audit from "../src/native-sequence-caption-messages";

const source = `sequenceDiagram
participant A
participant B
A->>+B: request
B->>B: validate
B-->>-A: reply`;

const matrix = {
  a: 1,
  b: 0,
  c: 0,
  d: 1,
  e: 0,
  f: 0,
  inverse() {
    return this;
  },
  multiply() {
    return this;
  },
};

function drawing(touching: boolean) {
  const element = (
    tag: string,
    attributes: Record<string, string>,
    box: { x: number; y: number; width: number; height: number },
    textContent = "",
  ) => ({
    localName: tag,
    textContent,
    previousElementSibling: undefined as unknown,
    getCTM: () => matrix,
    getBBox: () => ({ ...box }),
    getAttribute: (name: string) => attributes[name] ?? null,
    matches: (selector: string) =>
      selector.split(",").some((item) => {
        const [name, className] = item.split(".");
        return name === tag && attributes.class === className;
      }),
  });
  const actors = ["A", "B"].map((name, index) =>
    element(
      "line",
      { class: "actor-line", name },
      {
        x: index * 100,
        y: 0,
        width: 0,
        height: 160,
      },
    ),
  );
  const labels = [
    element(
      "text",
      { class: "messageText" },
      { x: 30, y: 5, width: 40, height: 10 },
      "request",
    ),
    element(
      "text",
      { class: "messageText" },
      { x: touching ? 95 : 110, y: 55, width: 50, height: 10 },
      "validate",
    ),
    element(
      "text",
      { class: "messageText" },
      { x: 30, y: 120, width: 40, height: 10 },
      "reply",
    ),
  ];
  const events = [
    ["i0", "A", "B"],
    ["i2", "B", "B"],
    ["i3", "B", "A"],
  ].map(([id, from, to], index) => {
    const event = element(
      index === 1 ? "path" : "line",
      {
        class: "messageLine0",
        "data-id": id,
        "data-from": from,
        "data-to": to,
      },
      {
        x: index === 1 ? 100 : 0,
        y: [20, 70, 140][index],
        width: 100,
        height: 0,
      },
    );
    event.previousElementSibling = labels[index];
    return event;
  });
  const activations = [
    element(
      "rect",
      { class: "activation0" },
      { x: 95, y: 20, width: 10, height: 120 },
    ),
  ];
  const svg = {
    getCTM: () => matrix,
    querySelectorAll: (selector: string) => {
      if (selector === "line.actor-line") return actors;
      if (selector === '[data-et="message"]') return events;
      if (selector === "text.messageText") return labels;
      if (selector === 'rect[class^="activation"]') return activations;
      return [];
    },
  };
  return {
    svg: svg as unknown as SVGSVGElement,
    labels,
    actors,
    events,
    activations,
  };
}

function withStyle(action: () => void) {
  const previous = Object.getOwnPropertyDescriptor(
    globalThis,
    "getComputedStyle",
  );
  Object.defineProperty(globalThis, "getComputedStyle", {
    configurable: true,
    value: () => ({ stroke: "black", strokeWidth: "1" }),
  });
  try {
    action();
  } finally {
    if (previous)
      Object.defineProperty(globalThis, "getComputedStyle", previous);
    else Reflect.deleteProperty(globalThis, "getComputedStyle");
  }
}

function inspect(svg: SVGSVGElement, input = source) {
  const method = Reflect.get(audit, "auditSequenceMessageInk");
  expect(typeof method).toBe("function");
  return method(svg, input) as audit.SequenceMessageLifelineAudit | undefined;
}

test("source-bound audit includes the self message's own lifeline and activation", () =>
  withStyle(() => {
    const { svg } = drawing(true);
    expect(audit.auditSequenceMessageLifelines(svg)?.contacts).toEqual([]);
    const result = inspect(svg);
    expect(result?.contacts).toEqual([
      JSON.stringify(["i2", "activation", "i1", "i4", "B", 0]),
      JSON.stringify(["i2", "actor", "B"]),
    ]);
  }));

test("same-source candidate cannot replace clear text with a new own-actor contact", () =>
  withStyle(() => {
    const before = inspect(drawing(false).svg),
      after = inspect(drawing(true).svg);
    expect(before?.contacts).toEqual([]);
    expect(audit.sequenceMessageLifelinesNotWorse(before, after)).toBe(false);
    expect(audit.sequenceMessageLifelinesNotWorse(after, before)).toBe(true);
  }));

test("source text, event identity and activation ownership must bind before comparison", () =>
  withStyle(() => {
    const one = drawing(true);
    expect(
      inspect(one.svg, source.replace("validate", "different")),
    ).toBeUndefined();
    one.labels[1].textContent = "different";
    expect(inspect(one.svg)).toBeUndefined();
    const wrongEvent = drawing(true);
    wrongEvent.events[1].getAttribute = () => "unknown";
    expect(inspect(wrongEvent.svg)).toBeUndefined();
    const wrongActivation = drawing(true);
    wrongActivation.activations[0].getBBox = () => ({
      x: -5,
      y: 20,
      width: 10,
      height: 120,
    });
    expect(inspect(wrongActivation.svg)).toBeUndefined();
  }));

test("missing or extra activation paint is insufficient evidence", () =>
  withStyle(() => {
    const missing = drawing(true);
    missing.activations.length = 0;
    expect(inspect(missing.svg)).toBeUndefined();
    const extra = drawing(true);
    extra.activations.push(extra.activations[0]);
    expect(inspect(extra.svg)).toBeUndefined();
  }));

test("unsupported source and failed measurement decline the optional proof", () =>
  withStyle(() => {
    expect(
      inspect(drawing(true).svg, `${source}\nNote over A,B: unsupported`),
    ).toBeUndefined();
    const failed = drawing(true);
    failed.labels[1].getBBox = () => {
      throw Error("measurement unavailable");
    };
    expect(inspect(failed.svg)).toBeUndefined();
  }));
