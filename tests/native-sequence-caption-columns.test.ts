import { expect, test } from "bun:test";
import {
  sequenceCaptionColumnPlan,
  sequenceCaptionColumnWidth,
  translateSequenceColumnSelfCurve,
} from "../src/native-sequence-caption-columns";

test("a self-reply borrows only spare donor width and preserves outer actors", () => {
  // The A5 inspected label needs 54.689 px between two 10 px activations.
  // Its 69 px lane is slightly too narrow after stroke and safety clearance.
  const centers = [29.165, 102.165, 171.165, 237.496, 303.827, 370.157];
  const minimum = [62.331, 62.331, 62.331, 62.331, 62.331];
  const required = [0, 70.439, 0, 0, 0];
  const plan = sequenceCaptionColumnPlan(
    centers,
    minimum,
    required,
    centers[5] - centers[0],
  );
  expect(plan).toBeDefined();
  if (!plan) throw Error("message lane plan missing");
  expect(plan[0]).toBe(centers[0]);
  expect(plan[5]).toBeCloseTo(centers[5], 6);
  expect(plan[2] - plan[1]).toBeGreaterThanOrEqual(70.439);
  for (let index = 0; index < minimum.length; index++)
    expect(plan[index + 1] - plan[index]).toBeGreaterThanOrEqual(
      minimum[index],
    );
  expect(
    sequenceCaptionColumnPlan([0, 69], [62.331], [70.439], 69),
  ).toBeUndefined();
});

test("self-curve translation preserves height, width and endpoint tangents", () => {
  const curve = "M 107,243 C 167,233 167,273 107,263";
  expect(translateSequenceColumnSelfCurve(curve, -1.25)).toBe(
    "M 105.75,243 C 165.75,233 165.75,273 105.75,263",
  );
  expect(translateSequenceColumnSelfCurve(curve, 0)).toBe(curve);
  const shifted = translateSequenceColumnSelfCurve(curve, 9);
  expect(translateSequenceColumnSelfCurve(shifted ?? "", -9)).toBe(curve);
});

test("column moves reject unknown self paths and non-finite offsets", () => {
  const curve = "M 107,243 C 167,233 167,273 107,263";
  for (const path of [
    `${curve} Z`,
    `${curve} L 0 0`,
    curve.replace("167,273", "169,273"),
  ])
    expect(translateSequenceColumnSelfCurve(path, 1)).toBeUndefined();
  for (const dx of [NaN, Infinity, -Infinity])
    expect(translateSequenceColumnSelfCurve(curve, dx)).toBeUndefined();
});

test("両側活性の列へ余白を再配分し、参加者順と全幅を保持する", () => {
  const plan = sequenceCaptionColumnPlan(
    [14, 99, 173, 229, 285, 341],
    [71, 60, 32, 32, 32],
    [0, 150, 0, 0, 0],
    327,
  );
  expect(plan).toBeDefined();
  if (!plan) throw new Error("column plan missing");
  expect(plan[0]).toBe(14);
  expect(plan.at(-1)).toBeCloseTo(341, 6);
  expect(plan[2] - plan[1]).toBeGreaterThanOrEqual(150);
  for (let i = 1; i < plan.length; i++)
    expect(plan[i]).toBeGreaterThan(plan[i - 1]);
});
test("全語を保持できる幅が紙面上限を超えれば変更しない", () => {
  expect(
    sequenceCaptionColumnPlan(
      [14, 99, 173, 229, 285, 341],
      [71, 60, 32, 32, 32],
      [0, 285, 0, 0, 0],
      327,
    ),
  ).toBeUndefined();
  expect(
    sequenceCaptionColumnPlan(
      [14, 99, 173, 229, 285, 341],
      [71, 60, 32, 32, 32],
      [0, 285, 0, 0, 0],
      452,
    ),
  ).toHaveLength(6);
});
test("不足のない条件と未知/非有限/逆転する幾何は変更しない", () => {
  expect(sequenceCaptionColumnPlan([0, 90], [30], [80], 90)).toBeUndefined();
  expect(sequenceCaptionColumnPlan([0, 90], [30], [100], NaN)).toBeUndefined();
  expect(sequenceCaptionColumnPlan([90, 0], [30], [100], 200)).toBeUndefined();
  expect(sequenceCaptionColumnPlan([0, 90], [], [100], 200)).toBeUndefined();
});

test("日本語の列は文章全体の一行化を強制せず、複数字の行に幅を割り当てる", () => {
  const source = "予約処理を実行できる場合";
  const measure = (value: string) => value.length * 12;
  const width = sequenceCaptionColumnWidth(source, measure);
  expect(width).toBeGreaterThanOrEqual(measure(`[${source}]`) / 2);
  expect(width).toBeLessThan(measure(`[${source}]`));
  expect(
    sequenceCaptionColumnWidth("受付 APIRequestReady を確認", measure),
  ).toBeGreaterThanOrEqual(measure("APIRequestReady"));
});

test("作者指定行と空行の幅および既存の欧文全語幅を保持する", () => {
  const measure = (value: string) => value.length * 6;
  expect(
    sequenceCaptionColumnWidth("ReservationService is ready", measure),
  ).toBe(measure("[ReservationService"));
  expect(
    sequenceCaptionColumnWidth("予約処理を確認<br/><br/>完了", measure),
  ).toBe(measure("[予約処理を確認"));
});
