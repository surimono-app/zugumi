"""Build a measured RC16 reader with the two reported routes and direction variants."""

import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path

from browser_env import ROOT
from make_development_reader import portable
from make_paper_reader import CSS, JS, compare_link, paper_record

BASELINE_CORE = "e8065f7467535d5bdfe4d56e74bd7ee08552e31d0890839b0ea64d89eef94f81"
REPORTED = {
    "request-path": (
        "system-design",
        "保存から分かれる二つの線と、配送ワーカーから発送通知へ向かう線を確認します。箱の位置を保ち、接続できる軸を揃えます。",
    ),
    "japanese-review-labels": (
        "quality-cases",
        "戻り線の出発元は、左下の「対象期間と更新履歴を再調査」です。下端から出して外側へ回し、戻る工程を追いやすくします。",
    ),
}
DIRECTIONS = {"TB": "上から下", "BT": "下から上", "LR": "左から右", "RL": "右から左"}

EXTRA_CSS = """
.card.feature{grid-column:span 3}.feature .art{height:32rem;max-width:55.7rem;width:calc(100% - 2.3rem);margin:.25rem auto .5rem}.feature .body{max-width:58rem;width:100%;margin:0 auto}
.version-label{margin:.2rem 1.15rem 0;color:var(--green);font-size:.9rem}
.focus{padding:.75rem 1rem;border-left:3px solid var(--green);background:#f3f7f3}
.baseline{border-top:1px solid var(--line);padding-top:.8rem}
.baseline-art{margin:.75rem 0;background:white;min-width:0;text-align:center;height:32rem}
.baseline-art img{display:block;max-width:100%;width:100%;height:100%;object-fit:contain}
.baseline-measure{font-size:.9rem;color:var(--muted);margin:.4rem 0}.baseline-note{margin:.6rem 0 0}
@media(min-width:981px){.card.feature .art,.baseline-art{height:35rem}}
@media(max-width:980px){.card.feature{grid-column:span 2}}
@media(max-width:620px){.card.feature{grid-column:span 1}.feature .art,.baseline-art{height:28rem}.feature .art{max-width:56rem;width:calc(100% - 2rem)}.feature .body{padding-left:1rem;padding-right:1rem}}
@media print{.card.feature{grid-column:span 2}.baseline{display:none}.feature .art{height:20rem}}
"""


def manuscripts():
    cases, seen = [], set()
    for id_, (folder, focus) in REPORTED.items():
        directory = ROOT / "fixtures" / folder
        source = next(row for row in json.loads((directory / "manifest.json").read_text())["cases"] if row["id"] == id_)
        cases.append({**source, "direction": "TB", "focus": focus, "sourcePath": directory / (id_ + ".mmd")})
        seen.add(id_)
    directory = ROOT / "fixtures/routing-readability-cases"
    for row in json.loads((directory / "manifest.json").read_text())["cases"]:
        assert row["id"] not in seen, ("Duplicate manuscript", row["id"])
        path = directory / (row["id"] + ".mmd")
        assert path.is_file() and row["anchors"] and row["purpose"] and row["check"], row["id"]
        assert row["direction"] in DIRECTIONS, row["id"]
        seen.add(row["id"])
        cases.append({**row, "sourcePath": path})
    return cases


def build(record, artwork, baseline, baseline_artwork, output, dist):
    output.mkdir(parents=True, exist_ok=True)
    (output / "figures").mkdir(exist_ok=True)
    manifest = manuscripts()
    report = json.loads(record.read_text())
    old_report = json.loads(baseline.read_text())
    assert report["coreSHA256"] == sha256((dist / "zugumi.js").read_bytes()).hexdigest()
    assert old_report["coreSHA256"] == BASELINE_CORE
    for rec in (report, old_report):
        assert rec["mode"] == "proof" and rec["theme"] == "sumikei"
        assert not rec["pageErrors"] and not rec["externalRequests"]
    measured = {case["id"]: case for case in report["cases"]}
    old = {case["id"]: case for case in old_report["cases"]}
    cards, payload = [], {}
    for case in manifest:
        id_, source = case["id"], case["sourcePath"].read_text()
        row = measured[id_]
        assert row["sourceSHA256"] == sha256(source.encode()).hexdigest(), id_
        papers, before = {}, {}
        for size in ("A4", "A5"):
            result = row["papers"][size]
            if result["ok"]:
                assert sha256((artwork / result["svgFile"]).read_bytes()).hexdigest() == result["svgSHA256"]
            papers[size] = paper_record(id_, result, case.get("expectedDiagnostics", {}).get(size, []), artwork, output)
            if id_ in REPORTED:
                assert old[id_]["sourceSHA256"] == row["sourceSHA256"]
                previous = old[id_]["papers"][size]
                assert previous["ok"] and not previous["diagnostics"]
                raw = (baseline_artwork / previous["svgFile"]).read_bytes()
                assert sha256(raw).hexdigest() == previous["svgSHA256"]
                destination = output / "figures" / ("before-" + previous["svgFile"])
                destination.write_text(portable(raw.decode()))
                before[size] = {
                    "image": "figures/" + destination.name,
                    "rawSHA256": sha256(raw).hexdigest(),
                    "svgSHA256": sha256(destination.read_bytes()).hexdigest(),
                    "sourceSHA256": row["sourceSHA256"],
                    "coreSHA256": BASELINE_CORE,
                    "size": f"{previous['reportedWidthPt'] * 25.4 / 72:.1f} × {previous['reportedHeightPt'] * 25.4 / 72:.1f} mm",
                    "font": f"最小文字 {previous['minPt']:.1f} pt",
                }
        selected = papers["A5"]
        payload[id_] = {
            "type": case["type"], "title": case["title"], "direction": case["direction"],
            "search": " ".join([id_, case["title"], case["purpose"], case["check"], case.get("focus", ""), source]),
            "papers": papers, "baseline": {}, "baselineFigures": before,
        }
        art = f'<img src="{escape(selected["image"])}" loading="lazy" alt="{escape(case["title"])}">' if selected["image"] else f'<img hidden loading="lazy" alt="{escape(case["title"])}">'
        diagnostics = "".join(f"<p>{escape(message)}</p>" for message in selected["diagnostics"])
        focus = f'<p class="focus">{escape(case["focus"])}</p>' if case.get("focus") else ""
        comparison = ""
        if before:
            prev = before["A5"]
            comparison = f'''<details class="baseline"><summary>RC15と見比べる</summary><p class="baseline-note">同じ原稿・用紙・墨罫テーマで描いた修正前の図です。全体表示の倍率は図の寸法に応じて変わります。</p><div class="baseline-art"><img src="{escape(prev["image"])}" loading="lazy" alt="RC15の{escape(case["title"])}"></div><p class="baseline-measure">A5 ・ {escape(prev["size"])} ・ {escape(prev["font"])}</p></details>'''
        measure = " ・ ".join(value for value in ["A5", selected["state"], selected.get("size"), selected.get("font")] if value)
        cards.append(f'''<article class="card{(" feature" if before else "")}" id="{escape(id_)}">
<div class="card-head"><p class="type">フローチャート ・ {escape(DIRECTIONS[case["direction"]])}</p><h2>{escape(case["title"])}</h2></div>
<p class="version-label">RC16</p><div class="art">{art}<p{(" hidden" if selected["image"] else "")}>{escape(selected["state"] + "。下の診断を確認してください。")}</p></div>
<div class="body"><p class="measure">{escape(measure)}</p>{focus}<p>{escape(case["purpose"])}</p><p class="check">{escape(case["check"])}</p><p class="change changed" hidden></p>
<div class="note"{(" hidden" if not diagnostics else "")}>{diagnostics}</div>
<div class="actions"><a class="compare" href="{escape(compare_link(id_, "A5"))}">原稿と組版を比較</a><a class="save" href="{escape(selected["image"] or "#")}"{(" hidden" if not selected["image"] else "")}>単独SVG</a></div>
{comparison}<details class="source"><summary>Mermaid原稿を読む</summary><pre>{escape(source)}</pre></details></div></article>''')
    data = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    script = JS.replace("record.type===type.value", "record.direction===type.value")
    script = script.replace("params.get('type')", "params.get('direction')").replace("url.searchParams.set('type',type.value)", "url.searchParams.set('direction',type.value)").replace("url.searchParams.delete('type')", "url.searchParams.delete('direction')")
    script = script.replace("const previous=record.baseline[paper.value];", """const old=record.baselineFigures[paper.value], baseline=card.querySelector('.baseline');
    if (baseline && old) {
      baseline.querySelector('img').src=old.image;
      baseline.querySelector('.baseline-measure').textContent=[paper.value,old.size,old.font].join(' ・ ');
    }
    const previous=record.baseline[paper.value];""")
    options = "".join(f'<option value="{key}">{label}</option>' for key, label in DIRECTIONS.items())
    output.joinpath("index.html").write_text(f'''<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>線の接続と戻り経路の見本帳｜図組 Zugumi</title><style>{CSS}{EXTRA_CSS}</style></head>
<body><header><a class="brand" href="../../comparison/index.html">図組 Zugumi</a><nav><a href="../../comparison/index.html">本文寸法で試す</a><a href="../../engineering/index.html">原稿を編集</a><a href="../rc15/index.html">読みやすさと新図種</a></nav></header>
<main><div class="intro"><p class="release">Zugumi {escape(report["version"])}</p><h1>線の出どころと流れを読む</h1><p>短い折れ曲がりと、最下段から戻る線を見直した{len(manifest)}原稿です。先頭の2例は「RC15と見比べる」を開くと修正前を確認できます。</p><p>上から下・下から上・左から右・右から左の流れに加え、分岐、合流、曲面、入れ子、複線、太線、折り返しを比較します。文字、接続先、矢頭や線種を保ち、安全に揃えられる接続を直線にします。接続点の比較では各候補の箱を動かしません。文字寸法の候補が変わる場合は、図の寸法も変わります。</p><p><a href="paper-A5.pdf">A5の実寸PDF</a>　<a href="paper-A4.pdf">A4の実寸PDF</a></p></div>
<div class="controls"><label for="paper">用紙<select id="paper"><option>A5</option><option>A4</option></select></label><label for="type">読み進む向き<select id="type"><option value="">すべて</option>{options}</select></label><label for="search">原稿を検索<input id="search" type="search" placeholder="戻り、合流、入れ子…" autocomplete="off"></label></div>
<p class="count" id="count" aria-live="polite">{len(manifest)}原稿</p><div class="grid">{"".join(cards)}</div><p class="empty" id="empty" hidden>条件に合う原稿がありません。検索語や読み進む向きを変えてください。</p>
<div class="foot"><p>墨罫テーマ、四辺15 mmの余白、倍率100%で計測しています。直線が他の箱や矢頭に接触する場合や、接続面が混み合う場合は、衝突しない経路を優先します。PDFはブラウザーの印刷経路で作成したもので、実紙の印刷確認は含みません。</p><p><a href="cases/current-chromium.json">測定記録</a></p></div></main>
<script id="records" type="application/json">{data}</script><script src="../rc10/systems/editor-font.js"></script><script>{script}</script></body></html>''')
    print(len(manifest), "manuscripts", len(REPORTED), "before/after comparisons", output / "index.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, default=ROOT / "evidence/rc16/cases/current-chromium.json")
    parser.add_argument("--artwork", type=Path, default=ROOT / "evidence/rc16/cases/current-svg")
    parser.add_argument("--baseline", type=Path, default=ROOT / "evidence/rc15/cases/current-chromium.json")
    parser.add_argument("--baseline-artwork", type=Path, default=ROOT / "evidence/rc15/cases/current-svg")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc16")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    build(args.record, args.artwork, args.baseline, args.baseline_artwork, args.output, args.dist)
