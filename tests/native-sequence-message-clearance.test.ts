import { expect, test } from "bun:test";
import {
  clearSequenceMessageInk,
  planSequenceMessageShift,
  type SequenceMessageBox,
  sequenceMessageHorizontalMarkerBox,
  sequenceMessagePathStrokePadding,
  sequenceMessageStrokePadding,
} from "../src/native-sequence-message-clearance";

test("単線と軸に平行な矩形は実線幅の半分を境界へ加える", () => {
  for (const shape of ["line", "rect", "circle", "ellipse"])
    expect(sequenceMessageStrokePadding(shape, 2, "miter", 4)).toBe(1);
});

test("折れ線・多角形・経路の角にはmiter上限の余白を保つ", () => {
  for (const shape of ["path", "polygon", "polyline", "text"])
    expect(sequenceMessageStrokePadding(shape, 2, "miter", 4)).toBe(4);
  expect(sequenceMessageStrokePadding("path", 2, "round", 4)).toBe(1);
});

test("不明な線幅・輪郭・結合は占有幅を推測しない", () => {
  expect(
    sequenceMessageStrokePadding("unknown", 2, "miter", 4),
  ).toBeUndefined();
  expect(sequenceMessageStrokePadding("path", -1, "miter", 4)).toBeUndefined();
  expect(sequenceMessageStrokePadding("path", 2, "unknown", 4)).toBeUndefined();
  expect(sequenceMessageStrokePadding("line", 2, "miter", NaN)).toBeUndefined();
});

test("角型の線端は軸方向を確認し、斜線では角の最大半径を保護する", () => {
  expect(
    sequenceMessageStrokePadding("line", 2, "miter", 4, "square", true),
  ).toBe(1);
  expect(
    sequenceMessageStrokePadding("line", 2, "miter", 4, "square", false),
  ).toBe(Math.SQRT2);
  expect(sequenceMessageStrokePadding("path", 2, "round", 4, "square")).toBe(
    Math.SQRT2,
  );
  expect(sequenceMessageStrokePadding("path", 2, "miter", 4, "square")).toBe(4);
});

test("不明な線端は推測せず、閉じた矩形の境界には線端を加えない", () => {
  expect(
    sequenceMessageStrokePadding("line", 2, "miter", 4, "unknown"),
  ).toBeUndefined();
  expect(sequenceMessageStrokePadding("rect", 2, "miter", 4, "square")).toBe(1);
});

test("既知の単一自己返信曲線には折れ角がなく、実線幅と線端だけを加える", () => {
  const curve = "M 10,20 C 70,10 70,50 10,40";
  expect(sequenceMessagePathStrokePadding(curve, 2, "miter", 4)).toBe(1);
  expect(sequenceMessagePathStrokePadding(curve, 2, "miter", 4, "square")).toBe(
    Math.SQRT2,
  );
  expect(sequenceMessagePathStrokePadding(curve, 2, "round", 4)).toBe(1);
});

test("複数区間・閉曲線・未知の自己返信は従来のmiter上限を保持する", () => {
  for (const path of [
    "M 10,20 C 70,10 70,50 10,40 L 10,50",
    "M 10,20 C 70,10 70,50 10,40 Z",
    "M 10,20 c 60,-10 60,30 0,20",
    "M 10,20 C 70,10 70,50 12,40",
    "M 10,20 C 70,10 75,50 10,40",
  ])
    expect(sequenceMessagePathStrokePadding(path, 2, "miter", 4)).toBe(4);
  expect(
    sequenceMessagePathStrokePadding(
      "M 10,20 C 70,10 70,50 10,40",
      2,
      "miter",
      NaN,
    ),
  ).toBeUndefined();
});

// The RC26 standard arrowhead is M -1 0 L 10 5 L 0 10 z. These bounds
// include its 1 px stroke and conservative 4x miter limit before rotation.
const arrowhead = { left: -3, right: 12, top: -2, bottom: 12 };
const arrowReference = { x: 7.9, y: 5 };

test("水平矢頭の占有範囲は線幅を含む輪郭を実際の向きへ置いた境界になる", () => {
  const result = sequenceMessageHorizontalMarkerBox(
    arrowhead,
    arrowReference,
    { x: 200, y: 100 },
    1,
    1,
  );
  expect(result).toEqual({ left: 189.1, right: 204.1, top: 93, bottom: 107 });
});

test("左向きと始端の反転ではref点を中心に縦横とも反転する", () => {
  const result = sequenceMessageHorizontalMarkerBox(
    { left: -3, right: 12, top: 1, bottom: 12 },
    arrowReference,
    { x: 200, y: 100 },
    -1,
    1,
  );
  expect(result).toEqual({ left: 195.9, right: 210.9, top: 93, bottom: 104 });
});

test("markerUnitsと図形の倍率を輪郭とref点からの距離へ同じように反映する", () => {
  const result = sequenceMessageHorizontalMarkerBox(
    arrowhead,
    arrowReference,
    { x: 200, y: 100 },
    1,
    3,
  );
  expect(result).toEqual({ left: 167.3, right: 212.3, top: 79, bottom: 121 });
});

test("不明な向き・参照点・倍率・輪郭からマーカー範囲を推測しない", () => {
  const point = { x: 200, y: 100 };
  expect(
    sequenceMessageHorizontalMarkerBox(arrowhead, arrowReference, point, 0, 1),
  ).toBeUndefined();
  expect(
    sequenceMessageHorizontalMarkerBox(
      arrowhead,
      { x: NaN, y: 5 },
      point,
      1,
      1,
    ),
  ).toBeUndefined();
  expect(
    sequenceMessageHorizontalMarkerBox(
      arrowhead,
      arrowReference,
      { x: Infinity, y: 100 },
      1,
      1,
    ),
  ).toBeUndefined();
  for (const scale of [0, -1, NaN, Infinity])
    expect(
      sequenceMessageHorizontalMarkerBox(
        arrowhead,
        arrowReference,
        point,
        1,
        scale,
      ),
    ).toBeUndefined();
  expect(
    sequenceMessageHorizontalMarkerBox(
      { ...arrowhead, right: -4 },
      arrowReference,
      point,
      1,
      1,
    ),
  ).toBeUndefined();
});

// Coordinates come from the saved RC26 A5 parallel-branch SVG and its
// message-delivery-chromium.json. The arrow range and 2.25 clearance remain
// unchanged; only the conservative marker envelope differs.
const parallelObstacles = [
  {
    left: 96.66535186767578,
    right: 107.66535186767578,
    top: 91.5,
    bottom: 562.5,
  },
  {
    left: 165.6653594970703,
    right: 176.6653594970703,
    top: 91.5,
    bottom: 562.5,
  },
  {
    left: 236.49606299212596,
    right: 238.49606299212596,
    top: 52,
    bottom: 2000,
  },
  { left: 302.8267716535433, right: 304.8267716535433, top: 52, bottom: 2000 },
];
const parallelMarker = (x: number, y: number, direction: number) =>
  sequenceMessageHorizontalMarkerBox(
    arrowhead,
    arrowReference,
    { x, y },
    direction,
    1,
  ) as SequenceMessageBox;

test("A5のpersistedは直前の矢頭を避けた空きへ移り、矢印の範囲と既存余白を保つ", () => {
  const row = {
    left: 147.32749938964844,
    right: 198.67250442504883,
    top: 534.249755859375,
    bottom: 551.250171661377,
  };
  const range = { left: 113.41535186767578, right: 233.24606323242188 };
  const obstacles = [
    ...parallelObstacles,
    parallelMarker(233.49606299212596, 520, 1),
    parallelMarker(110.16535433070865, 558, -1),
  ];
  const dx = planSequenceMessageShift(row, range, obstacles, 2.25);
  expect(dx).toBeCloseTo(31.587860107421875, 7);
  const moved = {
    ...row,
    left: row.left + (dx ?? 0),
    right: row.right + (dx ?? 0),
  };
  expect(planSequenceMessageShift(moved, range, obstacles, 2.25)).toBe(0);
  expect(moved.top).toBe(row.top);
  expect(moved.bottom).toBe(row.bottom);
});

test("A5の残る3行は文字幅と条件名背景の実障害があるため保持する", () => {
  const cases = [
    {
      text: "inspected",
      row: {
        left: 145.65557861328125,
        right: 200.34441375732422,
        top: 345.2497253417969,
        bottom: 362.2501411437988,
      },
      range: { left: 113.41535186767578, right: 233.24606323242188 },
      markers: [
        parallelMarker(233.49606299212596, 331, 1),
        parallelMarker(110.16535433070865, 369, -1),
      ],
    },
    {
      text: "authorize",
      row: {
        left: 176.38214111328125,
        right: 229.9665641784668,
        top: 416.2497253417969,
        bottom: 433.2501411437988,
      },
      range: { left: 110.41535186767578, right: 296.57678985595703 },
      markers: [parallelMarker(299.8267716535433, 440, 1)],
    },
    {
      text: "authorized",
      row: {
        left: 175.67112731933594,
        right: 236.32886123657227,
        top: 454.2497253417969,
        bottom: 471.2501411437988,
      },
      range: { left: 113.41535186767578, right: 299.57678985595703 },
      markers: [
        parallelMarker(299.8267716535433, 440, 1),
        parallelMarker(110.16535433070865, 478, -1),
      ],
    },
  ];
  const conditionBackground = {
    left: 233.0482635498047,
    right: 282.08066177368164,
    top: 398,
    bottom: 417.00041580200195,
  };
  for (const item of cases)
    expect(
      planSequenceMessageShift(
        item.row,
        item.range,
        [...parallelObstacles, conditionBackground, ...item.markers],
        2.25,
      ),
      item.text,
    ).toBeUndefined();
});

test("空き幅不足の対照2行はA4とA5の保存座標でも移動しない", () => {
  const obstacles = [{ left: 188.5, right: 199.5, top: 44.5, bottom: 161.5 }];
  const rows = [
    {
      label: {
        left: 90.4921875,
        right: 296.16455078125,
        top: 61.34375,
        bottom: 85.34375,
      },
      range: { left: 60.25, right: 324.75 },
    },
    {
      label: {
        left: 93.109375,
        right: 298.890625,
        top: 119.34375,
        bottom: 143.34375,
      },
      range: { left: 63.25, right: 327.75 },
    },
  ];
  for (const item of rows)
    expect(
      planSequenceMessageShift(item.label, item.range, obstacles, 2.25),
    ).toBeUndefined();
});

const label = { left: 80, right: 120, top: 20, bottom: 36 };
const range = { left: 10, right: 190 };
const life = { left: 99, right: 101, top: 0, bottom: 200 };
const shifted = (dx: number): SequenceMessageBox => ({
  ...label,
  left: label.left + dx,
  right: label.right + dx,
});

test("途中のライフラインから最短距離だけ水平移動する", () => {
  expect(planSequenceMessageShift(label, range, [life])).toBe(-23);
});

test("左が文字で塞がっているときは右の空き領域へ移動する", () => {
  const text = { left: 30, right: 80, top: 22, bottom: 35 };
  expect(planSequenceMessageShift(label, range, [life, text])).toBe(23);
});

test("作者行全体の幅を保ち、収まらないメッセージは動かさない", () => {
  expect(
    planSequenceMessageShift(label, { left: 75, right: 125 }, [life]),
  ).toBeUndefined();
});

test("線が文字の上下へ近接していても必要な余白を確保する", () => {
  const edge = { left: 99, right: 101, top: 37, bottom: 38 };
  expect(planSequenceMessageShift(label, range, [edge])).toBe(-23);
});

test("縦方向に十分離れた図形は横位置の制約にしない", () => {
  const below = { left: 0, right: 200, top: 40, bottom: 41 };
  expect(planSequenceMessageShift(label, range, [below])).toBe(0);
});

test("線も文字も消さず、移動先に別の接触を作らない", () => {
  const activation = { left: 90, right: 110, top: 0, bottom: 200 };
  const note = { left: 0, right: 69, top: 20, bottom: 36 };
  const result = planSequenceMessageShift(label, range, [activation, note]);
  expect(result).toBe(32);
  expect(
    planSequenceMessageShift(shifted(result as number), range, [
      activation,
      note,
    ]),
  ).toBe(0);
});

test("原図に接触がなければ文字を動かさない", () => {
  expect(planSequenceMessageShift(label, range, [])).toBe(0);
});

test("意味のない境界・過大な入力・非数値を拒否する", () => {
  for (const item of [
    { ...label, left: NaN },
    { ...label, bottom: Infinity },
    { ...label, right: label.left },
    { ...label, bottom: label.top - 1 },
  ])
    expect(planSequenceMessageShift(item, range, [life])).toBeUndefined();
  expect(
    planSequenceMessageShift(label, { left: 190, right: 10 }, [life]),
  ).toBeUndefined();
  expect(
    planSequenceMessageShift(label, range, [{ ...life, right: Infinity }]),
  ).toBeUndefined();
  expect(
    planSequenceMessageShift(
      label,
      range,
      Array.from({ length: 2049 }, () => life),
    ),
  ).toBeUndefined();
  expect(planSequenceMessageShift(label, range, [life], -1)).toBeUndefined();
});

test("入力を変更せず、障害物の列挙順に依存しない", () => {
  const items = [life, { left: 0, right: 50, top: 20, bottom: 36 }];
  const before = JSON.stringify({ label, range, items });
  expect(planSequenceMessageShift(label, range, items)).toBe(
    planSequenceMessageShift(label, range, [...items].reverse()),
  );
  expect(JSON.stringify({ label, range, items })).toBe(before);
});

test("計測できないSVGや対応外の原稿は元の状態を保つ", () => {
  expect(
    clearSequenceMessageInk(
      {} as SVGSVGElement,
      "sequenceDiagram\nA->>B: test",
    ),
  ).toBe(false);
});
