# 印刷用フローチャートの検証原稿

日本語のMermaid原稿を組版したとき、途中の枠、戻り線、入れ子でも読み進める側の余白が保たれるかを確認します。各原稿のタイトル・検査意図・期待する接続や描画診断は [目録](coverage/manifest.json) にあります。元原稿はすべてUTF-8の `.mmd` です。

| 原稿の条件 | 開いて確認できる例 | 校正時の期待結果 |
|---|---|---|
| 枠の中から次の枠や外の工程へ進む | [資料を引き渡す](coverage/archive-handoff.mmd)、[持出しを申請する](coverage/outside-ledger.mmd) | 入口・出口を保存し、各枠の最後の工程と罫の間に白地を確保する |
| 分岐、独立した工程、複数の終点がある | [開館前の書架確認](coverage/reading-shelf.mmd)、[入場券の照合](coverage/ticket-paths.mmd)、[三つの蔵書目録](coverage/merge-inventory.mmd) | 工程数と接続先、条件文、矢先が原稿と一致する |
| 内枠が二重・三重になる | [地域資料の保管](coverage/three-envelopes.mmd)、[工房から出荷する](coverage/nested-outlet.mmd) | 工程を持つ枠で空きを測り、子枠が親枠の罫を越えない |
| 読み進める向きが縦・横・逆方向に変わる | [左から読む出札](coverage/eastbound.mmd)、[右から読む返本](coverage/westbound.mmd)、[下から読む再点検票](coverage/reverse-review.mmd)、[聞き取りと掲載](coverage/mixed-directions.mmd) | 枠ごとの向きに従って工程が並び、BTでは最終工程と見出しの間に白地がある |
| 逆向きの接続、自己参照、出口のない循環がある | [貸出機の再点検](coverage/repair-loop.mmd)、[標本の再観察](coverage/checking-loop.mmd)、[風向の巡回観測](coverage/loop-only.mmd) | 巡回経路を最後まで描き、線が自分や途中の工程を横切らない |
| 同じ二工程に異なる接続がある、または両端の記号が異なる | [契約案の照会](coverage/parallel-ink.mmd)、[設備の端子表](coverage/mark-ends.mmd) | 実線・破線・太線、両端矢印・丸・交差・記号なしを区別する |
| 箱の形状、罫幅、文字の組み方が異なる | [返却物の仕分け](coverage/shape-sort.mmd)、[太罫の確定欄](coverage/wide-terminal-rule.mmd)、[写真資料の整理](coverage/linebreak-notes.mmd) | 矢先が各箱の輪郭に接し、指定改行、英数字、日本語の条件が残る |
| 著者が末尾または並列の一方だけを30pxに拡大する | [決裁欄を経て原本を保管する](coverage/large-type-handoff.mmd)、[原本と写しを登録する](coverage/mixed-type-siblings.mmd) | 工程ごとの実際の文字サイズで空きを測る。30px欄と、別の枠にある12px欄を個別に検証する |
| 菱形から別枠へ長い条件文二本が続く | [所蔵印の照合](coverage/museum-seal-review.mmd) | 鮮明テーマのA5でも、照合・再点検の条件を保ったまま紙面に収める |
| 同じ原稿がA4に収まり、A5で高さを超える | [巡回写真展の貸出](coverage/traveling-exhibition.mmd) | A4で22工程が原寸に収まる。A5の校正で高さ不足を示し、閲覧では同じ22工程と21本の接続を辿れる |
| 36工程が本文高さを超える | [資料受入れの全工程](coverage/full-accession.mmd) | 校正で不足する寸法を返し、はみ出しを許す閲覧では原寸で36工程すべてを読める |
| 別の図種、対応範囲外のフローチャート、不正な原稿 | [時系列図](coverage/sequence-transfer.mmd)、[円筒形](coverage/cylinder-store.mmd)、[閉じ忘れ](coverage/unfinished-label.mmd) | 原文と理由を返す。これらは描画成功数に含めない |

## 測定方法

対象は印刷向けエンジンの公開API `Zugumi.renderDiagram` です。テストでは、配布版JavaScriptと固定したMermaidパーサーを別の一時ディレクトリにコピーし、外部ネットワークを遮断してブラウザーに読み込みます。各原稿をA4・A5の本文領域へ、同梱7テーマと外部テーマ「潮風」で実寸配置します。ChromiumとWebKitは同じ目録を読みます。

期待する工程・接続・所属・原稿の文字列と、APIの配置結果・出力SVGを照合します。方向、線種、矢印の両端、実際の折れ線座標、書体の大きさと罫幅を使って、工程との交差、条件文の重なり、原寸での紙面収容を検査します。各行は実ブラウザーへSVGを挿入し、行の開始位置とフォントのインク寸法から、工程・枠見出し・条件文それぞれの表示領域内に文字が収まるかを調べます。「白地」は、枠に直接所属する工程のうち、読順末端側の罫に最も近い工程のインク外縁から、枠の罫の内縁までの距離です。下から上に読む枠では見出し帯または見出しの下罫までを測ります。同じ枠の複数の工程で文字サイズが違う場合は、各工程について実際の文字サイズに対する比も計算します。子枠だけを持つ親枠では、子枠までの距離を別に記録します。

## ラベルの全角空白を残すとき

Mermaid 12.2.0は、引用符内の語頭・語尾に直接書いた空白を解析時に取り除きます。左右の空白に意味がある欄では、例えば `a["#12288;整理票#12288;"]` と書くと、印刷向けSVGで全角空白を1文字ずつ残せます。本文中の空白、明示改行後の字下げ、空行はそのまま扱います。

## 再現

依存ツールと指定ブラウザー・フォントはプロジェクトの開発手順に従って用意します。プロジェクト直下で配布版をビルドしてから、ブラウザーごとに実行してください。古い版との比較には展開済みのRC5開発キットを指定します。

```sh
bun run build
python3 scripts/check_coverage_manuscripts.py --browser chromium --output evidence/rc6/coverage-chromium.json
python3 scripts/check_coverage_manuscripts.py --browser webkit --output evidence/rc6/coverage-webkit.json
python3 tests/test_coverage_oracle.py

python3 scripts/check_coverage_manuscripts.py --dist ../rc5/dist --baseline --browser chromium --output /tmp/coverage-rc5.json
python3 scripts/check_coverage_manuscripts.py --browser chromium --previous /tmp/coverage-rc5.json --specimens /tmp/coverage-svg --output /tmp/coverage-rc6.json
```

結果JSONの `totals` に校正・閲覧の件数と想定外の結果が入ります。`results` で各原稿・テーマ・判型の測定を確認できます。`frameEnds[].whiteMm` は実寸、`whiteEm` はその工程の文字サイズに対する比です。`minMemberEm` は枠に直接所属する全工程を個別に測った比の最小値です。`--specimens` は「潮風」で描いた単体SVGを保存します。校正で高さが不足した判型・原稿では閲覧用SVGを保存します。
