import { expect, test } from "bun:test";
import { printDiagramType } from "../src";
import { standardDiagramType } from "../src/standard-diagram";

for (const declaration of [
  "C4Container",
  "C4Component",
  "C4Dynamic",
  "C4Deployment",
] as const) {
  test(`${declaration} preserves the declared C4 view through both public entry points`, () => {
    const source = `%% 拠点ごとの図\n%% zugumi: fit=auto\n${declaration}\n`;
    expect(standardDiagramType(source)).toBe(declaration);
    expect(printDiagramType(source)).toBe(declaration);
    expect(standardDiagramType(`unknown\n${source}`)).toBeUndefined();
  });
}
