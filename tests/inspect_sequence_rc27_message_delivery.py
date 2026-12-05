"""Repaint final RC27 message labels and the actual RC26 counterparts.

The image document, text control, ink control and XML identity are independent
SVG loads. The established threshold and half-open per-character regions are
reused unchanged. Known retained contacts are named explicitly, never counted
as successful clearance.
"""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from inspect_native_label_readability import inspect as audit_saved
from inspect_sequence_delivery_characters import verify_mapping
from inspect_sequence_layout_delivery import (
    LOAD_FONTS, MEASURE as CHARACTER_MEASURE, glyph_pixel_region,
    pixel_difference, sha_file,
)

RELEASE = '0.1.0-rc.27'
BASE_RELEASE = '0.1.0-rc.26'
BASE_CORE = '846d9f4a26b789fc3027d264e275ba1fdd176e9514f1d216aceb62c7203f700e'
TARGETS = (
    'seq-message-middle-active', 'seq-message-crossing-return',
    'seq-height-nested-activation', 'seq-height-authored-two-blanks',
    'seq-height-par-branches', 'seq-message-tight-control',
    'seq-height-self-message', 'seq-height-self-markers',
    'seq-self-active-short', 'seq-self-active-markers', 'seq-self-tight-control',
)
BASE_CONTACTS = {
    'seq-message-tight-control': ('InventoryTransactionReady', 'InventoryTransactionResult'),
    'seq-height-self-message': ('inspect', 'inspected'),
    'seq-height-self-markers': ('inspect', 'inspected'),
    'seq-self-active-short': ('inspect', 'inspected'),
    'seq-self-active-markers': ('cancel', 'canceled', 'retry', 'retried'),
    'seq-self-tight-control': ('InventoryTransactionReady', 'InventoryTransactionResult'),
}

HELPERS = (
    'scripts/browser_env.py', 'scripts/make_development_reader.py',
    'tests/inspect_sequence_layout_delivery.py',
    'tests/inspect_native_label_readability.py',
    'tests/browser_native_readability.ts',
    'tests/inspect_sequence_delivery_characters.py',
)
MEASURE = CHARACTER_MEASURE.replace(
    "svg.querySelectorAll('text.loopText,text.sectionTitle')",
    "svg.querySelectorAll('text.messageText')",
)
assert MEASURE != CHARACTER_MEASURE
MESSAGE_IDENTITIES = r'''() => {
 const svg=document.querySelector('svg'),labels=[...svg.querySelectorAll('text.messageText')];
 const seen=new Set(),rows=[];
 for(const event of svg.querySelectorAll('[data-et="message"]')){
  const owned=[];let sibling=event.previousElementSibling;
  while(sibling?.matches('text.messageText')){owned.unshift(sibling);sibling=sibling.previousElementSibling;}
  for(const [row,label] of owned.entries()){
   if(seen.has(label))throw Error('message row has multiple owners');seen.add(label);
   rows.push({index:labels.indexOf(label),row,id:event.getAttribute('data-id'),from:event.getAttribute('data-from'),to:event.getAttribute('data-to'),text:label.textContent});
  }
 }
 if(seen.size!==labels.length||rows.some(row=>row.index<0||!row.id||!row.from||!row.to))throw Error('unbound message label');
 return rows.sort((a,b)=>a.index-b.index);
}'''
VARIANTS = r'''source => {
 const make=kind=>{const doc=new DOMParser().parseFromString(source,'image/svg+xml');
  if(kind==='ink')doc.querySelectorAll('text,rect,line,path,polygon,polyline,circle,ellipse,foreignObject,use,image').forEach(e=>{
   if(!e.matches('text.messageText,[data-zg-role="paper"]'))e.style.setProperty('visibility','hidden','important');
  });
  if(kind==='message')doc.querySelectorAll('text.messageText').forEach(e=>e.style.setProperty('visibility','hidden','important'));
  return new XMLSerializer().serializeToString(doc.documentElement);};
 return {identity:make('identity'),ink:make('ink'),message:make('message')};
}'''


def contained(base, relative):
    path = (base / relative).resolve()
    assert path.is_relative_to(base.resolve()) and path.is_file(), relative
    return path


def expected_contacts(name, paper, phase):
    if name == 'seq-height-par-branches' and paper == 'A5':
        return {'inspected', 'authorize', 'authorized'} | ({'persisted'} if phase == 'before' else set())
    if phase == 'before' and paper == 'A5' and name in ('seq-height-self-message', 'seq-height-self-markers'):
        return {'inspect', 'inspected', 'persisted'}
    if name in ('seq-message-tight-control', 'seq-self-tight-control'):
        return set(BASE_CONTACTS[name])
    if name in ('seq-height-self-message', 'seq-height-self-markers', 'seq-self-active-short') and paper == 'A5' and phase == 'after':
        return {'inspected'}
    if phase == 'before':
        return set(BASE_CONTACTS.get(name, ()))
    return set()


def validate_message_pixels(row):
    """Every observed contact must belong to an explicit retained control."""
    proof = row['imagePixelProof']
    assert proof['threshold'] == 8
    assert proof['identity']['differentPixels'] == 0, 'XML identity changed pixels'
    assert proof['glyphs'], 'missing glyph observations'
    assert set(row['expectedContactTexts']) == expected_contacts(row['id'], row['paper'], row['phase']), 'retained contact policy changed'
    assert all(isinstance(glyph[key], int) and glyph[key] >= 0 for glyph in proof['glyphs'] for key in ('inkHiddenPixels', 'messageHiddenPixels'))
    assert all(glyph['messageHiddenPixels'] > 0 for glyph in proof['glyphs']), 'message control did not remove each glyph'
    detected = {glyph['text'] for glyph in proof['glyphs'] if glyph['inkHiddenPixels'] > 0}
    expected = set(row['expectedContactTexts'])
    assert detected == expected, ('unexpected or missing contact', sorted(expected), sorted(detected))
    assert row['visibility']['svgUnchanged']
    assert row['sourceAudit']['complete']
    assert row['loadedFonts'] and all(font['status'] == 'loaded' for font in row['loadedFonts'])
    assert row['embeddedFonts'] and all(font['bytes'] > 0 for font in row['embeddedFonts'])


def repaint(page, row, source, image_path, output, stem):
    controls_dir = output.parent / 'message-delivery-svg'
    png_dir = output.parent / 'message-delivery-png'
    controls_dir.mkdir(exist_ok=True)
    png_dir.mkdir(exist_ok=True)
    controls = {}
    for name, svg in page.evaluate(VARIANTS, source).items():
        path = controls_dir / (stem + '-' + name + '.svg')
        path.write_text(svg)
        controls[name] = dict(path=path.relative_to(output.parent).as_posix(), sha256=sha_file(path))
    page.set_content('<!doctype html><meta charset="utf-8"><body><img style="width:1200px;height:auto" alt=""></body>')

    def painting(path, name):
        dimensions = page.evaluate("""async url=>{const image=document.querySelector('img');image.src=url;await image.decode();const b=image.getBoundingClientRect();return{width:b.width,height:b.height};}""", path.as_uri())
        png = png_dir / (stem + '-' + name + '.png')
        page.locator('img').screenshot(path=png)
        return png, Image.open(png).convert('RGB'), dimensions

    normal_path, normal, dimensions = painting(image_path, 'normal')
    paintings = {}
    for name in controls:
        path, painted, dims = painting(output.parent / controls[name]['path'], name)
        assert dims == dimensions and painted.size == normal.size
        paintings[name] = painted
        controls[name].update(png=path.relative_to(output.parent).as_posix(), pngSHA256=sha_file(path))
    vb = row['visibility']['viewBox']
    scale = min(dimensions['width'] / vb['width'], dimensions['height'] / vb['height'])
    matrix = [scale, 0, 0, scale, (dimensions['width'] - scale * vb['width']) / 2 - scale * vb['x'], (dimensions['height'] - scale * vb['height']) / 2 - scale * vb['y']]
    glyphs = []
    identities = {item['index']: item for item in row['messageIdentities']}
    for message in row['visibility']['captions']:
        identity = identities[message['index']]
        assert identity['text'] == message['text']
        for glyph in message['chars']:
            box = glyph['box']
            region = glyph_pixel_region(matrix[0] * box['x'] + matrix[4], matrix[3] * box['y'] + matrix[5], scale * box['width'], scale * box['height'], normal.size)
            assert region[2] > region[0] and region[3] > region[1]
            glyphs.append(dict(messageIndex=message['index'], messageID=identity['id'], row=identity['row'], text=message['text'], charIndex=glyph['index'], char=glyph['char'], roi=region, inkHiddenPixels=pixel_difference(normal, paintings['ink'], region), messageHiddenPixels=pixel_difference(normal, paintings['message'], region)))
    row['imagePixelProof'] = dict(normal=normal_path.relative_to(output.parent).as_posix(), normalSHA256=sha_file(normal_path), size=list(normal.size), projection=dict(matrix=matrix, **dimensions), threshold=8, identity=dict(path=controls['identity']['png'], sha256=controls['identity']['pngSHA256'], differentPixels=pixel_difference(normal, paintings['identity'])), controls=controls, glyphs=glyphs, mutation='Original and controls are independent file-backed img documents. Identity only serializes XML. Ink control hides all painted elements except message text and the paper. Message control hides only message text. Element geometry is unchanged.')


def capture(page, args, report, displayed, name, paper, phase, output):
    originals = {item['id']: item for item in report['cases']}
    original = originals[name]
    item = original['papers'][paper]
    assert item['ok'] and item['sourcePreserved']
    folder = 'current' if phase == 'after' else 'before'
    raw_path = contained(args.evidence / f'cases/{folder}-svg', item['svgFile'])
    assert sha_file(raw_path) == item['svgSHA256']
    figure = displayed[name]['papers'][paper] if phase == 'after' else displayed[name]['baselineFigures'][paper]
    image_path = contained(args.evidence, figure['image'])
    source = image_path.read_text()
    assert source == portable(raw_path.read_text()), 'portable differs from the measured actual bundle output'
    manuscript = contained(ROOT, original['path'])
    assert sha_file(manuscript) == original['sourceSHA256']
    fonts = page.evaluate(LOAD_FONTS, source)
    visibility = page.evaluate(MEASURE)
    identities = page.evaluate(MESSAGE_IDENTITIES)
    assert len(identities) == len(visibility['captions'])
    audit = audit_saved(page, manuscript.read_text(), source, 'sequenceDiagram')
    assert audit == item['profile']['readability']
    embedded = [b64decode(data, validate=True) for data in re.findall(r'url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)', source)]
    row = dict(id=name, paper=paper, phase=phase, release=report['version'], coreSHA256=report['coreSHA256'], expectedContactTexts=sorted(expected_contacts(name, paper, phase)), sourceFile=manuscript.relative_to(ROOT).as_posix(), sourceSHA256=sha_file(manuscript), svgFile=image_path.relative_to(ROOT).as_posix(), svgSHA256=sha_file(image_path), rawSVGPath=raw_path.relative_to(ROOT).as_posix(), rawSVGSHA256=sha_file(raw_path), request=dict(paper=paper, paperFit='auto', nativeOrientation='preserve', theme='sumikei'), visibility=visibility, messageIdentities=identities, sourceAudit=audit, loadedFonts=fonts, embeddedFonts=[dict(bytes=len(data), sha256=sha256(data).hexdigest()) for data in embedded])
    repaint(page, row, source, image_path, output, f'message-{phase}-{name}-{paper}-{args.browser}')
    assert sha_file(image_path) == row['svgSHA256']
    return row


def inspect(args):
    args.evidence = args.evidence.resolve()
    args.dist = args.dist.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    core = sha_file(args.dist / 'zugumi.js')
    reports = {}
    report_paths = {}
    for phase, folder, version, digest in [('after', 'current', RELEASE, core), ('before', 'before', BASE_RELEASE, BASE_CORE)]:
        path = args.evidence / f'cases/{folder}-chromium.json'
        report = json.loads(path.read_text())
        assert report['version'] == version and report['coreSHA256'] == digest
        assert report['mode'] == ('proof' if phase == 'after' else 'view')
        assert report['theme'] == 'sumikei' and not report['pageErrors'] and not report['externalRequests']
        reports[phase], report_paths[phase] = report, path
    reader = args.evidence / 'index.html'
    match = re.search(r'<script id="records" type="application/json">(.*?)</script>', reader.read_text(), re.S)
    assert match
    displayed = json.loads(match[1])
    cases, controls, errors, failures = {}, {}, [], []
    with tempfile.TemporaryDirectory(prefix='zugumi-message-delivery-', dir=reader.parent) as temp:
        directory = Path(temp)
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_native_readability.ts'), '--target', 'browser', '--outfile', str(directory / 'probe.js')], check=True, capture_output=True, text=True)
        (directory / 'host.html').write_text('<!doctype html><meta charset="utf-8"><script src="probe.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
            page = ctx.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto((directory / 'host.html').as_uri())
            characters = verify_mapping(page, CHARACTER_MEASURE)
            assert characters['passed'], characters['failures']
            for phase, destination in [('before', controls), ('after', cases)]:
                for name in TARGETS:
                    for paper in ('A4', 'A5'):
                        key = name + '-' + paper
                        try:
                            row = capture(page, args, reports[phase], displayed, name, paper, phase, output)
                            destination[key] = row
                            validate_message_pixels(row)
                        except AssertionError as error:
                            failures.append(dict(case=key, phase=phase, error=str(error)))
            page.close()
            if network or errors:
                failures.append(dict(environment=True, network=network, errors=errors))
    assert core == sha_file(args.dist / 'zugumi.js')
    receipt = dict(kind='final-portable-sequence-messages', release=RELEASE, coreSHA256=core, baselineRelease=BASE_RELEASE, baselineCoreSHA256=BASE_CORE, environment=environment, strictEnvironment=True, generatorSHA256=sha_file(Path(__file__)), measurementSHA256=sha256((LOAD_FONTS + '\n' + MEASURE + '\n' + MESSAGE_IDENTITIES + '\n' + VARIANTS).encode()).hexdigest(), helperSHA256={name: sha_file(ROOT / name) for name in HELPERS}, readerPath=reader.relative_to(ROOT).as_posix(), readerSHA256=sha_file(reader), reportPaths={phase: path.relative_to(ROOT).as_posix() for phase, path in report_paths.items()}, reportSHA256={phase: sha_file(path) for phase, path in report_paths.items()}, cases=cases, baselineControls=controls, characterMapping=characters, pageErrors=errors, externalRequests=network, failures=failures, passed=not failures)
    write_json(output, receipt)
    assert not failures, failures
    print(args.browser, len(cases), 'current message repaints and', len(controls), 'actual RC26 controls passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--evidence', type=Path, default=ROOT / 'evidence/rc27')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, required=True)
    inspect(parser.parse_args())
