import { expect, test } from "bun:test";
import { c4CaptionLocks } from "../src/c4-source";

const source = `C4Container
Container(a, "受付", "Web")
Container(b, "照会", "Web")
Container(c, "台帳", "SQL")
Rel(a, b, "利用者を照会", "HTTP / JSON")
Rel(b, c, "記録する", "SQL")`;
const captions = [
  ["利用者を照会", "[HTTP / JSON]"],
  ["記録する", "[SQL]"],
];

test("一つの接続名の位置指定は別の接続名を固定しない", () => {
  expect(
    c4CaptionLocks(`${source}\nUpdateRelStyle(a,b,$offsetY="-12")`, captions),
  ).toEqual(new Set([0]));
  expect(
    c4CaptionLocks(
      `${source}\nUpdateRelStyle(b,c,"red","blue","0","0")`,
      captions,
    ),
  ).toEqual(new Set([1]));
});

test("色だけを指定した接続名は位置の自動調整を続ける", () => {
  for (const style of [
    'UpdateRelStyle(a,b,"red","blue")',
    'UpdateRelStyle(a,b,$lineColor="blue",$textColor="red")',
  ])
    expect(c4CaptionLocks(source + "\n" + style, captions)).toEqual(new Set());
});

test("引用した別名、コメント、明示改行、順序の異なるSVGを照合する", () => {
  const authored =
    source.replace('"利用者を照会"', '"利用者を<br/>照会"') +
    '\nUpdateRelStyle("a",\n%% 対象\n"b",$offsetX="0")';
  expect(
    c4CaptionLocks(authored, [captions[1], ["利用者を照会", "[HTTP / JSON]"]]),
  ).toEqual(new Set([1]));
  expect(
    c4CaptionLocks(
      source + '\nUpdateRelStyle(a,b,\n%% 明示位置\n$offsetY="0")',
      captions,
    ),
  ).toEqual(new Set([0]));
  expect(
    c4CaptionLocks(source + '\n%% UpdateRelStyle(a,b,$offsetY="0")', captions),
  ).toEqual(new Set());
});

test("同じ説明を持つ接続は全部保護し、誤った接続を動かさない", () => {
  const repeated = source.replace(
    '"記録する", "SQL"',
    '"利用者を照会", "HTTP / JSON"',
  );
  expect(
    c4CaptionLocks(repeated + '\nUpdateRelStyle(a,b,$offsetY="0")', [
      captions[0],
      captions[0],
    ]),
  ).toEqual(new Set([0, 1]));
});

test("描画ラベルを同定できない場合と未知の式は従来どおり全体を保持する", () => {
  expect(
    c4CaptionLocks(source + '\nUpdateRelStyle(a,b,$offsetY="0")', [
      ["別の表示"],
    ]),
  ).toBeUndefined();
  expect(
    c4CaptionLocks(source + '\nUpdateRelStyle(x,b,$offsetY="0")', captions),
  ).toBeUndefined();
  expect(
    c4CaptionLocks(
      source.replace('"利用者を照会"', '"利用者&amp;照会"') +
        '\nUpdateRelStyle(a,b,$offsetY="0")',
      captions,
    ),
  ).toBeUndefined();
});

test("複数の位置指定をまとめ、固定位置の選択はゼロも含める", () => {
  expect(
    c4CaptionLocks(
      source +
        '\nUpdateRelStyle(a,b,$offsetX="0")\nUpdateRelStyle(b,c,$offsetY="0")',
      captions,
    ),
  ).toEqual(new Set([0, 1]));
});
