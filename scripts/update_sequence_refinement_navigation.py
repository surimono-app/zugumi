"""Refresh RC26 entry pages from the same manifests used for its printed reader."""

import re

from browser_env import ROOT
from check_development_print import documents
from make_sequence_refinement_reader import BASELINE_CASES, manuscripts


def update():
    catalogue = documents()
    rows = manuscripts()
    total, count, comparisons = len(catalogue), len(rows), len(BASELINE_CASES)
    formats = len({row['type'] for row in catalogue})
    summary = ('通常メッセージを、矢印や活性区間を動かさず、同じ高さの空いた位置へ配置します。'
               '配置の改善につながらない追加描画を省き、短い図の組版時間を抑えます。'
               '文字寸法、参加者の並び、送受信者、条件枠、作者の改行と空行は保持します。'
               '安全な空き幅を確保できない図は元の配置を保ち、残る制約を見本帳で示します。')
    path = ROOT / 'README.md'
    old = path.read_text()
    marker = 'A5本文の幅118 mm・高さ180 mmに合わせ'
    assert marker in old
    intro = f'''# 図組（Zugumi）0.1.0-rc.26

{summary}

[メッセージの読みやすさと組版時間](evidence/rc26/index.html) · [開発図を編集](engineering/index.html) · [原稿内の組版指定](.docs/manuscript-options.md) · [変更と受入記録](.docs/rc26-acceptance.md)

見本帳には、改善例と制約を確認する{count}原稿を収録します。{comparisons}例は実際のRC25バンドルで描いた図と比較できます。[A5の実寸PDF](evidence/rc26/paper-A5.pdf)と[A4の実寸PDF](evidence/rc26/paper-A4.pdf)は各{count}ページです。校正できた図を原寸で載せ、本文超過などが残る条件は診断ページとして示します。固定組版の配置は維持します。

'''
    text = intro + old[old.index(marker):]
    if '[RC26のメッセージ配置と組版時間]' not in text:
        text = text.replace('| 設計と検証結果を確認する | ',
                            '| 設計と検証結果を確認する | [RC26のメッセージ配置と組版時間](.docs/rc26-acceptance.md)、', 1)
    start = text.index('## 開発キットを検証する')
    tail = text[start:]
    if '受け取ったRC25のZIP' in tail:
        tail = re.sub(r'0\.1\.0-rc\.(?:24|25)|RC(?:24|25)|rc(?:24|25)',
                      lambda m: {'0.1.0-rc.24': '0.1.0-rc.25', '0.1.0-rc.25': '0.1.0-rc.26',
                                 'RC24': 'RC25', 'RC25': 'RC26', 'rc24': 'rc25', 'rc25': 'rc26'}[m[0]], tail)
    path.write_text(text[:start] + tail)

    path = ROOT / 'distribution/open-kit.html'
    text = path.read_text()
    text = re.sub(r'図組 v0\.1\.0-rc\.\d+', '図組 v0.1.0-rc.26', text)
    first = text.index('  <p>', text.index('図組 v0.1.0-rc.26'))
    last = text.index('  <nav aria-label="紙面の確認方法">', first)
    text = text[:first] + f'''  <p>{summary}<a href="zugumi/.docs/rc26-acceptance.md">変更と確認した範囲</a>を確認できます。</p>
  <p id="catalogue-summary">工程図、UML、C4、変更レビューなど{formats}書式・{total}原稿をA4とA5で試せます。今回の{count}原稿では、通常メッセージの空き、短い図の配置維持、既存の条件名と高さを確認できます。</p>
  <p>紙面に収まった図の文字寸法と、出力を止めた原稿の診断を表示します。C4で同じ始点・終点へ複数回接続すると、公式描画で先の関係が失われるため、診断を表示して校正用出力を停止します。</p>
  <p>作者の座標指定による重なりは、指定を保ったまま警告として表示します。</p>
  <p id="paper-summary">クラス図・状態図・ER図では、原稿に <code>%% zugumi: orientation=auto</code> と書くと、向きの異なる候補も比較します。既定では原稿に書かれた方向を保持します。収まらない原稿の制約は比較画面の診断で確認できます。今回のPDFは各{count}ページです。校正できた図は原寸で、本文に収まらない条件は診断を収録しています。</p>
''' + text[last:]
    for id_, href, label in (
        ('paper-cases', 'index.html', f'RC26の{count}原稿でメッセージの読みやすさと組版時間を確認する'),
        ('paper-a4', 'paper-A4.pdf', f'RC26の{count}原稿をA4の原寸で確認する（PDF・{count}ページ）'),
        ('paper-a5', 'paper-A5.pdf', f'RC26の{count}原稿をA5の原寸で確認する（PDF・{count}ページ）'),
    ):
        text, matches = re.subn(rf'<a id="{id_}"[^>]*>.*?</a>',
                                f'<a id="{id_}" href="zugumi/evidence/rc26/{href}">{label}</a>', text, count=1)
        assert matches == 1
    text = re.sub(r'RC\d+の検証結果は上の\d+原稿の見本帳から確認できます。',
                  f'RC26の検証結果は上の{count}原稿の見本帳から確認できます。', text)
    path.write_text(text)

    (ROOT / 'distribution/start-here.md').write_text(f'''# 図組 RC26 の確認方法

{summary}[今回の見本帳](zugumi/evidence/rc26/index.html)には{count}原稿を収録し、{comparisons}例は実RC25の図と比較できます。

1. [OPEN.html](OPEN.html) をブラウザーで開きます。サーバーの起動やフォントのインストールは不要です。
2. [{count}原稿の見本帳](zugumi/evidence/rc26/index.html)で用紙と原稿を選びます。通常メッセージと活性区間の空き、文字寸法、作者行を前版と比較できます。
3. [A5の実寸PDF](zugumi/evidence/rc26/paper-A5.pdf)と[A4の実寸PDF](zugumi/evidence/rc26/paper-A4.pdf)を、印刷の拡大・縮小なしで確認します。各{count}ページで、本文超過などの条件は診断ページです。
4. [紙面比較](zugumi/comparison/index.html)では、自分の原稿を貼り付けて用紙・テーマ・組版を比較できます。
5. [変更と受入記録](zugumi/.docs/rc26-acceptance.md)、[照合結果](zugumi/evidence/rc26/verification.json)、[原稿集](zugumi/evidence/rc26/manuscripts.zip)で詳細を確認できます。

ホストへ組み込むJS・型宣言は `zugumi/dist`、使い方は [README](zugumi/README.md) にあります。ソースからのビルドはBun 1.3.14とロックファイルを使用します。依存の初回取得にはレジストリまたはローカルキャッシュが必要です。

固定組版の配置と、作者が指定した改行・空行を保ちます。今回のPDFはLinuxのChromiumで作成し、macOSの実WKWebViewや実紙印刷の確認は含みません。
''')
    path = ROOT / 'comparison/index.html'
    text = path.read_text().replace('href="../evidence/rc25/index.html">日本語条件と作者行・自己返信の高さ',
                                    'href="../evidence/rc26/index.html">メッセージの読みやすさと組版時間')
    path.write_text(text)
    print(f'RC26 navigation: {formats} formats, {total} documents, {count} reader/PDF pages, {comparisons} comparisons')


if __name__ == '__main__':
    update()
