"""Exercise RC26 message clearance with every built-in and external theme.

The same three-party manuscript is rendered by actual RC25 and current bundles.
Automatic layout may change only message-label X coordinates. Fixed layout and
explicit padding preserve the complete SVG. The independent platform observer
records every visible shape, transform, font and marker for separate verification.
"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from verify_rc24 import canonical_svg_signature
from inspect_sequence_height_controls import PROBE as HEIGHT_PROBE

BASE_CORE = 'ce5cf93d57fb49aac0b29d34aff58817b01a96e30ee29af8beb5a787c22317fb'
THEMES = ('sumikei', 'shoseki', 'chohyo', 'aizuri', 'wakaba', 'benigara', 'senmei', 'shiokaze')
SOURCE_PATH = 'fixtures/sequence-message-cases/seq-message-middle-active.mmd'
EXTERNAL_THEME_PATH = 'fixtures/themes/shiokaze.json'
HELPERS = ('scripts/browser_env.py', 'scripts/verify_rc24.py',
           'tests/inspect_sequence_height_controls.py',
           'src/native-theme.ts', 'src/native-sequence-message-clearance.ts',
           'src/native-sequence-height.ts', 'src/standard-diagram.ts')
OBSERVE = HEIGHT_PROBE[HEIGHT_PROBE.index(' const observe=()=>{'):HEIGHT_PROBE.index(' let source=originalSource')]
RENDER = r'''async a => {
 const theme=structuredClone(a.theme==='shiokaze'?a.external:Zugumi.builtinThemes[a.theme]);
 theme.requiredProperties=[...new Set([...(theme.requiredProperties||[]),'colors.ink','colors.rule'])];
 const resolved=Zugumi.resolveTheme(theme);if(!resolved.ok)throw Error('Invalid test theme');
 const req={source:a.source,engine:'print',theme,mermaid,mode:'proof',allowOverflow:false,
   paper:Zugumi.paperPreset(a.paper),paperFit:a.fit,nativeOrientation:'preserve',
   availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP'],allowThemeDifferences:[],allowFontFallback:false};
 if(a.paddingPt!==null)req.appearance={paddingPt:a.paddingPt};
 const r=await Zugumi.renderDiagram(req);
 const common={ok:r.ok,sourcePreserved:r.source===a.source,version:Zugumi.version,
   theme:resolved.value,requestedTheme:theme,
   request:{engine:req.engine,mode:req.mode,allowOverflow:req.allowOverflow,
     allowFontFallback:req.allowFontFallback,allowThemeDifferences:req.allowThemeDifferences,
     paper:a.paper,paperFit:a.fit,nativeOrientation:req.nativeOrientation,appearance:req.appearance??null},
   diagnostics:r.diagnostics};
 if(!r.ok)return common;
 document.body.innerHTML=r.svg;await document.fonts.ready;
 const svg=document.querySelector('svg');
''' + OBSERVE + r'''
 const geometryObservation=observe();
 const paints=[...svg.querySelectorAll('text,rect,line,path,polygon,polyline,circle,ellipse,foreignObject')].filter(e=>!e.closest('defs,marker'));
 const messageRows=[];
 for(const event of svg.querySelectorAll('[data-et="message"]')){
   const rows=[];let label=event.previousElementSibling;
   while(label?.matches('text.messageText')){rows.unshift(label);label=label.previousElementSibling;}
   rows.forEach((text,row)=>{const elementIndex=paints.indexOf(text),shape=geometryObservation.shapes[elementIndex];
     messageRows.push({id:event.getAttribute('data-id'),from:event.getAttribute('data-from'),to:event.getAttribute('data-to'),
       row,elementIndex,text:text.textContent,x:text.getAttribute('x'),
       localBox:shape.localBox,box:shape.box,matrix:shape.matrix,style:shape.style});});
 }
 const events=[...svg.querySelectorAll('[data-et="message"]')].map(e=>({id:e.getAttribute('data-id'),from:e.getAttribute('data-from'),to:e.getAttribute('data-to'),tag:e.localName,class:e.getAttribute('class')}));
 const frames=[...svg.querySelectorAll('g[data-et="control-structure"]')].map(e=>({id:e.getAttribute('data-id'),parent:e.parentElement.closest('g[data-et="control-structure"]')?.getAttribute('data-id')??null}));
 return {...common,fonts:r.fonts,appearance:r.appearance,placement:r.placement.after,viewBox:r.viewBox,
   fits:r.fits,native:r.nativeLayout,geometryObservation,messageRows,events,frames,svg:r.svg};
}'''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def requests():
    return [dict(id=f'{theme}-{paper}-{fit}-' + ('default-padding' if padding is None else 'padding-8'),
                 theme=theme, paper=paper, fit=fit, paddingPt=padding)
            for theme in THEMES for paper in ('A4', 'A5')
            for fit in ('auto', 'fixed') for padding in (None, 8)]


def rgb(value):
    value = value.lstrip('#')
    if len(value) == 3:
        value = ''.join(char * 2 for char in value)
    return 'rgb(' + ', '.join(str(int(value[index:index+2], 16)) for index in (0, 2, 4)) + ')'


def signature(raw, allow_message_x=False):
    if allow_message_x:
        root = ET.fromstring(raw)
        for node in root.iter():
            if node.tag.rsplit('}', 1)[-1] == 'text' and 'messageText' in node.get('class', '').split():
                assert node.get('x') is not None and math.isfinite(float(node.get('x')))
                node.set('x', 'MESSAGE-X')
        raw = ET.tostring(root, encoding='unicode')
    return canonical_svg_signature(raw)


def contacts(row):
    """Measure contact pairs independently from saved platform observations."""
    pairs = set()
    for label in row['messageRows']:
        a = label['box']
        assert a and a['width'] > 0 and a['height'] > 0
        for shape in row['geometryObservation']['shapes']:
            if shape['index'] == label['elementIndex'] or shape['attributes'].get('data-zg-role') == 'paper':
                continue
            style, box = shape['style'], shape['box']
            if not box or style['display'] == 'none' or style['visibility'] == 'hidden' or float(style['opacity']) == 0 or (style['fill'] == 'none' and style['stroke'] == 'none'):
                continue
            matrix = shape['matrix']
            assert abs(matrix['b']) < .00001 and abs(matrix['c']) < .00001
            stroke = 0 if style['stroke'] == 'none' else float(style['strokeWidth'].removesuffix('px')) * max(abs(matrix['a']), abs(matrix['d'])) / 2
            left, right = box['x'] - stroke, box['x'] + box['width'] + stroke
            top, bottom = box['y'] - stroke, box['y'] + box['height'] + stroke
            if a['x'] < right - .01 and a['x'] + a['width'] > left + .01 and a['y'] < bottom - .01 and a['y'] + a['height'] > top + .01:
                pairs.add((label['id'], label['row'], shape['index']))
    return sorted(pairs)


def validate_pair(pair, raw):
    before, after = pair['before'], pair['after']
    request = pair['specification']
    label = request['id']
    for phase, row in (('before', before), ('after', after)):
        assert row['request']['mode'] == 'proof' and row['request']['allowThemeDifferences'] == [], (label, phase, 'relaxed theme request')
        assert row['ok'] and row['sourcePreserved'] and row['fits'] and not row['diagnostics'], (label, phase, row['diagnostics'])
        assert len(row['messageRows']) == 4 and len(row['events']) == 4, (label, phase, 'message inventory')
        assert len([s for s in row['geometryObservation']['shapes'] if s['tag'] == 'line' and 'actor-line' in s['attributes'].get('class', '').split()]) == 3, (label, phase, 'participant inventory')
        assert {item['color'] for item in row['appearance']['text']} == {rgb(row['theme']['colors']['ink'])}, (label, phase, 'text colour')
        assert {item['color'] for item in row['appearance']['rules']} == {rgb(row['theme']['colors']['rule'])}, (label, phase, 'rule colour')
        row['contacts'] = contacts(row)
    for field in ('fonts', 'appearance', 'placement', 'viewBox', 'events', 'frames'):
        assert before[field] == after[field], (label, field)
    assert signature(raw['before'], True) == signature(raw['after'], True), (label, 'changed an attribute other than message X')
    moves = []
    for old, new in zip(before['messageRows'], after['messageRows']):
        for field in ('id', 'from', 'to', 'row', 'elementIndex', 'text', 'matrix', 'style'):
            assert old[field] == new[field], (label, 'message ' + field)
        if old['x'] != new['x']:
            moves.append(dict(id=old['id'], row=old['row'], text=old['text'],
                              elementIndex=old['elementIndex'], beforeX=float(old['x']), afterX=float(new['x'])))
    assert set(map(tuple, after['contacts'])) <= set(map(tuple, before['contacts'])), (label, 'new ink contact')
    protected = request['fit'] == 'fixed' or request['paddingPt'] is not None
    if protected:
        assert not moves and signature(raw['before']) == signature(raw['after']), (label, 'protected drawing changed')
        outcome = 'preserved'
    else:
        assert len(moves) == 4 and not after['contacts'], (label, 'automatic clearance not applied safely', moves, after['contacts'])
        outcome = 'cleared'
    return dict(outcome=outcome, moves=moves,
                beforeContacts=len(before['contacts']), afterContacts=len(after['contacts']),
                geometryAndPaintPreserved=True, onlyMessageXChanged=not protected)


def run(args):
    args.output.parent.mkdir(parents=True, exist_ok=True)
    figures = args.output.parent / 'message-theme-svg' / args.browser
    figures.mkdir(parents=True, exist_ok=True)
    assert digest(args.previous_dist / 'zugumi.js') == BASE_CORE
    core = digest(args.dist / 'zugumi.js')
    source = (ROOT / SOURCE_PATH).read_text()
    external = json.loads((ROOT / EXTERNAL_THEME_PATH).read_text())
    corpus = requests()
    records, errors, failures, raw = {}, [], [], {}
    with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
        for phase, dist in (('before', args.previous_dist), ('after', args.dist)):
            for theme in THEMES:
                # Separate short-lived documents keep one theme's renderer cache
                # and host DOM out of the next theme's geometry observations.
                with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    for spec in [item for item in corpus if item['theme'] == theme]:
                        key = spec['id']
                        row = page.evaluate(RENDER, dict(**spec, source=source, external=external))
                        pair = records.setdefault(key, dict(specification=spec))
                        pair[phase] = row
                        if row['ok']:
                            svg = row.pop('svg')
                            path = figures / (key + '-' + phase + '.svg')
                            path.write_text(svg)
                            row.update(svgFile=path.relative_to(args.output.parent).as_posix(), svgSHA256=digest(path))
                            raw.setdefault(key, {})[phase] = svg
                        if phase == 'after':
                            try:
                                pair['validation'] = validate_pair(pair, raw.get(key, {}))
                            except (AssertionError, KeyError, ValueError) as error:
                                pair['failure'] = str(error)
                                failures.append([key, str(error)])
    if errors or network:
        failures.append(['environment', errors, network])
    if digest(args.dist / 'zugumi.js') != core:
        failures.append(['bundle changed'])
    receipt = dict(kind='sequence-message-theme-contract', release=json.loads((ROOT / 'package.json').read_text())['version'],
        environment=environment, strictEnvironment=True, coreSHA256=core, beforeSHA256=BASE_CORE,
        generatorSHA256=digest(Path(__file__)), measurementSHA256=sha256(RENDER.encode()).hexdigest(),
        helperSHA256={name: digest(ROOT / name) for name in HELPERS},
        sourceFile=SOURCE_PATH, sourceSHA256=digest(ROOT / SOURCE_PATH),
        externalThemeFile=EXTERNAL_THEME_PATH, externalThemeSHA256=digest(ROOT / EXTERNAL_THEME_PATH),
        cases=records, pageErrors=errors, externalRequests=network, failures=failures,
        cleared=sum(pair.get('validation', {}).get('outcome') == 'cleared' for pair in records.values()),
        preserved=sum(pair.get('validation', {}).get('outcome') == 'preserved' for pair in records.values()),
        passed=not failures)
    write_json(args.output, receipt)
    assert not failures, failures
    print(args.browser, len(records), 'message theme pairs passed;', receipt['cleared'], 'cleared,', receipt['preserved'], 'preserved')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args())
