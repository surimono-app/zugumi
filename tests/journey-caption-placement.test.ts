import { expect, test } from "bun:test";
import {
  captionInCard,
  captionSweepAvoids,
  journeyCaptionNudge,
} from "../src/engines/journey-caption-placement";

const narrowCard = { x: 334, y: 148, width: 62, height: 69 };
const wrappedWpe = { x: 344, y: 150.390625, width: 42, height: 52.21875 };

test("give the WPE A5 three-line caption room without a font or width change", () => {
  const move = journeyCaptionNudge(narrowCard, wrappedWpe);
  expect(move).toBe(5.75);
  if (!move) throw new Error("No proof for a measured small move");
  expect(wrappedWpe.y + move).toBeGreaterThan(narrowCard.y + 7.75);
  expect(wrappedWpe.y + wrappedWpe.height + move).toBeLessThan(
    narrowCard.y + narrowCard.height - 2,
  );
});

test("decline unnecessary shifts, other cell geometries and overfull text", () => {
  for (const caption of [
    { ...wrappedWpe, y: 156 },
    { ...wrappedWpe, y: 149.75 },
    { ...wrappedWpe, width: 60 },
    { ...wrappedWpe, x: 335.99 },
    { ...wrappedWpe, height: 59 },
    { ...wrappedWpe, height: 0 },
    { ...wrappedWpe, y: NaN },
  ])
    expect(journeyCaptionNudge(narrowCard, caption)).toBeUndefined();
  for (const width of [95, 63, Infinity])
    expect(
      journeyCaptionNudge({ ...narrowCard, width }, wrappedWpe),
    ).toBeUndefined();
});

test("a caption cannot sweep across unrelated ink or touch its bound", () => {
  expect(
    captionSweepAvoids(wrappedWpe, 5.75, {
      x: 300,
      y: 171,
      width: 44,
      height: 3,
    }),
  ).toBe(false);
  expect(
    captionSweepAvoids(wrappedWpe, 5.75, {
      x: 300,
      y: 171,
      width: 43.96,
      height: 3,
    }),
  ).toBe(true);
  expect(
    captionSweepAvoids(wrappedWpe, 5.75, {
      x: 346,
      y: 207,
      width: 7,
      height: 3,
    }),
  ).toBe(false);
  expect(
    captionSweepAvoids(wrappedWpe, 5.75, {
      x: 346,
      y: 209,
      width: 7,
      height: 3,
    }),
  ).toBe(true);
  expect(
    captionSweepAvoids(wrappedWpe, 5.75, {
      x: 300,
      y: NaN,
      width: 7,
      height: 3,
    }),
  ).toBe(false);
});

test("retain a measurement margin and recheck the actual inset", () => {
  expect(
    captionSweepAvoids(wrappedWpe, 5.75, {
      x: 300,
      y: 171,
      width: 43.99,
      height: 3,
    }),
  ).toBe(false);
  expect(
    captionSweepAvoids(wrappedWpe, 5.75, {
      x: 346,
      y: 208.375,
      width: 6,
      height: 3,
    }),
  ).toBe(false);
  expect(captionInCard(narrowCard, { ...wrappedWpe, y: 156.140625 })).toBe(
    true,
  );
  expect(captionInCard(narrowCard, { ...wrappedWpe, y: 162.79 })).toBe(false);
});
