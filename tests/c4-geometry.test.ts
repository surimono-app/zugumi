import { expect, test } from "bun:test";
import { c4ExtentCost, planC4HeaderBand } from "../src/c4-boundaries";
import { c4GeometryCounts } from "../src/c4-geometry";

const empty = {
  frames: [],
  headings: [],
  captions: [],
  shapes: [],
  relations: [],
};

test("境界の内部は許容し、枠線と見出しへの接触を別々に数える", () => {
  const frame = { left: 0, top: 0, right: 200, bottom: 200 };
  const heading = { left: 50, top: 10, right: 150, bottom: 30 };
  const input = { ...empty, frames: [frame], headings: [heading] };
  expect(
    c4GeometryCounts({
      ...input,
      captions: [{ left: 50, top: 60, right: 150, bottom: 80 }],
    }),
  ).toEqual({
    captionFrameContacts: 0,
    captionHeadingContacts: 0,
    captionNodeContacts: 0,
    headingNodeContacts: 0,
    relationNodeCrossings: 0,
    complete: true,
  });
  expect(
    c4GeometryCounts({
      ...input,
      captions: [{ left: 50, top: -5, right: 150, bottom: 5 }],
    }).captionFrameContacts,
  ).toBe(1);
  expect(
    c4GeometryCounts({
      ...input,
      captions: [{ left: 50, top: 32, right: 150, bottom: 45 }],
    }).captionHeadingContacts,
  ).toBe(1);
  expect(
    c4GeometryCounts({
      ...input,
      captions: [{ left: 50, top: 34, right: 150, bottom: 45 }],
    }).captionHeadingContacts,
  ).toBe(0);
});

test("接続名が文字のない箱の部分に重なる場合も接触として検出する", () => {
  const shape = { left: 20, top: 40, right: 140, bottom: 140 };
  expect(
    c4GeometryCounts({
      ...empty,
      shapes: [shape],
      captions: [{ left: 40, top: 100, right: 80, bottom: 115 }],
    }).captionNodeContacts,
  ).toBe(1);
  expect(
    c4GeometryCounts({
      ...empty,
      shapes: [shape],
      captions: [{ left: 40, top: 20, right: 80, bottom: 37 }],
    }).captionNodeContacts,
  ).toBe(0);
});

test("境界の種別見出しが子箱へ重なる場合も独立して検出する", () => {
  const shapes = [
    { left: 20, top: 40, right: 140, bottom: 140 },
    { left: 180, top: 40, right: 300, bottom: 140 },
  ];
  expect(
    c4GeometryCounts({
      ...empty,
      shapes,
      headings: [{ left: 130, top: 30, right: 190, bottom: 50 }],
    }).headingNodeContacts,
  ).toBe(2);
  expect(
    c4GeometryCounts({
      ...empty,
      shapes,
      headings: [{ left: 130, top: 18, right: 190, bottom: 38 }],
    }).headingNodeContacts,
  ).toBe(0);
});

test("見出し帯は必要量だけ上へ広げ、親境界と外部の箱を侵さない", () => {
  const frame = { left: 0, top: 0, right: 320, bottom: 200 };
  const labels = [
    { left: 100, top: 5, right: 220, bottom: 26 },
    { left: 130, top: 30, right: 190, bottom: 50 },
  ];
  const shapes = [
    { left: 20, top: 40, right: 140, bottom: 140 },
    { left: 180, top: 40, right: 300, bottom: 140 },
  ];
  expect(planC4HeaderBand(frame, labels, shapes, [])).toEqual({
    shift: 14,
    top: -15,
  });
  expect(
    planC4HeaderBand(
      frame,
      labels,
      shapes,
      [],
      [{ left: 80, top: 35, right: 170, bottom: 35 }],
    ),
  ).toEqual({ shift: 19, top: -20 });
  expect(
    planC4HeaderBand(frame, labels, shapes, [
      {
        box: { left: -20, top: -10, right: 340, bottom: 220 },
        headings: [],
      },
    ]),
  ).toBeUndefined();
  expect(
    planC4HeaderBand(
      frame,
      labels,
      [...shapes, { left: 40, top: -25, right: 120, bottom: -5 }],
      [],
    ),
  ).toBeUndefined();
  expect(
    planC4HeaderBand(
      frame,
      [{ left: 100, top: 10, right: 220, bottom: 38 }],
      shapes,
      [],
    ),
  ).toBeUndefined();
});

test("枠を貫く線は許容し、端点と無関係な箱を貫く線だけ数える", () => {
  const shapes = [
    { left: 0, top: 0, right: 40, bottom: 40 },
    { left: 80, top: 0, right: 120, bottom: 40 },
    { left: 160, top: 0, right: 200, bottom: 40 },
  ];
  const base = { ...empty, shapes };
  const direct = [
    { x: 40, y: 20 },
    { x: 155, y: 20 },
  ];
  expect(
    c4GeometryCounts({ ...base, relations: [direct] }).relationNodeCrossings,
  ).toBe(1);
  expect(
    c4GeometryCounts({
      ...base,
      frames: [{ left: 100, top: -50, right: 220, bottom: 100 }],
      relations: [
        [
          { x: 40, y: 20 },
          { x: 55, y: 20 },
          { x: 55, y: 60 },
          { x: 145, y: 60 },
          { x: 145, y: 20 },
          { x: 155, y: 20 },
        ],
      ],
    }).relationNodeCrossings,
  ).toBe(0);
});

test("辺上だけの接触は箱横断とせず、密図の計測上限を明示する", () => {
  const base = {
    ...empty,
    shapes: [
      { left: 0, top: 0, right: 40, bottom: 40 },
      { left: 80, top: 0, right: 120, bottom: 40 },
      { left: 160, top: 0, right: 200, bottom: 40 },
    ],
  };
  expect(
    c4GeometryCounts({
      ...base,
      relations: [
        [
          { x: 40, y: 0 },
          { x: 155, y: 0 },
        ],
      ],
    }).relationNodeCrossings,
  ).toBe(0);
  expect(
    c4GeometryCounts({
      ...base,
      relations: Array.from({ length: 161 }, () => [
        { x: 40, y: 20 },
        { x: 155, y: 20 },
      ]),
    }).complete,
  ).toBe(false);
});

test("縦長の本文では空いた横幅を使い、幅が支配する図では横拡張を抑える", () => {
  const tall = { left: 0, top: 0, right: 300, bottom: 600 };
  const beside = { left: 304, top: 300, right: 374, bottom: 400 };
  const below = { left: 120, top: 604, right: 220, bottom: 704 };
  expect(c4ExtentCost(tall, beside, 118 / 180)).toBeLessThan(
    c4ExtentCost(tall, below, 118 / 180),
  );
  const wide = { left: 0, top: 0, right: 600, bottom: 400 };
  expect(
    c4ExtentCost(wide, { ...beside, left: 604, right: 704 }, 118 / 180),
  ).toBeGreaterThan(
    c4ExtentCost(wide, { ...below, top: 404, bottom: 504 }, 118 / 180),
  );
});
