# Surimono での紙面配置と図全体の保存

`dist/surimono-bridge.js` は、Markdown・Org から生成された 1 個の `.mermaid-block > .mermaid-source` に Zugumi を適用する。用紙に載せる SVG は Surimono の印刷座標で配置し、保存時は一般の SVG ビューアーで同じ実寸になる原図を返す。出力先を決めるのはホストである。

このディレクトリの試験は Surimono `0cddd0c8be6eb8341fee6afac1696686b8a63d37` の実際の改ページ処理と保存索引を実行する。ここでホスト側のソースを修正する必要はない。Swift アプリに描画方式の選択を追加し、この橋を呼んだ場合の接続契約を示す。

原稿の行・列数や読み順は、Mermaidの宣言直後に `%% zugumi: lanes=4 style=return` と記載できる。ホストが `request` に指定した同じ項目を優先する。本文寸法と倍率はホストの実測値を使う。[原稿内の組版条件](../../.docs/manuscript-options.md)

ホストが図の上下に設けたマージン、パディング、罫と、固定版の改ページに使う2 CSS pxを本文高さから引いて組む。本文の下端まで使う図でも、改ページ時に起きる追加縮小によって文字や罫が指定下限を割る事態を避ける。直前の見出しや最終CSSの影響は配置後の実寸で検査する。

アプリを変更せずに紙面を試す場合は、[配置済みSVGとA4・A5のMarkdown原稿](../../evidence/rc7/folded-manuscripts.zip)を展開して対応する原稿を開く。[一括出力の手順](../../.docs/batch-export.md)で別の原稿からも作れる。この方式は選んだ紙面に対して固定した図を文書に挿入する。下記のブリッジは文書ごとの実際の印刷欄を使う。

## 呼び出しの順番

1. 文書を印刷する際、Surimono が使用する同じ `WKContentWorld.world(name: "surimono")` に、既存の公式 Mermaid、`zugumi.js`、`surimono-bridge.js` をロードする。Beautiful 方式を使用する場合は `beautiful-1.1.3.js` もロードする。保存索引を使用する場合は、通常どおり `surimonoRenderedDiagrams` を初期化する。
2. Zugumi の対象になる工程図や開発図に `renderBlock` を呼ぶ。本文の幅・高さは余白を引いたページ本文全体の印刷用 CSS px、`plannedScale` は予定倍率である。非対応・中断・書体の不一致などでは失敗理由と元の原稿が残る。Zugumi を選んだブロックを既存の Mermaid 描画でもう一度処理すると、校正が拒否した原稿を別エンジンで再描画してしまう。ホストの方式選択で各ブロックを一度だけ対象にする。
3. ホストが通常どおり print メディアに切り替え、文書全体で一度 `DiagramScript.fitPages` を実行する。紙高だけを超える校正候補には `result.fits === false` と `paper.overflow` が付く。対象の幅、字形、意匠、最小文字・罫の条件は、この段階でも必須である。
4. 各成功候補に `finishPlacement` を呼ぶ。校正では、実際の SVG 座標変換で文字・罫が下限を守り、用紙内に収まる場合に採用する。帯が欠落した場合や、配置を測れない場合、閲覧でも採用しない。失敗した図は索引から除いて原稿に戻す。ホストは返却された診断を印刷前に表示できる。
5. `DiagramGeometry.anchors` は各帯を同じ原図へ対応づける。アプリが右クリックで保存する SVG は、文書上のどの帯から選んでも図全体になる。PDF 生成と PDFKit 上の実際の保存操作は macOS で検収する。

```js
// Surimono が用紙条件と描画対象を選択した後、同じ準備ワールドで実行する。
const attempt = await ZugumiSurimono.renderBlock(preElement, {
  widthPx: printedColumnWidth,
  heightPx: printedColumnHeight,
  plannedScale: 1,
  request: { engine: "print", mode: "proof", mermaid: globalThis.mermaid },
});
if (attempt.ok) pendingDiagrams.push(attempt);
else recordDiagnostics(attempt.source, attempt.diagnostics);

// Swift が文書全体の fitPages を実行したあと、索引・PDFを作る前に呼ぶ。
for (const drawing of pendingDiagrams) {
  const final = ZugumiSurimono.finishPlacement(drawing);
  if (!final.ok || final.diagnostics.length) {
    recordDiagnostics(final.source, final.diagnostics);
  }
}
```

`pendingDiagrams` と `recordDiagnostics` はホストが用意する。上のコードでは初回の描画結果を同じワールド内に保持する。引用やリスト内では、紙面幅を反映した状態で対象ブロックの内側を測り、左右パディングを引いた列幅で日本語を折り返す。ネイティブ側へ持ち出す結果には、生きた SVG ノードの代わりに必要な数値・診断・原文を選ぶ。TypeScript の型は `dist/types/surimono-bridge.d.ts` にある。

## 紙面内での折り返し

長いフローチャートを1ページで読めるよう、ホストは図ごとに `request.paperFold` を指定できる。比較画面と同じ印刷向け方式を使う。紙面サイズの変更、リストや引用による段幅の減少、予定倍率を反映した本文領域で判定する。

| 値 | 紙面に載せる図 |
| --- | --- |
| `"off"`（既定） | 通常の配置を使用する。幅・高さの超過は従来の校正と改ページの条件で処理する。 |
| `"auto"` | 本文幅・高さと実寸の改行を調べ、必要なときに行数・列数を選ぶ。読み順も比較するには `paperFoldStyle: "auto"` を併用する。閉じた分岐や入口と出口が各1本の循環区間を一つのまとまりとして扱う。 |
| `"linear"` | 長い一本道が本文を超えたとき、縦の工程は隣の列、横の工程は次の行へ折り返す。 |
| `"branches"` | 一本道に加え、分岐した経路が途中で合流する構造を対象にする。分岐から合流までを一つのまとまりとして配置する。 |

```js
const attempt = await ZugumiSurimono.renderBlock(preElement, {
  widthPx: printedColumnWidth,
  heightPx: printedColumnHeight,
  request: { engine: "print", mode: "proof", mermaid, paperFold: "auto", paperFoldStyle: "auto" },
});
if (attempt.ok) {
  const fold = attempt.result.layout?.fold;
  if (fold) {
    // axis は "rows" または "columns"。lanes は行数または列数。
    showFoldSummary(fold.axis, fold.lanes, fold.style, fold.branchBlocks, fold.cycleBlocks);
  }
  pendingDiagrams.push(attempt);
}
```

`showFoldSummary` はホスト側の表示処理の例。実際に採用した読み順を `fold.style` から取得できる。`"snake"` は隣の列・行で読み進む向きを反転し、`"return"` は各列・行を同じ向きに読む。横の原稿なら次の行頭、縦の原稿なら次の列頭につなぐ。`BT` や `RL` でも原稿指定の向きに従う。

手動で3段の行頭・列頭戻りを試す場合は `paperFold: "branches", paperFoldLanes: 3, paperFoldStyle: "return"` を指定する。通常配置がすでに収まっていても、指定段数を検討する。紙面寸法、外枠、循環の出入りや配線からその段数を採用できない場合は、元の配置と `paper-fold-unavailable` の理由を返す。校正の幅・高さ超過は別途診断する。

読み順の指定を省略すると、次の段の先頭に戻る。`paperFoldStyle: "snake"` で蛇行、`"auto"` で両方を比較する。`paperFoldWhen: "elongated"` は紙面に収まる細長い図も対象とする。修正・再校など入口と出口が各1本の閉路は、`auto` と手動の `branches` で同じ段にまとめられる。複数の外枠が同じ軸に並ぶ直列の工程も、枠と工程間の接続を保つ候補を検査する。

`paperFit: "auto"`（既定）は紙面に合わせて工程名の改行や文字寸法を検討する。`"fixed"` を指定するとテーマの文字寸法を維持する。`minFontSizePt` では自動調整で許容する工程名と見出しの下限を7〜12 ptで指定できる。実際の工程名の中央値と図中の最小文字は、印刷向けの結果の `layout.printFit.bodyPt` と `layout.printFit.smallestTextPt` で確認できる。

折り返しと改ページは別の段階で決まる。1ページに収まった候補も `fitPages` と `finishPlacement` を通す。高さだけが超過した校正候補は、これまでどおりホストが帯に分けて配置できる。`paperFold` を指定しただけで最終PDFの採用や帯数は確定しない。

現行の `WebPaginator.prepareDOM` では、Mermaid の対象確認、`prepareMermaid` の実行、`DiagramScript.fitPages` の順に処理する。ホストで図の方式を選んだ後、印刷向けを選択したブロックを `renderBlock` に割り当て、対象の図が二重に描画されないようにする。通常の Mermaid のみで処理するブロックと、固定版の改ページ・保存索引は引き続き利用できる。

この接続は、提供された Surimono ソース（`surimono-master-20261203-012720.zip`）の改ページ・保存索引・本文CSS・紙面CSSが上記の固定版と一致することを確認した。[実ファイル5件の照合結果](../../evidence/rc7/host-snapshot.json)

Surimonoアプリの設定画面で選択できるようにするには、ホスト側の設定値をこのリクエストへ渡す変更が必要である。

## 実寸と縮小

一般の CSS は 1 pt = 96/72 px、Surimono の印刷座標は 1 pt = 1.25 px を使用する。たとえば仕上がり 100 pt の図は、Surimono の本文では幅 125 px、単独 SVG の標準換算幅では約 133.33 px である。図の座標と字形を保ち、紙面側の外寸だけを変換する。分割後の各帯も同じ座標系を使う。

ホストは、1ページに収めるための縮小が元の幅に対して 70% 以上なら通常は1ページへ縮める。縮小後に罫や文字が下限を割る場合、校正は元原稿に戻して `paper.below-minimum` を返す。閲覧は縮小した表示と診断を返す。安全な切れ目を求められない場合、上限40帯や文書の複製要素数を超えた場合にも、同じ寸法検査を通る。最終の PDF・プリンターで必要な余裕は、[仕上がり寸法の検査](../../.docs/verification.md) と [macOSでの検収](../../.docs/tickets.md) を参照。

### ページ境界で端点記号を保つ

縦長の図を原寸で複数ページに分けるときは、矢印・丸・交差印の全体を同じページに載せる。接続線の途中では引き続き改ページできる。たとえば A5 に縦48工程を印刷した場合、1ページ目を「校正11」で終え、2ページ目に「第12工程の確認」へ入る矢印の先端を印刷する。

ブリッジは、紙面を越える図に対して SVG の実際の端点、記号の大きさと基準点、線幅、座標変換から、どの向きにも対応できる改ページ禁止範囲を求める。印刷前の DOM にだけ不可視の矩形を加える。保存索引から取り出した原図にはこの矩形が入らない。印刷向け、Mermaid、Beautiful Mermaid の各出力と、両端に記号を持つ線を検査している。[旧版と新版のページ境界](../../evidence/rc9/host-font/page-marker-comparison.png)・[A5原寸PDF](../../evidence/rc9/host-font/surimono-font-a5.pdf)

## 検証資材と出典

| 資材 | 目的 |
| --- | --- |
| [折り返したA5のPDF](../../evidence/rc7/surimono-folded-a5.pdf)・[インクの照合結果](../../evidence/rc7/surimono-folded-pdf.json) | 改ページ後の横長・分岐原稿を1ページずつ収録。保存索引から取り出した原図の箱・辺・矢頭を実寸でPDFの印刷インクと照合する |
| [A5分割PDF](../../evidence/host-roundtrip/48-steps-a5.pdf)・[ページ別の画像](../../evidence/host-roundtrip/48-steps-a5.png) | 固定版が選んだ帯を通常の Chromium 印刷用座標に変換して作成する。各ページに含まれるラベルを抽出し、重複と欠落を検査する |
| [仕上がりを測ったA5 PDF](../../evidence/host-roundtrip/48-steps-a5-press.pdf)・[寸法測定値](../../evidence/host-roundtrip-print.json) | 仕上がりに余裕を持たせた文字 7.55 pt・罫 0.51 pt で、5ページすべてが 7.5 pt・0.5 pt 以上になることをPDFの描画命令で確認する |
| [分割境界の比較](../../evidence/host-roundtrip/ink-at-the-cut.png) | 同じ切れ目を原図・保護前・保護後で拡大し、Beautiful の節点を囲む上罫が消えないことを画素単位で確認する |
| [ホスト配置の性能](../../evidence/host-roundtrip/performance.png)・[Chromium](../../evidence/host-roundtrip-performance-chromium.json)・[WebKit](../../evidence/host-roundtrip-performance-webkit.json) | 描画済み 14・48・120 工程図に対し、改ページ・配置検査・原図索引の処理時間を測る |
| [保存した原図](../../evidence/host-roundtrip/48-steps-original.svg) | 固定版の保存索引から実際に返った、48工程と47辺ラベルを保つ単独SVG |
| [upstream](upstream/) | 固定した改ページJS・保存索引のSwift・本文と紙面のCSS・MIT許諾原文。これらは開発用の試験入力で、配布用ブリッジには取り込まない |
| [受入テスト](../../scripts/host_roundtrip.py) | SHA照合、校正拒否時の復元、異なる図の識別、両ブラウザーでの帯・索引・保存寸法を検査する |

```sh
python tests/inspect_surimono_folding.py --browser chromium --output evidence/rc7/surimono-fold-chromium.json
python tests/inspect_surimono_folding.py --browser webkit --output evidence/rc7/surimono-fold-webkit.json
python tests/inspect_fold_host_pdf.py --output-dir evidence/rc7
python scripts/host_roundtrip.py --strict-environment --visuals evidence/host-roundtrip --report evidence/host-roundtrip-chromium.json
python scripts/host_roundtrip.py --browser webkit --strict-environment --report evidence/host-roundtrip-webkit.json
python scripts/host_roundtrip_visuals.py --strict-environment
python scripts/host_roundtrip_performance.py --browser chromium --strict-environment --report evidence/host-roundtrip-performance-chromium.json
python scripts/host_roundtrip_performance.py --browser webkit --strict-environment --report evidence/host-roundtrip-performance-webkit.json
```

上流の固定版では、[WebPaginatorDOMPreparation.swift](https://github.com/phyten/surimono/blob/0cddd0c8be6eb8341fee6afac1696686b8a63d37/Packages/SurimonoKit/Sources/SurimonoRendering/WebPaginatorDOMPreparation.swift) がエンジンと改ページを、[DiagramGeometry.swift](https://github.com/phyten/surimono/blob/0cddd0c8be6eb8341fee6afac1696686b8a63d37/Packages/SurimonoKit/Sources/SurimonoRendering/DiagramGeometry.swift) が原図の索引を担当する。開発用に同梱した上流資材の著作権は 2026 phyten、許諾は [MIT](upstream/LICENSE)。

### 印刷スタイルの書体を図にも指定する

本文に使う書体と図の書体を合わせるには、Surimono が読み込んだ TTF・OTF・WOFF・WOFF2 のバイト列を、図の計測と印刷に使う文書に登録する。以下は1書体を箱・線のラベル・枠見出しのすべてに使う例である。役割ごとに異なる書体を使う場合は、それぞれを登録して該当する配列に指定する。

```js
const face = await Zugumi.registerDiagramFont({
  family: "出版社明朝",
  data: fontFileBytes,
});
const family = [face.family];
const request = {
  engine: "print",
  mode: "proof",
  theme: {
    ...Zugumi.builtinThemes.shoseki,
    fonts: { node: family, edge: family, group: family },
  },
  additionalFonts: family,
};
const result = await ZugumiSurimono.renderBlock(sourceElement, {
  widthPx: bodyWidthPx,
  heightPx: bodyHeightPx,
  request,
});
// 印刷・高さの確定とPDF出力が完了してから呼ぶ。
face.dispose();
```

`family` には他の端末で同じ書体を探せる正式なファミリー名を指定する。書体の読込と字形確認は別の段階で、対象の日本語を収録していない書体は校正で診断される。ホストが `availableFonts` で利用候補を確定する場合は、その配列にも登録名を含める。保存した通常のSVGは書体名を参照する。書体データの受け渡し・PDF埋め込み・SVGへの再配布の可否は、その書体のライセンスに従う。

比較画面の「図の書体」では、テーマ指定、明朝体、ゴシック体、手元のファイルを選べる。テーマ指定では同名の端末書体が見本原稿の文字を描けるかを最初に調べ、欠ける場合は収録範囲を確認済みの同梱WOFFを使う。端末内のファイルはこのタブで読み込む。単独SVGにそのバイト列を含めるのは、利用者が埋め込みを選んだ場合に限る。比較条件ファイルは書体名と識別値を記録し、ファイル本体や埋め込みの選択を受け渡さない。
