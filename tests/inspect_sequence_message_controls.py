"""Apply RC26 message clearance directly to actual RC25 drawings.

The current adapter is exercised independently of candidate selection. Every
changed SVG, platform geometry observation and deliberately refused input is
retained, including observations from failed checks.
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

BASE_CORE = 'ce5cf93d57fb49aac0b29d34aff58817b01a96e30ee29af8beb5a787c22317fb'
SOURCES = {
    'middle-active': 'fixtures/sequence-message-cases/seq-message-middle-active.mmd',
    'crossing-return': 'fixtures/sequence-message-cases/seq-message-crossing-return.mmd',
    'tight-control': 'fixtures/sequence-message-cases/seq-message-tight-control.mmd',
    'nested-activation': 'fixtures/sequence-height-cases/seq-height-nested-activation.mmd',
    'authored-blank': 'fixtures/sequence-height-cases/seq-height-authored-blank.mmd',
    'parallel': 'fixtures/sequence-height-cases/seq-height-par-branches.mmd',
}
ACCEPT = {'middle-active', 'crossing-return', 'nested-activation', 'authored-blank', 'parallel'}
REFUSALS = (
    'source-body', 'source-endpoint', 'source-order', 'duplicate-message-id',
    'unknown-marker', 'marker-viewbox', 'marker-transform', 'foreign-object',
    'rotate-label', 'nonuniform-label', 'nonfinite-coordinate',
    'measurement-failure', 'matrix-failure', 'late-measurement-rollback',
    'late-write-rollback',
)
FAULTS = ('measurement-failure', 'matrix-failure', 'late-measurement-rollback', 'late-write-rollback')
HELPERS = (
    'src/native-sequence-message-clearance.ts', 'src/native-sequence-height.ts',
    'tests/browser_sequence_message_clearance.ts', 'tests/inspect_sequence_columns.py',
    'tests/inspect_sequence_height_controls.py', 'scripts/browser_env.py',
)

# Reuse only the independent platform observer. It invokes prototype getBBox
# directly so fault injection into the product cannot falsify its evidence.
OBSERVE = HEIGHT_PROBE[HEIGHT_PROBE.index(' const observe=()=>{'):HEIGHT_PROBE.index(' let source=originalSource')]
PROBE = r'''async ({input,originalSource,alteration}) => {
 const doc=new DOMParser().parseFromString(input,'image/svg+xml');
 document.body.replaceChildren(document.importNode(doc.documentElement,true));await document.fonts.ready;
 const svg=document.querySelector('svg'),first=svg.querySelector('text.messageText');
 const messages=[...svg.querySelectorAll('[data-et="message"]')],message=messages[0];
 const markerId=/url\(#([^\s)]+)\)/u.exec(message.getAttribute('marker-end'))?.[1];
 const marker=[...svg.querySelectorAll('marker')].find(m=>m.id===markerId);
''' + OBSERVE + r'''
 let source=originalSource,trips=0,mutated=false;
 const sourceLines=()=>source.split('\n');
 const mutations={
  'source-body':()=>source=source.replace(': inspect',': altered'),
  'source-endpoint':()=>source=source.replace('P1->>P3: inspect','P1->>P2: inspect'),
  'source-order':()=>{const lines=sourceLines(),a=lines.findIndex(l=>l==='P1->>P3: inspect'),b=lines.findIndex(l=>l==='P3-->>P1: inspected');[lines[a],lines[b]]=[lines[b],lines[a]];source=lines.join('\n')},
  'duplicate-message-id':()=>messages[1].setAttribute('data-id',message.getAttribute('data-id')),
  'unknown-marker':()=>message.setAttribute('marker-end','url(#unresolved-proof-marker)'),
  'marker-viewbox':()=>marker.setAttribute('viewBox','0 0 12 12'),
  'marker-transform':()=>marker.firstElementChild.setAttribute('transform','rotate(1)'),
  'foreign-object':()=>{const f=document.createElementNS(svg.namespaceURI,'foreignObject');f.setAttribute('width','20');f.setAttribute('height','20');svg.append(f)},
  'rotate-label':()=>first.setAttribute('transform','rotate(1)'),
  'nonuniform-label':()=>first.setAttribute('transform','scale(1,0.9)'),
  'nonfinite-coordinate':()=>first.setAttribute('x','NaN'),
  'measurement-failure':()=>{first.getBBox=()=>{trips++;throw Error('controlled message getBBox failure')}},
  'matrix-failure':()=>{first.getCTM=()=>{trips++;throw Error('controlled message getCTM failure')}},
  'late-measurement-rollback':()=>{const native=first.getBBox.bind(first),x=first.getAttribute('x');first.getBBox=()=>{if(first.getAttribute('x')!==x){trips++;throw Error('controlled message post-write measurement failure')}return native()}},
  'late-write-rollback':()=>{const native=first.setAttribute.bind(first);first.setAttribute=(name,value)=>{native(name,value);if(name==='x'){trips++;throw Error('controlled message post-write failure')}}},
 };
 if(mutations[alteration]){mutations[alteration]();mutated=true;}
 const before=svg.outerHTML,beforeGeometry=observe();
 const applied=SequenceMessageProbe.clear(svg,source),after=svg.outerHTML,afterGeometry=observe();
 let idempotent=null;if(applied){const once=svg.outerHTML;idempotent=!SequenceMessageProbe.clear(svg,source)&&svg.outerHTML===once;}
 return {source,originalSource,alteration,applied,mutated,trips,unchanged:before===after,
  idempotent,beforeGeometry,afterGeometry,before,after};
}'''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def requests():
    return ([(name, name, name in ACCEPT) for name in SOURCES]
            + [(name, 'middle-active', False) for name in REFUSALS])


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    assert digest(args.previous_dist / 'zugumi.js') == BASE_CORE
    core = digest(args.dist / 'zugumi.js')
    probe = args.output / ('message-control-probe-' + args.browser + '.js')
    subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_message_clearance.ts'),
                    '--target=browser', '--format=iife', '--outfile=' + str(probe)],
                   check=True, capture_output=True)
    originals, cases, errors, failures = {}, {}, [], []
    with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
        with clean_consumer(ctx, dist=args.previous_dist, with_beautiful=False) as page:
            page.on('pageerror', lambda error: errors.append(str(error)))
            assert page.evaluate('Zugumi.version') == '0.1.0-rc.25'
            for name, relative in SOURCES.items():
                source_path = ROOT / relative
                source = source_path.read_text()
                sdk = page.evaluate(MEASURE, dict(source=source, paper='A5', fit='auto'))
                assert sdk['sourcePreserved']
                svg = sdk.pop('svg')
                path = args.output / 'svg' / f'input-{name}-{args.browser}.svg'
                path.write_text(svg)
                originals[name] = dict(sourceFile=relative, sourceSHA256=digest(source_path),
                    svgFile=path.relative_to(args.output).as_posix(), svgSHA256=digest(path),
                    sdk=sdk, source=source, svg=svg)
        page = ctx.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_content('<!doctype html><html lang="ja"><body></body></html>')
        page.add_script_tag(path=str(probe))
        for name, source_id, expected in requests():
            item = originals[source_id]
            row = page.evaluate(PROBE, dict(input=item['svg'], originalSource=item['source'], alteration=name))
            if row['applied'] is not expected:
                failures.append([name, 'admission', row['applied'], expected])
            if row['mutated'] is (name in SOURCES):
                failures.append([name, 'mutation inventory'])
            if not expected and not row['unchanged']:
                failures.append([name, 'refusal changed source'])
            if expected and row['idempotent'] is not True:
                failures.append([name, 'second application changed source'])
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
    receipt = dict(kind='sequence-message-direct-controls', release=json.loads((ROOT / 'package.json').read_text())['version'],
        coreSHA256=core, beforeSHA256=BASE_CORE, baselineRelease='0.1.0-rc.25',
        environment=environment, strictEnvironment=True, generatorSHA256=digest(Path(__file__)),
        helperSHA256={name:digest(ROOT / name) for name in HELPERS},
        measurementSHA256=sha256((MEASURE + '\n' + PROBE).encode()).hexdigest(),
        probeFile=probe.name, probeSHA256=digest(probe),
        input={name:{key:value for key,value in row.items() if key not in ('source', 'svg')}
               for name,row in originals.items()},
        cases=cases, accepted=sum(row['applied'] for row in cases.values()),
        refused=sum(not row['applied'] for row in cases.values()),
        pageErrors=errors, externalRequests=network, failures=failures, passed=not failures)
    write_json(args.output / f'message-controls-{args.browser}.json', receipt)
    assert not failures, failures
    print(args.browser, len(cases), 'message direct controls passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc26/message-controls')
    run(parser.parse_args())
