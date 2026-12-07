"""Create the RC36 comparison reader and exact-size proof books.

Only a complete frozen acceptance run can supply a release report. The reader
shows actual before/after SVGs; a retained overflow is printed as a diagnostic
page, never silently reduced to fit. Both engines contribute drawings, while
Chromium performs PDF conversion.
"""

import argparse
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import quote
import xml.etree.ElementTree as ET

import fitz

from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from make_rc28_report import font_css, print_document
from make_rc30_report import validate_svg
from make_rc33_report import STYLE, XML, digest, finite, printed_characters, require, within
from print_layout_specimens import PAPER
import reproduce_rc36 as release
from reproduce_rc36 import VERSION, BASELINE_VERSION, BASELINE_CORE, ENGINES
from verify_frozen_acceptance import verify_acceptance


PAPERS = ("A4", "A5")
SPECS = (
    dict(id="inline-branches", family="sequence-page-height", case="inline-branches",
         source="fixtures/rc36-sequence-height-cases/inline-branches.mmd",
         title="Nested activation branches fit the default A5 body",
         note="Measured caption clearance allows the existing empty-band compactor to reclaim vertical space. The original source, nested frames and activation intervals remain intact; A4 conditions keep complete words."),
    dict(id="authored-condition-rows", family="sequence-page-height", case="authored-condition-rows",
         source="fixtures/rc36-sequence-height-cases/authored-condition-rows.mmd",
         title="Authored condition rows keep their meaning",
         note="The caption repair distinguishes frame ink from deliberate text rows. Explicit line breaks and blank rows remain present while each candidate is checked at the requested physical size."),
    dict(id="caption-self-tight", family="sequence-caption-readability", case="caption-self-tight",
         source="fixtures/rc36-sequence-caption-cases/caption-self-tight.mmd",
         title="A tight self-message caption remains a visible limit",
         note="The current drawing retains a known self-caption contact. An experimental display wrap changed which participant belonged inside a frame and was rejected. The accepted result preserves the original frame membership, arrows and identifier characters."),
    dict(id="unbroken-name", family="er-unbroken-padding", case="unbroken-auto",
         source="fixtures/rc31-er-cases/unbroken-name-control.mmd", orientation="auto",
         title="An unbroken ER name receives measured cell padding",
         note="The name-column candidate can reserve the measured width of an unbroken word. A4 clears its cell borders without changing table width or physical type. A5 retains the previous drawing when its comment column cannot safely surrender space."),
    dict(id="unbroken-reference", family="er-unbroken-padding", case="unbroken-reference-tb",
         source="fixtures/rc36-er-cases/unbroken-reference-tb.mmd", orientation="preserve",
         title="A5 ER cell padding preserves the authored direction",
         note="A shorter unbroken reference identifier permits safe column redistribution. The tables retain their width, relationship endpoints, authored top-to-bottom direction and readable physical type."),
)


def checked_json(path):
    return json.loads(Path(path).read_text())


def validate_paper_fit(row, paper):
    """A report uses the same 15 mm body at the saved, unscaled dimensions."""
    body = dict(zip(("widthPt", "heightPt"), ((value - 30) * 72 / 25.4 for value in PAPER[paper])))
    sizes = {name: finite(row.get(name), name, positive=True) for name in body}
    overflowing = {"paper." + name for name in body if sizes[name] > body[name] + 1e-7}
    require(isinstance(row.get("fits"), bool) and row["fits"] == (not overflowing),
            "Selected paper fit differs from its physical dimensions")
    diagnostics = row.get("diagnostics")
    require(isinstance(diagnostics, list) and all(isinstance(item, dict) for item in diagnostics),
            "Selected diagnostics are missing")
    recorded = [item for item in diagnostics if item.get("code") == "paper.overflow"]
    require({item.get("path") for item in recorded} == overflowing and len(recorded) == len(overflowing),
            "Selected overflow diagnostic differs from its physical dimensions")
    for item in recorded:
        name = item["path"].removeprefix("paper.")
        require(abs(finite(item.get("actual"), "overflow size") - sizes[name]) < .05 and
                abs(finite(item.get("expected"), "paper body") - body[name]) < .05,
                "Selected overflow diagnostic differs from its physical dimensions")


def embed_drawing(raw, dimensions):
    """Embed the licensed font without changing any accepted drawing element."""
    document = validate_svg(raw, dimensions, "accepted SVG")
    require(not any(e.tag in (XML + "script", XML + "foreignObject") for e in document.iter()),
            "Proof specimens must be static SVG")
    embedded = portable(raw)
    result = validate_svg(embedded, dimensions, "portable SVG")
    original, copied = list(document), list(result)
    require(len(copied) == len(original) + 2 and copied[0].tag == XML + "metadata" and
            copied[1].tag == XML + "style", "Font embedding did not add an embedded font")
    font_style = copied[1].text or ""
    faces = list(re.finditer(r'@font-face\{font-family:"([^"]+)";src:url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\) format\("woff"\)\}', font_style))
    require(faces and ''.join(face[0] for face in faces) == font_style and
            all(face[1] in raw for face in faces), "Font embedding did not add the expected embedded font")
    require(result.attrib == document.attrib and not result.text and
            result.tail == document.tail and not copied[0].tail and
            (copied[1].tail or "") == (document.text or "") and
            all(ET.tostring(before) == ET.tostring(after) for before, after in zip(original, copied[2:])),
            "Font embedding changed drawing elements or geometry")
    return embedded


def selected_request(spec, paper):
    if spec["family"] == "er-unbroken-padding":
        return dict(paper=paper, fit="auto", orientation=spec["orientation"])
    result = dict(paper=paper, paperFit="auto", theme="sumikei", plannedScale=1, appearance=None)
    if spec["family"] == "sequence-page-height":
        result.update(marginMm=15, minFontSizePt=8)
    return result


def selected_measurements(spec, row):
    if spec["family"] == "er-unbroken-padding":
        padding = row.get("reopenedPadding", {})
        require(padding.get("complete") is True, "Saved ER padding audit is incomplete")
        minimum = finite(row.get("native", {}).get("smallestTextPt"), "physical text", positive=True)
        return minimum, dict(minimumCellClearancePt=padding["minimumClearancePt"],
            paddedTableCount=row["paddedTableCount"],
            sourceDirection=row["native"].get("sourceDirection"),
            selectedDirection=row["native"].get("selectedDirection"))
    audit = row.get("savedAudit", {})
    require(audit.get("complete") is True, "Saved sequence audit is incomplete")
    minimum = finite(row.get("minTextPt"), "physical text", positive=True)
    return minimum, dict(wordSplits=audit["wordSplits"], frameMembers=row["frameMembers"],
        activations=row["activations"], captionContacts=len(row["allCaptionContacts"]),
        messageLifelineContacts=len(row["messageLabelContacts"]))


def select_drawings(evidence, output):
    """Bind every displayed diagram to its frozen manuscript and saved SVG."""
    (output / "figures").mkdir()
    selected = []
    for spec in SPECS:
        source_path = ROOT / spec["source"]
        source = source_path.read_bytes()
        source_hash = sha256(source).hexdigest()
        source_file = "figures/" + spec["id"] + ".mmd"
        (output / source_file).write_bytes(source)
        item = {**spec, "sourcePath": spec["source"], "source": source_file,
                "sourceSHA256": source_hash, "browsers": {}}
        for engine in ENGINES:
            folder = evidence / spec["family"] / engine
            record = checked_json(folder / (spec["family"] + "-" + engine + ".json"))
            item["browsers"][engine] = {}
            for paper in PAPERS:
                pair = record["cases"][spec["case"] + "-" + paper + "-auto"]
                require(pair["request"] == selected_request(spec, paper), "Selected request differs")
                require(pair["source"].encode() == source and pair["sourceSHA256"] == source_hash and
                        pair.get("sourceFile") == spec["source"], "Selected source differs")
                item["browsers"][engine][paper] = {}
                for phase in ("before", "after"):
                    row = pair[phase]
                    require(row.get("sourcePreserved") is True, "Selected source was not preserved")
                    validate_paper_fit(row, paper)
                    raw_path = within(folder, row["svgFile"], "selected drawing")
                    require(digest(raw_path) == row["svgSHA256"], "Selected SVG bytes changed")
                    dimensions = {key: finite(row.get(key), key, positive=True) for key in ("widthPt", "heightPt")}
                    embedded = embed_drawing(raw_path.read_text(), dimensions)
                    filename = f'figures/{spec["id"]}-{engine}-{paper}-{phase}.svg'
                    (output / filename).write_text(embedded)
                    minimum, measurement = selected_measurements(spec, row)
                    item["browsers"][engine][paper][phase] = dict(file=filename, svgSHA256=digest(output / filename),
                        rawSvgSHA256=row["svgSHA256"], fits=row["fits"], minPt=minimum,
                        diagnostics=row.get("diagnostics", []), measurements=measurement, **dimensions)
        selected.append(item)
    return selected

def metric(row):
    status = "Fits on paper" if row["fits"] else "Recorded overflow"
    return f'{row["widthPt"]:.2f} × {row["heightPt"]:.2f} pt · min text {row["minPt"]:.3f} pt · {status}'


def make_reader(evidence, output, receipt, selected, proofs):
    cards = []
    for item in selected:
        pairs = []
        for engine in ENGINES:
            for paper in ("A5", "A4"):
                panels = []
                for phase, release in (("before", "RC35"), ("after", "RC36")):
                    row = item["browsers"][engine][paper][phase]
                    codes = ", ".join(d.get("code", "unknown") for d in row["diagnostics"]) or "none"
                    panels.append(f'<section class="panel"><h4>{engine.title()} · {paper} / {release}</h4>'
                        f'<p class="metric">{escape(metric(row))}</p><p class="metric">Diagnostics: {escape(codes)}</p>'
                        f'<a class="art" href="{row["file"]}"><img loading="lazy" src="{row["file"]}" alt="{escape(item["title"])}: {release}, {engine}, {paper}"></a>'
                        f'<a class="view-full" href="{row["file"]}">Open full-size SVG</a></section>')
                pairs.append(f'<div class="comparison" data-engine="{engine}" data-paper="{paper}"><div class="pair">{"".join(panels)}</div></div>')
        cards.append(f'<article class="case" id="{item["id"]}"><h3>{escape(item["title"])}</h3>'
                     f'<p class="note">{escape(item["note"])}</p>{"".join(pairs)}'
                     f'<p><a href="{item["source"]}" download>Download the exact manuscript</a></p></article>')
    comparisons = {e: checked_json(evidence / f"catalogue-comparison-{e}.json") for e in ENGINES}
    rows = "".join(f'<tr><th>{e.title()}</th><td>{c["counts"]["sharedDocuments"]}</td>'
                   f'<td>{c["counts"]["sharedConditions"]}</td><td>{len(c["regressions"])}</td>'
                   f'<td>{len(c["newPasses"])}</td><td>{c["counts"]["retainedDiagnosticConditions"]}</td></tr>'
                   for e, c in comparisons.items())
    focus = []
    for engine in ENGINES:
        for family in ("sequence-page-height", "sequence-caption-readability", "er-unbroken-padding"):
            record = checked_json(evidence / family / engine / f"{family}-{engine}.json")
            count = len(record.get("cases", []))
            controls = len(record.get("directControls", record.get("controls", [])))
            extra = f'{count} before/after conditions'
            focus.append(f'<tr><th>{engine.title()} / {family}</th><td>{extra}</td><td>{controls or "Included in conditions"}</td></tr>')
    relative = lambda p: escape(quote(os.path.relpath(ROOT / p, output), safe="/"))
    evidence_url = escape(quote(os.path.relpath(evidence, output), safe="/"))
    links = '<a href="proof-A4.pdf">A4 physical proof</a><a href="proof-A5.pdf">A5 physical proof</a>' if proofs else ''
    body = f'''<main><p class="eyebrow">Zugumi · {VERSION} · MIT</p>
<h1>More room on A5.<br>Every source detail stays intact.</h1>
<p class="intro">RC36 repairs sequence caption contacts before page-fit selection and reserves safe ER cell padding for unbroken names. The existing sequence height compactor can then use verified empty space at readable type sizes. Every result below is bound to the complete frozen acceptance run.</p>
<nav class="actions"><a href="https://github.com/surimono-app/zugumi">GitHub repository</a><a href="{relative('examples/browser.html')}">Offline playground</a>{links}<a href="{relative('docs/releases/rc36.md')}">Release notes</a></nav>
<h2>Measured before and after</h2><p>Screen previews fit their columns. The measurements and downloadable SVGs retain the actual physical dimensions. PDF books contain both engines' current drawings, converted by Chromium at 100% with 15 mm margins. A drawing that does not fit is represented by a diagnostic page.</p>
<form class="selectors" aria-label="Comparison view"><label>Paper <select id="paper"><option>A5</option><option>A4</option></select></label><label>Drawing engine <select id="engine"><option value="chromium">Chromium</option><option value="webkit">WebKit</option></select></label><span id="view-status" role="status" aria-live="polite"></span></form>
<noscript><p>JavaScript is disabled; all comparisons remain visible.</p></noscript>{''.join(cards)}
<h2>Source and presentation remain authoritative</h2><p>Layout candidates are checked against the original manuscript and the final saved SVG. Authored line breaks, blank rows, activation intervals, frame membership and marker identities remain visible. Explicit padding and fixed layout retain their previous geometry.</p>
<h2>Focused checks</h2><div class="scroll" tabindex="0"><table><thead><tr><th>Browser / inspection</th><th>Conditions</th><th>Additional controls</th></tr></thead><tbody>{''.join(focus)}</tbody></table></div>
<p>Fixed layout, explicit padding, custom themes, host scales, nested calls and saved SVG text are included in the focused conditions. ER controls reject malformed or unsafe column candidates and preserve the prior drawing.</p>
<h2>The unchanged 360-manuscript catalogue</h2><div class="scroll" tabindex="0"><table><thead><tr><th>Browser</th><th>Manuscripts</th><th>A4/A5 conditions</th><th>Regressions</th><th>New clean passes</th><th>Retained diagnostic conditions</th></tr></thead><tbody>{rows}</tbody></table></div>
<p>The complete run has {len(receipt['steps'])} stages. New repairs compare with the final RC35 distribution. Earlier repairs retain their original RC34, RC33, RC32, RC31, RC30 and RC29 controls. Passing historical controls is not counted as a new layout improvement.</p>
<h2>Remaining limits</h2><p>The catalogue retains the authored-direction ER width limits and unsupported sequence auto-orientation controls. The nested activation branch now fits the default A5 body; oversized authored or themed cases may still retain overflow. Very long unbroken ER identifiers cannot always fit without changing the source direction or lowering the accepted type floor. The reader distinguishes paper fit, readable type, geometry diagnostics and protected source meaning.</p>
<p>Linux browser checks and Chromium-generated PDFs do not establish native macOS WKWebView or physical-printer acceptance. No claim is made that every possible manuscript is collision-free.</p>
<h2>Reproduce and inspect</h2><p><a href="{relative('docs/development.md')}">Reproduction procedure</a> · <a href="{evidence_url}/acceptance.json">Complete acceptance receipt</a> · <a href="report.json">Report identities</a> · <a href="catalogue-comparison-chromium.json">Chromium catalogue comparison</a> · <a href="catalogue-comparison-webkit.json">WebKit catalogue comparison</a></p>
<p class="hash">Current core SHA-256<br><code>{receipt['coreSHA256']}</code></p><p class="footer">Original code: MIT. Bundled engines and Japanese font subsets retain their notices and corresponding sources.</p></main>'''
    style = STYLE + '.selectors{display:flex;flex-wrap:wrap;gap:20px;align-items:center;padding:16px;background:#e8eee8;border-radius:8px}.selectors select{font:inherit;padding:8px;border:1px solid #829c91;border-radius:4px;background:white}.selectors label{display:flex;gap:10px;align-items:center}[hidden]{display:none!important}h2{margin-top:36px}.panel{min-width:0}'
    script = '''const paper=document.getElementById('paper'),engine=document.getElementById('engine');function choose(){document.querySelectorAll('.comparison').forEach(e=>{e.hidden=e.dataset.paper!==paper.value||e.dataset.engine!==engine.value});document.getElementById('view-status').textContent=paper.value+' / '+engine.selectedOptions[0].text;}paper.addEventListener('change',choose);engine.addEventListener('change',choose);choose();'''
    (output / 'index.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zugumi RC36 - A5 sequence fit and ER cell padding</title><style>' + font_css(re.sub('<[^>]+>', '', body)) + style + '</style>' + body + '<script>' + script + '</script></html>')
    return comparisons


def proof_content(output, paper, row):
    """Choose exact drawing bytes or an explicit overflow page before printing."""
    validate_paper_fit(row, paper)
    path = within(output, row["file"], "proof drawing")
    require(digest(path) == row["svgSHA256"], "Proof SVG changed")
    svg = path.read_text()
    validate_svg(svg, row, "proof SVG")
    finite(row["minPt"], "physical text", positive=True)
    if row["fits"]:
        return '<div class="art">' + svg + '</div>', svg
    width, height = PAPER[paper]
    codes = ', '.join(d.get('code', 'unknown') for d in row['diagnostics'])
    content = f'<section class="diagnosis"><h1>Paper limit retained</h1><p>This control exceeds the {paper} body at the accepted physical type floor. No reduced or clipped drawing is presented as a successful proof.</p><p>Recorded size: {row["widthPt"]:.2f} × {row["heightPt"]:.2f} pt<br>Body size: {(width-30)*72/25.4:.2f} × {(height-30)*72/25.4:.2f} pt<br>Minimum text: {row["minPt"]:.3f} pt</p><p>The comparison reader contains the full inspection SVG and original manuscript.</p><p>Diagnostics: {escape(codes)}</p></section>'
    return content, None


def make_pdfs(output, selected, core):
    """Preserve the accepted SVG dimensions; never fit an overflow by scaling."""
    books = {}
    with browser_session(engine="chromium", strict=True) as (context, environment, network):
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        fonts = font_css(''.join(chr(c) for c in range(32, 127)) + '×·' + ''.join(s['title'] for s in selected))
        for paper in PAPERS:
            width, height = PAPER[paper]
            jobs = [(engine, item, item['browsers'][engine][paper]['after']) for engine in ENGINES for item in selected]
            entries = []
            with fitz.open() as book:
                for number, (engine, item, row) in enumerate(jobs, 1):
                    content, svg = proof_content(output, paper, row)
                    header = f'<header><span>Zugumi RC36 · {engine.title()} · {escape(item["title"])}</span><span>{paper}</span></header>'
                    codes = ', '.join(d.get('code', 'unknown') for d in row['diagnostics']) or 'none'
                    footer = f'<footer><span>{escape(metric(row))}<br>Diagnostics: {escape(codes)}</span><span>{number} / {len(jobs)}</span></footer>'
                    entry = dict(id=item['id'], drawingBrowser=engine, page=number, drawingPrinted=row['fits'],
                                 fits=row['fits'], sourceSHA256=item['sourceSHA256'], svgSHA256=row['svgSHA256'],
                                 diagnostics=row['diagnostics'])
                    page.set_content(print_document(paper, header + content + footer, fonts))
                    page.evaluate('document.fonts.ready')
                    if row['fits']:
                        size = page.locator('.art > svg').evaluate('e=>{const r=e.getBoundingClientRect(),p=e.closest("article").getBoundingClientRect();return {widthPt:r.width*.75,heightPt:r.height*.75,marginsMm:[r.left-p.left,r.top-p.top,p.right-r.right,p.bottom-r.bottom].map(v=>v*25.4/96)}}')
                        require(min(size['marginsMm']) >= 14.95 and abs(size['widthPt']-row['widthPt']) < .05 and abs(size['heightPt']-row['heightPt']) < .05, 'Physical SVG size changed')
                        entry.update(size)
                    with fitz.open(stream=page.pdf(prefer_css_page_size=True, print_background=True), filetype='pdf') as one:
                        require(len(one) == 1, 'A proof condition produced multiple pages')
                        one[0].set_mediabox(fitz.Rect(0, 0, width*72/25.4, height*72/25.4))
                        if row['fits']:
                            region = fitz.Rect(15*72/25.4-.1, 15*72/25.4-.1, (width-15)*72/25.4+.1, (height-15)*72/25.4+.1)
                            spans = [span for block in one[0].get_text('dict', clip=region)['blocks'] if 'lines' in block for line in block['lines'] for span in line['spans'] if span['text'].strip()]
                            require(bool(spans), 'Printed drawing has no searchable text')
                            minimum = min(span['size'] for span in spans)
                            require(abs(minimum-row['minPt']) < .3, 'Printed type size differs')
                            drawing = ET.fromstring(svg)
                            expected = ''.join(''.join(t.itertext()) for t in drawing.iter(XML+'text'))
                            placeholders = sum(1 for e in drawing.iter() if e.tag in (XML+'text', XML+'tspan') and not len(e) and e.get('data-zg-sequence-blank') == 'normalized' and e.text == '\u200b')
                            missing = printed_characters(expected, placeholders) - printed_characters(one[0].get_text(clip=region), placeholders)
                            require(not missing, 'Printed drawing is missing characters: ' + str(dict(missing)))
                            entry['minPrintedTextPt'] = minimum
                        else:
                            require('Paper limit retained' in one[0].get_text(), 'Missing diagnostic page')
                        book.insert_pdf(one)
                    entries.append(entry)
                target = output / f'proof-{paper}.pdf'
                book.set_metadata(dict(title=f'Zugumi RC36 {paper} physical proof', author='Zugumi', subject='Chromium conversion of Chromium and WebKit SVGs; physical printer not checked'))
                book.save(target, deflate=True, garbage=4, no_new_id=True)
            resources = subprocess.check_output(['pdffonts', str(target)], text=True).splitlines()[2:]
            require(resources and all(re.search(r'yes\s+yes\s+yes\s+\d+\s+\d+\s*$', line) for line in resources), 'PDF font embedding or Unicode map is missing')
            with fitz.open(target) as saved:
                require(len(saved) == len(jobs), 'Saved page count differs')
                for index, sheet in enumerate(saved):
                    require(abs(sheet.rect.width-width*72/25.4) < .001 and abs(sheet.rect.height-height*72/25.4) < .001, 'Saved paper dimensions differ')
                    sheet.get_pixmap(matrix=fitz.Matrix(1.1, 1.1), alpha=False).save(output / f'proof-{paper}-{index+1}.png')
            books[paper] = dict(file=target.name, sha256=digest(target), pageCount=len(entries), pages=entries,
                               fonts=dict(embedded=True, subset=True, unicodeMaps=True, resources=resources))
        require(not network and not errors, 'Unexpected PDF browser request or error')
    write_json(output / 'proofs.json', dict(kind='rc36-physical-proof', passed=True, coreSHA256=core,
        printBrowser='chromium', drawingBrowsers=list(ENGINES), environment=environment,
        externalRequests=network, pageErrors=errors, books=books,
        macOSWKWebViewChecked=False, physicalPrinterChecked=False))
    return books


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--pdf', action='store_true')
    args = parser.parse_args()
    require(not args.output.exists() and not args.output.is_symlink(), 'Choose a fresh report directory')
    evidence, output = args.evidence.resolve(), args.output.resolve()
    require(not output.is_relative_to(evidence), 'Choose a report directory outside the frozen evidence')
    receipt = verify_acceptance(evidence, release=release)
    require(receipt['inputSHA256'].get('scripts/make_rc36_report.py') == digest(__file__), 'Report producer was not part of the accepted source')
    acceptance_hash = digest(evidence / 'acceptance.json')
    output.mkdir(parents=True)
    selected = select_drawings(evidence, output)
    for engine in ENGINES:
        name = f'catalogue-comparison-{engine}.json'
        shutil.copyfile(evidence / name, output / name)
    books = make_pdfs(output, selected, receipt['coreSHA256']) if args.pdf else {}
    comparisons = make_reader(evidence, output, receipt, selected, bool(books))
    verify_acceptance(evidence, release=release)
    require(digest(evidence / 'acceptance.json') == acceptance_hash, 'Acceptance receipt changed during report generation')
    files = {p.relative_to(output).as_posix(): digest(p) for p in sorted(output.rglob('*')) if p.is_file()}
    write_json(output / 'report.json', dict(kind='rc36-review', version=VERSION,
        coreSHA256=receipt['coreSHA256'], baselineVersion=BASELINE_VERSION, baselineCoreSHA256=BASELINE_CORE,
        acceptedStageCount=len(receipt['steps']), acceptanceSHA256=acceptance_hash,
        generatorSHA256=digest(__file__), selected=selected, filesSHA256=files,
        summary={e:dict(conditions=c['counts']['sharedConditions'], regressions=len(c['regressions']),
                         newCleanPasses=len(c['newPasses']), retainedDiagnosticConditions=c['counts']['retainedDiagnosticConditions']) for e,c in comparisons.items()},
        proofs=books, physicalPrinterChecked=False, macOSWKWebViewChecked=False))
    print('Prepared', output / 'index.html', flush=True)


if __name__ == '__main__':
    main()
