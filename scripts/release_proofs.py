"""Print accepted SVGs at their exact physical size for release proof books.

The input is a source-bound comparison report. Overflow produces an explicit
explanation page, never a smaller drawing represented as a successful proof.
"""

from html import escape
import re
import subprocess
import xml.etree.ElementTree as ET

import fitz

from browser_env import browser_session, write_json
from make_rc28_report import font_css, print_document
from make_rc33_report import XML, digest, printed_characters, require
from make_rc36_report import metric, proof_content
from print_layout_specimens import PAPER

PAPERS = ("A4", "A5")
ENGINES = ("chromium", "webkit")


def make_pdfs(output, selected, core, *, release_name, version):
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
                    header = f'<header><span>Zugumi {release_name.upper()} · {engine.title()} · {escape(item["title"])}</span><span>{paper}</span></header>'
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
                book.set_metadata(dict(title=f'Zugumi {release_name.upper()} {paper} physical proof', author='Zugumi', subject='Chromium conversion of Chromium and WebKit SVGs; physical printer not checked'))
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
    write_json(output / 'proofs.json', dict(kind=release_name + '-physical-proof', version=version, passed=True, coreSHA256=core,
        printBrowser='chromium', drawingBrowsers=list(ENGINES), environment=environment,
        externalRequests=network, pageErrors=errors, books=books,
        macOSWKWebViewChecked=False, physicalPrinterChecked=False))
    return books

