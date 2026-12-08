import { expect, test } from "bun:test";
import {
  sequenceSelfCurveForLabel,
  sequenceSelfFrameBounds,
  sequenceSelfMarkerGap,
  sequenceSelfTimeShift,
} from "../src/native-sequence-self-label";

test("donating an adjacent message gap keeps its arrowhead clear of the label", () => {
  const label = { left: 40, right: 80, top: 20, bottom: 36 };
  const marker = { left: 5, right: 25, top: 34, bottom: 48 };
  expect(sequenceSelfMarkerGap(100, label, marker, "left")).toBe(70.5);
  expect(
    sequenceSelfMarkerGap(
      100,
      label,
      { ...marker, left: 95, right: 115 },
      "right",
    ),
  ).toBe(70.5);
  expect(
    sequenceSelfMarkerGap(
      100,
      label,
      { ...marker, top: 36, bottom: 48 },
      "left",
    ),
  ).toBe(0);
  expect(
    sequenceSelfMarkerGap(
      100,
      label,
      { ...marker, left: 45, right: 65 },
      "left",
    ),
  ).toBe(0);
  expect(sequenceSelfMarkerGap(NaN, label, marker, "left")).toBeUndefined();
});

test("height-compacted event rows retain a strictly vertical translation", () => {
  expect(sequenceSelfTimeShift("translate(0,-54.40847988128661)")).toBe(
    -54.40847988128661,
  );
  expect(sequenceSelfTimeShift("translate(0 -1.25e2)")).toBe(-125);
  for (const transform of [
    "translate(1,-50)",
    "translate(0,1)",
    "translate(0,NaN)",
    "translate(0,-Infinity)",
    "translate(0,-1e8)",
    "scale(1)",
    "translate(0,-5) scale(1)",
    "matrix(1,0,0,1,0,-5)",
    "translate(0,, -5)",
  ])
    expect(sequenceSelfTimeShift(transform)).toBeUndefined();
});

test("self-message columns retain the preceding passive participant outside the frame", () => {
  const centers = [14.5, 103.1563, 218.3126, 275.9689, 333.6252, 391.2815];
  const planned = [14.5, 89.2903, 263.9448, 306.3904, 348.836, 391.2815];
  const frame = { left: 19.5452, right: 227.4237 };
  const result = sequenceSelfFrameBounds(frame, centers, planned, [1, 2]);
  expect(result).toBeDefined();
  if (!result) throw Error("self-message frame plan missing");
  expect(result.left).toBeCloseTo(planned[0] + 2.25, 6);
  expect(result?.right).toBeCloseTo(frame.right + planned[2] - centers[2], 6);
  expect(
    planned.flatMap((x, i) => (x > result.left && x < result.right ? [i] : [])),
  ).toEqual([1, 2]);
});

test("a frame's right gutter does not acquire the next passive participant", () => {
  const frame = { left: 70, right: 285 };
  const result = sequenceSelfFrameBounds(
    frame,
    [0, 100, 200, 300],
    [0, 80, 250, 300],
    [1, 2],
  );
  expect(result).toEqual({ left: 50, right: 297.75 });
});

test("a translated frame keeps its painted border clear before crossing an outside lifeline", () => {
  const result = sequenceSelfFrameBounds(
    { left: 26, right: 180 },
    [14, 90, 160, 240],
    [14, 79.5, 205, 240],
    [1, 2],
  );
  expect(result?.left).toBe(16.25);
  expect(result?.right).toBe(225);
});

test("self-message frame planning rejects ambiguous or reversed membership", () => {
  for (const members of [[], [0], [1, 3], [2, 1], [1, 1], [1, NaN]])
    expect(
      sequenceSelfFrameBounds(
        { left: 70, right: 285 },
        [0, 100, 200, 300],
        [0, 80, 250, 300],
        members,
      ),
    ).toBeUndefined();
  expect(
    sequenceSelfFrameBounds(
      { left: 70, right: 285 },
      [0, 100, 200, 300],
      [0, 250, 80, 300],
      [1, 2],
    ),
  ).toBeUndefined();
  expect(
    sequenceSelfFrameBounds(
      { left: 70, right: Infinity },
      [0, 100, 200, 300],
      [0, 80, 250, 300],
      [1, 2],
    ),
  ).toBeUndefined();
});

test("a whole long label gets a wider self loop without moving either event endpoint", () => {
  const path = "M 151,251 C 211,241 211,281 151,271";
  const planned = sequenceSelfCurveForLabel(path, 205.78125);
  expect(planned).toBeDefined();
  const values = planned?.match(/[-+]?(?:\d+(?:\.\d*)?|\.\d+)/gu)?.map(Number);
  expect(values?.filter((_, index) => index % 2 === 1)).toEqual([
    251, 241, 281, 271,
  ]);
  expect(values?.[0]).toBe(151);
  expect(values?.[6]).toBe(151);
  expect(((values?.[2] ?? 0) - 151) * 0.75).toBeGreaterThan(
    205.78125 / 2 + 2.25,
  );
});

test("an already wide loop keeps its exact original path", () => {
  const path = "M 151,251 C 211,241 211,281 151,271";
  expect(sequenceSelfCurveForLabel(path, 50)).toBe(path);
});

test("a close label flattens the loop's excursions and keeps both event endpoints", () => {
  const path = "M 151,251 C 211,241 211,281 151,271";
  const result = sequenceSelfCurveForLabel(path, 50, 248);
  expect(result).toBe("M 151,251 C 211,248 211,274 151,271");
  expect(sequenceSelfCurveForLabel(path, 50, 252)).toBeUndefined();
  expect(sequenceSelfCurveForLabel(path, 50, NaN)).toBeUndefined();
});

test("unknown curves and non-finite or excessive label widths are declined", () => {
  for (const path of [
    "M 0 0 L 10 10",
    "M 0 0 C 10 -10 20 30 0 20",
    "M 0 0 C -10 -10 -10 30 0 20",
  ])
    expect(sequenceSelfCurveForLabel(path, 100)).toBeUndefined();
  for (const width of [0, -1, NaN, Infinity, 10000])
    expect(
      sequenceSelfCurveForLabel("M 0 0 C 60 -10 60 30 0 20", width),
    ).toBeUndefined();
});
