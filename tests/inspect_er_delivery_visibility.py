"""Repaint final portable reader SVGs; no SDK rendering or layout mutation."""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from inspect_er_visibility import PROBE, PROBE_PATH, record_pixels, parallel_association, check_parallel_association, sha_file, pixel_difference
from PIL import Image, ImageChops


TARGETS = (
    ('er-visible-long-label-lr', 'A4'),
    ('er-visible-long-label-lr', 'A5'),
    ('er-visible-parallel-lr', 'A4'),
    ('er-visible-parallel-lr', 'A5'),
    ('er-audit-lr-preserve', 'A5'),
)
LOAD_FONTS = """async source => {
  const doc = new DOMParser().parseFromString(source, 'image/svg+xml');
  document.body.replaceChildren(document.importNode(doc.documentElement, true));
  const fonts = [...new Set([...document.querySelectorAll('text')].map(t => getComputedStyle(t).font))];
  await Promise.all(fonts.map(font => document.fonts.load(font)));
  await document.fonts.ready;
  return [...document.fonts].map(f => ({family:f.family,status:f.status}));
}"""


def record_image_pixels(page, row, source, image_path, output, stem):
    """Use file-backed image documents for original and every paint control."""
    from math import floor, ceil
    directory = output.parent / 'delivery-svg'
    directory.mkdir(exist_ok=True)
    variants = page.evaluate("""source => {
      const make = (mode) => {
        const doc = new DOMParser().parseFromString(source, 'image/svg+xml');
        if(mode === 'background') doc.querySelectorAll('g.edgeLabel rect.background').forEach(e=>e.style.visibility='hidden');
        if(mode === 'route') doc.querySelectorAll('path.relationshipLine').forEach(e=>e.style.visibility='hidden');
        return new XMLSerializer().serializeToString(doc.documentElement);
      };
      return {identity:make('identity'),background:make('background'),route:make('route')};
    }""", source)
    controls = {}
    for kind in ('identity','background','route'):
        if kind == 'route' and not row['ownRouteMustClear']:
            continue
        path = directory / (stem + '-' + kind + '.svg')
        path.write_text(variants[kind])
        controls[kind] = dict(path=path.relative_to(output.parent).as_posix(),sha256=sha_file(path))
    page.set_content('<!doctype html><meta charset="utf-8"><body><img style="width:1200px;height:auto" alt=""></body>')
    def capture(path, kind):
        dimensions = page.evaluate("""async url=>{const image=document.querySelector('img');image.src=url;await image.decode();const box=image.getBoundingClientRect();return {width:box.width,height:box.height}}""", path.as_uri())
        destination = output.parent / 'png' / (stem + '-image-' + kind + '.png')
        page.locator('img').screenshot(path=destination)
        return destination, Image.open(destination).convert('RGB'), dimensions
    normal_path, normal, dimensions = capture(image_path, 'normal')
    identity_path, identity, identity_dimensions = capture(output.parent / controls['identity']['path'], 'identity')
    assert normal.size == identity.size and dimensions == identity_dimensions
    identity_difference = sum(max(pixel) >= 8 for pixel in ImageChops.difference(normal,identity).get_flattened_data())
    hidden_path, hidden, hidden_dimensions = capture(output.parent / controls['background']['path'], 'background-hidden')
    assert normal.size == hidden.size and dimensions == hidden_dimensions
    vb = row['visibility']['viewBox']
    scale = min(dimensions['width']/vb['width'], dimensions['height']/vb['height'])
    matrix = [scale,0,0,scale,(dimensions['width']-scale*vb['width'])/2-scale*vb['x'],(dimensions['height']-scale*vb['height'])/2-scale*vb['y']]
    projection = dict(matrix=matrix,**dimensions)
    def roi(box):
        x0=matrix[0]*box['x']+matrix[4];y0=matrix[3]*box['y']+matrix[5]
        x1=x0+matrix[0]*box['width'];y1=y0+matrix[3]*box['height']
        return [max(0,floor(x0)),max(0,floor(y0)),min(normal.width,ceil(x1)),min(normal.height,ceil(y1))]
    parts=[]
    for mi,marker in enumerate(row['visibility']['markers']):
        for pi,part in enumerate(marker['parts']):
            region=roi(part['box'])
            assert region[2]>region[0] and region[3]>region[1]
            parts.append(dict(markerIndex=mi,partIndex=pi,kind=part['kind'],roi=region,differentPixels=pixel_difference(normal,hidden,region)))
    row['imagePixelProof']=dict(normal=normal_path.relative_to(output.parent).as_posix(),normalSHA256=sha_file(normal_path),backgroundHidden=hidden_path.relative_to(output.parent).as_posix(),backgroundHiddenSHA256=sha_file(hidden_path),size=list(normal.size),projection=projection,threshold=8,parts=parts,controls=controls,identity=dict(path=identity_path.relative_to(output.parent).as_posix(),sha256=sha_file(identity_path),differentPixels=identity_difference),mutation='Original and controls use file-backed img documents; identity reserialization must paint identically; only existing caption background visibility is hidden in the background control.')
    inline=Image.open(output.parent/row['pixelProof']['normal']).convert('RGB')
    difference=None
    if inline.size==normal.size:
        difference=sum(max(pixel)>=8 for pixel in ImageChops.difference(inline,normal).get_flattened_data())
    row['imageRepaint']=dict(path=normal_path.relative_to(output.parent).as_posix(),sha256=sha_file(normal_path),size=list(normal.size),inlineSize=list(inline.size),threshold=8,differentPixels=difference,sourceURLKind='file',role='diagnostic-only: inline and image documents may rasterize at different subpixel origins')
    if row['ownRouteMustClear']:
        route_path, no_route, route_dimensions=capture(output.parent/controls['route']['path'],'own-route-hidden')
        assert normal.size==no_route.size and dimensions==route_dimensions
        labels=[]
        for label in row['visibility']['labels']:
            chars=label['chars'];x=min(b['x'] for b in chars);y=min(b['y'] for b in chars)
            box=dict(x=x,y=y,width=max(b['x']+b['width'] for b in chars)-x,height=max(b['y']+b['height'] for b in chars)-y)
            region=roi(box);labels.append(dict(edgeId=label['edgeId'],box=box,roi=region,differentPixels=pixel_difference(normal,no_route,region)))
        row['ownRouteImagePixelProof']=dict(normal=normal_path.relative_to(output.parent).as_posix(),normalSHA256=sha_file(normal_path),ownRouteHidden=route_path.relative_to(output.parent).as_posix(),ownRouteHiddenSHA256=sha_file(route_path),size=list(normal.size),projection=projection,threshold=8,labels=labels,edgesHidden=[l['edgeId'] for l in row['visibility']['labels']],backgroundAttributesRestored=True,mutation='Original and route-hidden images use file-backed img documents; only the single owning relationship path visibility is hidden; original backgrounds are unchanged.')


def inspect(args):
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    reader = ROOT / 'evidence/rc22/index.html'
    case_report = ROOT / 'evidence/rc22/cases/current-chromium.json'
    report = json.loads(case_report.read_text())
    core = sha_file(ROOT / 'dist/zugumi.js')
    assert report['coreSHA256'] == core and report['version'] == '0.1.0-rc.22'
    assert report['mode'] == 'proof' and not report['pageErrors'] and not report['externalRequests']
    records = {row['id']: row for row in report['cases']}
    reader_records = json.loads(re.search(r'<script id="records" type="application/json">(.*?)</script>', reader.read_text(), re.S)[1])
    manuscript_files = {}
    for folder in ('paper-cases', 'er-visibility-cases'):
        for path in (ROOT / 'fixtures' / folder).glob('*.mmd'):
            manuscript_files[path.stem] = path
    rows, errors, failures = {}, [], []
    with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
        # A plain file document permits both embedded data fonts and a real
        # file-backed img, with no inherited reader stylesheet or SDK script.
        with tempfile.NamedTemporaryFile(prefix='zugumi-portable-er-',suffix='.html',dir=reader.parent) as temporary:
            host = Path(temporary.name)
            host.write_text('<!doctype html><meta charset="utf-8"><body></body>')
            page = ctx.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(host.as_uri())
            for id_, paper in TARGETS:
                key = id_ + '-' + paper
                original = records[id_]
                raw_record = original['papers'][paper]
                assert raw_record['ok']
                raw_path = ROOT / 'evidence/rc22/cases/current-svg' / raw_record['svgFile']
                assert sha_file(raw_path) == raw_record['svgSHA256']
                image_path = reader.parent / reader_records[id_]['papers'][paper]['image']
                source = image_path.read_text()
                assert source == portable(raw_path.read_text()), 'portable SVG differs from its actual current-core render'
                manuscript_path = manuscript_files[id_]
                assert sha_file(manuscript_path) == original['sourceSHA256']
                embedded = [b64decode(data) for data in re.findall(r'url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)', source)]
                assert embedded, 'no embedded Japanese font'
                fonts = page.evaluate(LOAD_FONTS, source)
                assert fonts and all(font['status'] == 'loaded' for font in fonts), fonts
                observation = page.evaluate(PROBE, source)
                if id_ == 'er-visible-parallel-lr':
                    observation['parallelAssociation'] = parallel_association(observation)
                row = dict(
                    id=id_, paper=paper, sourceFile=manuscript_path.relative_to(ROOT).as_posix(),
                    sourceSHA256=original['sourceSHA256'], inputSVGPath=image_path.relative_to(ROOT).as_posix(),
                    inputSVGSHA256=sha_file(image_path), svgFile='../figures/' + image_path.name,
                    svgSHA256=sha_file(image_path), rawSVGPath=raw_path.relative_to(ROOT).as_posix(),
                    rawSVGSHA256=sha_file(raw_path), request=dict(paper=paper,paperFit='auto',nativeOrientation='preserve'),
                    ownRouteMustClear=id_ == 'er-visible-long-label-lr', visibility=observation,
                    loadedFonts=fonts, embeddedFonts=[dict(bytes=len(data),sha256=sha256(data).hexdigest()) for data in embedded],
                )
                row['visibility']['retainedOwnRouteConflicts'] = []
                record_pixels(page, row, output, 'delivery-' + key + '-' + args.browser)
                record_image_pixels(page,row,source,image_path,output,'delivery-'+key+'-'+args.browser)
                rows[key] = row
                try:
                    assert observation['svgUnchanged'] and observation['idsUnique'] and observation['labelsMapped']
                    assert not observation['unknown'] and len(observation['markers']) == 2 * len(observation['routes'])
                    assert all(part['inkSamples'] > 0 and part['strokeSamples'] > 0 for marker in observation['markers'] for part in marker['parts'])
                    assert not observation['opaqueBackgroundBoxContacts']
                    assert observation['opaqueOccludedInkSamples'] == 0 and observation['markerInkTextContacts'] == 0
                    assert not observation['captionConflicts']
                    assert all(part['differentPixels'] == 0 for part in row['pixelProof']['parts'])
                    if row['ownRouteMustClear']:
                        assert all(label['differentPixels'] == 0 for label in row['ownRoutePixelProof']['labels'])
                        assert all(label['differentPixels'] == 0 for label in row['ownRouteImagePixelProof']['labels'])
                    if 'parallelAssociation' in observation:
                        check_parallel_association(observation['parallelAssociation'])
                    assert row['imagePixelProof']['identity']['differentPixels'] == 0, 'same image rendering differs after identity serialization'
                    assert all(part['differentPixels'] == 0 for part in row['imagePixelProof']['parts']), 'required marker paint is hidden in the actual image document'
                except AssertionError as error:
                    failures.append(dict(case=key,error=str(error)))
                assert sha_file(image_path) == row['svgSHA256'], 'distributed SVG was modified'
            page.close()
        assert not errors and not network, (errors, network)
    assert sha_file(ROOT / 'dist/zugumi.js') == core
    receipt = dict(
        kind='final-portable-svg-repaint', release=report['version'],coreSHA256=core,
        environment=environment,strictEnvironment=True,generatorSHA256=sha_file(Path(__file__)),
        probeSHA256=sha_file(PROBE_PATH),probeFile=PROBE_PATH.relative_to(ROOT).as_posix(),
        helperSHA256={name:sha_file(ROOT/name) for name in ('tests/inspect_er_visibility.py','scripts/make_development_reader.py','scripts/make_er_visibility_reader.py')},
        readerPath=reader.relative_to(ROOT).as_posix(),readerSHA256=sha_file(reader),
        caseReportPath=case_report.relative_to(ROOT).as_posix(),caseReportSHA256=sha_file(case_report),
        cases=rows,pageErrors=errors,externalRequests=network,failures=failures,passed=not failures,
    )
    write_json(output, receipt)
    print(json.dumps(dict(browser=args.browser,cases=len(rows),failures=failures,output=str(output))))
    assert not failures, failures


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=('chromium','webkit'),default='chromium')
    parser.add_argument('--output',type=Path,default=ROOT/'evidence/rc22/er/delivery-visibility-chromium.json')
    inspect(parser.parse_args())
