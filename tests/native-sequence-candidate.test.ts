import { expect, test } from "bun:test";
import { retainSequenceCandidate } from "../src/native-sequence-candidate";

const candidate = (contacts?: string[], signature = "source-events") => ({
  svg: "complete SVG bytes",
  sequenceCaptionRepairApplied: true,
  sequenceMessageInk: contacts && { signature, contacts },
});

test("an unmeasured repair regenerates and retains the same established profile", async () => {
  const preceding = candidate();
  const repaired = candidate();
  const established = {
    ...candidate(),
    svg: "fresh legacy profile with all original geometry",
    sequenceCaptionRepairApplied: false,
  };
  let calls = 0;
  expect(
    await retainSequenceCandidate(preceding, repaired, async () => {
      calls++;
      return established;
    }),
  ).toBe(established);
  expect(calls).toBe(1);
  expect(repaired.sequenceCaptionRepairApplied).toBe(true);
  expect(repaired.svg).toBe("complete SVG bytes");
});

test("a new own-message contact declines only the repaired variant", async () => {
  const established = { ...candidate(), sequenceCaptionRepairApplied: false };
  expect(
    await retainSequenceCandidate(
      candidate([]),
      candidate(["own activation"]),
      async () => established,
    ),
  ).toBe(established);
});

test("a complete nonregressing repair is retained without another render", async () => {
  const repaired = candidate([]);
  expect(
    await retainSequenceCandidate(
      candidate(["retained contact"]),
      repaired,
      async () => {
        throw Error("No fallback should be rendered");
      },
    ),
  ).toBe(repaired);
});

test("an established unmarked profile keeps its original admission contract", async () => {
  const established = { ...candidate(), sequenceCaptionRepairApplied: false };
  expect(
    await retainSequenceCandidate(candidate(), established, async () => {
      throw Error("An established profile does not need the new audit");
    }),
  ).toBe(established);
});

test("different source signatures cannot prove a repaired candidate", async () => {
  const established = { ...candidate(), sequenceCaptionRepairApplied: false };
  expect(
    await retainSequenceCandidate(
      candidate([]),
      candidate([], "other source"),
      async () => established,
    ),
  ).toBe(established);
});

test("a failed fallback cannot promote the unproven repaired SVG", async () => {
  const failure = Error("Optional native render failed");
  await expect(
    retainSequenceCandidate(candidate(), candidate(), async () => {
      throw failure;
    }),
  ).rejects.toBe(failure);
  await expect(
    retainSequenceCandidate(candidate(), candidate(), async () => candidate()),
  ).rejects.toThrow("still includes an unproven repair");
});
