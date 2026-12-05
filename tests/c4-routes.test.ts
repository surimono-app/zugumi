import { expect, test } from "bun:test";
import { routeC4Segment } from "../src/c4-routes";

test("中間の端末箱を避け、接続位置と出入りの方向を維持する", () => {
  const route = routeC4Segment({ x: 159.5, y: 273 }, { x: 159.5, y: 666 }, [
    { left: 82, top: 430, right: 237, bottom: 509 },
  ]);
  expect(route).toBeDefined();
  expect(route?.[0]).toEqual({ x: 159.5, y: 273 });
  expect(route?.at(-1)).toEqual({ x: 159.5, y: 666 });
  expect(route?.length).toBe(6);
  expect(route?.[1].x).toBe(159.5);
  expect(route?.at(-2)?.x).toBe(159.5);
  expect(route?.[2].x === 70 || route?.[2].x === 249).toBe(true);
});

test("横線も同じ有限探索で迂回し、障害のない線や斜線を変更しない", () => {
  expect(
    routeC4Segment({ x: 0, y: 50 }, { x: 300, y: 50 }, [
      { left: 90, top: 20, right: 180, bottom: 80 },
    ])?.length,
  ).toBe(6);
  expect(
    routeC4Segment({ x: 0, y: 0 }, { x: 100, y: 0 }, [
      { left: 90, top: 20, right: 180, bottom: 80 },
    ]),
  ).toBeUndefined();
  expect(
    routeC4Segment({ x: 0, y: 0 }, { x: 100, y: 100 }, [
      { left: 40, top: 40, right: 60, bottom: 60 },
    ]),
  ).toBeUndefined();
});
