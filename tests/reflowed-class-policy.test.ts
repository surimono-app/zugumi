import { expect, test } from "bun:test";
import type { DiagramRequest } from "../src/contract";
import { canPreserveReflowedClassSpaces } from "../src/native-class-field-space";
import { paperPreset } from "../src/paper";
import { defaults } from "../src/theme/presets";

const source = await Bun.file(
  new URL(
    "../fixtures/readability-cases/class-readable-unsplit-token.mmd",
    import.meta.url,
  ),
).text();
const a5 = paperPreset("A5");
const check = (
  options: Partial<DiagramRequest> = {},
  original = source,
  paper = a5,
  theme = defaults,
  auto = true,
) =>
  canPreserveReflowedClassSpaces(
    { source, ...options },
    original,
    paper,
    theme,
    auto,
  );
test("only preserve field boundaries for stock vertical A5 auto class reflow", () => {
  expect(check()).toBe(true);
  for (const options of [
    { appearance: {} },
    { appearance: { paddingPt: 2 } },
    { minFontSizePt: 10 },
    { nativeOrientation: "preserve" },
    { allowVerticalPagination: false },
  ] as const)
    expect(check(options)).toBe(false);
  for (const body of [
    source.replace("TB", "LR"),
    source.replace("TB", "RL"),
    `${source}\nclassDef a fill:red`,
    source.replace("+String reference", "+ref() Boolean"),
    source.replace(" reference", "  reference"),
    source.replace("Record {", 'Record["Record<br/>note"] {'),
    `${source}\n%% line`,
  ])
    expect(check({ source: body }, body)).toBe(false);
  expect(check({}, `${source} `)).toBe(false);
  expect(check({}, source, paperPreset("A4"))).toBe(false);
  expect(check({}, source, paperPreset("A5", 15, 0.75))).toBe(false);
  expect(check({}, source, a5, { ...defaults, id: "custom" })).toBe(false);
  expect(check({}, source, a5, defaults, false)).toBe(false);
});
