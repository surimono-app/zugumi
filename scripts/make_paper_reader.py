"""Build the RC14 paper-choice reader from measured outputs and author-approved orientation pairs."""

import argparse
from html import escape
import json
from pathlib import Path
from urllib.parse import urlencode

from browser_env import ROOT
from make_development_reader import TITLES, portable


def compare_link(case_id, paper):
    return "../../comparison/index.html?" + urlencode(
        {
            "sample": case_id,
            "engine": "print",
            "theme": "sumikei",
            "mode": "view",
            "focusPaper": paper,
            "view": "figure",
        }
    )


def paper_record(case_id, result, expected, artwork, output, expected_warnings=()):
    diagnostics = result.get("diagnostics", [])
    codes = {item["code"] for item in diagnostics}
    expected_codes = set(expected)
    if expected_warnings and codes == set(expected_warnings):
        state = "作者指定の配置を確認"
    elif codes and codes <= {"paper.overflow"}:
        state = "本文寸法の制約"
    elif expected_codes and codes == expected_codes:
        state = "原稿の制約"
    elif not result["ok"]:
        state = "本文に収める条件を確認"
    elif diagnostics or result.get("missing") or result.get("outside"):
        state = "配置を確認"
    else:
        state = "本文内"
    data = {
        "state": state,
        "diagnostics": [d["message"] for d in diagnostics],
        "ok": result["ok"],
        "printable": result["ok"] and not diagnostics,
        "image": None,
    }
    profile = result.get("profile") or result.get("overflowInspection", {}).get("profile") or {}
    directions = {"LR": "左から右", "RL": "右から左", "TB": "上から下", "BT": "下から上"}
    selected_direction = profile.get("selectedDirection")
    original_direction = profile.get("sourceDirection")
    if selected_direction in directions:
        selected_label = directions[selected_direction]
        if original_direction in directions and selected_direction != original_direction:
            data["orientation"] = f"向き {directions[original_direction]} → {selected_label}"
        elif profile.get("orientationPolicy") == "auto":
            suffix = "原稿の向きで本文内" if profile.get("orientationStatus") == "not-needed" else "比較後も原稿の向き"
            data["orientation"] = f"向き {selected_label}（{suffix}）"
        else:
            data["orientation"] = f"向き {selected_label}を維持"
    for key, label in (
        ("missing", "原稿と一致しない表示文字"),
        ("outside", "図の外側に出た文字"),
        ("broken", "参照先を確認できない図中要素"),
    ):
        if result.get(key):
            data["diagnostics"].append(label + "「" + "」「".join(result[key]) + "」")
    if result["ok"]:
        data["size"] = (
            f"{result['reportedWidthPt'] * 25.4 / 72:.1f} × "
            f"{result['reportedHeightPt'] * 25.4 / 72:.1f} mm"
        )
        data["font"] = f"最小文字 {result['minPt']:.1f} pt"
        source = artwork / result["svgFile"]
        target = output / "figures" / source.name
        target.write_text(portable(source.read_text()))
        data["image"] = "figures/" + target.name
    return data


CSS = """
@font-face{font-family:ZugumiProof;src:url('../rc10/systems/system-sans.woff') format('woff');font-display:swap}
:root{--ink:#24312d;--muted:#53665e;--line:#bec9c1;--green:#285847;--paper:#f3f5f0;--warning:#75501d;color-scheme:light}
*{box-sizing:border-box}code{overflow-wrap:anywhere}[hidden]{display:none!important}body{margin:0;background:var(--paper);color:var(--ink);font-family:'Zugumi Engineering Sans',ZugumiProof,'Noto Sans CJK JP',sans-serif;line-height:1.7}
a{color:var(--green);text-underline-offset:.2em}a:focus-visible,button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline:3px solid #c38b39;outline-offset:3px}
header{border-bottom:1px solid var(--line);padding:1.25rem max(1rem,calc((100vw - 1200px)/2));display:flex;align-items:center;gap:1.5rem;flex-wrap:wrap}.brand{font-size:1.6rem;font-weight:700;text-decoration:none}nav{display:flex;gap:1.25rem;flex-wrap:wrap}main{max-width:1200px;margin:0 auto;padding:2.5rem 1.25rem 4rem}h1{font-size:clamp(1.8rem,4vw,3.2rem);line-height:1.25;margin:.25rem 0 1rem;font-weight:650}h2{font-size:1.2rem;line-height:1.5;margin:0}.intro{max-width:62rem}.intro p{margin:.5rem 0}.release{font-size:.9rem;color:var(--muted)}.controls{display:grid;grid-template-columns:minmax(10rem,1fr) minmax(10rem,1fr) minmax(12rem,2fr);gap:1rem;padding:1.5rem 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line);margin:2rem 0 1rem}label{font-size:.95rem;font-weight:650}select,input{display:block;width:100%;min-width:0;margin-top:.4rem;padding:.7rem .85rem;font:inherit;font-size:1rem;border:1px solid #879c8f;border-radius:4px;background:white;color:var(--ink)}select{appearance:none;padding-right:2.5rem;background-image:linear-gradient(45deg,transparent 50%,var(--green) 50%),linear-gradient(135deg,var(--green) 50%,transparent 50%);background-position:calc(100% - 17px) 50%,calc(100% - 12px) 50%;background-size:5px 5px;background-repeat:no-repeat}.count{color:var(--muted);margin:1rem 0}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1.25rem}.card{min-width:0;background:white;border:1px solid var(--line);border-radius:5px;overflow:hidden;display:flex;flex-direction:column}.card[hidden]{display:none}.card-head{padding:1.15rem 1.15rem .5rem}.type{color:var(--muted);font-size:.875rem;margin:0 0 .2rem}.art{min-height:15rem;height:19rem;margin:.25rem 1rem .5rem;display:flex;justify-content:center;align-items:center;text-align:center;overflow:hidden}.art img{display:block;width:100%;height:100%;object-fit:contain}.art p{font-size:.95rem;max-width:22rem;color:var(--warning);margin:1rem;overflow-wrap:anywhere}.body{padding:.65rem 1.15rem 1.2rem;display:flex;flex:1;flex-direction:column;gap:.7rem}.measure{font-size:.9rem;color:var(--muted);margin:0}.body>p{margin:0}.check{font-size:.95rem}.actions{display:flex;flex-wrap:wrap;gap:.6rem 1rem;margin-top:auto;padding-top:.4rem}.actions a{font-size:.95rem}.note{border-top:1px solid var(--line);padding-top:.7rem;font-size:.9rem;color:var(--warning)}.note p{margin:.25rem 0}.source{margin-top:.25rem;font-size:.9rem}summary{cursor:pointer;color:var(--green)}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f6f3;border:1px solid var(--line);padding:.8rem;font: .85rem/1.6 ui-monospace,monospace;max-height:24rem;overflow:auto}.empty{padding:2rem;text-align:center;border:1px solid var(--line);background:white}.foot{font-size:.9rem;color:var(--muted);border-top:1px solid var(--line);margin-top:2rem;padding-top:1.3rem}.summary{display:flex;gap:1rem;flex-wrap:wrap;margin:.8rem 0;color:var(--muted)}.summary span{margin-right:.5rem}.change{font-size:.9rem}.changed{color:var(--green)}@media(max-width:980px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:620px){main{padding:1.7rem 1rem 3rem}.grid{grid-template-columns:minmax(0,1fr)}.controls{grid-template-columns:1fr 1fr}.controls label:last-child{grid-column:1/-1}.art{height:22rem}.summary{display:block}header{gap:.5rem 1.2rem}nav{font-size:.95rem}}@media print{header,.controls,.actions,.source,.count{display:none}main{padding:0}.grid{grid-template-columns:1fr 1fr}.card{break-inside:avoid}.art{height:12rem}body{background:white}.body{font-size:.8rem}}
"""
JS = """
const records = JSON.parse(document.getElementById('records').textContent);
const cards = [...document.querySelectorAll('.card')];
const paper = document.getElementById('paper');
const type = document.getElementById('type');
const search = document.getElementById('search');
const params = new URL(location.href).searchParams;
if (['A4', 'A5'].includes(params.get('paper'))) paper.value=params.get('paper');
if ([...type.options].some(o=>o.value===params.get('type'))) type.value=params.get('type');
search.value=params.get('q') || '';
function update() {
  let visible=0, fit=0, attention=0;
  const term=search.value.normalize('NFKC').toLowerCase().trim();
  for (const card of cards) {
    const record=records[card.id], selected=record.papers[paper.value];
    const show=(!type.value || record.type===type.value) && (!term || record.search.normalize('NFKC').toLowerCase().includes(term));
    card.hidden=!show;
    if (!show) continue;
    visible++;
    if (selected.state==='本文内') fit++; else attention++;
    const image=card.querySelector('img');
    const message=card.querySelector('.art p');
    image.hidden=!selected.image;message.hidden=!!selected.image;
    if (selected.image) image.src=selected.image; else image.removeAttribute('src');
    message.textContent=selected.state+'。下の診断を確認してください。';
    card.querySelector('.measure').textContent=[paper.value,selected.state,selected.size,selected.font,selected.orientation].filter(Boolean).join(' ・ ');
    const details=card.querySelector('.note');details.hidden=!selected.diagnostics.length;
    details.replaceChildren(...selected.diagnostics.map(text=>{const p=document.createElement('p');p.textContent=text;return p}));
    const anchor=card.querySelector('.compare');const url=new URL(anchor.href);url.searchParams.set('focusPaper',paper.value);anchor.href=url.href;
    const saved=card.querySelector('.save');saved.hidden=!selected.image;if(selected.image)saved.href=selected.image;
    const previous=record.baseline[paper.value];
    const change=card.querySelector('.change');
    change.hidden=!(previous && previous!=='本文内' && selected.state==='本文内');
    change.textContent=previous==='未対応の組版指定'?'この版で指定に対応し、本文内に収まりました。':'RC13で確認が必要だった原稿が本文内に収まりました。';
  }
  document.getElementById('count').textContent=visible+' 原稿を表示 ・ 本文内 '+fit+' ・ 確認事項あり '+attention;
  document.getElementById('empty').hidden=visible>0;
  const url=new URL(location.href);url.searchParams.set('paper',paper.value);
  if(type.value)url.searchParams.set('type',type.value);else url.searchParams.delete('type');
  if(search.value)url.searchParams.set('q',search.value);else url.searchParams.delete('q');
  history.replaceState(null,'',url);
}
paper.addEventListener('change',update);type.addEventListener('change',update);search.addEventListener('input',update);update();
const face=globalThis.ZugumiEngineeringFont;
if(face && typeof FontFace==='function') new FontFace('Zugumi Engineering Sans','url(data:font/woff;base64,'+face.data+')').load().then(f=>document.fonts.add(f)).catch(()=>{});
"""


def build(record, artwork, baseline, output):
    output.mkdir(parents=True, exist_ok=True)
    (output / "figures").mkdir(exist_ok=True)
    manifest = json.loads((ROOT / "fixtures/paper-cases/manifest.json").read_text())["cases"]
    measured = {c["id"]: c for c in json.loads(record.read_text())["cases"]}
    before = {c["id"]: c for c in json.loads(baseline.read_text())["cases"]} if baseline else {}
    cards, payload = [], {}
    for case in manifest:
        row = measured[case["id"]]
        records = {}
        previous = {}
        for paper, result in row["papers"].items():
            records[paper] = paper_record(
                case["id"], result, case.get("expectedDiagnostics", {}).get(paper, []), artwork, output, case.get("expectedWarnings", {}).get(paper, [])
            )
            old = before.get(case["id"], {}).get("papers", {}).get(paper)
            if old:
                previous[paper] = "未対応の組版指定" if any(d["code"] == "manuscript-option.invalid" for d in old["diagnostics"]) else "本文内" if old["ok"] and not old["diagnostics"] and not old.get("missing") and not old.get("outside") else "確認事項あり"
        selected = records["A5"]
        source = (ROOT / "fixtures/paper-cases" / (case["id"] + ".mmd")).read_text()
        payload[case["id"]] = {
            "type": case["type"],
            "title": case["title"],
            "search": " ".join([case["id"],case["title"],case["purpose"],case["check"],source]),
            "papers": records,
            "baseline": previous,
        }
        art = f'<img src="{escape(selected["image"])}" loading="lazy" alt="{escape(case["title"])}">' if selected["image"] else '<img hidden loading="lazy" alt="' + escape(case["title"]) + '">'
        diag = "".join(f"<p>{escape(text)}</p>" for text in selected["diagnostics"])
        cards.append(f'''<article class="card" id="{escape(case["id"])}">
<div class="card-head"><p class="type">{escape(TITLES[case["type"]])}</p><h2>{escape(case["title"])}</h2></div>
<div class="art">{art}<p{(" hidden" if selected["image"] else "")}>{escape(selected["state"] + "。下の診断を確認してください。")}</p></div>
<div class="body"><p class="measure">{escape(" ・ ".join(v for v in ["A5",selected["state"],selected.get("size"),selected.get("font"),selected.get("orientation")] if v))}</p>
<p>{escape(case["purpose"])}</p><p class="check">{escape(case["check"])}</p><p class="change changed" hidden></p>
<div class="note"{(" hidden" if not diag else "")}>{diag}</div>
<div class="actions"><a class="compare" href="{escape(compare_link(case["id"],"A5"))}">原稿と組版を比較</a><a class="save" href="{escape(selected["image"] or '#')}"{(" hidden" if not selected["image"] else "")}>単独SVG</a></div>
<details class="source"><summary>Mermaid原稿を読む</summary><pre>{escape(source)}</pre></details></div></article>''')
    options = "".join(f'<option value="{escape(key)}">{escape(title)}</option>' for key,title in TITLES.items() if any(c["type"]==key for c in manifest))
    version=json.loads((ROOT / "package.json").read_text())["version"]
    data=json.dumps(payload,ensure_ascii=False).replace('<','\\u003c')
    output.joinpath("index.html").write_text(f'''<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>向きと長文の見本帳｜図組 Zugumi</title><style>{CSS}</style></head>
<body><header><a class="brand" href="../../comparison/index.html">図組 Zugumi</a><nav><a href="../../comparison/index.html">本文寸法で試す</a><a href="../../engineering/index.html">原稿を編集</a><a href="../rc13/index.html">これまでの開発図</a></nav></header>
<main><div class="intro"><p class="release">Zugumi {escape(version)}</p><h1>向きと長文を紙面で確かめる</h1><p>長い識別子、横方向の指定、複数の参加者、C4の長い接続名を含む{len(manifest)}原稿です。「指定方向を維持」と「向きの比較を許可」を同じ内容で見比べられます。</p><p>この見本帳では、原稿の <code>%% zugumi: orientation=auto</code> により向きの比較を許可しています。既定は原稿の方向を保持します。同じ原稿を編集して試すには「原稿と組版を比較」を開いてください。</p><p><a href="paper-A5.pdf">A5の実寸PDF</a>　<a href="paper-A4.pdf">A4の実寸PDF</a></p></div>
<div class="controls"><label for="paper">用紙<select id="paper"><option>A5</option><option>A4</option></select></label><label for="type">図の種類<select id="type"><option value="">すべて</option>{options}</select></label><label for="search">原稿を検索<input id="search" type="search" placeholder="向き、決済、C4…" autocomplete="off"></label></div>
<p class="count" id="count" aria-live="polite">{len(manifest)}原稿</p><div class="grid">{''.join(cards)}</div><p class="empty" id="empty" hidden>条件に合う原稿がありません。検索語や図の種類を変えてください。</p>
<div class="foot"><p>墨罫テーマ、四辺15 mmの余白、倍率100%で計測しています。紙面の幅と高さ、最小の文字寸法、文字や矢印の欠落を確認し、適用できない条件は各原稿に表示します。</p><p><a href="cases/current-chromium.json">測定記録</a></p></div></main>
<script id="records" type="application/json">{data}</script><script src="../rc10/systems/editor-font.js"></script><script>{JS}</script></body></html>''')
    print(len(manifest),"manuscripts",len({case["type"] for case in manifest}),"formats",output / "index.html")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record",required=True,type=Path)
    parser.add_argument("--artwork",required=True,type=Path)
    parser.add_argument("--baseline",type=Path)
    parser.add_argument("--output",type=Path,default=ROOT / "evidence/rc14")
    args=parser.parse_args()
    build(args.record,args.artwork,args.baseline,args.output)
