import { expect, test } from "bun:test";
import { routePenalty } from "../../src/layout/fold-policy";

const clean = {
  crossings: 0,
  contacts: 0,
  shortApproaches: 0,
  bends: 4,
  length: 500,
};
test("a crossing costs more than ordinary detours and another short final approach", () => {
  const score = (metrics: typeof clean) => routePenalty(metrics, 8, 13);
  expect(score({ ...clean, crossings: 1 })).toBeGreaterThan(
    score({ ...clean, bends: 10, shortApproaches: 1 }),
  );
  expect(score({ ...clean, contacts: 1 })).toBeGreaterThan(
    score({ ...clean, bends: 10 }),
  );
  expect(score({ ...clean, length: 550 })).toBeGreaterThan(score(clean));
});
