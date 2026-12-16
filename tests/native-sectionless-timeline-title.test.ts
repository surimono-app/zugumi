import { describe, expect, test } from "bun:test";
import {
  readStockSectionlessTimeline,
  timelineHeadWithinGap,
} from "../src/native-sectionless-timeline-title";

const incident =
  "timeline\n    title 注文遅延の対応\n    09時 : 遅延を検知\n         : 通知を確認\n    10時 : 投入量を制限\n    11時 : 滞留を解消\n         : 通常運用へ復帰\n";

describe("sectionless timeline source and guarded head interval", () => {
  test("ordinary periods and continuation events retain independent order", () => {
    expect(readStockSectionlessTimeline(incident)).toEqual({
      title: "注文遅延の対応",
      periods: ["09時", "10時", "11時"],
      events: [
        "遅延を検知",
        "通知を確認",
        "投入量を制限",
        "滞留を解消",
        "通常運用へ復帰",
      ],
    });
  });

  test("unsupported or ambiguous author topology cannot opt in", () => {
    for (const source of [
      incident.replace("timeline", "timeline TD"),
      incident.replace("timeline", "timeline LR"),
      incident.replace("    09時", "    section 発生日\n    09時"),
      incident.replace("    09時", "    : 先頭不正\n    09時"),
      incident.replace("    10時", "    09時"),
      incident.replace("滞留を解消", "通知を確認"),
      incident.replace("title 注文遅延の対応\n", ""),
      incident.replace("通知を確認", "通知:確認"),
      incident.replace("    09時", "    style 09時 fill:red\n    09時"),
      "%%{init: {}}%%\n" + incident,
    ])
      expect(readStockSectionlessTimeline(source)).toBeUndefined();
  });

  test("measured original A4 and A5 accept only an interior two-ended gap", () => {
    for (const [current, titleBottom, firstSpurInkTop] of [
      [76.2493, 86.7283, 114.2579],
      [52.0514, 59.0209, 76.9675],
      [76.2495, 86.2323, 114.264],
      [52.0522, 58.7781, 76.972],
    ]) {
      const head = timelineHeadWithinGap({
        current,
        titleBottom,
        firstSpurInkTop,
        axisArrowInkTop: firstSpurInkTop + 10,
        gap: 2.1,
      });
      expect(head).toBeCloseTo(titleBottom + 2.1);
      expect(head).toBeLessThan(firstSpurInkTop - 2.1);
    }
  });

  test("uses the final title envelope, not a scaled earlier glyph box", () => {
    const current = 101.66576721148115;
    const titleBottom = 115.63767558044125;
    const firstSpurInkTop = 114.25790906104245 / 0.75;
    const head = timelineHeadWithinGap({
      current,
      titleBottom,
      firstSpurInkTop,
      axisArrowInkTop: firstSpurInkTop + 10,
      gap: 2 / 0.75 + 0.25,
    });
    expect(head).toBeGreaterThan(118.26918940767223); // held V4 final head
    expect((head! - titleBottom) * 0.75).toBeCloseTo(2.1875, 9);
    expect((firstSpurInkTop - head!) * 0.75).toBeGreaterThan(2);
  });

  test("refuses a short or touching axis marker even with room before the first spur", () => {
    // Frozen auto-oriented marker: the path starts at x=0, refX=5,
    // stroke-width=4. The tail arrow therefore starts 20 SVG units above y2.
    // Use a scaled viewport with an offset; only the physical coordinates are comparable.
    const scale = 0.5;
    const offset = 14;
    const projectedArrowTop = (tail: number) => (tail - 20) * scale + offset;
    const interval = {
      current: 23,
      titleBottom: 30,
      firstSpurInkTop: 37,
      gap: 2.5,
    };
    expect(
      timelineHeadWithinGap({
        ...interval,
        axisArrowInkTop: projectedArrowTop(53),
      }),
    ).toBeUndefined();
    expect(
      timelineHeadWithinGap({
        ...interval,
        axisArrowInkTop: projectedArrowTop(57),
      }),
    ).toBeUndefined();
    expect(
      timelineHeadWithinGap({
        ...interval,
        axisArrowInkTop: projectedArrowTop(67),
      }),
    ).toBe(32.5);
    expect(
      timelineHeadWithinGap({ ...interval, axisArrowInkTop: Infinity }),
    ).toBeUndefined();
  });

  test("stops for touching guard bands, a previously clear shaft or invalid metrics", () => {
    expect(
      timelineHeadWithinGap({
        current: 8,
        titleBottom: 18,
        firstSpurInkTop: 22,
        axisArrowInkTop: 40,
        gap: 2,
      }),
    ).toBeUndefined();
    expect(
      timelineHeadWithinGap({
        current: 19,
        titleBottom: 18,
        firstSpurInkTop: 40,
        axisArrowInkTop: 50,
        gap: 2,
      }),
    ).toBeUndefined();
    expect(
      timelineHeadWithinGap({
        current: 8,
        titleBottom: 18,
        firstSpurInkTop: NaN,
        axisArrowInkTop: 40,
        gap: 2,
      }),
    ).toBeUndefined();
  });
});
