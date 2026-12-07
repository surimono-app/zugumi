"""Create the RC37 comparison reader and exact-size proof books.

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
from urllib.parse import quote

from browser_env import ROOT, write_json
from make_rc36_report import (checked_json, embed_drawing, metric, validate_paper_fit,
                              selected_measurements as sequence_measurements)
from release_proofs import make_pdfs
from make_rc28_report import font_css
from make_rc33_report import STYLE, digest, finite, require, within
import reproduce_rc37 as release
from reproduce_rc37 import VERSION, BASELINE_VERSION, BASELINE_CORE, ENGINES
from verify_frozen_acceptance import verify_acceptance


PAPERS = ("A4", "A5")
SPECS = (
    dict(id="self-tight", family="sequence-self-label-clearance", case="self-tight",
         source="fixtures/rc37-sequence-self-cases/self-tight.mmd",
         title="Long self-message labels keep their complete words",
         note="The comparison measures label contacts while preserving participant identities, activation intervals, frame membership and every source word. A candidate that introduces another contact is rejected."),
    dict(id="self-markers", family="sequence-self-label-clearance", case="self-markers",
         source="fixtures/rc37-sequence-self-cases/self-markers.mmd",
         title="Message markers and return direction stay attached",
         note="The displayed arrows retain their marker identities and original event order. Horizontal space is adjusted only when the final saved geometry and paper fit can be verified."),
    dict(id="self-authored-frame", family="sequence-self-label-clearance", case="self-authored-frame",
         source="fixtures/rc37-sequence-self-cases/self-authored-frame.mmd",
         title="Authored frame captions retain their rows and participants",
         note="Complete condition text and authored rows remain part of the source contract. Frame membership is checked independently of the measured text clearance."),
    dict(id="audit-table", family="er-single-table-width", case="audit-table",
         source="fixtures/rc37-er-single-table-cases/audit-table.mmd", orientation="preserve",
         title="An isolated audit table uses the available A5 width",
         note="One unconnected table can devote unused paper width to complete comments. The candidate must reduce height and comment rows while preserving readable type, records, keys, cell clearance and the authored direction."),
    dict(id="event-log", family="er-single-table-width", case="event-log",
         source="fixtures/rc37-er-single-table-cases/event-log.mmd", orientation="preserve",
         title="Event records retain their names, keys and complete comments",
         note="The additional width candidate is limited to one plain unconnected table. Connected tables, authored comment rows, explicit padding and fixed layout keep the preceding contract."),
)


def selected_request(spec, paper):
    if spec["family"] == "er-single-table-width":
        return dict(paper=paper, fit="auto", orientation=spec["orientation"])
    return dict(paper=paper, paperFit="auto", theme="sumikei", plannedScale=1, appearance=None)


def selected_measurements(spec, row):
    if spec["family"] != "er-single-table-width":
        return sequence_measurements(spec, row)
    padding = row.get("reopenedPadding", {})
    require(padding.get("complete") is True, "Saved ER padding audit is incomplete")
    minimum = finite(row.get("minTextPt"), "physical text", positive=True)
    rows = row.get("commentRowCount")
    require(type(rows) is int and rows >= 0, "Saved ER comment row count is incomplete")
    require(row.get("commentRows") == row.get("reopenedRows"), "Saved ER comments differ")
    return minimum, dict(commentRows=rows, minimumCellClearancePt=padding["minimumClearancePt"],
        paddedTableCount=row["paddedTableCount"], sourceDirection=row["native"].get("sourceDirection"),
        selectedDirection=row["native"].get("selectedDirection"))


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

def make_reader(evidence, output, receipt, selected, proofs):
    cards = []
    for item in selected:
        pairs = []
        for engine in ENGINES:
            for paper in ("A5", "A4"):
                panels = []
                for phase, release in (("before", "RC36"), ("after", "RC37")):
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
        for family in ("sequence-self-label-clearance", "er-single-table-width"):
            record = checked_json(evidence / family / engine / f"{family}-{engine}.json")
            count = len(record.get("cases", []))
            controls = len(record.get("directControls", record.get("controls", [])))
            extra = f'{count} before/after conditions'
            focus.append(f'<tr><th>{engine.title()} / {family}</th><td>{extra}</td><td>{controls or "Included in conditions"}</td></tr>')
    relative = lambda p: escape(quote(os.path.relpath(ROOT / p, output), safe="/"))
    evidence_url = escape(quote(os.path.relpath(evidence, output), safe="/"))
    links = '<a href="proof-A4.pdf">A4 physical proof</a><a href="proof-A5.pdf">A5 physical proof</a>' if proofs else ''
    body = f'''<main><p class="eyebrow">Zugumi · {VERSION} · MIT</p>
<h1>Readable self-messages.<br>Shorter tables on A5.</h1>
<p class="intro">RC37 compares source-preserving self-message spacing and an additional width candidate for isolated ER tables. The original words, message events, table records and explicit author settings remain authoritative. Every result below is bound to the complete frozen acceptance run.</p>
<nav class="actions"><a href="https://github.com/surimono-app/zugumi">GitHub repository</a><a href="{relative('examples/browser.html')}">Offline playground</a>{links}<a href="{relative('docs/releases/rc37.md')}">Release notes</a></nav>
<h2>Measured before and after</h2><p>Screen previews fit their columns. The measurements and downloadable SVGs retain the actual physical dimensions. PDF books contain both engines' current drawings, converted by Chromium at 100% with 15 mm margins. A drawing that does not fit is represented by a diagnostic page.</p>
<form class="selectors" aria-label="Comparison view"><label>Paper <select id="paper"><option>A5</option><option>A4</option></select></label><label>Drawing engine <select id="engine"><option value="chromium">Chromium</option><option value="webkit">WebKit</option></select></label><span id="view-status" role="status" aria-live="polite"></span></form>
<noscript><p>JavaScript is disabled; all comparisons remain visible.</p></noscript>{''.join(cards)}
<h2>Source and presentation remain authoritative</h2><p>Layout candidates are checked against the original manuscript and the final saved SVG. Authored line breaks, blank rows, activation intervals, frame membership and marker identities remain visible. Explicit padding and fixed layout retain their previous geometry.</p>
<h2>Focused checks</h2><div class="scroll" tabindex="0"><table><thead><tr><th>Browser / inspection</th><th>Conditions</th><th>Additional controls</th></tr></thead><tbody>{''.join(focus)}</tbody></table></div>
<p>Fixed layout, explicit padding, custom themes, host scales, nested calls and saved SVG text are included in the focused conditions. ER controls retain connected tables and authored comment rows, and recover the preceding drawing when the additional render or measurement fails.</p>
<h2>The unchanged 360-manuscript catalogue</h2><div class="scroll" tabindex="0"><table><thead><tr><th>Browser</th><th>Manuscripts</th><th>A4/A5 conditions</th><th>Regressions</th><th>New clean passes</th><th>Retained diagnostic conditions</th></tr></thead><tbody>{rows}</tbody></table></div>
<p>The complete run has {len(receipt['steps'])} stages. New repairs compare with the final RC36 distribution. Earlier repairs retain their original RC35, RC34, RC33, RC32, RC31, RC30 and RC29 controls. Passing historical controls is not counted as a new layout improvement.</p>
<h2>Remaining limits</h2><p>The catalogue retains the authored-direction ER width limits and unsupported sequence auto-orientation controls. A self-message candidate is rejected when its measured contacts, source membership or physical fit cannot be proved. Oversized authored or themed cases may still retain overflow. Very long unbroken ER identifiers cannot always fit without changing the source direction or lowering the accepted type floor. The reader distinguishes paper fit, readable type, geometry diagnostics and protected source meaning.</p>
<p>Linux browser checks and Chromium-generated PDFs do not establish native macOS WKWebView or physical-printer acceptance. No claim is made that every possible manuscript is collision-free.</p>
<h2>Reproduce and inspect</h2><p><a href="{relative('docs/development.md')}">Reproduction procedure</a> · <a href="{evidence_url}/acceptance.json">Complete acceptance receipt</a> · <a href="report.json">Report identities</a> · <a href="catalogue-comparison-chromium.json">Chromium catalogue comparison</a> · <a href="catalogue-comparison-webkit.json">WebKit catalogue comparison</a></p>
<p class="hash">Current core SHA-256<br><code>{receipt['coreSHA256']}</code></p><p class="footer">Original code: MIT. Bundled engines and Japanese font subsets retain their notices and corresponding sources.</p></main>'''
    style = STYLE + '.selectors{display:flex;flex-wrap:wrap;gap:20px;align-items:center;padding:16px;background:#e8eee8;border-radius:8px}.selectors select{font:inherit;padding:8px;border:1px solid #829c91;border-radius:4px;background:white}.selectors label{display:flex;gap:10px;align-items:center}[hidden]{display:none!important}h2{margin-top:36px}.panel{min-width:0}'
    script = '''const paper=document.getElementById('paper'),engine=document.getElementById('engine');function choose(){document.querySelectorAll('.comparison').forEach(e=>{e.hidden=e.dataset.paper!==paper.value||e.dataset.engine!==engine.value});document.getElementById('view-status').textContent=paper.value+' / '+engine.selectedOptions[0].text;}paper.addEventListener('change',choose);engine.addEventListener('change',choose);choose();'''
    (output / 'index.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zugumi RC37 - self-message clearance and isolated ER tables</title><style>' + font_css(re.sub('<[^>]+>', '', body)) + style + '</style>' + body + '<script>' + script + '</script></html>')
    return comparisons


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
    require(receipt['inputSHA256'].get('scripts/make_rc37_report.py') == digest(__file__), 'Report producer was not part of the accepted source')
    dependencies = {name: digest(ROOT / name) for name in ('scripts/release_proofs.py', 'scripts/make_rc36_report.py')}
    require(all(receipt['inputSHA256'].get(name) == checksum for name, checksum in dependencies.items()),
            'Shared proof producers were not part of the accepted source')
    acceptance_hash = digest(evidence / 'acceptance.json')
    output.mkdir(parents=True)
    selected = select_drawings(evidence, output)
    for engine in ENGINES:
        name = f'catalogue-comparison-{engine}.json'
        shutil.copyfile(evidence / name, output / name)
    books = make_pdfs(output, selected, receipt['coreSHA256'], release_name='rc37', version=VERSION) if args.pdf else {}
    comparisons = make_reader(evidence, output, receipt, selected, bool(books))
    verify_acceptance(evidence, release=release)
    require(digest(evidence / 'acceptance.json') == acceptance_hash, 'Acceptance receipt changed during report generation')
    files = {p.relative_to(output).as_posix(): digest(p) for p in sorted(output.rglob('*')) if p.is_file()}
    write_json(output / 'report.json', dict(kind='rc37-review', version=VERSION,
        coreSHA256=receipt['coreSHA256'], baselineVersion=BASELINE_VERSION, baselineCoreSHA256=BASELINE_CORE,
        acceptedStageCount=len(receipt['steps']), acceptanceSHA256=acceptance_hash,
        generatorSHA256=digest(__file__), generatorDependencies=dependencies, selected=selected, filesSHA256=files,
        summary={e:dict(conditions=c['counts']['sharedConditions'], regressions=len(c['regressions']),
                         newCleanPasses=len(c['newPasses']), retainedDiagnosticConditions=c['counts']['retainedDiagnosticConditions']) for e,c in comparisons.items()},
        proofs=books, physicalPrinterChecked=False, macOSWKWebViewChecked=False))
    print('Prepared', output / 'index.html', flush=True)


if __name__ == '__main__':
    main()
