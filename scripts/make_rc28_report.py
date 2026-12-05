"""Build the English RC28 review and exact-size A4/A5 proof PDFs.

The HTML can be prepared without starting a browser. Add --pdf only after the
serial acceptance run finishes. Every input is bound to the current core and
every printed drawing is the measured SVG with embedded Japanese fonts.
"""

import argparse
from base64 import b64encode
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

import fitz

from browser_env import ROOT, browser_session, write_json
from make_development_reader import family_subset, portable
from print_layout_specimens import PAPER


BASELINE_CORE = "46dee54dacdc7c08b9809104c1d0a89736cec49dab57f4db77772fe51e3362ef"
CASES = [
    ("seq-self-active-short", "Self messages beside an activation", "A5",
     "The recovered loop caption no longer leaves a large empty band. The reply label clears the activation without reducing its type size."),
    ("seq-height-self-message", "Nested frames and self messages", "A5",
     "Message labels use the available lane width. The nested branches, self curves, activation spans and event order remain intact."),
    ("seq-height-self-markers", "Termination and asynchronous markers", "A5",
     "Self-message marker shapes and directions are preserved while labels gain clear space."),
    ("seq-height-par-branches", "Parallel branch captions", "A5",
     "Parallel branches retain their order and captions. Message placement uses spare lane width when a verified plan is available."),
    ("seq-caption-alt-six", "Recovered alternative captions", "A5",
     "Excessive space left after caption reflow is removed. Ordinary event spacing and the original condition text are retained."),
    ("seq-lane-nested-control", "Nested caption bands", "A4",
     "The same measured-band rule also removes excess caption space in a larger paper layout; it does not depend on a manuscript ID."),
    ("seq-self-tight-control", "Tight control: existing limitation", "A5",
     "This layout has no safe width redistribution. Its existing label contact remains visible; RC28 does not claim to resolve this control."),
    ("state-fit-unbroken-lr", "Unbroken identifier: paper limit", "A5",
     "A long identifier fits the A4 specimen but exceeds the accepted A5 body width. The A5 proof contains the recorded diagnostic instead of a scaled or clipped drawing."),
]


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def data_url(contents, mime):
    if isinstance(contents, str):
        contents = contents.encode()
    return "data:" + mime + ";base64," + b64encode(contents).decode()


def load_evidence(output):
    core = digest(ROOT / "dist/zugumi.js")
    assert read(ROOT / "package.json")["version"] == "0.1.0-rc.28"
    records, comparisons, focused, inputs = {}, {}, {}, {}
    for engine in ("chromium", "webkit"):
        before_path = ROOT / f"evidence/rc27/development-{engine}.json"
        after_path = output / f"development-{engine}.json"
        comparison_path = output / f"catalogue-comparison-{engine}.json"
        before, after, comparison = read(before_path), read(after_path), read(comparison_path)
        assert before["coreSHA256"] == BASELINE_CORE
        assert after["coreSHA256"] == core and after["version"] == "0.1.0-rc.28"
        assert comparison["passed"] and comparison["comparable"]
        assert comparison["before"]["coreSHA256"] == BASELINE_CORE and comparison["after"]["coreSHA256"] == core
        assert comparison["recordSHA256"] == {"before": digest(before_path), "after": digest(after_path)}
        assert not comparison["regressions"] and not comparison["validationErrors"]
        assert not after["pageErrors"] and not after["externalRequests"]
        records[engine] = {"before": {c["id"]: c for c in before["cases"]}, "after": {c["id"]: c for c in after["cases"]}}
        comparisons[engine] = comparison
        inputs[str(comparison_path.relative_to(ROOT))] = digest(comparison_path)
        focused[engine] = {}
        for kind, path in (
            ("height", output / f"caption-whitespace/{engine}/caption-whitespace-{engine}.json"),
            ("message", output / f"sequence-message-columns/{engine}/message-columns-{engine}.json"),
        ):
            receipt = read(path)
            assert receipt["passed"] and receipt["coreSHA256"] == core
            assert receipt["baselineCoreSHA256"] == BASELINE_CORE
            assert receipt["pageErrors"] == receipt["externalRequests"] == []
            source_hashes = receipt["sourceSHA256"]
            if isinstance(source_hashes, str):
                source_hashes = {"src/native-sequence-height.ts": source_hashes}
            assert all(digest(ROOT / name) == checksum for name, checksum in source_hashes.items())
            focused[engine][kind] = receipt
            inputs[str(path.relative_to(ROOT))] = digest(path)
    return core, records, comparisons, focused, inputs


def assets(output, records):
    directory = output / "figures"
    directory.mkdir(exist_ok=True)
    selected = {}
    for case_id, title, _, note in CASES:
        current = records["chromium"]["after"][case_id]
        source = (ROOT / current["path"]).read_text()
        assert digest(ROOT / current["path"]) == current["sourceSHA256"]
        item = {"id": case_id, "title": title, "note": note, "sourcePath": current["path"],
                "sourceSHA256": current["sourceSHA256"], "source": source, "papers": {}}
        for paper in ("A4", "A5"):
            item["papers"][paper] = {}
            for phase, release in (("before", "rc27"), ("after", "rc28")):
                row = records["chromium"][phase][case_id]
                assert row["sourceSHA256"] == item["sourceSHA256"]
                observation = row["papers"][paper]
                value = {key: observation.get(key) for key in ("ok", "fits", "minPt", "widthPt", "heightPt", "diagnostics")}
                if observation["ok"] and not observation["diagnostics"]:
                    original = ROOT / f"evidence/{release}/development-svg-chromium" / observation["svgFile"]
                    assert digest(original) == observation["svgSHA256"]
                    filename = f"{case_id}-{paper}-{phase}.svg"
                    target = directory / filename
                    target.write_text(portable(original.read_text()))
                    value.update(file="figures/" + filename, rawSvgSHA256=digest(original), svgSHA256=digest(target))
                item["papers"][paper][phase] = value
        selected[case_id] = item
    return selected


def figure(output, row, label):
    if "file" not in row:
        codes = ", ".join(d["code"] for d in row["diagnostics"])
        return '<div class="diagnostic"><strong>No proof drawing</strong><p>' + escape(codes) + '</p><p>The recorded condition is outside the accepted paper layout.</p></div>'
    svg = (output / row["file"]).read_bytes()
    return f'<a class="art" href="{escape(row["file"])}"><img alt="{escape(label)}" src="{data_url(svg, "image/svg+xml")}"></a>'


def metric(row):
    if not row["ok"]:
        return "Diagnostic; no proof drawing"
    return f'{row["widthPt"]:.2f} × {row["heightPt"]:.2f} pt · minimum {row["minPt"]:.3f} pt'


def font_css(text):
    chars = "".join(sorted(c for c in set(text) if c.isprintable()))
    data = family_subset("Noto Sans CJK JP", chars)
    return '@font-face{font-family:ReportJP;src:url(data:font/woff;base64,' + data + ') format("woff");font-weight:100 900}'


STYLE = """
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#f5f4ef;color:#23332e;font:16px/1.65 ReportJP,'Noto Sans CJK JP',sans-serif}a{color:#175b4d;text-underline-offset:3px}main{max-width:1160px;margin:auto;padding:42px 28px 64px}h1,h2,h3,p{margin:0 0 16px}h1{font-size:clamp(32px,5vw,56px);line-height:1.16;letter-spacing:-.035em;max-width:900px}h2{font-size:27px;line-height:1.3}h3{font-size:21px;line-height:1.4}.eyebrow{font-size:13px;letter-spacing:.16em;text-transform:uppercase;color:#527267;font-weight:700}.intro{max-width:850px;font-size:19px;color:#4d6058}.actions{display:flex;flex-wrap:wrap;gap:12px;margin:26px 0 32px}.actions a{display:inline-block;padding:10px 17px;border:1px solid #90aca0;border-radius:7px;background:#fff;text-decoration:none;font-size:14px}.actions a:first-child{background:#215c4d;color:white;border-color:#215c4d}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:30px 0 46px}.stat{background:#e9eee7;border-radius:8px;padding:20px}.stat b{display:block;font-size:32px;line-height:1.25}.stat span{font-size:13px;color:#506359}.section{border-top:1px solid #cbd4ca;padding-top:32px;margin-top:36px}.case{background:#fff;border:1px solid #d5ddd4;border-radius:10px;padding:25px;margin-top:24px}.case .note{max-width:870px;color:#526359}.pair{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:20px}.panel{padding:16px;background:#fafbf8;border:1px solid #e0e5dd;border-radius:7px;min-width:0}.panel h4{margin:0 0 4px;font-size:15px}.panel small{display:block;color:#5a6b62;font-size:12px;margin-bottom:15px}.art{display:block;background:white;text-align:center;overflow:auto}.art img{display:block;max-width:100%;height:auto;margin:auto}.diagnostic{min-height:185px;padding:28px 20px;border-left:3px solid #a16c2c;background:#fbf5e9;font-size:14px}.source{font-size:12px;overflow-wrap:anywhere;margin:15px 0 0}.source a{margin-right:18px}.callout{padding:19px 22px;background:#f8f0dd;border-left:4px solid #9b742f;margin:20px 0}.callout p:last-child{margin:0}table{width:100%;border-collapse:collapse;font-size:13px;margin:18px 0}th,td{text-align:left;border-bottom:1px solid #dce2d9;padding:10px 12px;vertical-align:top}th{font-weight:700;background:#edf1e9}.table-wrap{overflow:auto}code,pre{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}pre{padding:18px;background:#eaf0e7;overflow:auto;font-size:12px;line-height:1.7;border-radius:6px}.hash{overflow-wrap:anywhere;font-size:11px}.muted{color:#607168;font-size:13px}details{margin-top:18px}summary{cursor:pointer;font-weight:600}ul{padding-left:22px}.footer{margin-top:42px;font-size:12px;color:#5f7167}@media(max-width:720px){main{padding:28px 17px}.pair,.stats{grid-template-columns:1fr}.case{padding:17px}h2{font-size:23px}}
"""


def make_html(output, core, selected, comparisons, focused):
    chromium = comparisons["chromium"]
    stats = [
        (str(chromium["counts"]["sharedDocuments"]), "unchanged manuscripts compared in each browser"),
        (str(chromium["counts"]["sharedConditions"] * 2), "paper conditions across Chromium and WebKit"),
        (str(len(chromium["heightImprovements"])), "shorter layouts in the Chromium catalogue"),
    ]
    cards = []
    for index, (case_id, title, paper, note) in enumerate(CASES, 1):
        item = selected[case_id]
        pair = item["papers"][paper]
        panels = ''.join(f'<div class="panel"><h4>{label}</h4><small>{metric(pair[phase])}</small>{figure(output, pair[phase], title + " " + label)}</div>' for phase, label in (("before", "RC27 / before"), ("after", "RC28 / after")))
        source_url = data_url(item["source"], "text/plain;charset=utf-8")
        cards.append(f'<article class="case" id="{case_id}"><p class="eyebrow">{index:02} / {paper}</p><h3>{title}</h3><p class="note">{note}</p><div class="pair">{panels}</div><p class="source"><a href="{source_url}" download="{case_id}.mmd">Download manuscript</a><code>{escape(item["sourcePath"])}</code></p></article>')
    rows = []
    for engine in ("chromium", "webkit"):
        report = comparisons[engine]
        height, message = focused[engine]["height"], focused[engine]["message"]
        rows.append(f'<tr><th>{engine.title()}</th><td>{report["counts"]["sharedConditions"]}</td><td>{len(report["regressions"])}</td><td>{len(report["heightImprovements"])}</td><td>{len(report["newPasses"])}</td><td>{report["counts"]["retainedDiagnosticConditions"]}</td></tr>')
        assert len(height["cases"]) and len(message["controls"])
    message = focused["chromium"]["message"]
    contacts = [(key, value) for key, value in message["product"].items() if key.endswith("-auto-None")]
    contact_rows = ''.join(f'<tr><td><code>{escape(key.removesuffix("-auto-None"))}</code></td><td>{escape(", ".join(value["before"]["contactLabels"]) or "None")}</td><td>{escape(", ".join(value["after"]["contactLabels"]) or "None")}</td></tr>' for key, value in contacts)
    active = selected["seq-self-active-short"]["papers"]["A5"]
    saved = active["before"]["heightPt"] - active["after"]["heightPt"]
    body = f'''<main><p class="eyebrow">Zugumi / 0.1.0-rc.28 / engineering review</p><h1>Clearer sequence diagrams on paper.</h1>
<p class="intro">RC28 removes excessive space left after caption reflow and uses spare participant-lane width to clear message labels. The recorded catalogue comparison found no new regressions in either browser; existing limitations remain visible below.</p>
<nav class="actions"><a href="../../examples/browser.html">Open offline playground</a><a href="proof-A4.pdf">A4 physical proof</a><a href="proof-A5.pdf">A5 physical proof</a><a href="https://github.com/surimono-app/zugumi">Source repository</a></nav>
<div class="stats">{''.join(f'<div class="stat"><b>{value}</b><span>{label}</span></div>' for value, label in stats)}</div>
<section><h2>Less empty space, the same type size</h2><p>The active self-message example is {saved * 25.4 / 72:.2f} mm shorter on A5 ({saved / active["before"]["heightPt"] * 100:.1f}%). Its minimum type remains 9 pt. The A4 version keeps its existing height and 12 pt minimum type. Fixed layouts and explicitly supplied padding retain their previous output.</p>
<p>Only measured empty bands after recovered captions can be trimmed. Message-width changes move lanes horizontally; height changes use one ordered vertical map. Authored condition lines, event order, activation spans and marker shapes remain protected by the focused checks.</p></section>
<section class="section"><h2>Before and after</h2><p class="muted">Screen previews resize to the available column width. Open a standalone SVG or the A4/A5 PDF to inspect physical dimensions. Each PDF prints the RC28 drawing at 100% in a body area with 15 mm margins; no extra fit-to-page scaling is applied.</p>{''.join(cards)}</section>
<section class="section"><h2>What was verified</h2><div class="table-wrap"><table><thead><tr><th>Browser</th><th>Conditions</th><th>New regressions</th><th>Shorter layouts</th><th>New clean passes</th><th>Retained diagnostic conditions</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p>Both runs use the same source hashes, paper settings, browser versions and Japanese font identities as their RC27 baseline. The comparison checks successful output, paper fit, missing or outside text, broken references and minimum type size. A shorter layout is not counted as an improvement when type size regresses. Existing diagnostics are compared by code, source location and multiplicity.</p>
<p>Each browser also passes {len(focused["chromium"]["height"]["cases"])} direct caption-space controls and {len(focused["chromium"]["height"]["product"])} full product comparisons, plus {len(message["controls"])} direct message-column controls and {len(message["product"])} full product comparisons. These include atomic refusal, rollback, authored empty lines, unknown geometry, fixed layout and explicit padding. The focused receipts record no page errors or external requests.</p>
<details><summary>Message contact observations</summary><p class="muted">These are the focused Chromium label/activation contact observations. They measure a different property from catalogue diagnostics.</p><div class="table-wrap"><table><thead><tr><th>Case and paper</th><th>RC27 contacts</th><th>RC28 contacts</th></tr></thead><tbody>{contact_rows}</tbody></table></div></details></section>
<section class="section"><h2>Known limits and protected controls</h2><div class="callout"><p><strong>Tight controls still contain label contact.</strong> The remaining space is insufficient for a verified redistribution, so the transformation declines the change. Paper fit alone does not imply that every label is clear.</p><p><strong>An authored-blank variant retains a pre-existing caption/frame overlap.</strong> Its explicit empty condition line and 9 pt type remain intact. The whitespace pass does not claim to fix that caption, although the message-label placement improves.</p></div>
<p>The catalogue retains {chromium["counts"]["retainedDiagnosticConditions"]} diagnostic conditions in Chromium. No new clean passes are claimed: this release improves geometry in drawings that were already accepted. The A5 unbroken-identifier specimen deliberately presents the paper-overflow diagnostic. The PDFs are digital physical-size proofs; no physical printer was checked.</p></section>
<section class="section"><h2>Reproduce and inspect the evidence</h2><p>Build the project with its pinned dependencies, then use the actual RC27 browser bundle as the baseline. The serial runner checks focused behavior, runtime delivery and the complete catalogue before comparing the records.</p>
<pre>bun install --frozen-lockfile
bun run build
python tests/inspect_bundle.py
python scripts/reproduce_rc28.py --previous-dist /path/to/rc27/dist \\
  --runtime /path/to/zugumi-runtime.zip
python scripts/make_rc28_report.py --pdf</pre>
<p><a href="catalogue-comparison-chromium.json">Chromium comparison</a> · <a href="catalogue-comparison-webkit.json">WebKit comparison</a> · <a href="report.json">Report inputs and selected drawing hashes</a> · <a href="proofs.json">Physical proof measurements</a></p>
<p class="hash"><strong>Current browser core SHA-256</strong><br><code>{core}</code></p><p class="hash"><strong>RC27 baseline SHA-256</strong><br><code>{BASELINE_CORE}</code></p>
<p class="muted">The compact report includes selected font-embedded SVGs and source downloads. Complete raw catalogue captures, focused receipts and scripts are preserved in the source repository and release source archive.</p></section>
<p class="footer">Zugumi RC28 · English review and controls · Original Japanese manuscripts retained · Noto Sans CJK JP embedded in diagram assets</p></main>'''
    font = font_css(re.sub(r'<[^>]+>', '', body) + ''.join(item["source"] for item in selected.values()))
    page = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zugumi RC28 - sequence layout review</title><style>' + font + STYLE + '</style>' + body + '</html>'
    (output / "index.html").write_text(page)


def print_document(paper, content, body_font):
    width, height = PAPER[paper]
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><style>{body_font}
@page{{size:{width}mm {height}mm;margin:0}}*{{box-sizing:border-box;print-color-adjust:exact}}html,body{{margin:0;background:white}}
article{{position:relative;width:{width}mm;height:{height}mm;color:#243a32;font-family:ReportJP,'Noto Sans CJK JP',sans-serif}}
header,footer{{position:absolute;left:15mm;right:15mm;display:flex;justify-content:space-between;gap:4mm;font-size:7pt;line-height:1.3}}header{{top:6mm;padding-bottom:1.2mm;border-bottom:.35pt solid #b8c8bc}}footer{{bottom:5mm;font-size:6pt}}
.art{{position:absolute;top:15mm;left:15mm;right:15mm;display:flex;justify-content:center}}.art svg{{display:block;flex:none;max-width:none}}
.cover,.diagnosis{{position:absolute;left:15mm;right:15mm;top:20mm;font-size:9pt;line-height:1.55}}h1{{font-size:24pt;line-height:1.18;margin:0 0 6mm}}h2{{font-size:15pt;line-height:1.4}}p{{margin:0 0 4mm}}table{{width:100%;border-collapse:collapse;font-size:8pt;margin:4mm 0}}td{{padding:1.5mm 0;border-bottom:.3pt solid #dae1d7;vertical-align:top}}td:first-child{{width:7mm}}.small{{font-size:7pt}}code{{overflow-wrap:anywhere;font-size:6.3pt}}.warning{{border-left:2pt solid #a57937;padding-left:3mm}}.source{{position:absolute;left:15mm;right:15mm;bottom:10mm;margin:0;font-size:5.3pt;line-height:1.3;overflow-wrap:anywhere}}
</style><article>{content}</article></html>'''


def make_pdfs(output, core, selected, comparisons):
    cover_text = "Zugumi RC28 Physical proof A4 A5 Source Minimum type Height Width Page Digital proof only No physical printer tested 100% × · " + core
    cover_text += ''.join(item["title"] + item["sourcePath"] + item["note"] for item in selected.values())
    cover_text += "Print at Actual size. Disable Fit to page. Existing tight-label contacts remain; paper fit alone is not a clearance guarantee. Diagnostics are printed when a proof drawing is unavailable. 0123456789.,:;()/-+"
    body_font = font_css(cover_text + ''.join(chr(c) for c in range(32, 127)))
    previews = output / "proof-previews"
    previews.mkdir(exist_ok=True)
    books = {}
    with browser_session(engine="chromium", strict=True) as (context, environment, network):
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        for paper in ("A4", "A5"):
            entries = []
            width, height = PAPER[paper]
            count = comparisons["chromium"]["counts"]["sharedConditions"]
            table = ''.join(f'<tr><td>{i + 2:02}</td><td>{item["title"]}</td></tr>' for i, item in enumerate(selected.values()))
            cover = f'''<header><span>Zugumi 0.1.0-rc.28</span><span>{paper} / {width} × {height} mm</span></header><section class="cover"><h1>RC28<br>Physical proof</h1><p>Selected drawings from the final Chromium catalogue, printed at their recorded physical size. Japanese diagram fonts are embedded.</p><p><strong>Print at Actual size (100%). Disable Fit to page.</strong><br>The body area has 15 mm margins. No additional drawing scale is applied by this proof generator.</p><table>{table}</table><p class="small">The full catalogue comparison covers {count} paper conditions per browser with no new recorded regressions. Existing tight-label contacts remain. An unavailable A5 proof appears as a diagnostic page.</p><p class="small">Digital PDF geometry and font embedding are checked. No physical printer was tested.</p><p class="small">Core SHA-256<br><code>{core}</code></p></section><footer><span>RC27 comparison and manuscripts: index.html</span><span>01 / 09</span></footer>'''
            with fitz.open() as book:
                page.set_content(print_document(paper, cover, body_font))
                page.evaluate("document.fonts.ready")
                bottom = page.locator(".cover").evaluate("e=>e.getBoundingClientRect().bottom*25.4/96")
                assert bottom < height - 17, (paper, "cover exceeds page", bottom)
                raw = page.pdf(prefer_css_page_size=True, print_background=True)
                with fitz.open(stream=raw, filetype="pdf") as cover_pdf:
                    assert len(cover_pdf) == 1
                    cover_pdf[0].set_mediabox(fitz.Rect(0, 0, width * 72 / 25.4, height * 72 / 25.4))
                    book.insert_pdf(cover_pdf)
                for item in selected.values():
                    row = item["papers"][paper]["after"]
                    number = len(book) + 1
                    heading = f'<header><span>{escape(item["title"])}</span><span>{paper} / RC28</span></header>'
                    size_note = f'{row["widthPt"]:.2f} × {row["heightPt"]:.2f} pt · min {row["minPt"]:.2f} pt' if "file" in row else 'Recorded diagnostic; no drawing'
                    scale_note = '100%' if "file" in row else 'No diagram'
                    footer = f'<p class="source">Source: {escape(item["sourcePath"])}</p><footer><span>{size_note}</span><span>{number:02} / 09 · {scale_note}</span></footer>'
                    entry = {"page": number, "id": item["id"], "sourcePath": item["sourcePath"], "sourceSHA256": item["sourceSHA256"]}
                    if "file" in row:
                        markup = (output / row["file"]).read_text()
                        assert digest(output / row["file"]) == row["svgSHA256"]
                        content = heading + '<div class="art">' + markup + '</div>' + footer
                        page.set_content(print_document(paper, content, body_font))
                        page.evaluate("document.fonts.ready")
                        dimensions = page.locator('.art > svg').evaluate('e=>{const r=e.getBoundingClientRect(),p=e.closest("article").getBoundingClientRect();return {widthPt:r.width*.75,heightPt:r.height*.75,marginsMm:[r.left-p.left,r.top-p.top,p.right-r.right,p.bottom-r.bottom].map(x=>x*25.4/96)}}')
                        assert min(dimensions["marginsMm"]) >= 14.95, (item["id"], paper, dimensions)
                        assert abs(dimensions["widthPt"] - row["widthPt"]) < .05
                        assert abs(dimensions["heightPt"] - row["heightPt"]) < .05
                        entry.update(outcome="drawn", svgSHA256=row["svgSHA256"], rawSvgSHA256=row["rawSvgSHA256"], **dimensions)
                    else:
                        codes = ', '.join(d["code"] + ' (' + (d.get("path") or "source") + ')' for d in row["diagnostics"])
                        content = heading + f'<section class="diagnosis"><h2>No drawing at the accepted paper settings</h2><p>{escape(item["note"])}</p><p class="warning"><strong>Recorded diagnostic</strong><br>{escape(codes)}</p><p>The original source and the accepted text-size floor are retained. Enlarge the paper or revise the manuscript before requesting a new proof.</p><p>This page intentionally contains no clipped or silently reduced diagram.</p></section>' + footer
                        page.set_content(print_document(paper, content, body_font))
                        page.evaluate("document.fonts.ready")
                        entry.update(outcome="diagnosed", diagnostics=row["diagnostics"])
                    raw = page.pdf(prefer_css_page_size=True, print_background=True)
                    with fitz.open(stream=raw, filetype="pdf") as one:
                        assert len(one) == 1, (paper, item["id"], len(one))
                        sheet = one[0]
                        sheet.set_mediabox(fitz.Rect(0, 0, width * 72 / 25.4, height * 72 / 25.4))
                        if entry["outcome"] == "drawn":
                            body = fitz.Rect(15 * 72 / 25.4 - .1, 15 * 72 / 25.4 - .1, (width - 15) * 72 / 25.4 + .1, (height - 15) * 72 / 25.4 + .1)
                            spans = [s for b in sheet.get_text("dict", clip=body)["blocks"] if "lines" in b for line in b["lines"] for s in line["spans"] if s["text"].strip()]
                            assert spans, (item["id"], paper, "missing printed text")
                            smallest = min(s["size"] for s in spans)
                            assert abs(smallest - row["minPt"]) < .3, (item["id"], paper, smallest, row["minPt"])
                            entry["minPrintedTextPt"] = round(smallest, 4)
                            source_root = ET.fromstring(markup)
                            expected = ''.join(''.join(t.itertext()) for t in source_root.iter('{http://www.w3.org/2000/svg}text'))
                            expected_japanese = {c for c in expected if '\u3040' <= c <= '\u9fff'}
                            assert expected_japanese <= set(sheet.get_text()), (item["id"], "Japanese glyph missing")
                        book.insert_pdf(one)
                    entries.append(entry)
                book.set_toc([[1, "Reading this proof", 1]] + [[1, item["title"], index + 2] for index, item in enumerate(selected.values())])
                book.set_metadata({"title": f"Zugumi RC28 physical proof {paper}", "author": "Zugumi", "subject": "Exact-size digital proof; physical printer not tested"})
                target = output / f"proof-{paper}.pdf"
                book.save(target, garbage=4, deflate=True, no_new_id=True)
            with fitz.open(target) as final:
                font_rows = subprocess.check_output(["pdffonts", str(target)], text=True).splitlines()[2:]
                assert font_rows and all(re.search(r"yes\s+yes\s+yes\s+\d+\s+\d+\s*$", line) for line in font_rows), (paper, "font embedding or Unicode mapping is missing")
                assert any("NotoSansCJKjp-Regular" in line for line in font_rows)
                # Chromium embeds CFF glyphs as Type 3 CharProcs. Poppler checks
                # those resources; extract_font alone cannot return their bytes.
                fonts = {"embedded": True, "subset": True, "unicodeMaps": True, "resources": font_rows}
                for sheet in final:
                    assert abs(sheet.rect.width - width * 72 / 25.4) < .001 and abs(sheet.rect.height - height * 72 / 25.4) < .001
                for number in (0, 1, 4, 6, 8):
                    final[number].get_pixmap(matrix=fitz.Matrix(1.25, 1.25), alpha=False).save(previews / f"{paper}-page-{number + 1:02}.png")
            books[paper] = {"file": target.name, "sha256": digest(target), "widthMm": width, "heightMm": height,
                            "pageCount": len(entries) + 1, "pages": entries, "fonts": fonts}
        assert not network and not errors, (network, errors)
        page.close()
    result = {"kind": "rc28-physical-proof", "coreSHA256": core, "environment": environment,
              "books": books, "pageErrors": errors, "externalRequests": network,
              "physicalPrinterChecked": False, "passed": True}
    write_json(output / "proofs.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc28")
    parser.add_argument("--pdf", action="store_true", help="Print and validate the prepared proofs with Chromium")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    core, records, comparisons, focused, inputs = load_evidence(output)
    selected = assets(output, records)
    make_html(output, core, selected, comparisons, focused)
    report = {"kind": "rc28-review", "version": "0.1.0-rc.28", "coreSHA256": core,
              "baselineCoreSHA256": BASELINE_CORE, "inputsSHA256": inputs,
              "generatorSHA256": digest(Path(__file__)), "selected": selected,
              "summary": {engine: {"conditions": report["counts"]["sharedConditions"],
                  "regressions": len(report["regressions"]), "shorterLayouts": len(report["heightImprovements"]),
                  "newCleanPasses": len(report["newPasses"]), "retainedDiagnosticConditions": report["counts"]["retainedDiagnosticConditions"]}
                  for engine, report in comparisons.items()}, "physicalPrinterChecked": False}
    if args.pdf:
        make_pdfs(output, core, selected, comparisons)
    write_json(output / "report.json", report)
    print("Report prepared:", output / "index.html")


if __name__ == "__main__":
    main()
