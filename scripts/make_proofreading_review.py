"""Create an offline visual comparison of the issued RC8 and the newly measured RC9."""

import argparse
from html import escape
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from browser_env import ROOT
from make_reading_atlas import EmbeddedFaces

FRAMES = ("nested-exit-LR-05", "nested-exit-RL-11")
CORNERS = "nested-exit-TB-03"
CSS = """
*{box-sizing:border-box}
:root{color-scheme:light;color:#202e29;background:#f6f6f0;font-family:"Noto Sans JP","Hiragino Sans","Yu Gothic",sans-serif;font-size:100%}
body{margin:0;line-height:1.6}main,.mast>div,footer{width:min(78rem,100%);margin:auto;padding-inline:clamp(1.05rem,4vw,3rem)}
.mast{border-bottom:1px solid #b8c3b7}.mast>div,nav,.links{display:flex;align-items:center;flex-wrap:wrap;gap:.6rem 1.3rem}.mast>div{min-height:4.4rem;justify-content:space-between}.brand{font:700 1.55rem "Noto Serif JP",serif;color:#153f31}.brand small{font-size:.85rem}
a{color:#15563e;text-underline-offset:.2em}a:focus-visible{outline:3px solid #b5592c;outline-offset:3px}
h1,h2{font-family:"Noto Serif JP","Yu Mincho",serif;line-height:1.3;letter-spacing:-.025em}h1{font-size:clamp(2rem,4.5vw,4rem);margin:2rem 0 .6rem}h2{font-size:clamp(1.6rem,3.0vw,2.5rem);margin:0 0 .5rem}
.intro{max-width:57rem;margin:0 0 1.1rem}.local-nav{margin:0 0 1.8rem;padding-bottom:1rem;border-bottom:1px solid #adb8ad}article{margin:2.8rem 0}article>p{max-width:65rem}.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:clamp(.8rem,2vw,1.6rem);margin:1rem 0}figure{margin:0}
.sheet{background:#fff;border-top:3px solid #52645b;padding:1rem;min-width:0}.sheet.new{border-color:#1c654e}.sheet h3{font-size:1.03rem;margin:0}.sheet p{font-size:.94rem;margin:.2rem 0 .6rem;font-variant-numeric:tabular-nums}
.art{display:block;background:#fff;padding:.3rem 0}.art img{display:block;width:var(--drawing,100%);height:auto}.inset{display:block;max-width:100%;width:48rem;height:auto}.paper-guide{position:relative;border-bottom:1px solid #ced6ce;padding-bottom:.5rem}.paper-guide:before{content:"";position:absolute;top:0;bottom:0;left:var(--measure);border-left:1px dashed #75877d;pointer-events:none}.footnote{font-size:.9rem;color:#485b51}.title-block .footnote{margin-top:0}
details{margin:1rem 0}summary{cursor:pointer;color:#1a563f}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#fff;border:1px solid #b8c4b9;padding:1rem;line-height:1.5;font-size:.95rem}
table{border-collapse:collapse;max-width:100%;font-variant-numeric:tabular-nums}th,td{border-bottom:1px solid #bac3ba;padding:.5em clamp(.3em,2vw,1em);text-align:right}th:first-child{text-align:left}footer{margin:2.5rem auto;padding-block:1rem;border-top:1px solid #abb7aa}.summary{max-width:58rem}ul{padding-left:1.4rem}li{margin:.45rem 0}
@media(max-width:690px){.pair{grid-template-columns:1fr}.mast>div{padding-block:.65rem}.local-nav{gap:.5rem 1rem}.sheet{padding:.7rem}article{margin:2rem 0}}
"""


def read(path):
    return json.loads(path.read_text())


def figure(file, version, description, ratio, guide=None):
    inside = f'<a class="art" href="{file}" aria-label="{version}の図を拡大"><img src="{file}" alt="{escape(description)}" style="--drawing:{ratio:.5f}%"></a>'
    if guide is not None:
        inside = (
            f'<div class="paper-guide" style="--measure:{guide:.5f}%">{inside}</div>'
        )
    cls = "new" if version == "RC9" else "old"
    return f'<figure class="sheet {cls}"><h3>{version}</h3><p>{escape(description)}</p>{inside}</figure>'


def make(out, input_dir):
    data = read(out / "connected-chromium.json")["examples"]
    report = read(out / "generated-chromium.json")
    row = next(r for r in report["rows"] if r["id"] == CORNERS)
    documents = {
        d["id"]: d for d in read(ROOT / "fixtures/proofreading/manifest.json")["cases"]
    }
    drawings = out / "figures"
    drawings.mkdir(exist_ok=True)
    fonts = EmbeddedFaces()
    articles = []

    def manuscript_links(key):
        source = (ROOT / "fixtures/proofreading" / f"{key}.mmd").read_text()
        theme = documents[key]["theme"]
        live = f"../../comparison/index.html?manuscript={key}&amp;engine=print&amp;theme={theme}&amp;mode=proof&amp;paperFold=auto&amp;focusPaper=A5"
        return f'<div class="links"><a href="{live}">この原稿をA4・A5で組む</a><a download href="patterns/sources/{key}.mmd">Mermaid原稿を保存</a></div><details><summary>Mermaid原稿を読む</summary><pre>{escape(source)}</pre></details>'

    for key in FRAMES:
        rows = data[key]
        span = max(r["widthMm"] for r in rows.values()) * 1.04
        heading = documents[key]["title"]
        cells = []
        for label, rev in (("before", "RC8"), ("after", "RC9")):
            r = rows[label]
            name = f"{key}-{label}.svg"
            assert "data:font/woff" in (input_dir / name).read_text(), name
            measures = f"{r['widthMm']:.1f} × {r['heightMm']:.1f} mm　工程 {r['nodePt']:.0f} pt　交差 {r['crossings']}か所"
            cells.append(
                figure(
                    "frames/" + name,
                    rev,
                    measures,
                    100 * r["widthMm"] / span,
                    100 * 118 / span,
                )
            )
        desc = (
            "編集部と出版の枠を二段に置きます。右端の校正・配布への矢印と、赤い枠を持つ工程の文字を追えます。"
            if key == FRAMES[0]
            else "編集部の中では右から左へ読み、枠を出た矢印は下段へ進みます。条件付きの破線と太い菱形の文字を比較できます。"
        )
        articles.append(
            f'<article id="{key}"><h2>{heading}</h2><p>{desc} 破線の縦ガイドはA5本文の右端（118 mm）です。二枚を同じ縮尺で表示します。</p><div class="pair">{"".join(cells)}</div>{manuscript_links(key)}</article>'
        )
    cells = []
    centers = row["before"]["elbowContacts"]
    assert centers
    points = [p for contact in centers for p in contact["points"]]
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    left = min(xs) - 28
    top = min(ys) - 30
    width = max(xs) - min(xs) + 56
    height = max(ys) - min(ys) + 60
    for label, rev in (("before", "RC8"), ("after", "RC9")):
        src = out / "elbows" / f"{CORNERS}-{label}.svg"
        text = src.read_text()
        standalone = text if "data:font/woff" in text else fonts.include(text)
        full = f"{CORNERS}-{label}.svg"
        (drawings / full).write_text(standalone)
        crop = ET.fromstring(standalone)
        crop.set("viewBox", f"{left:.4f} {top:.4f} {width:.4f} {height:.4f}")
        crop.set("width", str(round(width * 3)))
        crop.set("height", str(round(height * 3)))
        dest = f"corners-{label}.svg"
        ET.register_namespace("", "http://www.w3.org/2000/svg")
        (drawings / dest).write_bytes(ET.tostring(crop, encoding="utf-8"))
        count = len(row[label]["elbowContacts"])
        cells.append(
            figure(
                "figures/" + dest, rev, f"この原稿全体の折れ角の接触　{count}か所", 100
            )
        )
    all_after = report["totals"]
    articles.append(
        f'<article id="corners"><h2>十字に見える二つの折れ角</h2><p>編集部から外に出る二本の経路です。別の矢印どうしの折れ角が重なると、原文にない分岐に見えます。線の太さも含めて接触を調べ、余白のある側へ曲がる位置をずらしました。下は同じ範囲の拡大です。</p><div class="pair">{"".join(cells)}</div><div class="links"><a href="figures/{CORNERS}-before.svg">RC8の図全体</a><a href="figures/{CORNERS}-after.svg">RC9の図全体</a></div>{manuscript_links(CORNERS)}</article>'
    )
    articles.append(
        '<article id="field-notes"><h2>手書きでご指摘のあった「自然観察通信」</h2>'
        '<p>「林」を通る線は分岐から合流まで直線で、中央の矢先は「特集の構成を決める」の中心に入ります。'
        '潮風出版テーマのA5では二つの大枠の間に17.95 mm、最終工程「配布部数を記録する」と下枠の間に3.97 mmあります。'
        'テーマごとの原寸PDFでは、RC8・RC9の順に同じ原稿を並べました。</p>'
        '<a href="field-notes/field-notes-a5.pdf#page=2"><img class="inset" style="width:min(100%,25rem)" loading="lazy" src="field-notes/annotated-a5.png" alt="自然観察通信、潮風出版テーマのA5。海辺・林・過去記事の三つの線が編集工程に合流する"></a>'
        '<div class="links"><a href="field-notes/field-notes-a5.pdf">A5の8テーマを原寸で確認</a><a href="field-notes/field-notes-a4.pdf">A4の8テーマを原寸で確認</a>'
        '<a href="field-notes/printed.json">各ページの余白と埋め込み書体</a></div></article>'
    )
    articles.append(
        '<article id="font"><h2>保存したSVGでも選んだ書体を使う</h2><p>同じ等幅書体を「851手書き」という名前で登録して描画しました。比較画像は、Chromiumで保存したSVGを開き直した結果です。書体名が数字で始まる場合にも、工程・条件・枠見出しの字幅を維持します。</p><a href="font-roundtrip.png"><img class="inset" src="font-roundtrip.png" alt="WWWiiiの字幅。旧版は保存後43.47 px、新版は画面と同じ35.97 px"></a></article>'
    )
    articles.append(
        '<article id="pagebreak"><h2>ページをまたぐ矢印の先端</h2><p>Surimonoで48工程をA5に原寸で印刷した例です。旧版では、1ページ目の末尾と2ページ目の先頭に一つの三角が分かれていました。改ページの候補から、矢印・丸・交差印のインクがある高さを除きました。印刷向け方式では改ページ後も5ページ、95ラベルです。</p><a href="host-font/page-marker-comparison.png"><img class="inset" src="host-font/page-marker-comparison.png" alt="校正11と第12工程の確認を結ぶ矢印。RC9では三角全体が第12工程のすぐ上にある"></a><div class="links"><a href="host-font/surimono-font-a5.pdf">48工程のA5原寸PDF（5ページ）</a><a href="host-font/markers-chromium.json">Chromiumの端点検査</a><a href="host-font/markers-webkit.json">WebKitの端点検査</a></div></article>'
    )
    articles.append(
        '<article id="editor"><h2>編集中の原稿を開き直す</h2><p>紙面に反映済みの「記事」を「記事を再編集」に書き換えた直後、スマートフォン幅でページを再読み込みしました。編集欄には新しい文章、下の図には反映済みの「記事」が残っています。「原稿を保存」は編集中の文章を書き出せます。図の保存は新しい文章を反映した時点で使えます。</p><a href="mobile-draft.png"><img class="inset" style="width:min(100%,24rem)" src="mobile-draft.png" alt="再読み込み後の編集欄と、変更前の図であることを示す表示"></a></article>'
    )
    timings = [
        read(out / f"connected-timing-{name}.json")["results"]
        for name in ("chromium", "webkit")
    ]
    time_rows = []
    for key, caption in (
        (FRAMES[0], "左始まり・自動"),
        (FRAMES[1], "右始まり・自動"),
        ("fork-and-join-TB-01", "分岐の対照原稿・折り返しなし"),
    ):
        delta = [table[key]["pairedDelta"]["medianMs"] for table in timings]
        time_rows.append(
            f'<tr><th scope="row">{caption}</th><td>{delta[0]:+.2f} ms</td><td>{delta[1]:+.2f} ms</td></tr>'
        )
    articles.append(
        '<article id="time"><h2>紙面に収めるための計算時間</h2><p>同じ原稿を旧版・新版で交互に24組ずつ描画し、各組の時間差の中央値を取りました。プラスは新版で増えた時間です。複数の配置を試す右始まりの例で差が大きくなっています。</p><table><thead><tr><th>原稿と指定</th><th>Chromium</th><th>WebKit</th></tr></thead><tbody>'
        + "".join(time_rows)
        + '</tbody></table><p class="footnote">共有のLinux環境での測定。<a href="connected-timing-chromium.json">Chromiumの生データ</a>・<a href="connected-timing-webkit.json">WebKitの生データ</a></p></article>'
    )
    total_before = sum(len(r["before"]["elbowContacts"]) for r in report["rows"])
    total_after = sum(len(r["after"]["elbowContacts"]) for r in report["rows"])
    articles.append(
        f'<article id="checks" class="summary"><h2>何を検査したか</h2><ul><li>固定した480原稿でRC8とRC9を同じ条件で描画。Chromiumでは原寸収容が{sum(r["before"]["fits"] for r in report["rows"])}件から{all_after["fit"]}件、別々の線の折れ角が接触する箇所が{total_before}か所から{total_after}か所になりました。</li><li>画面に出した実際のSVGから、接続先・矢先の形・実線や破線・条件ラベルを原稿と照合しました。</li><li>A5の原寸PDFとブラウザーで検査しました。用紙に刷った結果と端末ごとの実機表示は別の確認項目です。</li></ul><div class="links"><a href="generated-chromium.json">Chromiumの原稿別記録</a><a href="generated-webkit.json">WebKitの原稿別記録</a><a href="patterns/a5-reading.pdf">A5原寸の見本PDF</a><a href="mobile/nested-A5-chromium.png">日本語書体がない端末条件でのA5画面</a></div></article>'
    )
    html = f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>枠と配線の校正 | 図組 RC9</title><style>{CSS}</style></head><body><header class="mast"><div><span class="brand">図組 <small>Zugumi</small></span><nav><a href="patterns/index.html">折り返しの見本帳</a><a href="../../comparison/index.html">A4・A5で組む</a></nav></div></header><main><div class="title-block"><h1>枠と配線の校正</h1><p class="intro">A5の本文幅を超えていた二つの原稿、分岐に見えていた折れ角、保存時に変わっていた書体と、改ページで分かれた矢印を、配布版RC8とRC9で見比べられます。</p></div><nav class="local-nav"><a href="#{FRAMES[0]}">左始まり</a><a href="#{FRAMES[1]}">右始まり</a><a href="#corners">折れ角</a><a href="#field-notes">自然観察通信</a><a href="#font">保存時の書体</a><a href="#pagebreak">改ページ</a><a href="#editor">原稿の復元</a><a href="#time">計算時間</a><a href="#checks">検証結果</a></nav>{"".join(articles)}</main><footer>図組 0.1.0-rc.9</footer></body></html>"""
    (out / "index.html").write_text(html)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--svg-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "evidence/rc9")
    args = parser.parse_args()
    make(args.out, args.svg_dir)
