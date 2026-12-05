import { describe, expect, test } from "bun:test";
import { breakLabel, measuredTextCache } from "../../src/layout/measure";

const width = (text: string) => Array.from(text).length * 10;

describe("和文の印刷ラベル", () => {
  test("明示改行、行頭の空白、空行、末尾の空行を保持する", () => {
    expect(breakLabel("場所<br/> 北岸<br><br>林\n", 80, width)).toEqual([
      "場所",
      " 北岸",
      "",
      "林",
      "",
    ]);
  });
  test("括弧を行末、句読点を行頭に残さない", () => {
    const source = "編集（資料）と記録、提出。";
    const lines = breakLabel(source, 40, width);
    expect(lines.join("")).toBe(source);
    expect(
      lines.every((line) => !line.endsWith("（") && !/^[）、。]/.test(line)),
    ).toBe(true);
  });
  test("短い欧文単語をまとめ、合成文字を分離しない", () => {
    expect(breakLabel("本文 PDF", 40, width)).toEqual(["本文 ", "PDF"]);
    expect(breakLabel("家族👩‍👩‍👧‍👦資料", 20, width)).toContain("👩‍👩‍👧‍👦");
  });
  test("二行に収まる長い辺ラベルを均して一字だけが残るのを防ぐ", () => {
    const source = "比較できる過去記事がある場合";
    const lines = breakLabel(source, 130, width);
    expect(lines.length).toBe(2);
    expect(lines.join("")).toBe(source);
    expect(Math.min(...lines.map((s) => s.length))).toBeGreaterThan(4);
  });
  test.each(["対応済みを整理", "対応済みの項目を確認"])(
    "三行以上の狭い箱でも末尾の一字を隣接行と均す: %s",
    (source) => {
      const lines = breakLabel(source, 30, width);
      expect(lines.join("")).toBe(source);
      expect(lines.length).toBe(Math.ceil(source.length / 3));
      expect(lines.every((line) => line.length >= 2 && width(line) <= 30)).toBe(
        true,
      );
    },
  );
  test("同じ文字列でも書体・サイズごとに計測し、一致すれば再利用する", () => {
    let calls = 0;
    const cached = measuredTextCache((text, font) => {
      calls++;
      return text.length * font.size;
    });
    expect(cached("位置", { family: "A", size: 12 })).toBe(24);
    cached("位置", { family: "A", size: 12 });
    cached("位置", { family: "B", size: 12 });
    cached("位置", { family: "A", size: 10 });
    expect(calls).toBe(3);
  });
});

test("公式12.2のレイアウトコールバックが渡す実体参照を文字幅計測前に復元する", () => {
  const decoded = breakLabel("ﬂ°°35¶ß1、ﬂ°quot¶ß引用ﬂ°quot¶ß", 200, width);
  expect(decoded).toEqual(['#1、"引用"']);
  expect(breakLabel("ﬂ°°60¶ßbrﬂ°°62¶ß", 200, width)).toEqual(["<br>"]);
});
