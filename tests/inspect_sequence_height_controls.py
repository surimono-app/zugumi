"""Exercise empty-band compaction and atomic refusal on actual RC23 SDK SVGs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_columns import MEASURE

BASELINE_SHA256 = 'a2a8a70abbe5a907ca2c5ef0a8b1013ce133b7dd4086d36cf50a925a53061ea1'
SOURCES = {
    'nested': 'fixtures/sequence-identifier-cases/seq-identifier-nested-active.mmd',
    'unbroken': 'fixtures/sequence-identifier-cases/seq-identifier-unbroken-control.mmd',
    'nested-activation': 'fixtures/sequence-height-cases/seq-height-nested-activation.mmd',
    'parallel': 'fixtures/sequence-height-cases/seq-height-par-branches.mmd',
    'authored-blank': 'fixtures/sequence-height-cases/seq-height-authored-blank.mmd',
    'self-message': 'fixtures/sequence-height-cases/seq-height-self-message.mmd',
}
ACCEPT = {'nested', 'nested-activation'}
NEGATIVE = (
    'already-fits', 'invalid-paper', 'unknown-path',
    'unknown-shape', 'rotate-transform', 'skew-transform', 'nonuniform-transform',
    'singular-transform', 'nonfinite-transform', 'invalid-transform-arity', 'root-transform',
    'css-transform', 'filter', 'unresolved-marker',
    'marker-viewbox', 'marker-units', 'marker-transform', 'nonfinite-coordinate',
    'diagonal-message', 'missing-message-id', 'duplicate-message-id',
    'missing-frame', 'source-endpoint', 'source-activation', 'author-break',
    'author-blank', 'unsupported-note', 'measurement-failure',
    'late-measurement-rollback', 'late-write-rollback', 'late-mark-rollback',
)
POSITIVE = ('translated-text', 'miter-stroke', 'close-activation-endpoint', 'limited-space')

PROBE = r'''async ({input,originalSource,alteration}) => {
 const doc=new DOMParser().parseFromString(input,'image/svg+xml');
 document.body.replaceChildren(document.importNode(doc.documentElement,true));await document.fonts.ready;
 const svg=document.querySelector('svg'),first=svg.querySelector('text.messageText'),messages=[...svg.querySelectorAll('[data-et="message"]')];
 const message=messages[0],last=messages.at(-1),frame=svg.querySelector('g[data-et="control-structure"]');
 const markerId=/url\(#([^\s)]+)\)/u.exec(message.getAttribute('marker-end'))?.[1];
 const marker=[...svg.querySelectorAll('marker')].find(m=>m.id===markerId);
 // An independent observer records rendered ink and matrices. It does not
 // import the adapter's classification, bands or geometry helpers. Calling
 // the platform method directly keeps deliberate adapter fault injection
 // from changing the observation or consuming the controlled exception.
 const observe=()=>{
  const inverse=svg.getScreenCTM().inverse();
  const attrs=e=>Object.fromEntries([...e.attributes].map(a=>[a.name,a.value]));
  const local=e=>{try{const b=SVGGraphicsElement.prototype.getBBox.call(e);return{x:b.x,y:b.y,width:b.width,height:b.height}}catch{return null}};
  const style=e=>{const s=getComputedStyle(e);return{fontSize:s.fontSize,fontFamily:s.fontFamily,fontWeight:s.fontWeight,fontStyle:s.fontStyle,fill:s.fill,stroke:s.stroke,strokeWidth:s.strokeWidth,strokeLinejoin:s.strokeLinejoin,strokeLinecap:s.strokeLinecap,strokeMiterlimit:s.strokeMiterlimit,strokeDasharray:s.strokeDasharray,opacity:s.opacity,display:s.display,visibility:s.visibility}};
  const elements=[...svg.querySelectorAll('text,rect,line,path,polygon,polyline,circle,ellipse,foreignObject')].filter(e=>!e.closest('defs,marker'));
  const shapes=elements.map((e,index)=>{const b=local(e),m=inverse.multiply(e.getScreenCTM());const corners=b?[[b.x,b.y],[b.x+b.width,b.y],[b.x,b.y+b.height],[b.x+b.width,b.y+b.height]].map(([x,y])=>({x:m.a*x+m.c*y+m.e,y:m.b*x+m.d*y+m.f})):[];const x=corners.length?Math.min(...corners.map(p=>p.x)):null,y=corners.length?Math.min(...corners.map(p=>p.y)):null;return{index,tag:e.localName,attributes:attrs(e),text:e.localName==='text'?e.textContent:null,matrix:{a:m.a,b:m.b,c:m.c,d:m.d,e:m.e,f:m.f},localBox:b,box:b?{x,y,width:Math.max(...corners.map(p=>p.x))-x,height:Math.max(...corners.map(p=>p.y))-y}:null,style:style(e)}});
  const markers=[...svg.querySelectorAll('marker')].map(e=>({attributes:attrs(e),children:[...e.querySelectorAll('path,polygon,polyline,circle,ellipse,line')].map(c=>({tag:c.localName,attributes:attrs(c),localBox:local(c),style:style(c)}))}));
  return{viewBox:svg.getAttribute('viewBox'),width:svg.getAttribute('width'),height:svg.getAttribute('height'),heightApplied:svg.getAttribute('data-zg-sequence-height'),shapes,markers};
 };
 let source=originalSource,trips=0,mutated=false;
 let paper={widthPt:334.48818897637796,heightPt:510.23622047244095,plannedScale:1};
 const mutate=fn=>{fn();mutated=true};
 const append=(tag,attrs)=>{const e=document.createElementNS(svg.namespaceURI,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);svg.append(e)};
 const mutations={
  'already-fits':()=>paper.heightPt=10000,
  'limited-space':()=>paper.heightPt=20,
  'invalid-paper':()=>paper.heightPt=Number.NaN,
  'unknown-path':()=>append('path',{d:'M 50 50 L 60 80',stroke:'black'}),
  'unknown-shape':()=>append('circle',{cx:'50',cy:'50',r:'4'}),
  'rotate-transform':()=>frame.setAttribute('transform','rotate(1)'),
  'skew-transform':()=>frame.setAttribute('transform','matrix(1 0.01 0 1 0 0)'),
  'nonuniform-transform':()=>frame.setAttribute('transform','scale(1 0.9)'),
  'singular-transform':()=>frame.setAttribute('transform','scale(0)'),
  'nonfinite-transform':()=>frame.setAttribute('transform','translate(1e309,0)'),
  'invalid-transform-arity':()=>frame.setAttribute('transform','matrix(1 0 0 1 0)'),
  'root-transform':()=>svg.setAttribute('transform','rotate(1)'),
  'css-transform':()=>first.style.transform='translateY(1px)',
  'filter':()=>first.style.filter='blur(1px)',
  'unresolved-marker':()=>message.setAttribute('marker-end','url(#unknown-marker)'),
  'marker-viewbox':()=>marker.setAttribute('viewBox','0 0 12 12'),
  'marker-units':()=>marker.setAttribute('markerUnits','objectBoundingBox'),
  'marker-transform':()=>marker.querySelector('path').setAttribute('transform','rotate(1)'),
  'nonfinite-coordinate':()=>message.setAttribute('y2','NaN'),
  'diagonal-message':()=>message.setAttribute('y2',String(Number(message.getAttribute('y2'))+1)),
  'missing-message-id':()=>message.removeAttribute('data-id'),
  'duplicate-message-id':()=>last.setAttribute('data-id',message.getAttribute('data-id')),
  'missing-frame':()=>frame.removeAttribute('data-et'),
  'source-endpoint':()=>source=source.replace('P0->>P1: check','P0->>P2: check'),
  'source-activation':()=>source=source.replace(/^activate P1\n/mu,'').replace(/^deactivate P1\n/mu,''),
  'author-break':()=>source=source.replace(': check',': check<br/>next'),
  'author-blank':()=>source=source.replace(': check',': check<br/><br/>next'),
  'unsupported-note':()=>source+='Note over P0,P1: manual note\n',
  'measurement-failure':()=>{first.getBBox=()=>{trips++;throw Error('controlled measurement failure')}},
  'late-measurement-rollback':()=>{const native=first.getBBox.bind(first),box=svg.getAttribute('viewBox');first.getBBox=()=>{if(svg.getAttribute('viewBox')!==box){trips++;throw Error('controlled late measurement failure')}return native()}},
  'late-write-rollback':()=>{const native=last.setAttribute.bind(last);last.setAttribute=(name,value)=>{if(name==='transform'){trips++;throw Error('controlled late write failure')}return native(name,value)}},
  'late-mark-rollback':()=>{const native=svg.setAttribute.bind(svg);svg.setAttribute=(name,value)=>{native(name,value);if(name==='data-zg-sequence-height'){trips++;throw Error('controlled post-mark failure')}}},
  'translated-text':()=>first.setAttribute('transform','translate(0,0.2)'),
  'miter-stroke':()=>{for(const e of svg.querySelectorAll('polygon.labelBox,line.loopLine,rect[class^="activation"]')){e.style.strokeWidth='2px';e.style.strokeLinejoin='miter';e.style.strokeMiterlimit='4'}},
  'close-activation-endpoint':()=>{const a=svg.querySelector('rect[class^="activation"]'),y=Number(a.getAttribute('y')),end=Number(messages.at(-2).getAttribute('y1'))+3;a.setAttribute('height',String(end-y))},
 };
 if(mutations[alteration])mutate(mutations[alteration]);
 const before=svg.outerHTML,beforeInner=svg.innerHTML,viewBox=svg.getAttribute('viewBox');
 const beforeGeometry=observe();
 const plan=ZugumiSequenceHeightProbe.compact(svg,source,paper),after=svg.outerHTML;
 const afterGeometry=observe();
 let idempotent=null;
 if(plan){const once=svg.outerHTML;const second=ZugumiSequenceHeightProbe.compact(svg,source,paper);idempotent=!second&&svg.outerHTML===once}
 return {applied:!!plan,plan:plan??null,mutated,trips,originalSource,source,alteration,paper:{...paper,heightPt:Number.isFinite(paper.heightPt)?paper.heightPt:null},unchanged:before===after,contentRestored:beforeInner===svg.innerHTML,viewportUnchanged:viewBox===svg.getAttribute('viewBox'),idempotent,beforeGeometry,afterGeometry,before,after};
}'''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    assert digest(args.previous_dist / 'zugumi.js') == BASELINE_SHA256
    core = digest(args.dist / 'zugumi.js')
    probe_source = ROOT / 'tests/browser_sequence_height.ts'
    modules = (probe_source, ROOT / 'src/native-sequence-height.ts', ROOT / 'src/native-sequence-caption-ink.ts', ROOT / 'src/native-marker-ink.ts')
    module_hashes = {str(path.relative_to(ROOT)): digest(path) for path in modules}
    probe = args.output / ('height-controls-probe-' + args.browser + '.js')
    subprocess.run(['bun', 'build', str(probe_source), '--target=browser', '--format=iife', '--outfile=' + str(probe)], check=True, capture_output=True)
    inputs, records, errors, failures = {}, {}, [], []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        with clean_consumer(context, dist=args.previous_dist, with_beautiful=False) as page:
            page.on('pageerror', lambda error: errors.append(str(error)))
            assert page.evaluate('Zugumi.version') == '0.1.0-rc.23'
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
        requests = [(name, name, name in ACCEPT) for name in SOURCES]
        requests += [(name, 'nested', False) for name in NEGATIVE]
        requests += [(name, 'nested', True) for name in POSITIVE]
        for name, source_id, expected in requests:
            item = inputs[source_id]
            result = page.evaluate(PROBE, dict(input=item['svg'], originalSource=item['manuscript'], alteration=name))
            if result['applied'] is not expected:
                failures.append([name, 'admission', result['applied'], expected])
            if name in NEGATIVE + POSITIVE and not result['mutated']:
                failures.append([name, 'control-not-exercised'])
            if not expected and not all(result[key] for key in ('unchanged', 'contentRestored', 'viewportUnchanged')):
                failures.append([name, 'refusal-not-atomic'])
            if name in ('measurement-failure', 'late-measurement-rollback', 'late-write-rollback', 'late-mark-rollback') and result['trips'] != 1:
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
    receipt = dict(schemaVersion=1, kind='sequence-empty-band-controls', coreSHA256=core, baselineCoreSHA256=BASELINE_SHA256,
                   producerPath=str(Path(__file__).relative_to(ROOT)), producerSHA256=digest(Path(__file__)),
                   measurementSHA256=sha256(PROBE.encode()).hexdigest(), probePath=probe.name, probeSHA256=digest(probe),
                   modulesSHA256=module_hashes,
                   units='SVG root user units', environment=environment, inputs=inputs, cases=records,
                   accepted=sum(row['applied'] for row in records.values()), refused=sum(not row['applied'] for row in records.values()),
                   failures=failures, pageErrors=errors, externalRequests=network)
    output = args.output / ('height-controls-' + args.browser + '.json')
    write_json(output, receipt)
    print(args.browser, len(records), 'height controls:', receipt['accepted'], 'applied,', len(failures), 'failures', flush=True)
    if failures:
        print(json.dumps(failures, ensure_ascii=False, indent=2))
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc24/height-controls')
    run(parser.parse_args())
