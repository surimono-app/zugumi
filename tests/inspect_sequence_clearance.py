"""Compare RC21 sequence clearance and authored rows with the immutable RC20 core."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_density import MEASURE
from inspect_native_refinements import EXTRA
from inspect_sequence_fragments import STRUCTURE
from inspect_sequence_typography import manuscripts as rc20_manuscripts

MEASURE = MEASURE.replace(
    'if(!r.ok)throw Error(JSON.stringify(r.diagnostics));',
    'if(!r.ok)return {ok:false,diagnostics:r.diagnostics};',
)
BLANK_LINE_CASES = {'seq-opt-three-empty-lines', 'seq-authored-four-fragments'}
OLD_BLANK_DIAGNOSTICS = [{
    'code': 'syntax-error', 'path': 'source',
    'message': 'svg element not in render tree', 'engine': 'print',
}]

CONTROLS = r'''() => {
 const svg=document.querySelector('svg');
 return {
  blankRows:[...svg.querySelectorAll('text')].filter(t=>t.textContent==='\u200b').map(t=>t.getAttribute('class')),
  actorOrder:[...svg.querySelectorAll('line.actor-line')].map(l=>({name:l.getAttribute('name'),x:Number(l.getAttribute('x1'))})).sort((a,b)=>a.x-b.x).map(a=>a.name),
  captionBackgrounds:[...svg.querySelectorAll('[data-zg-sequence-caption-background]')].map(rect=>({text:rect.nextElementSibling?.textContent??'',fill:getComputedStyle(rect).fill,x:Number(rect.getAttribute('x')),y:Number(rect.getAttribute('y')),width:Number(rect.getAttribute('width')),height:Number(rect.getAttribute('height'))}))
 };
}'''


CAPTIONS = r'''source => {
 const svg=document.querySelector('svg');
 const authored=[...source.matchAll(/^\s*(?:alt|else|opt|loop|par|and|critical|option|break)\s+([^\r\n]+)$/gmu)].map(m=>m[1]);
 const groups=[];let pending=[];
 for(const n of svg.querySelectorAll('text.loopText,text.sectionTitle')){
  const text=n.textContent??'';if(text.trim().startsWith('['))pending=[];
  pending.push(text);
  if(text.trim().endsWith(']')){groups.push(pending);pending=[];}
 }
 const captions=groups.map(rows=>{
  const text=rows.join('').replace(/\s/gu,'');
  const explicit=authored.some(a=>/<br\s*\/?\s*>/iu.test(a)&&'['+a.replace(/<br\s*\/?\s*>|\s/giu,'')+']'===text);
  let run=0,longest=0;
  for(const row of rows){
   const chars=[...row.replace(/[\s\[\]]/gu,'')];
   run=chars.length===1?run+1:0;longest=Math.max(longest,run);
  }
  return {rows,text,explicit,longestSingleGlyphRun:longest};
 });
 return {captions,stackedCaptions:captions.filter(c=>!c.explicit&&c.longestSingleGlyphRun>=3).length};
}'''


def manuscripts(*, include_rc20=True):
    cases = rc20_manuscripts(include_rc20=True)
    directory = ROOT / 'fixtures/sequence-clearance-cases'
    if (directory / 'manifest.json').exists():
        for row in json.loads((directory / 'manifest.json').read_text())['cases']:
            path = directory / (row['id'] + '.mmd')
            cases.append({**row, 'source': path.read_text(), 'path': str(path.relative_to(ROOT))})
    return cases


def canonical_marker(value):
    if value is None:
        return None
    def tree(node):
        # WebKit freezes this initial text property onto marker paths too.
        # It does not change path geometry, marker direction, colour or stroke.
        attributes = sorted((key, value) for key, value in node.attrib.items()
                            if (key, value) != ('baseline-shift', 'baseline'))
        return [node.tag, attributes, (node.text or '').strip(), [tree(child) for child in node]]
    return tree(ET.fromstring('<g>' + value + '</g>'))


def message_semantics(messages):
    return [{**message, 'start': canonical_marker(message['start']),
             'end': canonical_marker(message['end'])} for message in messages]


def inspect_pair(before, after, key, failures, fixed=False, same_browser=True):
    def require(condition, reason):
        if not condition:
            failures.append([key, reason])
    require(after['sourcePreserved'], 'source-preservation')
    for field in ('text', 'messages', 'actors', 'fragments', 'activations', 'actorNames'):
        if field == 'messages' and not same_browser:
            require(message_semantics(before[field]) == message_semantics(after[field]), field)
        else:
            require(before[field] == after[field], field)
    require(not before['fits'] or after['fits'], 'fit-regression')
    for field in ('outsideLabels', 'overfullLabels', 'overlappingLabels'):
        require(after['native'][field] <= before['native'][field], field)
    require(after['minPaintPt'] >= 8 - .001, 'actual-font-floor')
    require(after['minPaintPt'] >= before['minPaintPt'] - .1, 'font-regression')
    require(after['native']['considered'] <= (1 if fixed else 4), 'candidate-budget')
    require(after['stackedCaptions'] <= before['stackedCaptions'], 'caption-regression')
    if fixed and same_browser:
        require(after['geometry'] == before['geometry'], 'fixed-geometry')
        require(after['captions'] == before['captions'], 'fixed-caption-lines')


def assert_blank_controls(case, row):
    if case['id'] not in BLANK_LINE_CASES | {'seq-caption-authored-six'}:
        return
    expected = (['noteText'] if case['id'] == 'seq-opt-three-empty-lines'
                else ['loopText'] if case['id'] == 'seq-caption-authored-six'
                else ['loopText', 'noteText'])
    assert sorted(row['blankRows']) == expected, (case['id'], 'authored-empty-rows', row['blankRows'])
    expected_order = re.findall(r'^\s*(?:participant|actor)\s+(\S+)', case['source'], re.MULTILINE)
    assert row['actorOrder'] == expected_order, (case['id'], 'actor-order', row['actorOrder'])
    assert row['sourcePreserved'], (case['id'], 'source-preservation')


def chromium_reference(args, case, paper, fixed):
    path = args.reference_chromium or args.output / 'sequence-typography-chromium.json'
    report = json.loads(path.read_text())
    assert report['environment']['engine'] == 'chromium', ('reference-engine', path)
    assert report['beforeSHA256'] == sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest(), ('reference-version', path)
    key = case['id'] if fixed else case['id'] + '-' + paper
    row = report['fixed' if fixed else 'cases'][key]['before']
    assert row.get('ok', True), ('reference-failure', key)
    source_row = report['cases'][case['id'] + '-' + paper]['before']
    assert source_row['sourceSHA256'] == sha256(case['source'].encode()).hexdigest(), ('reference-source', key)
    return row, {'engine': 'chromium', 'report': Path(os.path.relpath(path.resolve(), args.output.resolve())).as_posix(),
                 'reportSHA256': sha256(path.read_bytes()).hexdigest(),
                 'recordSHA256': sha256(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest(),
                 'record': key, 'section': 'fixed' if fixed else 'cases',
                 'phase': 'before', 'coreSHA256': report['beforeSHA256']}


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    corpus = manuscripts(include_rc20=True)
    if args.only:
        requested = args.only.split(',')
        corpus = [case for case in corpus if case['id'] in requested]
        assert len(corpus) == len(requested), ('unknown-cases', requested)
    records, fixed, floors, failures, errors, baseline_failures = {}, {}, {}, [], [], []
    with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
        for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                for case in corpus:
                    for paper in ('A4', 'A5'):
                        key = case['id'] + '-' + paper
                        row = page.evaluate(MEASURE, dict(source=case['source'], paper=paper))
                        row.setdefault('ok', True)
                        if not row['ok']:
                            assert (phase == 'before' and args.browser == 'webkit'
                                    and case['id'] in BLANK_LINE_CASES and row['diagnostics'] == OLD_BLANK_DIAGNOSTICS), (key, phase, row)
                            _, reference = chromium_reference(args, case, paper, False)
                            row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(),
                                       sourcePath=case['path'], semanticReference=reference)
                            records.setdefault(key, {})[phase] = row
                            baseline_failures.append({'id': case['id'], 'paper': paper, 'fit': 'auto', **row})
                            continue
                        row.update(page.evaluate(EXTRA))
                        row.update(page.evaluate(STRUCTURE))
                        row.update(page.evaluate(CAPTIONS, case['source']))
                        row.update(page.evaluate(CONTROLS))
                        svg = row.pop('svg')
                        stem = key + '-' + phase + '-' + args.browser
                        path = args.output / 'svg' / (stem + '.svg')
                        path.write_text(svg)
                        row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(),
                                   sourcePath=case['path'], svgFile='svg/' + path.name,
                                   svgSHA256=sha256(svg.encode()).hexdigest())
                        records.setdefault(key, {})[phase] = row
                        if phase == 'after':
                            before = records[key]['before']
                            same_browser = before['ok']
                            if not same_browser:
                                before, reference = chromium_reference(args, case, paper, False)
                                row['semanticReference'] = reference
                            inspect_pair(before, row, key, failures, same_browser=same_browser)
                            assert_blank_controls(case, row)
                        if args.artwork and paper == 'A5' and (
                                'sequence-typography-cases' in case['path'] or 'sequence-caption-cases' in case['path'] or 'sequence-clearance-cases' in case['path'] or case['id'] == 'seq-self-six'):
                            page.locator('svg').screenshot(path=args.output / (stem + '.png'))
                    row = page.evaluate(MEASURE, dict(source=case['source'], paper='A5', fit='fixed'))
                    row.setdefault('ok', True)
                    if not row['ok']:
                        assert (phase == 'before' and args.browser == 'webkit'
                                and case['id'] in BLANK_LINE_CASES and row['diagnostics'] == OLD_BLANK_DIAGNOSTICS), (case['id'], phase, row)
                        _, reference = chromium_reference(args, case, 'A5', True)
                        row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(),
                                   sourcePath=case['path'], semanticReference=reference,
                                   sameBrowserGeometryCompared=False)
                        fixed.setdefault(case['id'], {})[phase] = row
                        baseline_failures.append({'id': case['id'], 'paper': 'A5', 'fit': 'fixed', **row})
                        continue
                    row.update(page.evaluate(EXTRA))
                    row.update(page.evaluate(STRUCTURE))
                    row.update(page.evaluate(CAPTIONS, case['source']))
                    row.update(page.evaluate(CONTROLS))
                    svg = row.pop('svg')
                    path = args.output / 'svg' / (case['id'] + '-A5-fixed-' + phase + '-' + args.browser + '.svg')
                    path.write_text(svg)
                    row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(),
                               sourcePath=case['path'], svgFile='svg/' + path.name,
                               svgSHA256=sha256(svg.encode()).hexdigest())
                    fixed.setdefault(case['id'], {})[phase] = row
                    if phase == 'after':
                        before = fixed[case['id']]['before']
                        same_browser = before['ok']
                        if not same_browser:
                            before, reference = chromium_reference(args, case, 'A5', True)
                            row['semanticReference'] = reference
                        row['sameBrowserGeometryCompared'] = same_browser
                        inspect_pair(before, row, case['id'], failures, fixed=True, same_browser=same_browser)
                        assert_blank_controls(case, row)
                if phase == 'after':
                    for case in [case for case in corpus if case['id'] in ('seq-self-six', 'native-twelve-fragments')]:
                        row = page.evaluate(MEASURE, dict(source=case['source'], paper='A5', changes={'minFontSizePt': 10}))
                        row.setdefault('ok', True)
                        assert row['ok'], (case['id'], 'custom-font-floor-render', row)
                        row.update(page.evaluate(EXTRA))
                        svg = row.pop('svg')
                        path = args.output / 'svg' / (case['id'] + '-A5-min10-after-' + args.browser + '.svg')
                        path.write_text(svg)
                        row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(),
                                   sourcePath=case['path'], svgFile='svg/' + path.name,
                                   svgSHA256=sha256(svg.encode()).hexdigest())
                        if row['minPaintPt'] < 10 - .001 or not row['sourcePreserved']:
                            failures.append([case['id'], 'custom-font-floor'])
                        floors[case['id']] = row
        if errors or network:
            failures.append(['environment', errors, network])
    for paper in ('A4', 'A5'):
        authored = records.get('seq-caption-authored-six-' + paper)
        if authored and not authored['after']['fits']:
            failures.append(['seq-caption-authored-six-' + paper, 'authored-caption-still-overflows'])
        parallel = records.get('seq-caption-par-eight-' + paper)
        if parallel and (not parallel['after']['fits'] or parallel['after']['native']['readability']['wordSplits']):
            failures.append(['seq-caption-par-eight-' + paper, 'parallel-caption-still-overflows-or-splits'])
        english = records.get('seq-english-six-caption-' + paper)
        if english and english['after']['native']['readability']['wordSplits']:
            failures.append(['seq-english-six-caption-' + paper, 'condition-identifier-still-split'])
        for identifier, expected in (
                ('seq-caption-nested-six', {'[processingremains]'}),
                ('seq-english-six-caption', {'[pre-approved', 'recordsremain]'})):
            selected = records.get(identifier + '-' + paper)
            if selected:
                protected = {re.sub(r'\s', '', patch['text']) for patch in selected['after']['captionBackgrounds']}
                if not expected <= protected:
                    failures.append([identifier + '-' + paper, 'selected-native-condition-crosses-lifeline'])
        pair = records.get('seq-self-six-' + paper)
        if pair:
            after = pair['after']
            if after['stackedCaptions'] or len(after['fragmentRows']) > 4 or not after['fits']:
                failures.append(['seq-self-six-' + paper, 'short-fragment-still-stacked'])
    for paper in ('A4', 'A5'):
        critical = records.get('seq-caption-critical-six-' + paper)
        if critical and (not critical['after']['native']['readability']['complete'] or critical['after']['native']['readability']['wordSplits']):
            failures.append(['seq-caption-critical-six-' + paper, 'activation-safe-condition-still-split'])
        authored = records.get('seq-caption-authored-six-' + paper)
        if authored and not authored['after']['native']['readability']['complete']:
            failures.append(['seq-caption-authored-six-' + paper, 'authored-blank-rows-not-measured'])
    write_json(args.output / f'sequence-clearance-{args.browser}.json', {
        'environment': env,
        'generatorSHA256': sha256(Path(__file__).read_bytes()).hexdigest(),
        'probeSHA256': sha256('\n'.join((MEASURE, EXTRA, STRUCTURE, CAPTIONS, CONTROLS)).encode()).hexdigest(),
        'dependencySHA256': {name: sha256((ROOT / 'tests' / name).read_bytes()).hexdigest() for name in ('inspect_sequence_density.py', 'inspect_native_refinements.py', 'inspect_sequence_fragments.py', 'inspect_sequence_typography.py')},
        'coreSHA256': sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest(),
        'beforeSHA256': sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest(),
        'cases': records, 'fixed': fixed, 'customFloor': floors,
        'baselineUnavailable': baseline_failures,
        'fixedGeometryCompared': sum(pair['after']['sameBrowserGeometryCompared'] for pair in fixed.values()),
        'externalRequests': network, 'pageErrors': errors, 'failures': failures,
    })
    assert not failures, failures
    print(args.browser, len(records), 'sequence conditions; fixed geometry',
          sum(pair['after']['sameBrowserGeometryCompared'] for pair in fixed.values()),
          '; recovered baseline failures', len(baseline_failures))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc21/sequence')
    parser.add_argument('--only')
    parser.add_argument('--artwork', action='store_true')
    parser.add_argument('--reference-chromium', type=Path)
    run(parser.parse_args())
