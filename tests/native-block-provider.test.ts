import { expect, test } from "bun:test";
import {
  nativeBlockCylinder,
  nativeBlockEdgeOwner,
  nativeBlockEdgeState,
} from "../src/native-block-provider";

const a = {
  id: "a",
  kind: "rect" as const,
  cx: 0,
  cy: 0,
  width: 40,
  height: 32,
};
const b = { ...a, id: "b", cx: 48 };
const encoded = (x: number, y: number, z: number) =>
  btoa(
    JSON.stringify([
      { x, y: 0 },
      { x: y, y: 0 },
      { x: z, y: 0 },
    ]),
  );
const short = "M20,0L20.667,0C21.333,0,22.667,0,23.333,0C24,0,24,0,24,0L24,0";
test("four native shaft pixels trigger a trial while a generous direct route stays intact", () => {
  expect(nativeBlockEdgeState(a, b, encoded(20, 24, 28), short, 4)).toBe(
    "defective",
  );
  expect(
    nativeBlockEdgeState(
      a,
      { ...b, cx: 68 },
      encoded(20, 34, 48),
      "M20,0L44,0",
      24,
    ),
  ).toBe("clear");
});
test("reject missing, foreign, displaced or unsupported native routes", () => {
  for (const points of [
    "BAD",
    btoa("{}"),
    encoded(0, 24, 28),
    encoded(20, 12, 28),
    encoded(20, 24, 48),
  ]) {
    expect(nativeBlockEdgeState(a, b, points, short, 4)).toBe("unknown");
  }
  expect(
    nativeBlockEdgeState(a, b, encoded(20, 24, 28), "M20,0Q24,0,24,0", 4),
  ).toBe("unknown");
});
test("read both identity attributes and the exact endpoint order", () => {
  const root = "zg-aaa-1",
    dataId = `${root}-1-a-b`;
  expect(
    nativeBlockEdgeOwner(root, "a", "b", dataId, `${root}-${dataId}`),
  ).toBe(true);
  expect(
    nativeBlockEdgeOwner(root, "b", "a", dataId, `${root}-${dataId}`),
  ).toBe(false);
  expect(
    nativeBlockEdgeOwner(root, "a", "b", "other-1-a-b", `${root}-${dataId}`),
  ).toBe(false);
  expect(nativeBlockEdgeOwner(root, "a", "b", dataId, "wrong")).toBe(false);
});
test("read the closed native cylinder and reject altered flags or open walls", () => {
  const shape =
    "M0,5 a20,5 0,0,0 40,0 a20,5 0,0,0 -40,0 l0,20 a20,5 0,0,0 40,0 l0,-20";
  expect(nativeBlockCylinder(shape)).toEqual({ width: 40, height: 30, ry: 5 });
  for (const d of [
    `${shape}z`,
    shape.replace("0,0,0", "0,1,0"),
    shape.replace("l0,-20", "l0,-10"),
  ])
    expect(nativeBlockCylinder(d)).toBeNull();
});

test("a short straight painted shaft loses four more pixels behind its marker", () => {
  const state = (gap: number) => {
    const target = { ...b, cx: 40 + gap };
    return nativeBlockEdgeState(
      a,
      target,
      encoded(20, target.cx / 2, target.cx - 20),
      `M20,0L${target.cx - 24},0`,
      gap - 4,
    );
  };
  expect(state(13.99)).toBe("defective");
  expect(state(12)).toBe("defective"); // 8 px of path, 3.5 px of exposed shaft.
  expect(state(14.499)).toBe("defective");
  expect(state(14.5)).toBe("clear");
  expect(state(14.501)).toBe("clear");
  expect(state(15.25)).toBe("clear"); // 6.75 px is healthy on an existing route.
});
test("an encoded port on the far side cannot belong to a directed connection", () => {
  const tiny = { ...a, width: 4 },
    right = { ...b, width: 4, cx: 12 };
  expect(
    nativeBlockEdgeState(tiny, right, encoded(-2, 6, 10), "M-2,0L6,0", 8),
  ).toBe("unknown");
});
