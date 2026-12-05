"""Print each RC14 paper-choice manuscript, including an explicit page for constraints."""

import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont

from browser_env import ROOT, browser_session, write_json
from make_development_reader import TITLES
from print_layout_specimens import PAPER, physical_page


def diagnostic_page(page, size, row, rec, paired_page):
    width, height = PAPER[size]
    messages = [item['message'] for item in rec['diagnostics']]
    assert messages
    overflow = all(d['code'] == 'paper.overflow' for d in rec['diagnostics'])
    authored = {d['code'] for d in rec['diagnostics']} == {'native-label-geometry'}
    title = '作者指定の配置に文字の重なりがあります' if authored else 'この指定条件では本文に収まりません' if overflow else 'この組版指定には対応していません'
    action = '読みやすい文字寸法のまま、指定した本文の幅と高さに収められませんでした。用紙を広げるか、原稿を分けてください。' if overflow else 'この図種では向きの比較を利用できません。原稿の orientation=auto を外して組版してください。'
    if authored: action = '作者による位置指定を保っています。原稿の UpdateRelStyle の値を調整してから、図を確認してください。'
    note = f'同じ内容で向きの比較を許可した原稿は {paired_page} ページです。' if paired_page else '原稿と診断内容は、見本帳の編集画面でも確認できます。'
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
<footer><span>{escape(TITLES[row['type']])}　組版の診断</span><span>図の出力なし</span></footer></article></html>''')
    page.evaluate('document.fonts.ready')
    rect = page.locator('section').evaluate('e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]}')
    assert rect[3] * 25.4 / 96 < height - 15, (row['id'], rect)
    return page.pdf(prefer_css_page_size=True, print_background=True), messages


def build(record, output):
    measured = json.loads(record.read_text())
    core = sha256((ROOT / 'dist/zugumi.js').read_bytes()).hexdigest()
    assert measured['coreSHA256'] == core
    manifest = json.loads((ROOT / 'fixtures/paper-cases/manifest.json').read_text())['cases']
    wanted = {case['id'] for case in manifest}
    docs = {case['id']: case for case in measured['cases'] if case['id'] in wanted}
    assert set(docs) == wanted
    page_numbers = {case['id']: i + 1 for i, case in enumerate(manifest)}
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
                    rec = row['papers'][size]
                    entry = {'page': len(entries) + 1, 'id': id_, 'type': row['type'], 'sourceSHA256': row['sourceSHA256']}
                    if rec['ok'] and not rec['diagnostics']:
                        svg = output / 'figures' / (id_ + '-' + size + '.svg')
                        raw, margins = physical_page(page, svg.read_text(), size, row['title'], TITLES[row['type']] + f"　最小文字 {rec['minPt']:.1f} pt")
                        entry.update(outcome='drawn', anchors=row['anchors'], svgSHA256=sha256(svg.read_bytes()).hexdigest(), marginsMm=[round(m, 2) for m in margins])
                    else:
                        paired = page_numbers.get(case.get('pair', '') + '-auto') if case.get('orientation') == 'preserve' else None
                        raw, messages = diagnostic_page(page, size, row, rec, paired)
                        entry.update(outcome='diagnosed', messages=messages, codes=[d['code'] for d in rec['diagnostics']])
                    with fitz.open(stream=raw, filetype='pdf') as one:
                        assert len(one) == 1, (id_, size, len(one))
                        sheet = one[0]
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
                book.set_metadata({'title': f'図組 RC14 向きと長文の実寸見本 {size}', 'author': 'Zugumi'})
                destination = output / f'paper-{size}.pdf'
                book.save(destination, garbage=4, deflate=True, no_new_id=True)
            books[size] = {'path': destination.relative_to(ROOT).as_posix(), 'sha256': sha256(destination.read_bytes()).hexdigest(), 'pages': entries}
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
    result = {'environment': env, 'coreSHA256': core, 'books': books, 'externalRequests': [], 'physicalPrinterChecked': False}
    write_json(output / 'printed.json', result)
    print({size: {'pages': len(book['pages']), 'drawn': sum(p['outcome'] == 'drawn' for p in book['pages'])} for size, book in books.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', type=Path, default=ROOT / 'evidence/rc14/cases/current-chromium.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc14')
    args = parser.parse_args()
    build(args.record, args.output)
