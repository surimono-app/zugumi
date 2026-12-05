"""Print the current readability and chart manuscripts at their measured physical size."""

import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont

from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from make_readability_reader import TITLES, manuscripts
from print_layout_specimens import PAPER, physical_page


def verified_svg(artwork, result, figure):
    """Follow the measurement's raw SVG through font embedding to print input."""
    raw = (artwork / result['svgFile']).read_bytes()
    assert sha256(raw).hexdigest() == result['svgSHA256'], ('measured SVG hash', result['svgFile'])
    expected = portable(raw.decode('utf-8')).encode('utf-8')
    printed = figure.read_bytes()
    assert printed == expected, ('print SVG differs from measurement', str(figure))
    return printed.decode('utf-8')


def diagnostic_page(page, size, row, rec, print_note=None):
    width, height = PAPER[size]
    messages = [item['message'] for item in rec['diagnostics']]
    assert messages
    overflow = all(d['code'] == 'paper.overflow' for d in rec['diagnostics'])
    title = 'この指定条件では本文に収まりません' if overflow else '原稿の条件を確認してください'
    action = '読みやすい文字寸法のまま、指定した本文の幅と高さに収められませんでした。用紙を広げるか、原稿を分けてください。' if overflow else '診断に示された原稿の指定を確認し、編集画面で再度組版してください。'
    note = '原稿と診断内容は、見本帳の編集画面でも確認できます。'
    page.set_content(f'''<!doctype html><html lang="ja"><meta charset="utf-8"><style>
@page{{size:{width}mm {height}mm;margin:0}}*{{box-sizing:border-box}}html,body{{margin:0;background:white}}
article{{position:relative;width:{width}mm;height:{height}mm;color:#29483f;font-family:'Noto Sans CJK JP',sans-serif}}
header,footer{{position:absolute;left:15mm;right:15mm;font-size:7.5pt;display:flex;justify-content:space-between}}
header{{top:6mm;border-bottom:.4pt solid #b7c3bc;padding-bottom:1.2mm}}footer{{bottom:5mm}}
section{{position:absolute;left:15mm;right:15mm;top:22mm;font-size:10pt;line-height:1.8}}
h1{{font-size:15pt;line-height:1.5;margin:0 0 8mm}}p{{margin:0 0 5mm}}.reason{{border-left:2pt solid #946f30;padding-left:4mm}}
</style><article><header><span>{escape(row['title'])}</span><span>{size}</span></header>
<section><h1>{title}</h1><p>{escape(row['caption'])}</p><div class="reason">{''.join('<p>'+escape(text)+'</p>' for text in messages)}</div>
<p>{escape(note)}</p><p>{escape(action)}</p></section>
<footer><span>{escape(TITLES[row['type']])}　組版の診断{('　' + escape(print_note)) if print_note else ''}</span><span>図の出力なし</span></footer></article></html>''')
    page.evaluate('document.fonts.ready')
    rect = page.locator('section').evaluate('e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]}')
    assert rect[3] * 25.4 / 96 < height - 15, (row['id'], rect)
    return page.pdf(prefer_css_page_size=True, print_background=True), messages


def normalize_page_size(sheet, size):
    """Use the physical paper rectangle without changing content-stream scale.

    Chromium rounds CSS page sizes by fractions of a point. Changing only the
    PDF page box keeps every glyph and stroke at its measured printed size.
    """
    width, height = PAPER[size]
    sheet.set_mediabox(fitz.Rect(0, 0, width * 72 / 25.4, height * 72 / 25.4))


def build(record, output, dist, *, manifest=None, title="読みやすさと図種の実寸見本", artwork=None, exact_page_size=False):
    measured = json.loads(record.read_text())
    core = sha256((dist / 'zugumi.js').read_bytes()).hexdigest()
    assert measured['coreSHA256'] == core
    manifest = manuscripts() if manifest is None else manifest
    artwork = record.parent / 'current-svg' if artwork is None else artwork
    wanted = {case['id'] for case in manifest}
    docs = {case['id']: case for case in measured['cases'] if case['id'] in wanted}
    assert set(docs) == wanted
    books = {}
    previews = output / 'printed'
    previews.mkdir(parents=True, exist_ok=True)
    with browser_session(engine='chromium', strict=True) as (ctx, env, network):
        page = ctx.new_page()
        for size in ('A4', 'A5'):
            entries = []
            with fitz.open() as book:
                for case in manifest:
                    row, id_ = docs[case['id']], case['id']
                    assert row['sourceSHA256'] == sha256(case['sourcePath'].read_bytes()).hexdigest(), id_
                    rec = row['papers'][size]
                    entry = {'page': len(entries) + 1, 'id': id_, 'type': row['type'], 'sourceSHA256': row['sourceSHA256']}
                    if case.get('printNote'):
                        entry['printNote'] = case['printNote']
                    if rec['ok'] and not rec['diagnostics']:
                        svg = output / 'figures' / (id_ + '-' + size + '.svg')
                        markup = verified_svg(artwork, rec, svg)
                        subtitle = TITLES[row['type']] + f"　最小文字 {rec['minPt']:.1f} pt"
                        if case.get('printNote'):
                            subtitle += '　' + case['printNote']
                        raw, margins = physical_page(page, markup, size, row['title'], subtitle)
                        entry.update(outcome='drawn', anchors=row['anchors'], svgSHA256=sha256(svg.read_bytes()).hexdigest(), measuredSvgSHA256=rec['svgSHA256'], marginsMm=[round(m, 2) for m in margins])
                    else:
                        raw, messages = diagnostic_page(page, size, row, rec, case.get('printNote'))
                        entry.update(outcome='diagnosed', messages=messages, codes=[d['code'] for d in rec['diagnostics']])
                    with fitz.open(stream=raw, filetype='pdf') as one:
                        assert len(one) == 1, (id_, size, len(one))
                        sheet = one[0]
                        if exact_page_size:
                            normalize_page_size(sheet, size)
                        body = sheet.rect + (0, 14.5 * 72 / 25.4, 0, -13 * 72 / 25.4)
                        text = ''.join(sheet.get_text(clip=body).split())
                        expected = entry.get('anchors', entry.get('messages', []))
                        missing = [label for label in expected if ''.join(label.split()) not in text]
                        assert not missing, (id_, size, missing)
                        spans = [span for block in sheet.get_text('dict', clip=body)['blocks'] if 'lines' in block for line in block['lines'] for span in line['spans'] if span['text'].strip()]
                        assert spans, (id_, size)
                        points = min(span['size'] for span in spans)
                        entry['minTextPt'] = round(points, 3)
                        if rec['ok'] and not rec['diagnostics']:
                            assert abs(points - rec['minPt']) < .3, (id_, size, points, rec['minPt'])
                            assert min(margins) > 14.7 and len(sheet.get_drawings()) >= 2
                        else:
                            assert points >= 9.5, (id_, size, points)
                        book.insert_pdf(one)
                    entries.append(entry)
                book.set_toc([[1, docs[e['id']]['title'], e['page']] for e in entries])
                book.set_metadata({'title': f"図組 {measured['version']} {title} {size}", 'author': 'Zugumi'})
                destination = output / f'paper-{size}.pdf'
                book.save(destination, garbage=4, deflate=True, no_new_id=True)
            books[size] = {'path': destination.relative_to(ROOT).as_posix() if destination.is_relative_to(ROOT) else str(destination), 'sha256': sha256(destination.read_bytes()).hexdigest(), 'pages': entries}
            cards = []
            with fitz.open(destination) as pdf:
                for entry in entries:
                    sheet = pdf[entry['page'] - 1]
                    pix = sheet.get_pixmap(matrix=fitz.Matrix(1.2, 1.2), alpha=False)
                    target = previews / f"{entry['id']}-{size}.png"
                    pix.save(target)
                    thumb = Image.open(target).convert('RGB')
                    thumb.thumbnail((276, 390))
                    card = Image.new('RGB', (300, 425), '#eef2ed')
                    card.paste(thumb, ((300 - thumb.width) // 2, 5))
                    draw = ImageDraw.Draw(card)
                    draw.text((10, 400), f"{entry['page']:02}  {entry['id']}", font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 10), fill='#24312d')
                    cards.append(card)
            contact = Image.new('RGB', (300 * 4, 425 * ((len(cards) + 3) // 4)), '#eef2ed')
            for i, card in enumerate(cards):
                contact.paste(card, ((i % 4) * 300, (i // 4) * 425))
            contact.save(previews / f'contact-{size}.png')
        page.close()
        assert not network, network
    result = {'environment': env, 'coreSHA256': core, 'measurementsSHA256': sha256(record.read_bytes()).hexdigest(), 'books': books, 'externalRequests': [], 'physicalPrinterChecked': False}
    write_json(output / 'printed.json', result)
    print({size: {'pages': len(book['pages']), 'drawn': sum(p['outcome'] == 'drawn' for p in book['pages'])} for size, book in books.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', type=Path, default=ROOT / 'evidence/rc15/cases/current-chromium.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc15')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--artwork', type=Path, help='Measured raw SVG directory; defaults to current-svg beside the record.')
    args = parser.parse_args()
    build(args.record, args.output, args.dist, artwork=args.artwork)
