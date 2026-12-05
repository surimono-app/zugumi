"""Apply self-label clearance to frozen RC26 SVGs and retain refusal evidence.

The baseline renderer supplies real layouts for both paper sizes. Independent
prototype geometry observations and a complete DOM comparison prove that an
accepted change modifies only the X coordinates of verified self-message text.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_columns import MEASURE
from inspect_sequence_height_controls import PROBE as HEIGHT_PROBE

BASE_CORE = '846d9f4a26b789fc3027d264e275ba1fdd176e9514f1d216aceb62c7203f700e'
SOURCES = {
    'self-message': 'fixtures/sequence-height-cases/seq-height-self-message.mmd',
    'self-markers': 'fixtures/sequence-recovery-cases/seq-height-self-markers.mmd',
    'active-short': 'fixtures/sequence-self-cases/seq-self-active-short.mmd',
    'active-markers': 'fixtures/sequence-self-cases/seq-self-active-markers.mmd',
    'tight-control': 'fixtures/sequence-self-cases/seq-self-tight-control.mmd',
}
REFUSALS = (
    'source-body', 'source-endpoint', 'source-order', 'source-arrow',
    'source-frame-kind', 'source-frame-condition', 'source-branch',
    'source-inline-activation', 'source-message-break', 'wrong-message-id',
    'duplicate-message-id', 'wrong-frame-id', 'wrong-frame-label',
    'unknown-curve', 'displaced-activation', 'unknown-marker',
    'swapped-marker-kind', 'marker-viewbox', 'foreign-object',
    'nonuniform-label', 'nonfinite-coordinate', 'nonfinite-y', 'measurement-failure',
    'matrix-failure', 'late-measurement-rollback', 'late-write-rollback',
)
FAULTS = ('measurement-failure', 'matrix-failure',
          'late-measurement-rollback', 'late-write-rollback')
HELPERS = (
    'src/native-sequence-self-clearance.ts', 'src/native-sequence-message-clearance.ts',
    'src/native-sequence-height.ts', 'tests/browser_sequence_self_clearance.ts',
    'tests/inspect_sequence_height_controls.py', 'tests/inspect_sequence_columns.py',
    'scripts/browser_env.py',
)
OBSERVE = HEIGHT_PROBE[HEIGHT_PROBE.index(' const observe=()=>{'):HEIGHT_PROBE.index(' let source=originalSource')]
PROBE = r'''async ({input,originalSource,alteration}) => {
 const doc=new DOMParser().parseFromString(input,'image/svg+xml');
 document.body.replaceChildren(document.importNode(doc.documentElement,true));await document.fonts.ready;
 const svg=document.querySelector('svg');
 const events=[...svg.querySelectorAll('[data-et="message"]')];
 const self=events.filter(e=>e.getAttribute('data-from')===e.getAttribute('data-to'));
 const message=self[0],first=message.previousElementSibling;
 const markerId=/url\(#([^\s)]+)\)/u.exec(message.getAttribute('marker-end'))?.[1];
 const marker=[...svg.querySelectorAll('marker')].find(m=>m.id===markerId);
''' + OBSERVE + r'''
 let source=originalSource,trips=0,mutated=false;
 const mutations={
  'source-body':()=>source=source.replace('P1->>P1: inspect','P1->>P1: changed'),
  'source-endpoint':()=>source=source.replace('P1->>P1: inspect','P1->>P2: inspect'),
  'source-order':()=>source=source.replace('P1->>P1: inspect\nP1-->>P1: inspected','P1-->>P1: inspected\nP1->>P1: inspect'),
  'source-arrow':()=>source=source.replace('P1->>P1: inspect','P1-xP1: inspect'),
  'source-frame-kind':()=>source=source.replace('loop OrderService','opt OrderService'),
  'source-frame-condition':()=>source=source.replace('OrderService is active','OtherService is active'),
  'source-branch':()=>source=source.replace('XMLParserReady is valid','OtherBranch is valid'),
  'source-inline-activation':()=>source=source.replace('P1->>P1: inspect','P1->>+P1: inspect'),
  'source-message-break':()=>source=source.replace(': inspect\n',': inspect<br/>again\n'),
  'wrong-message-id':()=>message.setAttribute('data-id','i99'),
  'duplicate-message-id':()=>self[1].setAttribute('data-id',message.getAttribute('data-id')),
  'wrong-frame-id':()=>svg.querySelector('g[data-et="control-structure"]').setAttribute('data-id','i99'),
  'wrong-frame-label':()=>svg.querySelector('text.labelText').textContent='wrong',
  'unknown-curve':()=>message.setAttribute('d',message.getAttribute('d')+' L 0 0'),
  'displaced-activation':()=>{const r=svg.querySelector('rect[class^="activation"]');r.setAttribute('x',String(Number(r.getAttribute('x'))-7))},
  'unknown-marker':()=>message.setAttribute('marker-end','url(#missing-proof-marker)'),
  'swapped-marker-kind':()=>marker.firstElementChild.setAttribute('d','M 1,2 L 6,7 M 6,2 L 1,7'),
  'marker-viewbox':()=>marker.setAttribute('viewBox','0 0 12 12'),
  'foreign-object':()=>{const f=document.createElementNS(svg.namespaceURI,'foreignObject');f.setAttribute('width','20');f.setAttribute('height','20');svg.append(f)},
  'nonuniform-label':()=>first.setAttribute('transform','scale(1,0.9)'),
  'nonfinite-coordinate':()=>first.setAttribute('x','NaN'),
  'nonfinite-y':()=>first.setAttribute('y','Infinity'),
  'measurement-failure':()=>{first.getBBox=()=>{trips++;throw Error('controlled self measurement failure')}},
  'matrix-failure':()=>{first.getCTM=()=>{trips++;throw Error('controlled self matrix failure')}},
  'late-measurement-rollback':()=>{const native=first.getBBox.bind(first),x=first.getAttribute('x');first.getBBox=()=>{if(first.getAttribute('x')!==x){trips++;throw Error('controlled self late measurement failure')}return native()}},
  'late-write-rollback':()=>{const native=first.setAttribute.bind(first);first.setAttribute=(name,value)=>{native(name,value);if(name==='x'){trips++;throw Error('controlled self late write failure')}}},
 };
 if(mutations[alteration]){mutations[alteration]();mutated=true;}
 const rows=()=>{const result=[];for(const event of svg.querySelectorAll('[data-et="message"]')){
  const labels=[];let label=event.previousElementSibling;
  while(label?.matches('text.messageText')){labels.unshift(label);label=label.previousElementSibling;}
  labels.forEach((e,row)=>result.push({id:event.getAttribute('data-id'),from:event.getAttribute('data-from'),to:event.getAttribute('data-to'),row,text:e.textContent,x:e.getAttribute('x')}));
 }return result;};
 const before=svg.outerHTML,beforeGeometry=observe(),beforeRows=rows();
 const applied=SequenceSelfProbe.clear(svg,source),after=svg.outerHTML,afterGeometry=observe(),afterRows=rows();
 const moves=afterRows.filter((row,i)=>row.x!==beforeRows[i].x);
 const restored=svg.cloneNode(true),restoredRows=[...restored.querySelectorAll('text.messageText')];
 restoredRows.forEach((row,i)=>row.setAttribute('x',beforeRows[i].x));
 let idempotent=null;if(applied){const once=svg.outerHTML;idempotent=!SequenceSelfProbe.clear(svg,source)&&svg.outerHTML===once;}
 return {source,originalSource,alteration,applied,mutated,trips,unchanged:before===after,
  onlySelfXChanged:restored.outerHTML===before&&moves.every(row=>row.from===row.to),
  idempotent,moves,beforeRows,afterRows,beforeGeometry,afterGeometry,before,after};
}'''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    assert digest(args.previous_dist / 'zugumi.js') == BASE_CORE
    core = digest(args.dist / 'zugumi.js')
    probe = args.output / f'self-control-probe-{args.browser}.js'
    subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_self_clearance.ts'),
                    '--target=browser', '--format=iife', '--outfile=' + str(probe)],
                   check=True, capture_output=True)
    originals, cases, errors, failures = {}, {}, [], []
    with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
        with clean_consumer(ctx, dist=args.previous_dist, with_beautiful=False) as page:
            page.on('pageerror', lambda error: errors.append(str(error)))
            assert page.evaluate('Zugumi.version') == '0.1.0-rc.26'
            for name, relative in SOURCES.items():
                source_path = ROOT / relative
                source = source_path.read_text()
                for paper in ('A4', 'A5'):
                    sdk = page.evaluate(MEASURE, dict(source=source, paper=paper, fit='auto'))
                    assert sdk['sourcePreserved']
                    svg = sdk.pop('svg')
                    key = f'{name}-{paper}'
                    path = args.output / 'svg' / f'input-{key}-{args.browser}.svg'
                    path.write_text(svg)
                    originals[key] = dict(sourceFile=relative, sourceSHA256=digest(source_path),
                        svgFile=path.relative_to(args.output).as_posix(), svgSHA256=digest(path),
                        sdk=sdk, source=source, svg=svg)
        page = ctx.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_content('<!doctype html><html lang="ja"><body></body></html>')
        page.add_script_tag(path=str(probe))
        requests = [(key, key, not key.startswith('tight-control')) for key in originals]
        requests += [(name, 'self-message-A4', False) for name in REFUSALS]
        for name, source_id, expected in requests:
            item = originals[source_id]
            row = page.evaluate(PROBE, dict(input=item['svg'], originalSource=item['source'], alteration=name))
            if row['applied'] is not expected:
                failures.append([name, 'admission', row['applied'], expected])
            if row['mutated'] is (name in originals):
                failures.append([name, 'mutation inventory'])
            if not expected and not row['unchanged']:
                failures.append([name, 'refusal changed SVG'])
            if expected and (not row['onlySelfXChanged'] or row['idempotent'] is not True):
                failures.append([name, 'only self X / idempotence', row['onlySelfXChanged'], row['idempotent']])
            if row['trips'] != (1 if name in FAULTS else 0):
                failures.append([name, 'fault not exercised exactly once', row['trips']])
            for phase in ('before', 'after'):
                path = args.output / 'svg' / f'{name}-{phase}-{args.browser}.svg'
                path.write_text(row.pop(phase))
                row[phase] = dict(svgFile=path.relative_to(args.output).as_posix(), svgSHA256=digest(path))
            row['inputSource'] = source_id
            cases[name] = row
        page.close()
        if errors or network:
            failures.append(['environment', errors, network])
    assert digest(args.dist / 'zugumi.js') == core
    receipt = dict(kind='sequence-self-direct-controls', release=json.loads((ROOT / 'package.json').read_text())['version'],
        coreSHA256=core, beforeSHA256=BASE_CORE, baselineRelease='0.1.0-rc.26',
        environment=environment, strictEnvironment=True, generatorSHA256=digest(Path(__file__)),
        helperSHA256={name: digest(ROOT / name) for name in HELPERS},
        measurementSHA256=sha256((MEASURE + '\n' + PROBE).encode()).hexdigest(),
        probeFile=probe.name, probeSHA256=digest(probe),
        input={name: {key: value for key, value in row.items() if key not in ('source', 'svg')}
               for name, row in originals.items()},
        cases=cases, accepted=sum(row['applied'] for row in cases.values()),
        refused=sum(not row['applied'] for row in cases.values()),
        pageErrors=errors, externalRequests=network, failures=failures, passed=not failures)
    write_json(args.output / f'self-controls-{args.browser}.json', receipt)
    print(args.browser, len(cases), 'self direct controls', 'PASS' if not failures else failures)
    print('moves', {key: [item['text'] for item in row['moves']] for key, row in cases.items() if key in originals})
    assert not failures, failures


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc27/self-controls')
    run(parser.parse_args())
