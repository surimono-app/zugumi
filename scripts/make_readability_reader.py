"""Build the RC15 readability and chart reader from measured public API output."""

import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path

from browser_env import ROOT
from make_development_reader import TITLES as DEVELOPMENT_TITLES
from make_paper_reader import CSS, JS, compare_link, paper_record

TITLES = {
    **DEVELOPMENT_TITLES,
    "xychart-beta": "XYチャート",
    "xychart": "XYチャート",
    "sankey-beta": "サンキー図",
    "packet-beta": "パケット図",
    "packet": "パケット図",
    "kanban": "カンバン",
    "radar-beta": "レーダーチャート",
    "treemap-beta": "ツリーマップ",
}


def manuscripts():
    """Keep the catalogue, printed books and gallery in manifest order."""
    cases = []
    seen = set()
    for folder in ("readability-cases", "chart-cases"):
        directory = ROOT / "fixtures" / folder
        manifest = directory / "manifest.json"
        if folder == "chart-cases" and not manifest.exists():
            continue
        for row in json.loads(manifest.read_text())["cases"]:
            assert row["id"] not in seen, ("Duplicate manuscript", row["id"])
            seen.add(row["id"])
            path = directory / (row["id"] + ".mmd")
            assert path.is_file(), path
            assert row["anchors"] and row["purpose"] and row["check"], row["id"]
            cases.append({**row, "sourcePath": path})
    assert cases
    return cases


def build(record, artwork, baseline, output, dist):
    output.mkdir(parents=True, exist_ok=True)
    (output / "figures").mkdir(exist_ok=True)
    manifest = manuscripts()
    report = json.loads(record.read_text())
    assert report["coreSHA256"] == sha256((dist / "zugumi.js").read_bytes()).hexdigest()
    assert report["mode"] == "proof" and report["theme"] == "sumikei"
    assert not report["pageErrors"] and not report["externalRequests"]
    measured = {case["id"]: case for case in report["cases"]}
    before = {case["id"]: case for case in json.loads(baseline.read_text())["cases"]} if baseline else {}
    cards, payload = [], {}
    for case in manifest:
        row = measured[case["id"]]
        source = case["sourcePath"].read_text()
        assert row["sourceSHA256"] == sha256(source.encode()).hexdigest(), case["id"]
        records, previous = {}, {}
        for paper in ("A4", "A5"):
            result = row["papers"][paper]
            if result["ok"]:
                figure = artwork / result["svgFile"]
                assert sha256(figure.read_bytes()).hexdigest() == result["svgSHA256"], figure
            records[paper] = paper_record(
                case["id"], result, case.get("expectedDiagnostics", {}).get(paper, []),
                artwork, output, case.get("expectedWarnings", {}).get(paper, []),
            )
            old = before.get(case["id"], {}).get("papers", {}).get(paper)
            if old:
                previous[paper] = "本文内" if old["ok"] and not old["diagnostics"] and not old.get("missing") and not old.get("outside") else "確認事項あり"
        selected = records["A5"]
        payload[case["id"]] = {
            "type": case["type"], "title": case["title"],
            "search": " ".join([case["id"], case["title"], case["purpose"], case["check"], source]),
            "papers": records, "baseline": previous,
        }
        art = f'<img src="{escape(selected["image"])}" loading="lazy" alt="{escape(case["title"])}">' if selected["image"] else '<img hidden loading="lazy" alt="' + escape(case["title"]) + '">'
        diagnostics = "".join(f"<p>{escape(text)}</p>" for text in selected["diagnostics"])
        check = "" if case["check"].strip() == case["purpose"].strip() else f'<p class="check">{escape(case["check"])}</p>'
        measure = " ・ ".join(v for v in ["A5", selected["state"], selected.get("size"), selected.get("font"), selected.get("orientation")] if v)
        title = TITLES.get(case["type"], case["type"])
        cards.append(f'''<article class="card" id="{escape(case["id"])}">
<div class="card-head"><p class="type">{escape(title)}</p><h2>{escape(case["title"])}</h2></div>
<div class="art">{art}<p{(" hidden" if selected["image"] else "")}>{escape(selected["state"] + "。下の診断を確認してください。")}</p></div>
<div class="body"><p class="measure">{escape(measure)}</p>
<p>{escape(case["purpose"])}</p>{check}<p class="change changed" hidden></p>
<div class="note"{(" hidden" if not diagnostics else "")}>{diagnostics}</div>
<div class="actions"><a class="compare" href="{escape(compare_link(case["id"], "A5"))}">原稿と組版を比較</a><a class="save" href="{escape(selected["image"] or '#')}"{(" hidden" if not selected["image"] else "")}>単独SVG</a></div>
<details class="source"><summary>Mermaid原稿を読む</summary><pre>{escape(source)}</pre></details></div></article>''')
    kinds = list(dict.fromkeys(case["type"] for case in manifest))
    options = "".join(f'<option value="{escape(key)}">{escape(TITLES.get(key, key))}</option>' for key in kinds)
    data = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    script = JS.replace("RC13で確認が必要だった原稿が", "RC14で確認が必要だった原稿が")
    version = report["version"]
    output.joinpath("index.html").write_text(f'''<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>読みやすさと図種の見本帳｜図組 Zugumi</title><style>{CSS}</style></head>
<body><header><a class="brand" href="../../comparison/index.html">図組 Zugumi</a><nav><a href="../../comparison/index.html">本文寸法で試す</a><a href="../../engineering/index.html">原稿を編集</a><a href="../rc14/index.html">向きと長文の見本帳</a></nav></header>
<main><div class="intro"><p class="release">Zugumi {escape(version)}</p><h1>読める文字と余白を確かめる</h1><p>クラス名の改行、ER図の説明幅、C4の境界との余白、複数の担当者のやり取りと、開発に使う図種を集めた{len(manifest)}原稿・{len(kinds)}種類の見本です。</p><p>A4とA5を切り替えて、文字寸法と図のまとまりを確認できます。本文内に収まらない場合は、その条件と診断を表示します。原稿のオプションを変えて試すには「原稿と組版を比較」を開いてください。</p><p><a href="paper-A5.pdf">A5の実寸PDF</a>　<a href="paper-A4.pdf">A4の実寸PDF</a></p></div>
<div class="controls"><label for="paper">用紙<select id="paper"><option>A5</option><option>A4</option></select></label><label for="type">図の種類<select id="type"><option value="">すべて</option>{options}</select></label><label for="search">原稿を検索<input id="search" type="search" placeholder="決済、担当者、監査…" autocomplete="off"></label></div>
<p class="count" id="count" aria-live="polite">{len(manifest)}原稿</p><div class="grid">{''.join(cards)}</div><p class="empty" id="empty" hidden>条件に合う原稿がありません。検索語や図の種類を変えてください。</p>
<div class="foot"><p>墨罫テーマ、四辺15 mmの余白、倍率100%で計測しています。図ごとの寸法・文字・診断は測定記録に残しています。実寸PDFはブラウザーの印刷経路で作成したもので、実紙の印刷確認は含みません。</p><p><a href="cases/current-chromium.json">測定記録</a></p></div></main>
<script id="records" type="application/json">{data}</script><script src="../rc10/systems/editor-font.js"></script><script>{script}</script></body></html>''')
    print(len(manifest), "manuscripts", len(kinds), "formats", output / "index.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", required=True, type=Path)
    parser.add_argument("--artwork", required=True, type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc15")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    build(args.record, args.artwork, args.baseline, args.output, args.dist)
