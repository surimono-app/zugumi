import { expect, test } from "bun:test";
import { renderDiagram } from "../src/index";
import {
  applyManuscriptOptions,
  readManuscriptOptions,
} from "../src/manuscript-options";
import { nativeOrientationCandidate } from "../src/native-orientation";
import { paperPreset } from "../src/paper";

test("only the top-level layout direction changes in a display copy", () => {
  const source =
    'stateDiagram-v2\r\n  direction RL %% direction remains in this comment\r\n  state "direction LR" as Outer {\r\n    direction LR\r\n    A --> B: direction TB\r\n  }\r\n  Outer --> End';
  const result = nativeOrientationCandidate(source, "stateDiagram-v2");
  expect(result).toEqual({
    original: "RL",
    selected: "TB",
    source: source.replace("direction RL %%", "direction TB %%"),
  });
});

test("default direction is explicit only in the candidate; labels and comments stay intact", () => {
  const source =
    '%% leading\nclassDiagram\n%% direction RL\nclass Service {\n +direction(direction: String)\n}\nnote for Service "direction TB"';
  expect(nativeOrientationCandidate(source, "classDiagram")).toEqual({
    original: "TB",
    selected: "LR",
    source: source.replace("classDiagram\n", "classDiagram\n  direction LR\n"),
  });
});

test("ER attributes, subgraphs, quoted braces and labels are opaque to direction selection", () => {
  const source =
    'erDiagram\n direction LR\n ORDER {\n string key "a } and direction BT"\n }\n subgraph inner\n direction RL\n A ||--o{ B : keeps\n end\n ORDER ||--o{ A : "direction LR"';
  expect(nativeOrientationCandidate(source, "erDiagram")?.source).toBe(
    source.replace(" direction LR\n", " direction TB\n"),
  );
});

test("a multiline state note never becomes a layout directive", () => {
  const source =
    "stateDiagram-v2\n direction LR\n note right of A\n direction BT\n text with { braces }\n end note\n A --> B";
  expect(nativeOrientationCandidate(source, "stateDiagram-v2")?.source).toBe(
    source.replace(" direction LR\n", " direction TB\n"),
  );
});

test("ambiguous roots, compound statements, unsupported families and excessive input keep their source", () => {
  for (const source of [
    "classDiagram\n direction LR\n direction TB\n A --> B",
    "classDiagram\n direction LR; A --> B",
    "classDiagram; class A",
    "classDiagram\n" + " ".repeat(8193),
  ])
    expect(nativeOrientationCandidate(source, "classDiagram")).toBeUndefined();
  expect(
    nativeOrientationCandidate(
      "sequenceDiagram\nA->>B: hello",
      "sequenceDiagram",
    ),
  ).toBeUndefined();
});

test("native orientation hints use normal precedence and paper-specific rules", () => {
  const source =
    "classDiagram\n%% zugumi: orientation=preserve\n%% zugumi: [width<=125mm] orientation=auto\nA --> B";
  const a4 = readManuscriptOptions(source, paperPreset("A4"));
  const a5 = readManuscriptOptions(source, paperPreset("A5"));
  expect(a4.ok && a4.value.options).toMatchObject({
    nativeOrientation: "preserve",
  });
  expect(a5.ok && a5.value.options).toMatchObject({
    nativeOrientation: "auto",
  });
  if (!a5.ok) throw Error("valid options");
  expect(
    applyManuscriptOptions({ source, nativeOrientation: "preserve" }, a5.value)
      .nativeOrientation,
  ).toBe("preserve");
  expect(
    readManuscriptOptions(
      "classDiagram\n%% zugumi: orientation=sideways\nA --> B",
    ).ok,
  ).toBe(false);
});

test("unsupported orientation requests and invalid values are diagnosed before rendering", async () => {
  const result = await renderDiagram({
    source: "sequenceDiagram\n%% zugumi: orientation=auto\nA->>B: hi",
  });
  expect(result).toMatchObject({
    ok: false,
    diagnostics: [{ code: "native-orientation-unsupported" }],
  });
  expect(
    await renderDiagram({
      source: "flowchart LR\nA-->B",
      nativeOrientation: "auto",
    }),
  ).toMatchObject({
    ok: false,
    diagnostics: [{ code: "native-orientation-unsupported" }],
  });
  expect(
    await renderDiagram({
      source: "classDiagram\nA --> B",
      nativeOrientation: "sideways" as "auto",
    }),
  ).toMatchObject({
    ok: false,
    diagnostics: [{ code: "request.invalid", path: "nativeOrientation" }],
  });
});
