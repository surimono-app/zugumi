"""Build a readable RC29 comparison and physical-size proofs from verified SVGs."""
import argparse
from base64 import b64encode
from collections import Counter
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

import fitz

from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from make_rc28_report import font_css, print_document
from print_layout_specimens import PAPER
from reproduce_rc29 import RC28_CORE

sys.path.insert(0, str(ROOT / 'tests'))
from inspect_er_authored_titles import manuscripts


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def portable_svg(svg, expected_font_sha=None):
    if 'Liberation Mono' not in svg:
        return portable(svg)
    # Embed the original, unmodified font bytes. This proof therefore preserves
    # its measured monospace advance even on a machine without that family.
    path = subprocess.check_output(['fc-match', '-f', '%{file}', 'Liberation Mono'], text=True)
    if expected_font_sha is not None and digest(path) != expected_font_sha:
        raise ValueError('The proof font differs from the measured Liberation Mono font')
    data = b64encode(Path(path).read_bytes()).decode()
    license_text = Path('/usr/share/doc/fonts-liberation/copyright').read_text()
    at = svg.index('>') + 1
    extra = '<metadata>' + escape(license_text) + '</metadata><style>@font-face{font-family:"Liberation Mono";src:url(data:font/ttf;base64,' + data + ') format("truetype");font-weight:400}</style>'
    return svg[:at] + extra + svg[at:]


def selected_drawings(evidence, output, core, inputs=None):
    figures = output / 'figures'
    figures.mkdir(exist_ok=True)
    er_dir = evidence / 'er-authored-titles/chromium'
    flow_dir = evidence / 'near-port/chromium'
    sequence_dir = evidence / 'sequence-natural-columns/chromium'
    er = read(er_dir / 'er-authored-titles-chromium.json')
    flow = read(flow_dir / 'near-port-chromium.json')
    sequence = read(sequence_dir / 'sequence-natural-columns-chromium.json')
    for record in [er, flow]:
        assert record['passed'] is True and record['coreSHA256'] == core
        assert record['baselineCoreSHA256'] == RC28_CORE
    assert sequence['coreSHA256'] == core and sequence['beforeSHA256'] == RC28_CORE
    assert sequence['failures'] == [] and sequence['pageErrors'] == [] and sequence['externalRequests'] == []
    if inputs is not None:
        for path in (er_dir / 'er-authored-titles-chromium.json', flow_dir / 'near-port-chromium.json',
                     sequence_dir / 'sequence-natural-columns-chromium.json'):
            inputs[os.path.relpath(path, ROOT)] = digest(path)
    definitions = [
        ('er-authored-heading', 'ER headings keep their authored rows',
         'Explicit heading breaks are retained while attribute names use the existing narrow-record layout. Direction, key roles and relationship markers stay unchanged.', 'er', 'authored-heading'),
        ('er-japanese-heading', 'Japanese headings retain their two lines',
         'The same measured heading rule applies to Japanese text. It does not depend on a manuscript identifier or a translated label.', 'er', 'japanese-heading'),
        ('flowchart-compact', 'Compact flowcharts with safe port alignment',
         'A tiny port-alignment fallback lets the automatic search keep a smaller layout at the same 9 pt text size. The selected drawing keeps 16 bends, zero crossings and two pre-existing contacts.', 'flow', None),
        ('sequence-natural-columns', 'Sequence conditions use natural identifier breaks',
         'CamelCase boundaries provide a narrower safe caption candidate after the whole-word candidate fails. The A5 condition labels clear the activations without smaller type; the original A4 result remains intact.', 'sequence', None),
    ]
    result = []
    for identifier, title, note, kind, case in definitions:
        if kind == 'er':
            source = manuscripts()[case]
        else:
            source = (ROOT / ('fixtures/rc29-flowchart-cases/near-coincident-branches.mmd' if kind == 'flow' else 'fixtures/sequence-lane-cases/seq-lane-right-both.mmd')).read_text()
        source_file = 'figures/' + identifier + '.mmd'
        (output / source_file).write_text(source)
        item = dict(id=identifier, title=title, note=note, source=source_file, sourceSHA256=sha256(source.encode()).hexdigest(), papers={})
        for paper in ['A4', 'A5']:
            if kind == 'er':
                pair = next(value for key, value in er['cases'].items() if key.startswith(f'{case}-{paper}-auto-'))
                folder = er_dir
            elif kind == 'flow':
                pair = flow['records'][f'TB-Liberation-Mono-{paper}-auto']
                folder = flow_dir
            else:
                pair = sequence['cases'][f'seq-lane-right-both-{paper}-auto']
                folder = sequence_dir
            if kind == 'flow':
                assert flow['sourceSHA256'] == item['sourceSHA256'], 'Flowchart manuscript changed after verification'
            elif kind == 'sequence':
                assert pair['sourceSHA256'] == item['sourceSHA256'] and pair['source'] == source, 'Sequence manuscript changed after verification'
            item['papers'][paper] = {}
            for phase in ['before', 'after']:
                row = pair[phase]
                if kind == 'er':
                    assert row['sourceSHA256'] == item['sourceSHA256'], 'ER manuscript changed after verification'
                original = (folder / row['svgFile']).resolve()
                assert original.is_relative_to(folder.resolve()), 'SVG path must stay inside its evidence directory'
                raw = original.read_bytes()
                raw_sha = sha256(raw).hexdigest()
                assert raw_sha == row['svgSHA256'], original
                if inputs is not None:
                    inputs[os.path.relpath(original, ROOT)] = raw_sha
                file = 'figures/' + f'{identifier}-{paper}-{phase}.svg'
                font_sha = flow['additionalFonts']['Liberation Mono']['sha256'] if kind == 'flow' else None
                (output / file).write_text(portable_svg(raw.decode('utf-8'), font_sha))
                dimensions = row['placement']['after'] if kind == 'flow' else row['dimensions']
                minimum = min(node['label']['font']['size'] for node in row['layout']['nodes']) * .75 if kind == 'flow' else row['minTextPt'] if kind == 'sequence' else row['native']['smallestTextPt']
                value = dict(file=file, rawSvgSHA256=raw_sha, svgSHA256=digest(output / file),
                             widthPt=dimensions['widthPt'], heightPt=dimensions['heightPt'], minPt=minimum,
                             fits=row['fits'], diagnostics=row.get('diagnostics', []))
                if kind == 'sequence':
                    value['captionContacts'] = row['captionContactCount']
                if kind == 'flow':
                    value['routeQuality'] = {k: row['observation'][k] for k in ['bends', 'crossings', 'contacts', 'overlaps']}
                item['papers'][paper][phase] = value
        result.append(item)
    return result


STYLE = '''*{box-sizing:border-box}body{margin:0;background:#f3f6f8;color:#142c39;font:16px/1.65 ReportJP,'Noto Sans CJK JP',sans-serif}main{max-width:1200px;margin:auto;padding:40px 24px 70px}a{color:#116c65;text-underline-offset:3px}h1{font-size:clamp(32px,5vw,54px);line-height:1.15;letter-spacing:-.03em;margin:12px 0 22px}h2{font-size:27px;line-height:1.3}h3{font-size:21px;line-height:1.4}p{margin:0 0 16px}.eyebrow{font-size:14px;text-transform:uppercase;letter-spacing:.12em;color:#386764}.intro{max-width:880px;font-size:19px}.actions{display:flex;gap:12px;flex-wrap:wrap;margin:24px 0 36px}.actions a{border:1px solid #b4c8ce;padding:10px 15px;border-radius:6px;background:white;text-decoration:none}.actions a:first-child{background:#146b61;color:white;border-color:#146b61}.case{margin:28px 0;padding:25px;border:1px solid #ccd9df;border-radius:9px;background:white}.note{max-width:900px;color:#415967}.pair{display:grid;grid-template-columns:1fr 1fr;gap:18px}.panel{min-width:0;border:1px solid #d7e0e5;padding:16px;border-radius:6px;background:#f8fafb}.panel h4{margin:0 0 6px;font-size:17px}.metric{font-size:14px;line-height:1.5;color:#3b5361}.panel img{display:block;max-width:100%;height:auto;margin:auto;background:white}.art{display:block;margin:16px 0;text-align:center}.limits{padding:20px;border-left:4px solid #856b2b;background:#fffaf0}table{width:100%;border-collapse:collapse;font-size:14px;margin:18px 0}th,td{padding:11px;text-align:left;border-bottom:1px solid #ccd9df}th{background:#eaf1f4}.scroll{overflow:auto}code,pre{font-family:ui-monospace,monospace}pre{padding:18px;background:#e8eff3;overflow:auto;font-size:14px}.hash{overflow-wrap:anywhere;font-size:13px}details{margin-top:18px}summary{cursor:pointer;font-size:16px;font-weight:600}.footer{margin-top:36px;font-size:14px;color:#4b636f}@media(max-width:760px){main{padding:28px 16px}.pair{grid-template-columns:1fr}.case{padding:16px}}'''


def html(output, core, selected, comparisons, evidence_relative, proofs=False):
    cards = []
    for item in selected:
        sections = []
        for paper in ['A5', 'A4']:
            panels = []
            for phase, label in [('before', 'RC28'), ('after', 'RC29')]:
                row = item['papers'][paper][phase]
                fit = 'Fits the paper' if row['fits'] else 'Exceeds the accepted paper width'
                metric = f'{row["widthPt"]:.2f} × {row["heightPt"]:.2f} pt · minimum {row["minPt"]:.3f} pt · {fit}'
                if 'captionContacts' in row:
                    metric += f' · caption contacts {row["captionContacts"]}'
                panels.append(f'<div class="panel"><h4>{paper} / {label}</h4><p class="metric">{escape(metric)}</p><a class="art" href="{escape(row["file"])}"><img src="{escape(row["file"])}" alt="{escape(item["title"])} — {paper} {label}"></a></div>')
            pair = '<div class="pair">' + ''.join(panels) + '</div>'
            sections.append(pair if paper == 'A5' else '<details><summary>Compare the A4 condition</summary>' + pair + '</details>')
        cards.append(f'<article class="case" id="{escape(item["id"])}"><h3>{escape(item["title"])}</h3><p class="note">{escape(item["note"])}</p>{"".join(sections)}<p><a href="{escape(item["source"])}" download>Download the exact manuscript</a></p></article>')
    evidence_relative = escape(evidence_relative)
    core = escape(core)
    table = ''.join(f'<tr><th>{engine.title()}</th><td>{report["counts"]["sharedConditions"]}</td><td>{len(report["regressions"])}</td><td>{len(report["newPasses"])}</td><td>{report["counts"]["retainedDiagnosticConditions"]}</td></tr>' for engine, report in comparisons.items())
    body = f'''<main><p class="eyebrow">Zugumi · 0.1.0-rc.29 · MIT</p><h1>More room for diagrams.<br>The original meaning stays intact.</h1><p class="intro">RC29 fits multiline ER headings, clears a crowded sequence condition with natural identifier breaks, and selects a smaller flowchart layout. Pending SDK requests are isolated from later edits. The public repository now contains the source and focused development commits.</p><nav class="actions"><a href="https://github.com/surimono-app/zugumi">Open the GitHub repository</a><a href="../../examples/browser.html">Try the offline playground</a><a href="proof-A4.pdf">A4 physical proof</a><a href="proof-A5.pdf">A5 physical proof</a><a href="../../docs/releases/rc29.md">Release notes</a></nav><h2>Measured before and after</h2><p>Screen previews resize to each column. Their apparent on-screen size is not a physical-size comparison; use the printed dimensions or the proof PDFs. The PDFs place the accepted RC29 drawings at 100%, inside 15 mm page margins.</p>{''.join(cards)}<h2>Validation results</h2><div class="scroll"><table><thead><tr><th>Browser</th><th>Catalogue conditions</th><th>New regressions</th><th>New clean passes</th><th>Retained diagnostic conditions</th></tr></thead><tbody>{table}</tbody></table></div><p>Each browser checks 360 unchanged manuscripts on A4 and A5. Focused tests additionally inspect heading rows, relationship endpoints and markers, caption and activation contacts, fixed layouts, explicit padding, request isolation and rollback. Source hashes, browsers, fonts and the final build identify every observation.</p><h2>Known limits</h2><div class="limits"><p>Two pre-existing contacts remain in the compact flowchart. The blocked left-hand sequence and the self-message control keep their earlier output. Blank-row ER headings retain the upstream Linux WebKit rejection; unsupported headings are not silently rewritten.</p><p>Passing these measurements does not certify every possible Mermaid drawing. These PDFs are browser-generated digital proofs. macOS WKWebView and physical printers were not tested in this release.</p></div><h2>Reproduce the results</h2><pre>bun install --frozen-lockfile
bun run check
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime.zip
python scripts/reproduce_rc29.py --previous-dist /path/to/rc28-mit/dist \\
  --runtime /tmp/zugumi-runtime.zip --output /tmp/zugumi-rc29-acceptance</pre><p>The compact handoff can include the exact comparison build at <code>baselines/rc28/dist</code>. Historical catalogue observations remain bound to their original RC28 build. The MIT amendment separately proves that its executable code was unchanged.</p><p><a href="{evidence_relative}/acceptance.json">Complete browser run</a> · <a href="report.json">Selected drawings and input hashes</a> · <a href="proofs.json">PDF geometry and fonts</a> · <a href="catalogue-comparison-chromium.json">Chromium catalogue</a> · <a href="catalogue-comparison-webkit.json">WebKit catalogue</a></p><p class="hash">Current core SHA-256<br><code>{core}</code></p><p class="footer">Original code: MIT. Bundled engines and fonts retain their own licenses. The public source history starts at the RC28 import; the recovered historical Git bundle remains a separate archive.</p></main>'''
    if not proofs:
        body = body.replace('<a href="proof-A4.pdf">A4 physical proof</a><a href="proof-A5.pdf">A5 physical proof</a>', '')
        body = body.replace('<a href="proofs.json">PDF geometry and fonts</a> · ', '')
        body = body.replace('use the printed dimensions or the proof PDFs. The PDFs place the accepted RC29 drawings at 100%, inside 15 mm page margins.', 'use the recorded dimensions. PDF proofs have not been generated for this report.')
        body = body.replace('These PDFs are browser-generated digital proofs.', 'This HTML report records browser SVG measurements.')
    page = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zugumi RC29 — paper layout review</title><style>' + font_css(re.sub('<[^>]+>', '', body)) + STYLE + '</style>' + body + '</html>'
    (output / 'index.html').write_text(page)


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
                    row = item['papers'][paper]['after']
                    assert row['fits'], (paper, item['id'])
                    assert digest(output / row['file']) == row['svgSHA256'], 'Proof SVG changed after selection'
                    assert digest(output / item['source']) == item['sourceSHA256'], 'Proof manuscript changed after selection'
                    svg = (output / row['file']).read_text()
                    content = f'<header><span>Zugumi RC29 · {escape(item["title"])}</span><span>{paper}</span></header><div class="art">{svg}</div><footer><span>{row["widthPt"]:.2f} × {row["heightPt"]:.2f} pt · min {row["minPt"]:.2f} pt</span><span>{number} / {len(selected)} · Actual size 100%</span></footer>'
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
                    entries.append(dict(id=item['id'], page=number, sourceSHA256=item['sourceSHA256'], minPrintedTextPt=minimum, svgSHA256=row['svgSHA256'], **size))
                book.set_metadata({'title': f'Zugumi RC29 {paper} physical proof', 'author': 'Zugumi', 'subject': 'Browser digital proof; physical printer not tested'})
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
    write_json(output / 'proofs.json', dict(kind='rc29-physical-proof', coreSHA256=core, passed=True, books=books, environment=environment, pageErrors=errors, externalRequests=network, physicalPrinterChecked=False, macOSWKWebViewChecked=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc29')
    parser.add_argument('--pdf', action='store_true')
    args = parser.parse_args()
    evidence, output = args.evidence.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    core = digest(ROOT / 'dist/zugumi.js')
    acceptance = read(evidence / 'acceptance.json')
    assert acceptance['passed'] is True and acceptance['completeAcceptance'] is True and acceptance['coreSHA256'] == core
    assert acceptance['baselineCoreSHA256'] == RC28_CORE
    assert read(ROOT / 'package.json')['version'] == '0.1.0-rc.29'
    comparisons, inputs = {}, {os.path.relpath(evidence / 'acceptance.json', ROOT): digest(evidence / 'acceptance.json')}
    for engine in ['chromium', 'webkit']:
        source = evidence / f'catalogue-comparison-{engine}.json'
        comparison = read(source)
        assert comparison['passed'] and comparison['comparable'] and comparison['after']['coreSHA256'] == core
        assert comparison['recordSHA256']['after'] == digest(evidence / f'development-{engine}.json')
        baseline = ROOT / f'evidence/rc28/development-{engine}.json'
        assert comparison['recordSHA256']['before'] == digest(baseline)
        assert comparison['after']['version'] == '0.1.0-rc.29' and comparison['before']['version'] == '0.1.0-rc.28'
        comparisons[engine] = comparison
        for path in (source, baseline, evidence / f'development-{engine}.json'):
            inputs[os.path.relpath(path, ROOT)] = digest(path)
        if source != output / source.name:
            shutil.copyfile(source, output / source.name)
    selected = selected_drawings(evidence, output, core, inputs)
    relative = os.path.relpath(evidence, output)
    if args.pdf:
        pdfs(output, core, selected)
        inputs[os.path.relpath(output / 'proofs.json', ROOT)] = digest(output / 'proofs.json')
    assert all(digest(ROOT / path) == value for path, value in inputs.items()), 'Evidence changed during report generation'
    assert digest(ROOT / 'dist/zugumi.js') == core, 'Build changed during report generation'
    html(output, core, selected, comparisons, relative, proofs=args.pdf)
    write_json(output / 'report.json', dict(kind='rc29-review', version='0.1.0-rc.29', coreSHA256=core, inputsSHA256=inputs,
        generatorSHA256=digest(Path(__file__)), selected=selected, summary={engine:dict(conditions=value['counts']['sharedConditions'], regressions=len(value['regressions']), newCleanPasses=len(value['newPasses']), retainedDiagnosticConditions=value['counts']['retainedDiagnosticConditions']) for engine,value in comparisons.items()}, physicalPrinterChecked=False))
    print('Prepared', output / 'index.html', flush=True)


if __name__ == '__main__':
    main()
