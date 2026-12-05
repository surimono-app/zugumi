"""Repaint font-embedded RC24 sequence SVGs through independent image documents."""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from inspect_native_label_readability import inspect as audit_saved
from PIL import Image, ImageChops

TARGETS = (
    ('seq-clearance-critical-both-six', 'A4'),
    ('seq-clearance-critical-both-six', 'A5'),
    ('seq-clearance-critical-long-six', 'A4'),
    ('seq-clearance-critical-long-six', 'A5'),
    ('seq-identifier-authored-blank', 'A4'),
    ('seq-identifier-authored-blank', 'A5'),
    ('seq-identifier-nested-active', 'A4'),
    ('seq-identifier-nested-active', 'A5'),
    ('seq-identifier-unbroken-control', 'A5'),
)
LOAD_FONTS = r'''async source => {
 const doc=new DOMParser().parseFromString(source,'image/svg+xml');
 document.body.replaceChildren(document.importNode(doc.documentElement,true));
 const fonts=[...new Set([...document.querySelectorAll('text')].map(t=>getComputedStyle(t).font))];
 await Promise.all(fonts.map(font=>document.fonts.load(font)));await document.fonts.ready;
 return [...document.fonts].map(f=>({family:f.family,status:f.status}));
}'''
MEASURE = r'''() => {
 const svg=document.querySelector('svg'),before=svg.outerHTML,root=svg.getCTM().inverse();
 const box=(b,e)=>{const m=root.multiply(e.getCTM());const p=[[b.x,b.y],[b.x+b.width,b.y],[b.x,b.y+b.height],[b.x+b.width,b.y+b.height]].map(([x,y])=>({x:m.a*x+m.c*y+m.e,y:m.b*x+m.d*y+m.f}));const x=Math.min(...p.map(v=>v.x)),y=Math.min(...p.map(v=>v.y));return {x,y,width:Math.max(...p.map(v=>v.x))-x,height:Math.max(...p.map(v=>v.y))-y};};
 const paintBox=e=>{const b=box(e.getBBox(),e),m=root.multiply(e.getCTM()),s=getComputedStyle(e),stroke=s.stroke==='none'?0:parseFloat(s.strokeWidth)*Math.hypot(m.a,m.b)/2;return{x:b.x-stroke,y:b.y-stroke,width:b.width+stroke*2,height:b.height+stroke*2};};
 const captions=[...svg.querySelectorAll('text.loopText,text.sectionTitle')].map((t,index)=>{
  const text=t.textContent??'',whiteSpace=getComputedStyle(t).whiteSpace;
  if(t.children.length||Array.from(text).length!==text.length)throw Error('Unsupported SVG character structure');
  const collapse=['normal','nowrap'].includes(whiteSpace),preserve=['pre','pre-wrap','break-spaces'].includes(whiteSpace);
  if(!collapse&&!preserve||preserve&&/[\r\n]/u.test(text))throw Error('Unsupported SVG white-space mode');
  let xmlSpace=null;for(let e=t;e&&xmlSpace===null;e=e.parentElement)xmlSpace=e.getAttributeNS('http://www.w3.org/XML/1998/namespace','space');
  if(xmlSpace!==null&&!['default','preserve'].includes(xmlSpace))throw Error('Unsupported xml:space');
  const renderedText=collapse?text.replace(/[\t\r\n ]+/gu,' ').replace(/^ | $/gu,''):text;
  const renderedCharCount=t.getNumberOfChars();
  if(renderedText.length!==renderedCharCount)throw Error('SVG rendered character count differs from white-space normalization');
  const chars=Array.from({length:renderedCharCount},(_,i)=>({index:i,char:renderedText[i]})).filter(c=>c.char&&!/[\s\u200b]/u.test(c.char)).map(c=>({...c,box:box(t.getExtentOfChar(c.index),t)}));
  return{index,text,renderedText,renderedCharCount,whiteSpace,xmlSpace,box:box(t.getBBox(),t),chars};
 });
 const activations=[...svg.querySelectorAll('rect[class^="activation"]')].map(paintBox);
 const messages=[...svg.querySelectorAll('line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1')].map(paintBox);
 const frames=[...svg.querySelectorAll('line.loopLine,polygon.labelBox,text.labelText')].map(paintBox);
 const backgrounds=[...svg.querySelectorAll('[data-zg-sequence-caption-background]')].map(paintBox);
 const overlap=(a,b)=>a.x<b.x+b.width-.01&&a.x+a.width>b.x+.01&&a.y<b.y+b.height-.01&&a.y+a.height>b.y+.01;
 const contacts=captions.flatMap(c=>[...activations.map((b,i)=>({kind:'activation',index:i,box:b})),...messages.map((b,i)=>({kind:'message',index:i,box:b}))].filter(o=>overlap(c.box,o.box)).map(o=>({caption:c.index,kind:o.kind,index:o.index})));
 const obstacles=[...activations.map((b,i)=>({kind:'activation',index:i,box:b})),...messages.map((b,i)=>({kind:'message',index:i,box:b})),...frames.map((b,i)=>({kind:'frame',index:i,box:b}))];
 const frameContacts=captions.flatMap(c=>frames.map((b,i)=>({kind:'frame',index:i,box:b})).filter(o=>overlap(c.box,o.box)).map(o=>({caption:c.index,kind:o.kind,index:o.index})));
 const backgroundContacts=backgrounds.flatMap((b,i)=>obstacles.filter(o=>overlap(b,o.box)).map(o=>({background:i,kind:o.kind,index:o.index})));
 const v=svg.viewBox.baseVal;
 return {viewBox:{x:v.x,y:v.y,width:v.width,height:v.height},captions,activationBoxes:activations,messageBoxes:messages,frameBoxes:frames,backgroundBoxes:backgrounds,captionContacts:contacts,frameContacts,backgroundContacts,svgUnchanged:svg.outerHTML===before};
}'''
VARIANTS = r'''source => {
 const make=kind=>{const doc=new DOMParser().parseFromString(source,'image/svg+xml');
  if(kind==='ink')doc.querySelectorAll('line.actor-line,rect[class^="activation"],line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1,line.loopLine,polygon.labelBox,text.labelText').forEach(e=>e.style.setProperty('visibility','hidden','important'));
  if(kind==='caption')doc.querySelectorAll('text.loopText,text.sectionTitle').forEach(e=>e.style.setProperty('visibility','hidden','important'));
  return new XMLSerializer().serializeToString(doc.documentElement);};
 return {identity:make('identity'),ink:make('ink'),caption:make('caption')};
}'''


def sha_file(path):
    return sha256(path.read_bytes()).hexdigest()


def pixel_difference(left, right, region=None):
    if region:
        left, right = left.crop(region), right.crop(region)
    return sum(max(pixel) >= 8 for pixel in ImageChops.difference(left, right).get_flattened_data())


def glyph_pixel_region(x, y, width, height, image_size):
    """Select pixels whose centers lie inside the half-open glyph rectangle."""
    image_width, image_height = image_size
    return [max(0, min(image_width, ceil(x - .5))),
            max(0, min(image_height, ceil(y - .5))),
            max(0, min(image_width, ceil(x + width - .5))),
            max(0, min(image_height, ceil(y + height - .5)))]


def check_case(row):
    assert row['visibility']['svgUnchanged']
    assert row['sourceAudit']['complete']
    assert row['loadedFonts'] and all(f['status'] == 'loaded' for f in row['loadedFonts'])
    assert row['embeddedFonts'] and all(f['bytes'] > 0 for f in row['embeddedFonts'])
    proof = row['imagePixelProof']
    assert proof['identity']['differentPixels'] == 0
    assert proof['glyphs'] and all(g['captionHiddenPixels'] > 0 for g in proof['glyphs']), 'caption control did not remove the expected glyph'
    if row['requiresClear']:
        assert row['sourceAudit']['wordSplits'] == 0
        assert not row['visibility']['captionContacts'], 'condition crosses activation or message geometry'
        assert not row['visibility']['frameContacts'], 'condition crosses frame or tab geometry'
        assert not row['visibility']['backgroundContacts'], 'caption background hides semantic geometry'
        assert all(g['inkHiddenPixels'] == 0 for g in proof['glyphs']), 'activation, lifeline or message paint crosses a glyph region'
    else:
        assert row['sourceAudit']['wordSplits'] > 0, 'known narrow-lane limitation disappeared without a new acceptance decision'
        assert any(g['inkHiddenPixels'] > 0 for g in proof['glyphs']), 'retained narrow-lane control must expose the known contact'


def repaint(page, row, source, input_path, output, stem):
    controls_dir = output.parent / 'delivery-svg'
    png_dir = output.parent / 'png'
    controls_dir.mkdir(exist_ok=True)
    png_dir.mkdir(exist_ok=True)
    controls = {}
    for name, svg in page.evaluate(VARIANTS, source).items():
        path = controls_dir / (stem + '-' + name + '.svg')
        path.write_text(svg)
        controls[name] = dict(path=path.relative_to(output.parent).as_posix(), sha256=sha_file(path))
    page.set_content('<!doctype html><meta charset="utf-8"><body><img style="width:1200px;height:auto" alt=""></body>')
    def image(path, name):
        dimensions = page.evaluate("""async url=>{const image=document.querySelector('img');image.src=url;await image.decode();const box=image.getBoundingClientRect();return{width:box.width,height:box.height};}""", path.as_uri())
        png = png_dir / (stem + '-' + name + '.png')
        page.locator('img').screenshot(path=png)
        return png, Image.open(png).convert('RGB'), dimensions
    normal_path, normal, dimensions = image(input_path, 'normal')
    paintings = {}
    for name in controls:
        path, painted, dims = image(output.parent / controls[name]['path'], name)
        assert dims == dimensions and painted.size == normal.size
        paintings[name] = painted
        controls[name].update(png=path.relative_to(output.parent).as_posix(), pngSHA256=sha_file(path))
    vb = row['visibility']['viewBox']
    scale = min(dimensions['width'] / vb['width'], dimensions['height'] / vb['height'])
    matrix = [scale, 0, 0, scale, (dimensions['width'] - scale * vb['width']) / 2 - scale * vb['x'], (dimensions['height'] - scale * vb['height']) / 2 - scale * vb['y']]
    glyphs = []
    for caption in row['visibility']['captions']:
        for glyph in caption['chars']:
            box = glyph['box']
            x = matrix[0] * box['x'] + matrix[4]
            y = matrix[3] * box['y'] + matrix[5]
            region = glyph_pixel_region(x, y, scale * box['width'], scale * box['height'], normal.size)
            assert region[2] > region[0] and region[3] > region[1]
            glyphs.append(dict(captionIndex=caption['index'], charIndex=glyph['index'], char=glyph['char'], roi=region, inkHiddenPixels=pixel_difference(normal, paintings['ink'], region), captionHiddenPixels=pixel_difference(normal, paintings['caption'], region)))
    row['imagePixelProof'] = dict(normal=normal_path.relative_to(output.parent).as_posix(), normalSHA256=sha_file(normal_path), size=list(normal.size), projection=dict(matrix=matrix, **dimensions), threshold=8, identity=dict(path=controls['identity']['png'], sha256=controls['identity']['pngSHA256'], differentPixels=pixel_difference(normal, paintings['identity'])), controls=controls, glyphs=glyphs, mutation='Original and controls are independent file-backed img documents. Identity only serializes XML. Ink control hides lifelines, activations, messages, control frames and tabs. Caption control hides only condition text. Geometry and caption backgrounds stay unchanged.')


def inspect(args):
    from inspect_sequence_delivery_characters import verify_mapping
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    reader = ROOT / 'evidence/rc24/index.html'
    case_report = ROOT / 'evidence/rc24/cases/current-chromium.json'
    report = json.loads(case_report.read_text())
    core = sha_file(ROOT / 'dist/zugumi.js')
    assert report['version'] == '0.1.0-rc.24' and report['coreSHA256'] == core
    assert report['mode'] == 'proof' and not report['pageErrors'] and not report['externalRequests']
    records = {r['id']: r for r in report['cases']}
    reader_records = json.loads(re.search(r'<script id="records" type="application/json">(.*?)</script>', reader.read_text(), re.S)[1])
    sources = {p.stem: p for folder in ('sequence-clearance-cases', 'sequence-identifier-cases') for p in (ROOT / 'fixtures' / folder).glob('*.mmd')}
    rows, errors, failures = {}, [], []
    with tempfile.TemporaryDirectory(prefix='zugumi-sequence-delivery-', dir=reader.parent) as temp:
        folder = Path(temp)
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_native_readability.ts'), '--target', 'browser', '--outfile', str(folder / 'probe.js')], check=True, capture_output=True, text=True)
        (folder / 'host.html').write_text('<!doctype html><meta charset="utf-8"><script src="probe.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
            page = ctx.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto((folder / 'host.html').as_uri())
            character_mapping=verify_mapping(page,MEASURE)
            assert character_mapping['passed'],character_mapping['failures']
            for id_, paper in TARGETS:
                key = id_ + '-' + paper
                original = records[id_]
                raw_record = original['papers'][paper]
                assert raw_record['ok']
                raw_path = ROOT / 'evidence/rc24/cases/current-svg' / raw_record['svgFile']
                assert sha_file(raw_path) == raw_record['svgSHA256']
                image_path = reader.parent / reader_records[id_]['papers'][paper]['image']
                source = image_path.read_text()
                assert source == portable(raw_path.read_text()), 'portable SVG differs from current-core output'
                manuscript = sources[id_]
                assert sha_file(manuscript) == original['sourceSHA256']
                fonts = page.evaluate(LOAD_FONTS, source)
                visibility = page.evaluate(MEASURE)
                audit = audit_saved(page, manuscript.read_text(), source, 'sequenceDiagram')
                assert audit == raw_record['profile']['readability'], 'portable audit differs from the published SDK audit'
                embedded = [b64decode(data) for data in re.findall(r'url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)', source)]
                row = dict(id=id_, paper=paper, requiresClear=not (id_ == 'seq-clearance-critical-long-six' and paper == 'A4'), sourceFile=manuscript.relative_to(ROOT).as_posix(), sourceSHA256=sha_file(manuscript), inputSVGPath=image_path.relative_to(ROOT).as_posix(), inputSVGSHA256=sha_file(image_path), svgFile='../figures/' + image_path.name, svgSHA256=sha_file(image_path), rawSVGPath=raw_path.relative_to(ROOT).as_posix(), rawSVGSHA256=sha_file(raw_path), request=dict(paper=paper, paperFit='auto', nativeOrientation='preserve', theme='sumikei'), visibility=visibility, sourceAudit=audit, loadedFonts=fonts, embeddedFonts=[dict(bytes=len(data), sha256=sha256(data).hexdigest()) for data in embedded])
                repaint(page, row, source, image_path, output, 'sequence-' + key + '-' + args.browser)
                rows[key] = row
                try:
                    check_case(row)
                except AssertionError as error:
                    failures.append(dict(case=key, error=str(error)))
                assert sha_file(image_path) == row['svgSHA256'], 'distributed SVG changed'
            page.close()
        assert not network and not errors
    assert core == sha_file(ROOT / 'dist/zugumi.js')
    receipt = dict(kind='final-portable-sequence-repaint', release=report['version'], coreSHA256=core, environment=environment, strictEnvironment=True, generatorSHA256=sha_file(Path(__file__)), measurementSHA256=sha256((LOAD_FONTS + '\n' + MEASURE + '\n' + VARIANTS).encode()).hexdigest(), helperSHA256={name: sha_file(ROOT / name) for name in ('scripts/browser_env.py', 'scripts/make_development_reader.py', 'scripts/make_sequence_layout_reader.py', 'tests/inspect_native_label_readability.py', 'tests/browser_native_readability.ts', 'tests/inspect_sequence_delivery_characters.py')}, readerPath=reader.relative_to(ROOT).as_posix(), readerSHA256=sha_file(reader), caseReportPath=case_report.relative_to(ROOT).as_posix(), caseReportSHA256=sha_file(case_report), cases=rows, characterMapping=character_mapping, pageErrors=errors, externalRequests=network, failures=failures, passed=not failures)
    write_json(output, receipt)
    assert not failures, failures
    print(args.browser, len(rows), 'portable sequence image repaints passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc24/sequence/delivery-layout-chromium.json')
    inspect(parser.parse_args())
