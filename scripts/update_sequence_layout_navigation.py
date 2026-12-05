"""Refresh RC24 entry pages from the same manifests used for its printed reader."""

import re

from browser_env import ROOT
from check_development_print import documents
from make_sequence_layout_reader import BASELINE_CASES, manuscripts


def update():
    catalogue = documents()
    rows = manuscripts()
    total, count, comparisons = len(catalogue), len(rows), len(BASELINE_CASES)
    formats = len({row['type'] for row in catalogue})
    summary = ('シーケンス図の条件名を置く幅と、図全体の高さを改善します。'
               '参加者の並び、メッセージの接続と順序、条件枠の所属、作者の改行を保ちながら、'
               '実際に空いている領域を利用します。本文超過・可読性の診断を残し、'
               '自動診断が出ない日本語・並行区間の既存接触は保持対照として注記します。'
               '作者改行を含む図は高さ調整の対象外です。')
    path = ROOT / 'README.md'
    old = path.read_text()
    marker = 'A5本文の幅118 mm・高さ180 mmに合わせ'
    assert marker in old
    intro = f'''# 図組（Zugumi）0.1.0-rc.24

{summary}

[条件名の幅と図の高さ](evidence/rc24/index.html) · [開発図を編集](engineering/index.html) · [原稿内の組版指定](.docs/manuscript-options.md) · [変更と受入記録](.docs/rc24-acceptance.md)

見本帳には、既存{comparisons}原稿と追加{count-comparisons}原稿の計{count}原稿を収録します。{comparisons}例は実際のRC23バンドルで描いた図と比較できます。[A5の実寸PDF](evidence/rc24/paper-A5.pdf)と[A4の実寸PDF](evidence/rc24/paper-A4.pdf)は各{count}ページです。校正できた図を原寸で載せ、本文超過などが残る条件は診断ページとして示します。固定組版の配置は維持します。

'''
    text = intro + old[old.index(marker):]
    if '[RC24の条件名と高さ]' not in text:
        text = text.replace('| 設計と検証結果を確認する | ',
                            '| 設計と検証結果を確認する | [RC24の条件名と高さ](.docs/rc24-acceptance.md)、', 1)
    start = text.index('## 開発キットを検証する')
    tail = text[start:]
    if '受け取ったRC23のZIP' in tail:
        tail = re.sub(r'0\.1\.0-rc\.(?:22|23)|RC(?:22|23)|rc(?:22|23)',
                      lambda m: {'0.1.0-rc.22': '0.1.0-rc.23', '0.1.0-rc.23': '0.1.0-rc.24',
                                 'RC22': 'RC23', 'RC23': 'RC24', 'rc22': 'rc23', 'rc23': 'rc24'}[m[0]], tail)
    path.write_text(text[:start] + tail)

    path = ROOT / 'distribution/open-kit.html'
    text = path.read_text()
    text = re.sub(r'図組 v0\.1\.0-rc\.\d+', '図組 v0.1.0-rc.24', text)
    first = text.index('  <p>', text.index('図組 v0.1.0-rc.24'))
    last = text.index('  <nav aria-label="紙面の確認方法">', first)
    text = text[:first] + f'''  <p>{summary}<a href="zugumi/.docs/rc24-acceptance.md">変更と確認した範囲</a>を確認できます。</p>
  <p id="catalogue-summary">工程図、UML、C4、変更レビューなど{formats}書式・{total}原稿をA4とA5で試せます。今回の{count}原稿では、条件名の幅、活性区間との空き、入れ子の図の高さを確認できます。</p>
  <p>紙面に収まった図の文字寸法と、出力を止めた原稿の診断を表示します。C4で同じ始点・終点へ複数回接続すると、公式描画で先の関係が失われるため、診断を表示して校正用出力を停止します。</p>
  <p>作者の座標指定による重なりは、指定を保ったまま警告として表示します。</p>
  <p id="paper-summary">クラス図・状態図・ER図では、原稿に <code>%% zugumi: orientation=auto</code> と書くと、向きの異なる候補も比較します。既定では原稿に書かれた方向を保持します。収まらない原稿の制約は比較画面の診断で確認できます。今回のPDFは各{count}ページです。校正できた図は原寸で、本文に収まらない条件は診断を収録しています。</p>
''' + text[last:]
    for id_, href, label in (
        ('paper-cases', 'index.html', f'RC24の{count}原稿で条件名の幅と図の高さを確認する'),
        ('paper-a4', 'paper-A4.pdf', f'RC24の{count}原稿をA4の原寸で確認する（PDF・{count}ページ）'),
        ('paper-a5', 'paper-A5.pdf', f'RC24の{count}原稿をA5の原寸で確認する（PDF・{count}ページ）'),
    ):
        text, matches = re.subn(rf'<a id="{id_}"[^>]*>.*?</a>',
                                f'<a id="{id_}" href="zugumi/evidence/rc24/{href}">{label}</a>', text, count=1)
        assert matches == 1
    text = re.sub(r'RC\d+の検証結果は上の\d+原稿の見本帳から確認できます。',
                  f'RC24の検証結果は上の{count}原稿の見本帳から確認できます。', text)
    path.write_text(text)

    (ROOT / 'distribution/start-here.md').write_text(f'''# 図組 RC24 の確認方法

{summary}[今回の見本帳](zugumi/evidence/rc24/index.html)には{count}原稿を収録し、{comparisons}例は実RC23の図と比較できます。

1. [OPEN.html](OPEN.html) をブラウザーで開きます。サーバーの起動やフォントのインストールは不要です。
2. [{count}原稿の見本帳](zugumi/evidence/rc24/index.html)で用紙と原稿を選びます。条件名と活性区間の空き、入れ子の図の高さを前版と比較できます。
3. [A5の実寸PDF](zugumi/evidence/rc24/paper-A5.pdf)と[A4の実寸PDF](zugumi/evidence/rc24/paper-A4.pdf)を、印刷の拡大・縮小なしで確認します。各{count}ページで、本文超過などの条件は診断ページです。
4. [紙面比較](zugumi/comparison/index.html)では、自分の原稿を貼り付けて用紙・テーマ・組版を比較できます。
5. [変更と受入記録](zugumi/.docs/rc24-acceptance.md)、[照合結果](zugumi/evidence/rc24/verification.json)、[原稿集](zugumi/evidence/rc24/manuscripts.zip)で詳細を確認できます。

ホストへ組み込むJS・型宣言は `zugumi/dist`、使い方は [README](zugumi/README.md) にあります。ソースからのビルドはBun 1.3.14とロックファイルを使用します。依存の初回取得にはレジストリまたはローカルキャッシュが必要です。

固定組版の配置と、作者が指定した改行・空行を保ちます。今回のPDFはLinuxのChromiumで作成し、macOSの実WKWebViewや実紙印刷の確認は含みません。
''')
    path = ROOT / 'comparison/index.html'
    text = path.read_text().replace('href="../evidence/rc23/index.html">表の余白と条件名の改行',
                                    'href="../evidence/rc24/index.html">条件名の幅と図の高さ')
    path.write_text(text)
    print(f'RC24 navigation: {formats} formats, {total} documents, {count} reader/PDF pages, {comparisons} comparisons')


if __name__ == '__main__':
    update()
