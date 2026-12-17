import { expect, test } from "bun:test";
import {
  erBendPoints,
  erStartBranch,
  movedErBend,
  planErStartBend,
} from "../src/native-er-start-bend";

// Prior final SVG observations from the RC41 stock comment branch (local units).
for (const [name, start, turn, exit, end, top, bottom, scale] of [
  ["A4", 130, 142.928932, 157.071068, 232, 169, 191.001, 1],
  [
    "A5",
    145.552726,
    162.176766,
    180.360745,
    316.307164,
    203.244,
    256.135,
    0.97874588,
  ],
] as const) {
  test(`retain both bends and expose all three painted gaps on ${name}`, () => {
    const ring = start + 36.5,
      bar = end - 15.5;
    const input = {
      first: turn,
      last: exit,
      startFar: ring,
      endNear: bar,
      top,
      bottom,
      half: 0.5,
      scale,
    };
    expect((turn - 0.5 - ring) * scale).toBeLessThan(0);
    const plan = planErStartBend(input);
    expect(plan).toBeDefined();
    if (!plan) throw Error("Missing eligible bend adjustment");
    expect((turn + plan.bend - 0.5 - ring) * scale).toBeGreaterThanOrEqual(3);
    expect(
      (top + plan.caption - exit - plan.bend - 0.5) * scale,
    ).toBeGreaterThanOrEqual(3);
    expect((bar - bottom - plan.caption) * scale).toBeGreaterThanOrEqual(3);
    expect(
      planErStartBend({
        ...input,
        first: turn + plan.bend,
        last: exit + plan.bend,
        top: top + plan.caption,
        bottom: bottom + plan.caption,
      }),
    ).toBeUndefined();
    expect(planErStartBend({ ...input, endNear: bottom })).toBeUndefined();
  });
}

test("source topology follows ownership for renamed tables and labels", async () => {
  const source = await Bun.file(
    new URL("../fixtures/quality-cases/er-long-comments.mmd", import.meta.url),
  ).text();
  const renamed = source
    .replaceAll("ORDER", "PURCHASE")
    .replaceAll("CUSTOMER", "BUYER")
    .replaceAll("購入した利用者を参照する", "refers to");
  expect(erStartBranch(renamed)?.target).toMatchObject({
    from: "PURCHASE",
    to: "BUYER",
    label: "refers to",
  });
  for (const changed of [
    ...["TB", "BT", "LR", "RL"].map((d) =>
      source.replace("erDiagram", `erDiagram\n direction ${d}`),
    ),
    source.replace("erDiagram", "erDiagram\n %% zugumi: orientation=auto"),
    `${source}\n classDef color fill:red`,
    source.replace("}o--||", "}o..||"),
    source.replace("}o--||", "}|--||"),
    source.replace("}o--|| CUSTOMER", "}o--|| ORDER_ITEM"),
  ])
    expect(erStartBranch(changed)).toBeUndefined();
});

test("bend translation keeps both smooth corners, endpoints and tangent directions", () => {
  const path = "M0 0 L0 10 Q0 15 5 15 L20 15 Q25 15 25 20 L25 100";
  const before = erBendPoints(path, 1);
  expect(before).toBeDefined();
  if (!before) throw Error("Expected rounded stock route");
  const after = erBendPoints(movedErBend(before, 25), 1);
  expect(after).toEqual(
    before.map(({ x, y }, i) => ({ x, y: y + (i > 0 && i < 7 ? 25 : 0) })),
  );
  for (const changed of [
    path.replace("L0 10", "L1 10"),
    path.replace("Q25 15", "Q25 14"),
    path.replace("L25 100", "L50 100"),
    path.replace("L20 15", "L1 15"),
  ]) {
    expect(erBendPoints(changed, 1)).toBeUndefined();
  }
  expect(erBendPoints(path, -1)).toBeUndefined();
});
