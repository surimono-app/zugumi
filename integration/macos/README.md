# MacでA4・A5の仕上がりを検査する

同じ日本語原稿を、実機のWKWebViewでA4・A5に印刷してPDFに保存する。紙幅、和文字形、最終配置後の文字・罫の寸法は、Linuxで作成したPDFとmacOSの印刷経路で差が生じうる。受入の単位は用紙2種と予定倍率100%・80%の4条件である。

## 実行する

macOS 15以降のGUIセッションにログインし、Xcode Command Line Tools、Python 3.9以降、ヒラギノ角ゴシックまたは対応する日本語書体を用意する。ZIP全体を展開し、`zugumi` ディレクトリから次を実行する。校正には付属のJavaScriptとmacOSの標準フレームワークを使用する。パッケージの追加ダウンロードや実プリンターへの送信は発生しない。

```sh
python3 scripts/mac_proof.py --output "$HOME/Downloads/zugumi-mac-proof"
```

印刷ジョブは非表示のWebViewをウィンドウに載せ、保存用の `NSPrintOperation` として実行する。出力先には新しいディレクトリが必要である。既存の結果を上書きせず、失敗したときは診断と、その時点までの出力を保持する。すべての検査が通った場合だけ終了コード0と `report.json` を返す。

| 出力 | 確認できること |
| --- | --- |
| `a4-100.pdf`、`a4-80.pdf`、`a5-100.pdf`、`a5-80.pdf` | 同一原稿をMacの印刷経路で組んだ4枚の実PDF。各ファイルは指定判型の1ページ |
| 同名の `.svg` と `.png` | SVGは上流の図インデックスが実PDFのリンクから回収した完全な原図、PNGは仕上がりPDFからPDFKitが作ったプレビュー |
| `index/` 内の4条件のPDF | 図を同定するリンクを載せた2回目の印刷。仕上がり用4枚にはリンクを付けない |
| `native.json` | macOS・WebKitの版、JS・原稿・検証コードのSHA-256、書体、配置条件、PDFKitが抽出した文字列・文字位置の集計、Quartzが読んだ文字・罫の実測値 |
| `scanner-check.json` | 既知の寸法を持つ4ページの校正用PDFを同じQuartz測定器で読んだ結果 |
| `report.json` | 4条件の寸法、フォント、ハッシュ、成功・未実施の区分。実紙とSurimonoアプリ操作の欄は `pending` |

同じ候補版を展開した別のコンピューターで、保存済みの報告とファイルの対応を再照合できる。下のコマンドは印刷を行わず、記録済みの実測値・紙面の条件とファイルのSHA-256を検査する。

```sh
python3 scripts/mac_proof.py --verify "$HOME/Downloads/zugumi-mac-proof"
```

## 測定と合否

1. **入力と描画**　Macに存在する日本語書体を基準に、固定した公式Mermaid、配布用 `dist/zugumi.js`、配布用 `dist/surimono-bridge.js` を名前付き `WKContentWorld` にロードする。ページ本体にスクリプトから見える公開APIがないことを確かめる。原稿は `.mermaid-block > .mermaid-source` のテキストとして渡す。
2. **紙面と原図**　A4/A5の四辺15 mmの本文領域をホスト単位（1.25 CSS px/pt）で渡す。100%・80%それぞれで校正に成功し、図全体が収まり、原文が保持されていることを求める。保存した原図で14ノード・14辺・2グループと19種類のラベルを照合する。対象外のサンキー図は `source-unsupported` を返し、原文だけが残り、SVG・PDFを保存しないことを確認する。
3. **出力**　上流の水平組み経路にならい、印刷幅の丸め、用紙高の2 pt余裕、下余白への加算、仕上がり高への切り戻しを行う。保存したPDFを開き直し、ページ数、MediaBox、全対象ラベルのテキスト抽出、各非空白文字の位置を測る。用紙寸法と文字の境界にはプリンターの丸めを考慮して0.75 ptまでの許容差を設ける。
4. **実寸**　呼び出し時の指定は辺ラベル7.55 pt・通常罫0.51 pt。Quartzの `CGPDFScanner` でPDFのテキスト描画命令と線を実際に引いた命令をたどる。フォームXObjectの入れ子、変換行列、保存・復元、罫幅指定を合成する。可視テキストの最小emが7.5 pt以上、最も細いストロークが0.5 pt以上で合格とする。ここには許容差を加えない。ゼロ幅のヘアラインを0 ptと数え、ラスタ画像、不明な資源等がある場合も不合格にする。
5. **実PDFから元SVGを回収**　図の索引のために2回目の印刷を行う。固定コミットの上流 `DiagramGeometry.anchors` が付けたリンクを実PDFで読み、同じ上流の `DiagramGeometry.Pass.diagrams` が原図・ページ番号・実寸を返す。仕上がりPDFから独立に探した4つのラベルの中心と、索引上で予測した位置を比較し、各軸の差が3 pt以内であることを求める。実ラベルを選択すると元図が取得でき、図の外側では取得できないことを `RenderedDiagram.hitTest` で検査する。回収された元SVGの縦横比、14本の矢頭、19種類のラベル、およびPDF上の寸法との差が1 pt以内であることも確認する。[固定した上流型と許諾](upstream/README.md)
6. **測定器の校正**　精度の判定前に、0.8倍で文字8 pt・罫0.48 ptになる原稿、入れ子フォームの非等方変換、ゼロ幅の罫と不可視文字、ラスタ画像を含む原稿を読む。予め定めた数値・描画数・測定不能件数と突き合わせる。校正失敗時には紙面を合格として報告しない。

本検査はSurimonoの水平組みで利用する印刷APIとホスト寸法を用いた単独の受入プログラムである。実アプリのメニュー、複数図を含む文書全体、長図の改ページ、プリンタードライバーから先の出力は別の受入項目である。[参照したホストの印刷処理](https://github.com/phyten/surimono/blob/0cddd0c8be6eb8341fee6afac1696686b8a63d37/Packages/SurimonoKit/Sources/SurimonoRendering/PaginationSession.swift)・[AppleのWKWebView印刷API](https://developer.apple.com/documentation/webkit/wkwebview/printoperation(with:))

## 実紙で記録する項目

4枚のPDFから対象の条件を選び、製品で予定するプリンター・用紙・ドライバー設定で出力する。PDFビューアの印刷倍率と、帳票に指定した配置倍率を別々に記録する。実測を伴う項目は担当者が結果を記入する。

| 記入項目 | 確認内容 |
| --- | --- |
| 実施日・担当・環境 | Macの機種・OS、用紙、プリンター、印刷倍率、対象PDFのファイル名とSHA-256 |
| 読みやすさ | A5で「観察した場所は？」「比較できる過去記事がある場合」および終端の「配布部数を記録する」を読めるか |
| 合流線 | 「特集の構成を決める」に入る実線2本・破線1本を別々にたどれるか。外枠と混同する位置があれば記録 |
| 物理的な用紙 | 四辺のマージン、端の欠落、ドライバーによる追加の拡大・縮小。紙に実際に刷った判定と、PDFでの合否を個別に記録 |
| 判定 | 採用可／要修正／未実施。差があれば紙・PDF上の場所、観測値、印刷条件を記載 |

## Linuxで先行検証できる範囲

`python3 -m unittest discover -s tests -p mac_proof_test.py` で、未対応OS、ファイル破損、原図欠落、用紙不一致、紙面外の文字、寸法下限割れ、校正失敗、拒否ケースの誤出力を確認できる。`python3 scripts/mac_proof_browser.py --strict-environment` は、固定したLinux Chromium・WPE WebKitでMacハーネスと共通の描画処理と、上流の原図回収スクリプトを実行する。結果は `evidence/mac-proof-linux.json` に記録する。実機の `native.json` と実紙結果はMac・プリンターでの検証時に初めて作成する。

PDF読取ツールを導入済みの開発環境では、実機の結果を別のPDF実装でも測れる。次の検査はPyMuPDFを使用し、PDFから読んだ文字・罫がともに下限を満たすこと、全非空白文字の枠内に濃いインクがあること、Quartzとの実測差が0.02 pt以内であることを確認する。通常のMac実機検証にはPyMuPDFは不要である。

```sh
python3 scripts/mac_proof_audit.py "$HOME/Downloads/zugumi-mac-proof"
```

下図はこの独立検査を、既存のLinux印刷PDFに適用したもの。137文字の位置とインク、29本のベクター罫を照合した。[検査対象のPDF](../../evidence/print-margin-example.pdf)

![A5のLinux PDFで辺ラベルの実測値と文字枠を照合](../../evidence/mac-proof-audit.png)

### 同じDOMを一般ブラウザーで印刷した負の対照

Macのホスト用に準備したA5のDOMを、そのままChromiumで印刷する試験もある。通常PDFには索引リンクが0件、索引用PDFには1件あり、両者の印刷画素は一致する。一方、1.25 CSS px/ptで準備した図を通常のCSS単位で刷ると、PDF上では予定幅の約93.75%になる。A5・100%の代表例は文字7.0725 pt、罫0.47810 ptで下限を割った。索引のリンク幅は313.5 pt、SVG上の予定幅は約334.4 ptだった。実Macの合否はこの負の対照と分けて記録する。[通常PDF](../../evidence/mac-proof-chromium-native-units.pdf)・[索引用PDF](../../evidence/mac-proof-chromium-native-units-index.pdf)・[4条件の観測](../../evidence/mac-proof-linux.json)
