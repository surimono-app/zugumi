"""Preserve authored row blocks and rigid self-message curves during RC25 height fitting."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_columns import MEASURE
from inspect_sequence_height_controls import PROBE as BASE_PROBE, NEGATIVE, POSITIVE

BASELINE_SHA256 = 'ec92918701ca731203cb5f86b5308ca46ed3442aeb4cf9055f5b01704194b782'
SOURCES = {
    'authored-blank': 'fixtures/sequence-height-cases/seq-height-authored-blank.mmd',
    'self-message': 'fixtures/sequence-height-cases/seq-height-self-message.mmd',
    'authored-two-blanks': 'fixtures/sequence-recovery-cases/seq-height-authored-two-blanks.mmd',
    'self-markers': 'fixtures/sequence-recovery-cases/seq-height-self-markers.mmd',
    'authored-branches': 'fixtures/sequence-recovery-cases/seq-height-authored-branches.mmd',
}
ACCEPT = {'authored-blank', 'self-message', 'authored-two-blanks', 'self-markers'}
AUTHORED_NEGATIVE = ('condition-row-count', 'condition-source-order', 'condition-row-text', 'condition-blank-drop', 'condition-unknown-break')
SELF_NEGATIVE = ('self-extra-path', 'self-relative-path', 'self-wrong-endpoint', 'self-marker-reference', 'self-marker-viewbox', 'self-curve-measurement-failure', 'self-curve-late-write-rollback')
AUTHORED_POSITIVE = ('authored-common-transform',)
SELF_POSITIVE = ('self-marker-radius',)
FAULTS = ('measurement-failure', 'late-measurement-rollback', 'late-write-rollback', 'late-mark-rollback', 'self-curve-measurement-failure', 'self-curve-late-write-rollback')

EXTRA_MUTATIONS = r'''
  'condition-row-count':()=>source=source.replace('OrderService<br/><br/>is active','OrderService<br/>is active'),
  'condition-source-order':()=>source=source.replace('OrderService','TEMPCondition').replace('HTTPRequestReady','OrderService').replace('TEMPCondition','HTTPRequestReady'),
  'condition-row-text':()=>caption.textContent='[ChangedService',
  'condition-blank-drop':()=>blank.remove(),
  'condition-unknown-break':()=>source=source.replace('<br/>','<br data-row="1"/>'),
  'self-extra-path':()=>self.setAttribute('d',self.getAttribute('d')+' L 160,260'),
  'self-relative-path':()=>self.setAttribute('d',self.getAttribute('d').replace(' C ',' c ')),
  'self-wrong-endpoint':()=>self.setAttribute('data-to','P2'),
  'self-marker-reference':()=>selfMarker.setAttribute('refX','NaN'),
  'self-marker-viewbox':()=>selfMarker.setAttribute('viewBox','0 0 12 12'),
  'self-curve-measurement-failure':()=>{self.getBBox=()=>{trips++;throw Error('controlled self curve measurement failure')}},
  'self-curve-late-write-rollback':()=>{const native=self.setAttribute.bind(self);self.setAttribute=(name,value)=>{if(name==='transform'){trips++;throw Error('controlled self curve write failure')}return native(name,value)}},
  'self-marker-radius':()=>selfMarker.setAttribute('refX',String(Number(selfMarker.getAttribute('refX'))-16)),
  'authored-common-transform':()=>{for(const t of svg.querySelectorAll('text.loopText'))if(t.textContent.includes('OrderService')||t.textContent==='\u200b'||t.textContent==='is active]')t.setAttribute('transform','translate(0,0.2)')},
  'touching-authored-condition':()=>paper.heightPt=340,
'''
PROBE = BASE_PROBE.replace(' const mutations={', r'''
 const self=svg.querySelector('path.messageLine0,path.messageLine1');
 const selfMarkerId=/url\(#([^\s)]+)\)/u.exec(self?.getAttribute('marker-end')??'')?.[1];
 const selfMarker=[...svg.querySelectorAll('marker')].find(m=>m.id===selfMarkerId);
 const blank=svg.querySelector('text[data-zg-sequence-blank="normalized"]');
 const caption=[...svg.querySelectorAll('text.loopText')].find(t=>t.textContent.includes('OrderService'));
 const mutations={''' + EXTRA_MUTATIONS)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def requests():
    return ([(name, name, name in ACCEPT) for name in SOURCES]
            + [(name, 'authored-blank', False) for name in NEGATIVE + AUTHORED_NEGATIVE]
            + [(name, 'authored-blank', True) for name in POSITIVE + AUTHORED_POSITIVE]
            + [(name, 'self-message', False) for name in SELF_NEGATIVE]
            + [(name, 'self-message', True) for name in SELF_POSITIVE]
            + [('touching-authored-condition', 'authored-branches', False)])


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    assert digest(args.previous_dist / 'zugumi.js') == BASELINE_SHA256
    core = digest(args.dist / 'zugumi.js')
    probe_source = ROOT / 'tests/browser_sequence_height.ts'
    modules = (probe_source, ROOT / 'src/native-sequence-height.ts', ROOT / 'src/native-sequence-caption-ink.ts', ROOT / 'src/native-marker-ink.ts')
    module_hashes = {str(path.relative_to(ROOT)): digest(path) for path in modules}
    probe = args.output / ('height-preservation-probe-' + args.browser + '.js')
    subprocess.run(['bun', 'build', str(probe_source), '--target=browser', '--format=iife', '--outfile=' + str(probe)], check=True, capture_output=True)
    inputs, records, errors, failures = {}, {}, [], []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        with clean_consumer(context, dist=args.previous_dist, with_beautiful=False) as page:
            page.on('pageerror', lambda error: errors.append(str(error)))
            assert page.evaluate('Zugumi.version') == '0.1.0-rc.24'
            for name, path in SOURCES.items():
                source = (ROOT / path).read_text()
                result = page.evaluate(MEASURE, dict(source=source, paper='A5', fit='auto'))
                assert result['sourcePreserved']
                svg = result.pop('svg')
                input_file = args.output / 'svg' / ('input-' + name + '-' + args.browser + '.svg')
                input_file.write_text(svg)
                inputs[name] = dict(sourceFile=path, sourceSHA256=sha256(source.encode()).hexdigest(), svgFile=input_file.relative_to(args.output).as_posix(), svgSHA256=digest(input_file), sdk=result, manuscript=source, svg=svg)
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_content('<!doctype html><html lang="ja"><body></body></html>')
        page.add_script_tag(path=str(probe))
        for name, source_id, expected in requests():
            item = inputs[source_id]
            result = page.evaluate(PROBE, dict(input=item['svg'], originalSource=item['manuscript'], alteration=name))
            if result['applied'] is not expected:
                failures.append([name, 'admission', result['applied'], expected])
            if result['mutated'] is (name in SOURCES):
                failures.append([name, 'control-not-exercised'])
            if not expected and not all(result[key] for key in ('unchanged', 'contentRestored', 'viewportUnchanged')):
                failures.append([name, 'refusal-not-atomic'])
            if result['trips'] != (1 if name in FAULTS else 0):
                failures.append([name, 'injected-failure-not-exercised', result['trips']])
            if expected and not result['idempotent']:
                failures.append([name, 'not-idempotent'])
            if name == 'limited-space' and not (result['plan'] and result['plan']['limited'] and result['plan']['afterHeight'] > result['plan']['requestedHeight']):
                failures.append([name, 'partial-plan-not-distinguished'])
            for phase in ('before', 'after'):
                text = result.pop(phase)
                path = args.output / 'svg' / (name + '-' + phase + '-' + args.browser + '.svg')
                path.write_text(text)
                result[phase] = dict(svgFile=path.relative_to(args.output).as_posix(), svgSHA256=digest(path))
            result.update(sourceId=source_id, expectedApplied=expected, inputSVGSHA256=item['svgSHA256'])
            records[name] = result
        page.close()
        if errors or network:
            failures.append(['browser', errors, network])
    assert digest(args.dist / 'zugumi.js') == core
    assert {str(path.relative_to(ROOT)): digest(path) for path in modules} == module_hashes, 'source changed during control capture'
    for item in inputs.values():
        del item['manuscript'], item['svg']
    receipt = dict(schemaVersion=1, kind='sequence-height-preservation-controls', coreSHA256=core, baselineCoreSHA256=BASELINE_SHA256,
                   producerPath=str(Path(__file__).relative_to(ROOT)), producerSHA256=digest(Path(__file__)),
                   baseProducerSHA256=digest(ROOT/'tests/inspect_sequence_height_controls.py'),
                   measurementSHA256=sha256(PROBE.encode()).hexdigest(), probePath=probe.name, probeSHA256=digest(probe),
                   modulesSHA256=module_hashes, units='SVG root user units', environment=environment, inputs=inputs, cases=records,
                   accepted=sum(row['applied'] for row in records.values()), refused=sum(not row['applied'] for row in records.values()),
                   failures=failures, pageErrors=errors, externalRequests=network)
    output = args.output / ('height-preservation-' + args.browser + '.json')
    write_json(output, receipt)
    print(args.browser, len(records), 'height preservation controls:', receipt['accepted'], 'applied,', len(failures), 'failures', flush=True)
    if failures:
        print(json.dumps(failures, ensure_ascii=False, indent=2))
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc25/height-controls')
    run(parser.parse_args())
