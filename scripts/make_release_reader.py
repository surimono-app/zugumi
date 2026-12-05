"""Create the offline RC11 review from the released render measurements."""

from html import escape
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence/rc11"
EDITOR = "../../comparison/index.html"
EXAMPLE = "long-framed-sections-RL-28"


def header():
    return """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>A5で読む工程図 ｜ 図組 Zugumi</title><link rel="stylesheet" href="release.css"><script defer src="release.js"></script></head><body>
<header><div class="container mast"><a class="brand" href="../../comparison/index.html"><span class="monogram" aria-hidden="true">田</span> 図組 <small>Zugumi</small></a><nav aria-label="作業画面"><a href="../../comparison/index.html">紙面比較</a><a href="../rc10/systems/index.html">開発図の見本帳</a><a href="../../engineering/index.html">開発図を編集</a></nav></div></header><main class="container">
<div class="eyebrow">紙面校正記録 <span>0.1.0-rc.11</span></div><h1>A5で読む、28工程</h1>
<p class="lede">受付から編集部に渡る28工程を、右から左へ読む4行に組みます。用紙を切り替えると、同じ原稿がどの字の大きさで印刷されるかを比較できます。</p>"""


def figure(row, size, before):
    old = row["before"] if before else row
    width, height = (118, 180) if size == "A5" else (180, 267)
    scale = min(1, width / old["widthMm"], height / old["heightMm"])
    filename = (
        f"frames/framed-sections-RL-28-{size}-{'before' if before else 'after'}.svg"
    )
    edition = "RC9" if before else "RC11"
    return f'''<figure class="{"previous" if before else "current"}"><figcaption><strong>{edition}</strong><span>{"通常配置" if before else "4行・同方向"}</span></figcaption>
<div class="sheet" style="--paper:{(width + 30) / (height + 30):.6f};--x:{1500 / (width + 30):.6f}%;--y:{1500 / (height + 30):.6f}%;--bw:{100 * width / (width + 30):.6f}%;--bh:{100 * height / (height + 30):.6f}%"><div class="bodybox"><a href="{filename}" aria-label="{size} {edition}の図を拡大"><img alt="受付と編集部の28工程・{edition}" src="{filename}" style="width:{100 * old["widthMm"] * scale / width:.6f}%"></a></div></div>
<p class="metrics">本文に合わせた倍率 <b>{scale:.1%}</b><br>紙面の工程名 <b>{old["minimumNodePt"] * scale:.2f} pt</b></p></figure>'''


def build():
    records = json.loads((OUT / "frames/chromium.json").read_text())["cases"]
    docs = json.loads((ROOT / "fixtures/system-design/manifest.json").read_text())[
        "cases"
    ]
    html = (
        header()
        + """<div class="toolbar"><fieldset><legend>判型</legend><label><input type="radio" name="paper" value="A5" checked>A5</label><label><input type="radio" name="paper" value="A4">A4</label></fieldset><a class="action" href="../../comparison/index.html?manuscript=long-framed-sections-RL-28&amp;engine=print&amp;theme=benigara&amp;mode=proof&amp;paperFold=manual&amp;paperFoldStyle=return&amp;paperFoldLanes=4">この原稿で組む</a></div>"""
    )
    for size in ("A5", "A4"):
        row = next(
            r
            for r in records
            if r["source"] == "framed-sections-RL-28"
            and r["paper"] == size
            and r["mode"] == "manual"
        )
        body_dims = "118 × 180" if size == "A5" else "180 × 267"
        html += f'''<section id="{size}" class="comparison" aria-label="{size}の比較"><h2>{size}<small>本文 {body_dims} mm</small></h2>
<div class="pair">{figure(row, size, True)}{figure(row, size, False)}</div>
<p>RC11の図は <b>{row["widthMm"]:.2f} × {row["heightMm"]:.2f} mm</b>。28個の工程、30本の接続、2つのグループを保ち、線の交差は{row["crossings"]}件です。点線は本文領域です。図を選ぶとSVGを拡大できます。</p></section>'''
    html += """<section class="resources"><h2>組み方を調べる</h2><div class="cards">
<a href="compound/index.html"><strong>所属と読み順</strong><span>親の部署、子の部署、枠外の受付が混在する図。部署の境界と矢印を原稿と照合できます。</span></a>
<a href="paper-fit/index.html"><strong>自動組版の選び方</strong><span>独立したサービス、英字の識別子、指定段数がある原稿の実寸と候補を比較できます。</span></a>
<a href="../../comparison/index.html?manuscript=by-paper-budget&amp;engine=print&amp;mode=proof"><strong>原稿内の条件</strong><span>本文幅が125 mm以下なら3段。それより広ければ自動。原稿を開き、行数を変えて試せます。</span></a>
</div></section>"""
    html += f"""<section><h2>システム開発の図</h2><p>アーキテクチャ、シーケンス、クラス、状態、ER、C4、Git履歴、PRの変更前後を含む{len(docs)}原稿。見本を選んで原文・寸法を確認し、そのまま編集できます。</p>
<p class="links"><a href="../rc10/systems/index.html">開発図{len(docs)}原稿を開く</a><a href="../rc10/systems/development-a5.pdf">A5原寸PDF</a><a href="../rc10/systems/development-a4.pdf">A4原寸PDF</a><a href="../rc10/systems/manuscripts.zip" download>Mermaid原稿集（ZIP）</a></p></section>"""
    html += """<section><h2>検証条件</h2><p>印刷向け工程図は、幅と高さの両方に収まるかを実寸で確認しています。工程名の字級、単語の分断、配線の交差・接触・曲がりは「紙面比較」の各判型で確認できます。開発図の標準描画では、候補ごとに紙面の最小文字と文字領域の重なりを測ります。</p>
<p>A4・A5の検証原稿107件は、RC9ではA4で89件、A5で69件が本文に収まりました。RC11では両判型とも107件が原寸で収まります。別の配線試験480原稿はすべて収まり、個別の接続には交差が残っています。</p>
<p class="links"><a href="frames/chromium.json">28工程と関連原稿の検証値</a><a href="native-chromium.json">開発図の字級と余白</a><a href="crossing-examples/index.html">交差が増えた例と矢先の間隔</a><a href="compound/compound-proofs-A5.pdf">複数グループ6図のA5原寸PDF</a><a href="verification.json">配布版の検証記録</a><a href="../rc10/index.html">RC9とRC10の107原稿比較</a></p></section>
</main><footer class="container">図組 Zugumi ／ 2026年12月4日</footer></body></html>"""
    (OUT / "index.html").write_text(html)


if __name__ == "__main__":
    build()
