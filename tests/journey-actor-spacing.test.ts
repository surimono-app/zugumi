import { expect, test } from "bun:test";
import {
  journeyActorSweepClears,
  separatedJourneyActorCenters,
} from "../src/engines/journey-actor-spacing";

test("separate only overlapping actor circles while preserving their pair midpoint", () => {
  expect(separatedJourneyActorCenters(14, 24, 7.5, 7.5, 0, 62)).toEqual([
    10.75, 27.25,
  ]);
});
test("respect the side inset or keep the original route rather than move both actors", () => {
  expect(separatedJourneyActorCenters(10, 20, 7.5, 7.5, 0, 62)).toBeUndefined();
  expect(separatedJourneyActorCenters(35, 45, 7.5, 7.5, 0, 52)).toBeUndefined();
});
test("leave already separated, misordered, nonfinite, or invalid extents untouched", () => {
  expect(separatedJourneyActorCenters(14, 30, 7.5, 7.5, 0, 62)).toBeUndefined();
  expect(separatedJourneyActorCenters(24, 14, 7.5, 7.5, 0, 62)).toBeUndefined();
  expect(separatedJourneyActorCenters(14, 24, NaN, 7.5, 0, 62)).toBeUndefined();
  expect(separatedJourneyActorCenters(14, 24, -1, 7.5, 0, 62)).toBeUndefined();
});

test("an out-of-range score can move a painted face into the actor's path", () => {
  const raisedFace = { x: 47.5, y: 150, ink: 15.5 };
  expect(journeyActorSweepClears(24, 24, 148, 7.5, raisedFace)).toBe(true);
  expect(journeyActorSweepClears(24, 27.25, 148, 7.5, raisedFace)).toBe(false);
  expect(
    journeyActorSweepClears(24, 27.25, 148, 7.5, { ...raisedFace, y: 330 }),
  ).toBe(true);
});
