"""Produce a single offline viewer containing the verified generated Mermaid sources and public SVGs."""

import argparse
import base64
import hashlib
import json
import re
import subprocess
from collections import Counter
from html import escape
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from browser_env import PIN, ROOT, browser_session, clean_consumer, render, write_json
from fontTools import subset
from fontTools.ttLib import TTFont
from generate_route_manuscripts import MOTIFS, SEED, cases

OUT = ROOT / "evidence/rc6"
MOTIF_NAMES = {
    "returns": "原稿の査読・差し戻し",
    "self-and-return": "受付と再検査",
    "parallel": "受注・支払・発送",
    "fork-and-join": "観測試料の測定",
    "disconnected": "機材貸出と写真公開",
    "two-to-two": "路線の運行",
    "nested-exit": "取材・編集・配布",
    "cross-frames": "製造と検査",
    "bypass": "見積りと契約",
    "local-direction": "音声と写真の制作",
}
DIRECTION_NAMES = {
    "TB": "上から下",
    "BT": "下から上",
    "LR": "左から右",
    "RL": "右から左",
}
THEME_NAMES = {
    "sumikei": "墨罫",
    "shoseki": "書籍",
    "chohyo": "帳票",
    "aizuri": "藍摺",
    "wakaba": "若葉",
    "benigara": "弁柄",
    "senmei": "鮮明",
}


def sha(data):
    return hashlib.sha256(
        data if isinstance(data, bytes) else data.encode()
    ).hexdigest()


def canonical(svg):
    # Caller-specific generated IDs provide isolation. All geometry, labels,
    # paint, internal references and order remain part of the comparison.
    return re.sub(r"zg-[a-zA-Z0-9]+-\d+-", "zg-session-", svg)


def svg_asset(svg, paper, mode):
    root = ET.fromstring(svg)
    width, height = (
        float(root.attrib[k].removesuffix("pt")) * 25.4 / 72
        for k in ("width", "height")
    )
    return {
        "paper": paper,
        "mode": mode,
        "widthMm": round(width, 3),
        "heightMm": round(height, 3),
        "svg": svg,
        "sha256": sha(svg),
    }


def render_assets(page, case, prior, out):
    fits = prior["rc6"]["fits"]
    original = render(page, case.source, "print", case.theme, case.paper, mode="proof")
    requested = (
        original
        if fits
        else render(
            page,
            case.source,
            "print",
            case.theme,
            case.paper,
            mode="view",
            allowOverflow=True,
        )
    )
    assert original["ok"] == fits and requested["ok"] and requested["fits"] == fits
    assert requested["source"] == case.source and requested["engine"] == "print"
    assert (
        max(
            abs(requested["viewBox"][i] - prior["rc6"][k])
            for i, k in [(2, "widthPx"), (3, "heightPx")]
        )
        < 0.01
    )
    assets = [svg_asset(requested["svg"], case.paper, "proof" if fits else "view")]
    if not fits:
        assert case.paper == "A5" and [d["code"] for d in original["diagnostics"]] == [
            "paper.overflow"
        ]
        alt = render(page, case.source, "print", case.theme, "A4", mode="proof")
        shipped = (out / "a4-proofs" / (case.key + ".svg")).read_text()
        assert (
            alt["ok"] and alt["fits"] and canonical(alt["svg"]) == canonical(shipped)
        ), (case.key, "A4 proof differs")
        assets.append(svg_asset(shipped, "A4", "proof"))
    return assets


def verify_svg_contents(case, assets):
    for asset in assets:
        svg = ET.fromstring(asset["svg"])
        assert {
            e.get("data-node") for e in svg.iter() if "data-node" in e.attrib
        } == set(case.labels)
        assert sum("data-edge" in e.attrib for e in svg.iter()) == len(case.edges)
        for node, label in case.labels.items():
            group = svg.find(f".//*[@data-node='{node}']")
            assert (
                "".join(
                    t.text or ""
                    for t in group.iter("{http://www.w3.org/2000/svg}tspan")
                )
                == label
            )


def build_rows(out):
    evidence = json.loads((out / "generated-chromium.json").read_text())
    core = sha((ROOT / "dist/zugumi.js").read_bytes())
    assert evidence["versions"]["rc6"]["bundleSHA256"] == core
    assert set(MOTIF_NAMES) == {motif[0] for motif in MOTIFS}
    previous = {r["case"]: r for r in evidence["rows"]}
    artwork = []
    receipt = []
    titles = set()
    with (
        browser_session(strict=True, engine="chromium") as (context, env, requests),
        clean_consumer(context) as page,
    ):
        for case in cases():
            prior = previous[case.key]
            assert prior["sourceSHA256"] == sha(case.source)
            assert (
                prior["theme"] == case.theme
                and prior["paper"] == case.paper
                and prior["rc6"]["ok"]
            )
            assets = render_assets(page, case, prior, out)
            verify_svg_contents(case, assets)
            row = {
                "id": case.key,
                "motif": case.motif,
                "direction": case.direction,
                "theme": case.theme,
                "paper": case.paper,
                "fits": prior["rc6"]["fits"],
                "source": case.source,
                "sourceSHA256": prior["sourceSHA256"],
                "assets": assets,
            }
            artwork.append(row)
            receipt.append(
                {k: v for k, v in row.items() if k not in ("source", "assets")}
                | {
                    "assets": [
                        {k: v for k, v in a.items() if k != "svg"} for a in assets
                    ]
                }
            )
            titles.add(case.key)
        assert not requests
    assert (
        len(titles) == len(previous) == 480
        and len(artwork) == len(titles)
        and set(previous) == titles
    )
    return artwork, receipt, core, env["chromium"]


def font_resources(strings):
    # Embed locally generated subsets of the same two pinned Japanese font faces
    # used to measure every SVG. No recipient system fonts or network are needed.
    points = {ord(c) for c in strings if ord(c) >= 32}
    face_css = []
    hashes = {}
    for family, expected in PIN["fonts"].items():
        path = Path(
            subprocess.check_output(["fc-match", "-f", "%{file}", family], text=True)
        )
        assert sha(path.read_bytes()) == expected
        font = TTFont(path, fontNumber=0, recalcTimestamp=False)
        points_for_face = {p for p in points if p != 0xFEFF}
        missing = points_for_face - font.getBestCmap().keys()
        assert not missing, (family, sorted(missing))
        opts = subset.Options()
        opts.name_IDs = ["*"]
        opts.name_languages = ["*"]
        opts.layout_features = ["*"]
        opts.notdef_outline = True
        cut = subset.Subsetter(options=opts)
        cut.populate(unicodes=points_for_face)
        cut.subset(font)
        font.flavor = "woff"
        stream = BytesIO()
        font.save(stream)
        font.close()
        binary = stream.getvalue()
        hashes[family] = sha(binary)
        encoded = base64.b64encode(binary).decode()
        face_css.append(
            f'@font-face{{font-family:"{family}";src:url(data:font/woff;base64,{encoded}) format("woff");font-weight:100 900;font-display:block}}'
        )
    return "".join(face_css), hashes


CSS = """
:root{color-scheme:light;--ink:#18352f;--dim:#4d635b;--accent:#145b48;--line:#c7d0c4;--paper:#fff;--base:#f3f4ed}
*{box-sizing:border-box}body{margin:0;background:var(--base);color:var(--ink);font:15px/1.6 "Noto Sans CJK JP",sans-serif}button,input,select{font:inherit;color:inherit}
main{max-width:1450px;margin:auto;padding:30px clamp(16px,3vw,50px) 35px}h1,h2,h3,p{margin:0}
h1,h2{font-family:"Noto Serif CJK JP",serif;font-weight:600}h1{font-size:clamp(28px,3.2vw,46px);line-height:1.3}.head{padding-bottom:16px;border-bottom:2px solid var(--accent)}.head p{margin-top:7px;color:var(--dim)}
.filters{display:grid;grid-template-columns:2.35fr 1.25fr 1fr 1.15fr;gap:12px;margin:18px 0}
label{display:grid;gap:3px;color:var(--dim);font-size:13px}input,select,button,.save{border:1px solid #90a294;border-radius:4px;background:white}input,select{width:100%;min-width:0;padding:7px 10px;min-height:40px;font-size:15px}button,.save{cursor:pointer}
.layout{display:grid;grid-template-columns:minmax(230px,320px) minmax(0,1fr);gap:clamp(15px,2vw,30px);align-items:start}
.index,.sheet{background:var(--paper);border:1px solid var(--line);min-width:0}.indexHead,.pagebar{padding:10px 13px;display:flex;align-items:center;justify-content:space-between;gap:6px}.indexHead{background:#e5ebe0;font-size:14px}
#list{display:grid}.item{border:none;border-top:1px solid #d6dfd1;border-radius:0;text-align:left;padding:6px 13px;line-height:1.45;background:#fff}.item:hover{background:#f1f6ef}.item[aria-current=true]{background:#e2efe5;box-shadow:inset 4px 0 var(--accent)}.item strong{display:block;font-weight:550}.item small{display:block;font-size:11px;color:var(--dim);overflow-wrap:anywhere}.pagebar{border-top:1px solid var(--line);font-size:12px}.pagebar button{padding:3px 9px}.pagebar button:disabled{opacity:.42}
.sheetHead{padding:17px 20px 13px}.sheetHead h2{font-size:clamp(22px,2.4vw,32px)}.identifier{font-size:12px;color:var(--dim);overflow-wrap:anywhere}.recipe{display:flex;gap:6px 18px;flex-wrap:wrap;font-size:14px;margin-top:7px}
.tools{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;padding:9px 17px;border-block:1px solid var(--line);background:#f7f8f3}.tools label{display:flex;align-items:center;gap:6px}.tools select{width:auto;min-height:30px;padding:3px 8px;font-size:13px}.save{display:inline-block;background:var(--accent);color:white;text-decoration:none;padding:5px 11px;border-color:var(--accent);font-size:13px}
.drawing{min-height:200px;padding:18px;display:flex;justify-content:center;align-items:flex-start;overflow:auto}.drawing svg{display:block;width:100%;max-width:100%;height:auto;max-height:580px;flex:none}.drawing.zoom{justify-content:flex-start}.drawing.zoom svg{width:auto;max-width:none;max-height:none}
.measure{padding:0 18px 12px;color:var(--dim);font-size:12px}details.source{border-top:1px solid var(--line);padding:10px 18px 15px}summary{cursor:pointer}.source pre{white-space:pre;overflow:auto;max-height:46vh;background:#f4f5f0;padding:12px;margin:8px 0 0;font:13px/1.65 "Noto Sans CJK JP",sans-serif;tab-size:4}
.license{margin-top:24px;font-size:12px;color:var(--dim)}.license pre{white-space:pre-wrap;overflow-wrap:anywhere}button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible,a:focus-visible{outline:3px solid #bd662c;outline-offset:2px}[hidden]{display:none!important}
@media(max-width:780px){main{padding-top:16px}.filters{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}.layout{display:flex;flex-direction:column;gap:10px}.index,.sheet{width:100%}#list{max-height:177px;overflow:auto}.drawing{padding:8px}.sheetHead{padding:12px}.pagebar{padding:7px 10px}}
"""

JS = r"""
(() => {
  "use strict";
  const element = (id) => document.getElementById(id);
  const catalogue = JSON.parse(element("catalogue").textContent);
  const documentsById = new Map(catalogue.rows.map((record) => [record.id, record]));
  const pageSize = 10;
  let matches = [];
  let selected = null;
  let pageIndex = 0;
  let artworkIndex = 0;
  let downloadUrl = null;

  function addOption(select, value, label) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    select.append(option);
  }

  for (const [id, label] of Object.entries(catalogue.motifs)) {
    addOption(element("motif"), id, label);
  }
  for (const [direction, label] of Object.entries(catalogue.directions)) {
    addOption(element("direction"), direction, label);
  }

  function paperStatus(record) {
    return record.fits ? record.paper + "で原寸収容" : "A5で超過・A4で原寸収容";
  }

  function searchable(value) {
    return value.normalize("NFKC").toLocaleLowerCase("ja");
  }

  const searchIndex = new Map(catalogue.rows.map((record) => {
    const terms = [
      record.id, catalogue.motifs[record.motif], catalogue.directions[record.direction],
      catalogue.themes[record.theme], record.paper, paperStatus(record), record.source
    ];
    return [record.id, searchable(terms.join(" "))];
  }));

  function displayArtwork() {
    if (!selected) return;
    const asset = selected.assets[artworkIndex];
    const parsed = new DOMParser().parseFromString(asset.svg, "image/svg+xml");
    const art = element("art");
    art.replaceChildren(document.importNode(parsed.documentElement, true));
    art.classList.toggle("zoom", element("zoom").checked);
    art.dataset.case = selected.id;
    art.dataset.asset = String(artworkIndex);
    const kind = asset.mode === "proof" ? "校正図" : "紙面を超えた部分を含む閲覧図";
    const dimensions = asset.widthMm.toFixed(1) + " × " + asset.heightMm.toFixed(1);
    element("measure").textContent = kind + "　" + dimensions + " mm（原寸）";
  }

  function setDownload(record) {
    if (downloadUrl) URL.revokeObjectURL(downloadUrl);
    downloadUrl = null;
    const link = element("save");
    if (!record) {
      link.removeAttribute("href");
      return;
    }
    const file = new Blob([record.source], { type: "text/plain;charset=utf-8" });
    downloadUrl = URL.createObjectURL(file);
    link.href = downloadUrl;
    link.download = record.id + ".mmd";
  }

  function displayRecord(record) {
    selected = record;
    artworkIndex = 0;
    element("detail").hidden = !record;
    setDownload(record);
    if (!record) {
      element("art").replaceChildren();
      element("source").textContent = "";
      return;
    }

    element("title").textContent = catalogue.motifs[record.motif];
    element("identifier").textContent = record.id;
    element("directionLabel").textContent = record.direction + "　" + catalogue.directions[record.direction];
    element("themeLabel").textContent = catalogue.themes[record.theme];
    element("fitLabel").textContent = paperStatus(record);
    element("source").textContent = record.source;
    const selector = element("view");
    selector.replaceChildren();
    record.assets.forEach((asset, index) => {
      const kind = asset.mode === "proof" ? "校正図" : "閲覧図（全体）";
      addOption(selector, String(index), asset.paper + " " + kind);
    });
    element("viewLabel").hidden = record.assets.length <= 1;
    element("zoom").checked = false;
    displayArtwork();
  }

  function listButton(record) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "item";
    button.dataset.case = record.id;
    button.setAttribute("aria-current", String(selected === record));
    const title = document.createElement("strong");
    title.textContent = catalogue.motifs[record.motif];
    const note = document.createElement("small");
    note.textContent = record.id + "　／　" + catalogue.themes[record.theme] + "　" + record.paper;
    button.append(title, note);
    button.addEventListener("click", () => selectRecord(record));
    return button;
  }

  function displayResults() {
    const pageCount = Math.ceil(matches.length / pageSize);
    const first = pageIndex * pageSize;
    const shown = matches.slice(first, first + pageSize);
    element("list").replaceChildren(...shown.map(listButton));
    element("count").textContent = matches.length + " / " + catalogue.rows.length + " 件";
    element("position").textContent = pageCount ? (pageIndex + 1) + " / " + pageCount : "0 / 0";
    element("previous").disabled = pageIndex <= 0;
    element("next").disabled = pageIndex + 1 >= pageCount;
    element("none").hidden = matches.length > 0;
  }

  function selectRecord(record, updateAddress = true) {
    displayRecord(record);
    displayResults();
    if (!record || !updateAddress) return;
    const hash = "#" + encodeURIComponent(record.id);
    if (hash === location.hash) return;
    try {
      history.replaceState(null, "", hash);
    } catch {
      location.replace(hash);
    }
  }

  function applyFilters(preferredId) {
    const terms = searchable(element("query").value.trim()).split(/\s+/).filter(Boolean);
    const motif = element("motif").value;
    const direction = element("direction").value;
    const fit = element("fit").value;
    matches = catalogue.rows.filter((record) =>
      (!motif || record.motif === motif) &&
      (!direction || record.direction === direction) &&
      (!fit || record.fits === (fit === "yes")) &&
      terms.every((term) => searchIndex.get(record.id).includes(term))
    );
    const preferred = documentsById.get(preferredId) || selected;
    const next = matches.includes(preferred) ? preferred : matches[0];
    pageIndex = next ? Math.floor(matches.indexOf(next) / pageSize) : 0;
    // Searching can select hundreds of documents. Only explicit selections
    // update the deep link, keeping local-file history within browser limits.
    selectRecord(next, false);
  }

  function changePage(delta) {
    pageIndex += delta;
    selectRecord(matches[pageIndex * pageSize]);
  }

  for (const id of ["motif", "direction", "fit"]) {
    element(id).addEventListener("change", () => applyFilters());
  }
  element("query").addEventListener("input", () => applyFilters());
  element("previous").addEventListener("click", () => changePage(-1));
  element("next").addEventListener("click", () => changePage(1));
  element("view").addEventListener("change", (event) => {
    artworkIndex = Number(event.currentTarget.value);
    displayArtwork();
  });
  element("zoom").addEventListener("change", (event) => {
    element("art").classList.toggle("zoom", event.currentTarget.checked);
  });
  applyFilters(location.hash.slice(1));
})();
"""

BODY = """<main>
<header class="head"><h1>生成原稿の見本帳</h1><p>480本のMermaid原稿を印刷向け方式で組版しました。用途や向きから選び、図と原文を見比べられます。</p></header>
<div class="filters">
<label>原稿を検索<input id="query" type="search" placeholder="ラベル・用途・原稿ID" autocomplete="off"></label>
<label>用途<select id="motif"><option value="">すべての用途</option></select></label>
<label>図の向き<select id="direction"><option value="">すべての向き</option></select></label>
<label>原寸での収容<select id="fit"><option value="">すべての結果</option><option value="yes">指定判型に収容</option><option value="no">A5で超過・A4に収容</option></select></label>
</div>
<div class="layout"><section class="index" aria-label="検索結果"><div class="indexHead"><strong>原稿一覧</strong><span id="count" aria-live="polite"></span></div><div id="list"></div><p id="none" hidden style="padding:12px">条件に合う原稿はありません。</p><div class="pagebar"><button id="previous">前の10件</button><span id="position"></span><button id="next">次の10件</button></div></section>
<section id="detail" class="sheet" aria-label="選択した原稿">
<div class="sheetHead"><p class="identifier" id="identifier"></p><h2 id="title"></h2><div class="recipe"><span id="directionLabel"></span><span id="themeLabel"></span><span id="fitLabel"></span></div></div>
<div class="tools"><label id="viewLabel">判型と用途<select id="view"></select></label><label><input type="checkbox" id="zoom" style="width:auto;min-height:auto">図を元の表示倍率で見る</label><a class="save" id="save" download>原稿を保存（.mmd）</a></div>
<div class="drawing" id="art"></div><p id="measure" class="measure"></p>
<details class="source"><summary>Mermaid原文を表示</summary><pre id="source"></pre></details></section></div>
</main>"""


def assemble(out, rows, receipt, core, version):
    db = {
        "motifs": MOTIF_NAMES,
        "directions": DIRECTION_NAMES,
        "themes": THEME_NAMES,
        "rows": rows,
    }
    # A <script type="application/json"> is inert; escaping '<' also prevents a
    # future literal closing tag within an authored text from terminating it.
    payload = json.dumps(db, separators=(",", ":"), ensure_ascii=False).replace(
        "<", "\\u003c"
    )
    license_text = (ROOT / "licenses/preview-fonts-OFL.txt").read_text()
    strings = (
        BODY
        + JS
        + "使用書体のライセンス 図組 生成原稿の見本帳"
        + license_text
        + "".join(MOTIF_NAMES.values())
        + "".join(DIRECTION_NAMES.values())
        + "".join(THEME_NAMES.values())
        + "".join(row["source"] for row in rows)
    )
    fonts, font_sha = font_resources(strings)
    csp = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; img-src data:; connect-src 'none'; object-src 'none'; base-uri 'none'"
    html = (
        '<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="'
        + csp
        + '"><title>図組 | 生成原稿の見本帳</title><style>'
        + fonts
        + CSS
        + "</style></head><body>"
        + BODY.removesuffix("</main>")
        + '<footer class="license"><details><summary>使用書体のライセンス</summary><pre>'
        + escape(license_text)
        + '</pre></details></footer></main><script id="catalogue" type="application/json">'
        + payload
        + "</script><script>"
        + JS
        + "</script></body></html>"
    )
    out.mkdir(parents=True, exist_ok=True)
    dest = out / "generated-gallery.html"
    dest.write_text(html)
    origins = json.loads((OUT / "generated-chromium.json").read_text())
    result = {
        "coreSHA256": core,
        "sourceConfigurationSHA256": origins["sourceConfigurationSHA256"],
        "seed": SEED,
        "generationBrowser": version,
        "documents": len(rows),
        "artworks": sum(len(r["assets"]) for r in rows),
        "fitAtAssignedPaper": sum(r["fits"] for r in rows),
        "a5OverflowA4Fits": [r["id"] for r in rows if not r["fits"]],
        "motifs": dict(Counter(r["motif"] for r in rows)),
        "directions": dict(Counter(r["direction"] for r in rows)),
        "embeddedFontSHA256": font_sha,
        "htmlSHA256": sha(dest.read_bytes()),
        "htmlBytes": dest.stat().st_size,
        "externalRequests": 0,
        "rows": receipt,
    }
    write_json(out / "generated-gallery.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    options = parser.parse_args()
    summary = assemble(options.output_dir, *build_rows(OUT))
    print(
        summary["documents"],
        "原稿",
        summary["artworks"],
        "図",
        summary["htmlBytes"],
        "bytes",
    )
