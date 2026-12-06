"""Build the English RC30 review from a complete, immutable acceptance run.

Every selected before/after SVG is checked for both browsers and paper sizes.
The optional four-page A4 and A5 PDFs use Chromium's current drawings at their
recorded physical size. A retained control is identified rather than hidden.
"""

import argparse
from collections import Counter
from hashlib import sha256
from html import escape
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import fitz

from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from make_rc28_report import font_css, print_document
from print_layout_specimens import PAPER
from reproduce_rc30 import RC29_CORE, RC29_CATALOGUE_SHA256, catalogue_baseline


ENGINES = ("chromium", "webkit")
ENGINE_NAMES = {"chromium": "Chromium", "webkit": "WebKit"}
PAPERS = ("A4", "A5")
XML = "{http://www.w3.org/2000/svg}"
SPECIMENS = (
    dict(id="sequence-left-caption", kind="sequence", case="seq-lane-left-both",
         title="Left-hand conditions clear their activations",
         note="Unused participant spacing makes room for natural identifier rows. The distant check and reply move within their unchanged arrows. Both paper sizes keep their text size and diagram width.",
         path="fixtures/sequence-lane-cases/seq-lane-left-both.mmd"),
    dict(id="sequence-whole-word", kind="sequence", case="whole-word-reply",
         title="Whole words use the recovered reply space",
         note="On A5, the lowercase words fit without splitting and the distant messages remain clear. The A4 drawing is an unchanged control: its existing caption contacts and readability diagnostic remain visible.",
         path="fixtures/sequence-lane-cases/seq-lane-left-both.mmd",
         replacements={"ReservationService": "reservationsservice", "ReconciliationService": "reconciliationservice"}),
    dict(id="class-authored-heading", kind="class", case="authored-lr",
         title="Class headings retain their authored rows",
         note="The Access / Request heading keeps its exact two rows and painted spans. Long members use the existing bounded class-chain layout, preserving compartments, relationship endpoints and arrowheads.",
         path="fixtures/rc30-class-cases/authored-chain.mmd"),
    dict(id="class-japanese-heading", kind="class", case="authored-japanese",
         title="Japanese class headings keep the same line breaks",
         note="The same source-bound heading rule applies to Japanese text. Measured heading width is reserved before the surrounding class compartments are laid out.",
         path="fixtures/rc30-class-cases/japanese-chain.mmd"),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def remember(path, inputs):
    if inputs is not None:
        inputs[os.path.relpath(path, ROOT)] = digest(path)


def validate_svg(raw, dimensions, description):
    document = ET.fromstring(raw)
    require(document.tag == XML + "svg", description + ": expected an SVG root")
    for attribute, field in (("width", "widthPt"), ("height", "heightPt")):
        match = re.fullmatch(r"([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?)pt", document.get(attribute, ""), re.I)
        expected = dimensions.get(field)
        require(match is not None and isinstance(expected, (int, float))
                and math.isfinite(expected) and expected > 0,
                description + ": missing physical dimensions")
        require(abs(float(match[1]) - expected) < .05,
                description + ": physical dimensions differ from the receipt")
    return document


def focused_records(evidence, core, inputs):
    records = {}
    for engine in ENGINES:
        records[engine] = {}
        for kind, name, baseline_key in (
            ("sequence", "sequence-caption-replies", "beforeSHA256"),
            ("class", "class-authored-titles", "previousSHA256"),
        ):
            folder = evidence / name / engine
            path = folder / f"{name}-{engine}.json"
            record = read(path)
            require(record["coreSHA256"] == core and record[baseline_key] == RC29_CORE,
                    str(path) + ": comparison builds do not match")
            require(record["failures"] == record["pageErrors"] == record["externalRequests"] == [],
                    str(path) + ": the focused inspection did not pass")
            require(record["environment"]["engine"] == engine,
                    str(path) + ": the browser identity differs")
            if kind == "class":
                require(record.get("passed") is True and (record.get("direct") or {}).get("passed") is True,
                        str(path) + ": full class and rollback checks are required")
            else:
                require(record.get("targetOnly") is False and bool(record.get("direct")),
                        str(path) + ": full sequence and rollback checks are required")
            remember(path, inputs)
            records[engine][kind] = (folder, record)
    return records


def selected_drawings(evidence, output, core, inputs=None):
    records = focused_records(evidence, core, inputs)
    (output / "figures").mkdir(parents=True, exist_ok=True)
    result = []
    for spec in SPECIMENS:
        source_path = ROOT / spec["path"]
        source = source_path.read_text()
        for old, new in spec.get("replacements", {}).items():
            source = source.replace(old, new)
        source_sha = sha256(source.encode()).hexdigest()
        remember(source_path, inputs)
        source_file = f'figures/{spec["id"]}.mmd'
        (output / source_file).write_text(source)
        item = dict(id=spec["id"], title=spec["title"], note=spec["note"],
                    source=source_file, sourcePath=spec["path"], sourceSHA256=source_sha,
                    replacements=spec.get("replacements", {}), browsers={})
        for engine in ENGINES:
            folder, record = records[engine][spec["kind"]]
            item["browsers"][engine] = {}
            for paper in PAPERS:
                key = spec["case"] + "-" + paper + ("-auto" if spec["kind"] == "sequence" else "")
                pair = record["cases"][key]
                require(pair["sourceSHA256"] == source_sha and pair["source"] == source,
                        key + ": the manuscript differs from the verified source")
                item["browsers"][engine][paper] = {}
                for phase in ("before", "after"):
                    row = pair[phase]
                    reference = row["svgFile"] if spec["kind"] == "sequence" else row["svg"]
                    original = (folder / reference).resolve()
                    require(original.is_relative_to(folder.resolve()),
                            key + ": the SVG path leaves its evidence directory")
                    raw = original.read_bytes()
                    require(sha256(raw).hexdigest() == row["svgSHA256"],
                            key + ": the saved SVG changed after inspection")
                    require(row["sourcePreserved"] is True, key + ": source preservation failed")
                    document = validate_svg(raw, row["dimensions"], key)
                    remember(original, inputs)
                    filename = f'figures/{spec["id"]}-{engine}-{paper}-{phase}.svg'
                    embedded = portable(raw.decode())
                    proof = validate_svg(embedded, row["dimensions"], key + " embedded fonts")
                    require(["".join(text.itertext()) for text in document.iter(XML + "text")]
                            == ["".join(text.itertext()) for text in proof.iter(XML + "text")],
                            key + ": font embedding changed displayed text")
                    (output / filename).write_text(embedded)
                    minimum = row["minTextPt"] if spec["kind"] == "sequence" else row["native"]["smallestTextPt"]
                    require(isinstance(minimum, (int, float)) and math.isfinite(minimum) and minimum > 0,
                            key + ": missing measured text size")
                    value = dict(file=filename, rawSvgSHA256=row["svgSHA256"], svgSHA256=digest(output / filename),
                                 widthPt=row["dimensions"]["widthPt"], heightPt=row["dimensions"]["heightPt"],
                                 minPt=minimum, fits=row["fits"], diagnostics=row.get("diagnostics", []))
                    if spec["kind"] == "sequence":
                        value.update(captionContacts=row["captionContactCount"],
                                     wordSplits=row["savedAudit"]["wordSplits"],
                                     messageContacts=len(row["messageInkContacts"]))
                    else:
                        value.update(nodeOverlaps=row["nodeOverlaps"],
                                     classIntrusions=sum(node["intrusion"] for node in row["nodes"]),
                                     authoredRows=[[part["text"] for part in title["rows"]]
                                                   for title in row["authoredHeaders"]])
                    item["browsers"][engine][paper][phase] = value
        result.append(item)
    return result


STYLE = """*{box-sizing:border-box}body{margin:0;background:#f3f6f8;color:#142c39;font:16px/1.65 ReportJP,'Noto Sans CJK JP',sans-serif}main{max-width:1200px;margin:auto;padding:40px 24px 70px}a{color:#116c65;text-underline-offset:3px}h1{font-size:clamp(32px,5vw,54px);line-height:1.15;margin:12px 0 22px}h2{font-size:27px;line-height:1.3}h3{font-size:21px}p{margin:0 0 16px}.eyebrow{font-size:14px;letter-spacing:.12em;color:#386764}.intro{max-width:880px;font-size:19px}.actions{display:flex;gap:12px;flex-wrap:wrap;margin:24px 0 36px}.actions a{border:1px solid #b4c8ce;padding:10px 15px;border-radius:6px;background:white;text-decoration:none}.actions a:first-child{background:#146b61;color:white}.case{margin:28px 0;padding:25px;border:1px solid #ccd9df;border-radius:9px;background:white}.note{max-width:900px;color:#415967}.pair{display:grid;grid-template-columns:1fr 1fr;gap:18px}.panel{min-width:0;border:1px solid #d7e0e5;padding:16px;border-radius:6px;background:#f8fafb}.panel h4{margin:0 0 6px;font-size:17px}.metric{font-size:14px;line-height:1.5;color:#3b5361}.panel img{display:block;max-width:100%;height:auto;margin:auto;background:white}.art{display:block;margin:16px 0;text-align:center}.limits{padding:20px;border-left:4px solid #856b2b;background:#fffaf0}table{width:100%;border-collapse:collapse;font-size:14px;margin:18px 0}th,td{padding:11px;text-align:left;border-bottom:1px solid #ccd9df}th{background:#eaf1f4}.scroll{overflow:auto}code,pre{font-family:ui-monospace,monospace}pre{padding:18px;background:#e8eff3;overflow:auto;font-size:14px}.hash{overflow-wrap:anywhere;font-size:13px}details{margin-top:18px}summary{cursor:pointer;font-size:16px;font-weight:600}.footer{margin-top:36px;font-size:14px;color:#4b636f}@media(max-width:760px){main{padding:28px 16px}.pair{grid-template-columns:1fr}.case{padding:16px}}"""


def metric(row):
    text = f'{row["widthPt"]:.2f} × {row["heightPt"]:.2f} pt · min {row["minPt"]:.3f} pt'
    text += " · Fits the text area" if row["fits"] else " · Exceeds the text area"
    if "captionContacts" in row:
        text += f' · caption contacts {row["captionContacts"]} · word splits {row["wordSplits"]}'
    return text


def html(output, core, selected, comparisons, evidence_relative, proofs=False):
    cards = []
    for item in selected:
        sections = []
        for engine in ENGINES:
            for paper in ("A5", "A4"):
                panels = []
                for phase, release in (("before", "RC29"), ("after", "RC30")):
                    row = item["browsers"][engine][paper][phase]
                    panels.append(f'<div class="panel"><h4>{ENGINE_NAMES[engine]} · {paper} / {release}</h4><p class="metric">{escape(metric(row))}</p><a class="art" href="{escape(row["file"])}"><img loading="lazy" src="{escape(row["file"])}" alt="{escape(item["title"])} — {engine} {paper} {release}"></a></div>')
                pair = '<div class="pair">' + ''.join(panels) + '</div>'
                sections.append(pair if (engine, paper) == ("chromium", "A5") else f'<details><summary>Compare {ENGINE_NAMES[engine]} on {paper}</summary>{pair}</details>')
        cards.append(f'<article class="case" id="{item["id"]}"><h3>{escape(item["title"])}</h3><p class="note">{escape(item["note"])}</p>{"".join(sections)}<p><a href="{item["source"]}" download>Download the exact manuscript</a></p></article>')
    table = ''.join(f'<tr><th>{ENGINE_NAMES[engine]}</th><td>{value["counts"]["sharedDocuments"]}</td><td>{value["counts"]["sharedConditions"]}</td><td>{len(value["regressions"])}</td><td>{len(value["newPasses"])}</td><td>{value["counts"]["retainedDiagnosticConditions"]}</td></tr>' for engine, value in comparisons.items())
    playground = escape(os.path.relpath(ROOT / "examples/browser.html", output))
    release_notes = escape(os.path.relpath(ROOT / "docs/releases/rc30.md", output))
    proof_links = '<a href="proof-A4.pdf">A4 physical proof</a><a href="proof-A5.pdf">A5 physical proof</a>' if proofs else ''
    proof_description = ('The four-page PDFs place the current Chromium drawings at 100%, inside 15 mm page margins. The unchanged A4 whole-word control is included with its measured contacts.' if proofs else 'PDF proofs have not been generated for this report.')
    proof_record = '<a href="proofs.json">PDF geometry and fonts</a> · ' if proofs else ''
    body = f'''<main><p class="eyebrow">Zugumi · 0.1.0-rc.30 · MIT</p><h1>Readable captions.<br>Authored headings kept intact.</h1><p class="intro">RC30 gives left-hand sequence conditions safe space while keeping distant messages clear. Class diagrams can retain explicit heading rows as their long members are reflowed. Provider failures can use a host's explicitly allowed viewing fallback.</p><nav class="actions"><a href="https://github.com/surimono-app/zugumi">Open the GitHub repository</a><a href="{playground}">Try the offline playground</a>{proof_links}<a href="{release_notes}">Release notes</a></nav><h2>Measured before and after</h2><p>These four manuscripts include before and after SVGs for both paper sizes and both browser engines. Screen previews resize to each column; the displayed dimensions give the physical comparison. {proof_description}</p>{''.join(cards)}<h2>Validation results</h2><div class="scroll"><table><thead><tr><th>Browser</th><th>Unchanged manuscripts</th><th>Paper conditions</th><th>New regressions</th><th>New clean passes</th><th>Retained diagnostic conditions</th></tr></thead><tbody>{table}</tbody></table></div><p>The full run compares the same catalogue manuscripts on A4 and A5. Focused inspections also check authored rows, styled spans, compartment membership, relationships, markers, caption and message contacts, fixed layouts, explicit padding, provider failures and rollback. Each observation is bound to its source, fonts, browser and final build.</p><h2>Known limits</h2><div class="limits"><p>The self-message caption control and oversized unbroken words retain their earlier limitations. The A4 whole-word specimen retains its original contacts. Unsupported class shapes, branches, duplicate headings and explicit blank heading rows remain protected controls; an inherited upstream rejection is reported as such.</p><p>A successful paper-fit measurement is not a complete collision check. Browser-generated digital proofs do not establish macOS WKWebView or physical-printer acceptance.</p></div><h2>Reproduce the results</h2><pre>bun install --frozen-lockfile
bun run check
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime.zip
python scripts/reproduce_rc30.py --previous-dist /path/to/rc29/dist \\
  --runtime /tmp/zugumi-runtime.zip --output /tmp/zugumi-rc30-acceptance
python scripts/make_rc30_report.py --evidence /tmp/zugumi-rc30-acceptance \\
  --output /tmp/zugumi-rc30-review --pdf</pre><p>Use the exact RC29 baseline identified by the acceptance runner. Its historical catalogue remains a comparison baseline; the focused tests and current catalogue are new executions.</p><p><a href="{escape(evidence_relative)}/acceptance.json">Complete browser run</a> · <a href="report.json">Selected drawings and input hashes</a> · {proof_record}<a href="catalogue-comparison-chromium.json">Chromium catalogue</a> · <a href="catalogue-comparison-webkit.json">WebKit catalogue</a></p><p class="hash">Current core SHA-256<br><code>{escape(core)}</code></p><p class="footer">Original code: MIT. Bundled engines and fonts retain their own licenses. Japanese fonts are embedded in the selected drawings.</p></main>'''
    page = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zugumi RC30 — paper layout review</title><style>' + font_css(re.sub('<[^>]+>', '', body)) + STYLE + '</style>' + body + '</html>'
    (output / "index.html").write_text(page)


def pdfs(output, core, selected):
    books = {}
    with browser_session(engine='chromium', strict=True) as (context, environment, network):
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        body_font = font_css(''.join(chr(c) for c in range(32, 127)) + '×·' + ''.join(item['title'] for item in selected))
        for paper, (width, height) in PAPER.items():
            if paper not in ['A4', 'A5']:
                continue
            entries = []
            with fitz.open() as book:
                for number, item in enumerate(selected, 1):
                    row = item['browsers']['chromium'][paper]['after']
                    assert row['fits'], (paper, item['id'])
                    assert digest(output / row['file']) == row['svgSHA256'], 'Proof SVG changed after selection'
                    assert digest(output / item['source']) == item['sourceSHA256'], 'Proof manuscript changed after selection'
                    svg = (output / row['file']).read_text()
                    content = f'<header><span>Zugumi RC30 · {escape(item["title"])}</span><span>{paper}</span></header><div class="art">{svg}</div><footer><span>{escape(metric(row))}</span><span>{number} / {len(selected)} · Actual size 100%</span></footer>'
                    page.set_content(print_document(paper, content, body_font))
                    page.evaluate('document.fonts.ready')
                    size = page.locator('.art > svg').evaluate('e=>{const r=e.getBoundingClientRect(),p=e.closest("article").getBoundingClientRect();return {widthPt:r.width*.75,heightPt:r.height*.75,marginsMm:[r.left-p.left,r.top-p.top,p.right-r.right,p.bottom-r.bottom].map(v=>v*25.4/96)}}')
                    assert min(size['marginsMm']) >= 14.95 and abs(size['widthPt']-row['widthPt']) < .05 and abs(size['heightPt']-row['heightPt']) < .05, (paper, item['id'], size)
                    with fitz.open(stream=page.pdf(prefer_css_page_size=True, print_background=True), filetype='pdf') as one:
                        assert len(one) == 1
                        one[0].set_mediabox(fitz.Rect(0, 0, width*72/25.4, height*72/25.4))
                        region = fitz.Rect(15*72/25.4-.1, 15*72/25.4-.1, (width-15)*72/25.4+.1, (height-15)*72/25.4+.1)
                        spans = [span for block in one[0].get_text('dict', clip=region)['blocks'] if 'lines' in block for line in block['lines'] for span in line['spans'] if span['text'].strip()]
                        assert spans, (item['id'], paper, 'missing printed text')
                        minimum = min(span['size'] for span in spans)
                        assert abs(minimum-row['minPt']) < .3, (item['id'], paper, minimum, row['minPt'])
                        expected = ''.join(''.join(text.itertext()) for text in ET.fromstring(svg).iter('{http://www.w3.org/2000/svg}text'))
                        missing = Counter(c for c in expected if not c.isspace()) - Counter(c for c in one[0].get_text(clip=region) if not c.isspace())
                        assert not missing, (item['id'], paper, 'printed characters missing', dict(missing))
                        book.insert_pdf(one)
                    entries.append(dict(id=item['id'], page=number, sourceSHA256=item['sourceSHA256'],
                        minPrintedTextPt=minimum, svgSHA256=row['svgSHA256'], diagnostics=row['diagnostics'],
                        **{key: row[key] for key in ('captionContacts', 'wordSplits', 'messageContacts') if key in row}, **size))
                book.set_metadata({'title': f'Zugumi RC30 {paper} physical proof', 'author': 'Zugumi', 'subject': 'Browser digital proof; physical printer not tested'})
                target = output / f'proof-{paper}.pdf'
                book.save(target, deflate=True, garbage=4, no_new_id=True)
            font_rows = subprocess.check_output(['pdffonts', str(target)], text=True).splitlines()[2:]
            assert font_rows and all(re.search(r'yes\s+yes\s+yes\s+\d+\s+\d+\s*$', row) for row in font_rows), font_rows
            with fitz.open(target) as saved:
                assert len(saved) == len(entries)
                for index in range(len(saved)):
                    assert abs(saved[index].rect.width-width*72/25.4) < .001 and abs(saved[index].rect.height-height*72/25.4) < .001
                    saved[index].get_pixmap(matrix=fitz.Matrix(1.1, 1.1), alpha=False).save(output / f'proof-{paper}-{index+1}.png')
            books[paper] = dict(file=target.name, sha256=digest(target), pageCount=len(entries), pages=entries, fonts=dict(embedded=True, subset=True, unicodeMaps=True, resources=font_rows))
        assert not network and not errors, (network, errors)
    write_json(output / 'proofs.json', dict(kind='rc30-physical-proof', sourceBrowser='chromium', coreSHA256=core, passed=True, books=books, environment=environment, pageErrors=errors, externalRequests=network, physicalPrinterChecked=False, macOSWKWebViewChecked=False))


def load_acceptance(evidence, core, inputs):
    path = evidence / "acceptance.json"
    receipt = read(path)
    require(receipt.get("passed") is True and receipt.get("completeAcceptance") is True,
            "A complete successful RC30 acceptance run is required before preparing a report")
    require(receipt.get("coreSHA256") == core and receipt.get("baselineCoreSHA256") == RC29_CORE,
            "Acceptance does not describe the current core and exact RC29 baseline")
    require(receipt.get("version") == "0.1.0-rc.30", "The acceptance version differs")
    remember(path, inputs)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc30")
    parser.add_argument("--pdf", action="store_true")
    args = parser.parse_args()
    evidence, output = args.evidence.resolve(), args.output.resolve()
    core = digest(ROOT / "dist/zugumi.js")
    inputs = {}
    load_acceptance(evidence, core, inputs)
    require(read(ROOT / "package.json")["version"] == "0.1.0-rc.30", "Build RC30 before generating its report")
    output.mkdir(parents=True, exist_ok=True)
    comparisons = {}
    for engine in ENGINES:
        path = evidence / f"catalogue-comparison-{engine}.json"
        comparison = read(path)
        baseline, current = catalogue_baseline(engine), evidence / f"development-{engine}.json"
        require(comparison["passed"] and comparison["comparable"]
                and not comparison["regressions"] and not comparison["validationErrors"],
                engine + ": the catalogue comparison did not pass")
        require(comparison["after"]["coreSHA256"] == core and comparison["before"]["coreSHA256"] == RC29_CORE,
                engine + ": catalogue build identities differ")
        require(comparison["recordSHA256"] == {"before": digest(baseline), "after": digest(current)}
                and digest(baseline) == RC29_CATALOGUE_SHA256[engine],
                engine + ": catalogue records changed after comparison")
        require(comparison["after"]["version"] == "0.1.0-rc.30"
                and comparison["before"]["version"] == "0.1.0-rc.29", engine + ": catalogue versions differ")
        comparisons[engine] = comparison
        for item in (path, baseline, current):
            remember(item, inputs)
        if path != output / path.name:
            shutil.copyfile(path, output / path.name)
    selected = selected_drawings(evidence, output, core, inputs)
    if args.pdf:
        pdfs(output, core, selected)
        remember(output / "proofs.json", inputs)
    require(all(digest(ROOT / path) == checksum for path, checksum in inputs.items()),
            "Evidence changed during report generation")
    require(digest(ROOT / "dist/zugumi.js") == core, "The build changed during report generation")
    html(output, core, selected, comparisons, os.path.relpath(evidence, output), proofs=args.pdf)
    write_json(output / "report.json", dict(kind="rc30-review", version="0.1.0-rc.30", coreSHA256=core,
        baselineCoreSHA256=RC29_CORE, inputsSHA256=inputs, generatorSHA256=digest(__file__),
        selected=selected, selectedSvgCount=len(selected) * len(ENGINES) * len(PAPERS) * 2,
        proofBrowser="chromium" if args.pdf else None,
        summary={engine: dict(conditions=value["counts"]["sharedConditions"], regressions=len(value["regressions"]),
            newCleanPasses=len(value["newPasses"]), retainedDiagnosticConditions=value["counts"]["retainedDiagnosticConditions"])
                 for engine, value in comparisons.items()},
        physicalPrinterChecked=False, macOSWKWebViewChecked=False))
    print("Prepared", output / "index.html", flush=True)


if __name__ == "__main__":
    main()
