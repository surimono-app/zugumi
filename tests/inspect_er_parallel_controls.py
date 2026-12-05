"""Verify bounded parallel-table reflow, refusal and rollback on actual RC22 SDK SVGs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_orientation_routes import MEASURE

BASELINE_SHA256 = '1ee2ecf34a3a02fd7ddbfb2ad75f921e26316ccb25609618a16309f9ba80ad94'
SOURCES = {
    'parallel-lr': 'fixtures/er-visibility-cases/er-visible-parallel-lr.mmd',
    'parallel-rl': 'tests/fixtures/er-visibility-parallel-rl.mmd',
    'rounded-comments': 'fixtures/er-spacing-cases/er-spacing-comments-lr.mmd',
    'authored-title': 'fixtures/er-spacing-cases/er-spacing-authored-lr.mmd',
    'branch': 'fixtures/er-paper-fit-cases/er-fit-branch-lr.mmd',
    'cycle': 'fixtures/er-paper-fit-cases/er-fit-cycle-lr.mmd',
    'vertical': 'fixtures/er-visibility-cases/er-visible-zero-or-more-tb.mmd',
}
ACCEPT = {'parallel-lr', 'parallel-rl', 'rounded-comments'}
MUTATIONS = (
    'third-relationship', 'missing-edge-id', 'duplicate-edge-id',
    'missing-label-id', 'duplicate-label-id', 'unknown-label-id',
    'missing-node-id', 'duplicate-node-id', 'unknown-marker-path',
    'marker-viewbox', 'marker-transform', 'marker-unknown-units', 'marker-ref',
    'middle-marker', 'relative-route', 'backtracking-route', 'overlapping-routes',
    'vertical-tangent', 'path-scale', 'path-filter', 'foreign-object',
    'unknown-node-child', 'unaligned-tables', 'late-measurement-rollback',
)
SOURCE_CONTROLS = (
    'missing-original-source', 'authored-comment-break', 'wrong-source-comment',
    'wrong-source-type', 'wrong-source-name', 'wrong-source-key',
    'missing-source-row', 'duplicate-source-table', 'duplicate-display-title',
)
PROBE = r'''async ({source,manuscript,control,normalizePaperScale}) => {
 const doc=new DOMParser().parseFromString(source,'image/svg+xml');
 document.body.replaceChildren(document.importNode(doc.documentElement,true));await document.fonts.ready;
 const svg=document.querySelector('svg'),edges=[...svg.querySelectorAll('path.relationshipLine')],labels=[...svg.querySelectorAll('g.edgeLabel')],nodes=[...svg.querySelectorAll('g.node')];
 const normalization=[];
 // The adapter runs before final paper scaling in the SDK. A saved RC22 A5
 // render has that scale already applied; remove only its one direct wrapper
 // to reproduce the adapter's input while retaining the complete source SVG.
 if(normalizePaperScale){const wrapper=svg.querySelector(':scope > g[transform]');const value=wrapper?.getAttribute('transform');if(!/^scale\(0\.\d+\)$/u.test(value??''))throw Error('Unexpected final paper scale');normalization.push({kind:'remove-final-uniform-paper-scale',previous:value});wrapper.removeAttribute('transform')}
 const edge=edges[0],label=labels[0].querySelector('g.label[data-id]');
 const markerId=/url\(["']?#([^"')]+)["']?\)/u.exec(edge.getAttribute('marker-start'))[1];
 const marker=[...svg.querySelectorAll('marker')].find(m=>m.id===markerId);
 const total=edge.getTotalLength(),a=edge.getPointAtLength(0),b=edge.getPointAtLength(total);
 let mutated=false;
 const mutate=action=>{action();mutated=true};
 if(control==='third-relationship')mutate(()=>{const clone=edge.cloneNode(true);clone.setAttribute('data-id','extra-control-relation');edge.parentNode.append(clone)});
 if(control==='missing-edge-id')mutate(()=>edge.removeAttribute('data-id'));
 if(control==='duplicate-edge-id')mutate(()=>edges[1].setAttribute('data-id',edge.getAttribute('data-id')));
 if(control==='missing-label-id')mutate(()=>label.removeAttribute('data-id'));
 if(control==='duplicate-label-id')mutate(()=>labels[1].querySelector('[data-id]').setAttribute('data-id',label.getAttribute('data-id')));
 if(control==='unknown-label-id')mutate(()=>label.setAttribute('data-id','unowned-control'));
 if(control==='missing-node-id')mutate(()=>nodes[0].removeAttribute('id'));
 if(control==='duplicate-node-id')mutate(()=>nodes[1].setAttribute('id',nodes[0].id));
 if(control==='unknown-marker-path')mutate(()=>marker.querySelector('path').setAttribute('d','M0,0 L100,100'));
 if(control==='marker-viewbox')mutate(()=>marker.setAttribute('viewBox','0 0 18 18'));
 if(control==='marker-transform')mutate(()=>marker.setAttribute('transform','translate(1,0)'));
 if(control==='marker-unknown-units')mutate(()=>marker.setAttribute('markerUnits','unknown'));
 if(control==='marker-ref')mutate(()=>marker.setAttribute('refX','999'));
 if(control==='middle-marker')mutate(()=>edge.setAttribute('marker-mid',edge.getAttribute('marker-start')));
 if(control==='relative-route')mutate(()=>edge.setAttribute('d',`M${a.x},${a.y} l${b.x-a.x},${b.y-a.y}`));
 if(control==='backtracking-route')mutate(()=>edge.setAttribute('d',`M${a.x},${a.y} L${b.x+20},${a.y} L${b.x},${b.y}`));
 if(control==='overlapping-routes')mutate(()=>edges[1].setAttribute('d',edge.getAttribute('d')));
 if(control==='vertical-tangent')mutate(()=>edge.setAttribute('d',`M${a.x},${a.y} L${a.x},${a.y+3} L${b.x},${a.y+3}`));
 if(control==='path-scale')mutate(()=>edge.setAttribute('transform','scale(1.1)'));
 if(control==='path-filter')mutate(()=>edge.style.filter='blur(1px)');
 if(control==='foreign-object')mutate(()=>svg.append(document.createElementNS(svg.namespaceURI,'foreignObject')));
 if(control==='unknown-node-child')mutate(()=>nodes[0].append(document.createElementNS(svg.namespaceURI,'ellipse')));
 if(control==='unaligned-tables')mutate(()=>nodes[0].setAttribute('transform','translate(0,10) '+nodes[0].getAttribute('transform')));
 if(control==='missing-original-source')mutate(()=>manuscript=undefined);
 if(control==='authored-comment-break')mutate(()=>manuscript=manuscript.replace('口座の識別番号','口座の<br/>識別番号'));
 if(control==='wrong-source-comment')mutate(()=>manuscript=manuscript.replace('口座の識別番号','違う口座識別番号'));
 if(control==='wrong-source-type')mutate(()=>manuscript=manuscript.replace('string accountIdentifier','int accountIdentifier'));
 if(control==='wrong-source-name')mutate(()=>manuscript=manuscript.replace('accountIdentifier','otherIdentifier'));
 if(control==='wrong-source-key')mutate(()=>manuscript=manuscript.replace('accountIdentifier PK','accountIdentifier UK'));
 if(control==='missing-source-row')mutate(()=>manuscript=manuscript.replace(/^.*organizationIdentifier.*\n/mu,''));
 if(control==='duplicate-source-table')mutate(()=>manuscript=manuscript.replace('LEDGER {','ACCOUNT {'));
 if(control==='duplicate-display-title')mutate(()=>nodes[1].querySelector('g.label.name text').textContent=nodes[0].querySelector('g.label.name text').textContent);
 let trips=0;
 if(control==='late-measurement-rollback')mutate(()=>{const native=svg.getBBox.bind(svg);svg.getBBox=()=>{if(svg.querySelector('[data-zg-er-reflow]')){trips++;throw Error('controlled late reflow failure')}return native()}});
 const before=svg.outerHTML,beforeInner=svg.innerHTML,viewBox=svg.getAttribute('viewBox');
 const accepted=ZugumiErReflowProbe(svg,{widthPt:334.48818897637796,heightPt:510.23622047244095,plannedScale:1},manuscript);
 const after=svg.outerHTML;
 return {accepted,mutated,trips,normalization,originalSource:manuscript??null,unchanged:before===after,contentRestored:beforeInner===svg.innerHTML,viewportUnchanged:viewBox===svg.getAttribute('viewBox'),before,after};
}'''


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    baseline = args.previous_dist / 'zugumi.js'
    assert sha256(baseline.read_bytes()).hexdigest() == BASELINE_SHA256
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    probe_file = args.output / ('parallel-controls-probe-' + args.browser + '.js')
    subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_er_paper_fit.ts'), '--target=browser', '--format=iife', '--outfile=' + str(probe_file)], check=True, capture_output=True)
    inputs, cases, errors = {}, {}, []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        with clean_consumer(context, dist=args.previous_dist, with_beautiful=False) as page:
            page.on('pageerror', lambda error: errors.append(str(error)))
            assert page.evaluate('Zugumi.version') == '0.1.0-rc.22'
            for name, path in SOURCES.items():
                source = (ROOT / path).read_text()
                row = page.evaluate(MEASURE, dict(source=source, paper='A4', fit='fixed', orientation='preserve'))
                assert row['ok'] and row['sourcePreserved'] and not row['broken'], (name, row)
                inputs[name] = dict(sourceFile=path, sourceSHA256=sha256(source.encode()).hexdigest(), manuscript=source, svg=row['svg'])
                if name == 'rounded-comments':
                    wrapped = page.evaluate(MEASURE, dict(source=source, paper='A5', fit='auto', orientation='preserve'))
                    assert wrapped['ok'] and wrapped['sourcePreserved'] and not wrapped['broken']
                    inputs['automatic-comments'] = {**inputs[name], 'svg': wrapped['svg']}
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_content('<html lang="ja"><body></body></html>')
        page.add_script_tag(path=str(probe_file))
        requests = [(name, name, name in ACCEPT) for name in SOURCES]
        requests += [(name, 'parallel-lr', False) for name in MUTATIONS]
        requests += [('automatic-comments', 'automatic-comments', True)]
        requests += [(name, 'automatic-comments', False) for name in SOURCE_CONTROLS]
        for name, input_name, expected in requests:
            item = inputs[input_name]
            result = page.evaluate(PROBE, dict(source=item['svg'], manuscript=item['manuscript'], control=name, normalizePaperScale=input_name == 'automatic-comments'))
            assert result['accepted'] is expected, (name, 'admission', {k:v for k,v in result.items() if k not in ('before','after')})
            if name in MUTATIONS or name in SOURCE_CONTROLS:
                assert result['mutated'], (name, 'mutation not exercised')
            if not expected:
                assert result['unchanged'] and result['contentRestored'] and result['viewportUnchanged'], (name, 'refusal changed SVG')
            if name == 'late-measurement-rollback':
                assert result['trips'] == 1, (name, 'late failure not exercised')
            for phase in ('before', 'after'):
                svg = result.pop(phase)
                file = args.output / 'svg' / (name + '-' + phase + '-' + args.browser + '.svg')
                file.write_text(svg)
                result[phase] = dict(svgFile=file.relative_to(args.output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest())
            result.update(expectedAccepted=expected, inputName=input_name, sourceFile=item['sourceFile'], sourceSHA256=item['sourceSHA256'], inputSVGSHA256=sha256(item['svg'].encode()).hexdigest())
            cases[name] = result
        page.close()
        assert not errors and not network, (errors, network)
    assert sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest() == core
    input_receipts = {}
    for name, item in inputs.items():
        path = args.output / 'svg' / ('input-' + name + '-' + args.browser + '.svg')
        path.write_text(item['svg'])
        input_receipts[name] = dict(sourceFile=item['sourceFile'],sourceSHA256=item['sourceSHA256'],svgFile=path.relative_to(args.output).as_posix(),svgSHA256=sha256(path.read_bytes()).hexdigest())
    receipt = dict(kind='parallel-er-reflow-controls', coreSHA256=core, previousSHA256=BASELINE_SHA256, environment=environment, generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), measurementSHA256=sha256(PROBE.encode()).hexdigest(), probeFile=probe_file.name, probeSHA256=sha256(probe_file.read_bytes()).hexdigest(), modulesSHA256={path:sha256((ROOT/path).read_bytes()).hexdigest() for path in ('src/engines/er-reflow.ts', 'src/native-er-clearance.ts', 'src/native-er-visibility.ts', 'src/native-er-comments.ts', 'tests/browser_er_paper_fit.ts')}, inputs=input_receipts,cases=cases, accepted=sum(row['accepted'] for row in cases.values()), refused=sum(not row['accepted'] for row in cases.values()), pageErrors=errors, externalRequests=network)
    output = args.output / ('parallel-controls-' + args.browser + '.json')
    write_json(output, receipt)
    print(json.dumps(dict(browser=args.browser, accepted=receipt['accepted'], refused=receipt['refused'], output=str(output))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), required=True)
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc23/er-controls')
    run(parser.parse_args())
