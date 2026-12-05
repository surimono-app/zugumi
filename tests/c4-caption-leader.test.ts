import { expect, test } from "bun:test";
import { routeC4CaptionLeader, routeC4Segment } from "../src/c4-routes";

test("C4のほぼ水平な曲線も中間サービスの箱を避ける", () => {
  const route = routeC4Segment({ x: 197, y: 406 }, { x: 483, y: 411 }, [
    { left: 263, top: 350, right: 417, bottom: 461 },
  ]);
  expect(route).toBeDefined();
  expect(route?.[0]).toEqual({ x: 197, y: 406 });
  expect(route?.at(-1)).toEqual({ x: 483, y: 411 });
});

test("曲線を迂回しても始点と終点の接線方向を変えない", () => {
  const start = { x: Math.cos(0.1), y: Math.sin(0.1) };
  const end = { x: Math.cos(0.03), y: Math.sin(0.03) };
  const route = routeC4Segment(
    { x: 197, y: 406 },
    { x: 483, y: 411 },
    [{ left: 263, top: 350, right: 417, bottom: 461 }],
    { start, end },
  );
  expect(route).toBeDefined();
  if (!route) return;
  const first = route[1],
    last = route[route.length - 2];
  expect((first.y - 406) / (first.x - 197)).toBeCloseTo(start.y / start.x, 8);
  expect((411 - last.y) / (483 - last.x)).toBeCloseTo(end.y / end.x, 8);
});

test("C4の説明から対応する接続の途中まで、箱と見出しを避けて案内する", () => {
  const caption = { left: 100, top: 190, right: 250, bottom: 240 };
  const anchor = { x: 172, y: 367 };
  const route = routeC4CaptionLeader(
    caption,
    [anchor],
    [
      { left: 120, top: 260, right: 325, bottom: 294 },
      { left: 15, top: 270, right: 84, bottom: 286 },
      { left: 30, top: 302, right: 152, bottom: 432 },
      { left: 191, top: 302, right: 312, bottom: 432 },
    ],
  );
  expect(route).toBeDefined();
  expect(route?.at(-1)).toEqual(anchor);
  expect(route?.length).toBeLessThanOrEqual(5);
  expect(route?.length).toBeGreaterThan(2);
});

test("空いた場所では直線の引出線を使い、閉じ込められた接続には線を増やさない", () => {
  const caption = { left: 0, top: 0, right: 60, bottom: 30 };
  expect(routeC4CaptionLeader(caption, [{ x: 30, y: 90 }], [])?.length).toBe(2);
  expect(
    routeC4CaptionLeader(
      caption,
      [{ x: 30, y: 90 }],
      [{ left: 20, top: 80, right: 40, bottom: 100 }],
    ),
  ).toBeUndefined();
});

test("別の関係線を横断する経路と探索上限を超える原稿を避ける", () => {
  const caption = { left: 0, top: 0, right: 60, bottom: 30 };
  const relation = { a: { x: -500, y: 60 }, b: { x: 500, y: 60 } };
  expect(
    routeC4CaptionLeader(caption, [{ x: 30, y: 90 }], [], [relation]),
  ).toBeUndefined();
  expect(
    routeC4CaptionLeader(
      caption,
      [{ x: 30, y: 90 }],
      Array.from({ length: 161 }, () => caption),
    ),
  ).toBeUndefined();
});
