"""Prove that extra caption space never permits collisions with neighbouring text or notes."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_lanes import MEASURE

CONTROL = r'''({kind}) => {
 const svg=document.querySelector('svg');
 const caption=svg.querySelector('[data-zg-sequence-caption="identifier"]');
 if(!caption)throw Error('clearance caption missing');
 const originalSVG=svg.outerHTML;
 const captionTextIndex=[...svg.querySelectorAll('text')].indexOf(caption);
 const box=caption.getBBox();
 const captionLocalBBox={x:box.x,y:box.y,width:box.width,height:box.height};
 const matrix=svg.getCTM().inverse().multiply(caption.getCTM());
 const captionMatrix=[matrix.a,matrix.b,matrix.c,matrix.d,matrix.e,matrix.f];
 const rootBounds=element=>{const b=element.getBBox(),m=svg.getCTM().inverse().multiply(element.getCTM());const points=[[b.x,b.y],[b.x+b.width,b.y],[b.x,b.y+b.height],[b.x+b.width,b.y+b.height]].map(([x,y])=>({x:m.a*x+m.c*y+m.e,y:m.b*x+m.d*y+m.f}));return {x:Math.min(...points.map(p=>p.x)),y:Math.min(...points.map(p=>p.y)),width:Math.max(...points.map(p=>p.x))-Math.min(...points.map(p=>p.x)),height:Math.max(...points.map(p=>p.y))-Math.min(...points.map(p=>p.y))};};
 const frame=caption.closest('g[data-et="control-structure"]');
 const rows=[...frame.querySelectorAll('text.loopText,text.sectionTitle')].filter(t=>t.closest('g[data-et="control-structure"]')===frame);
 const start=rows.indexOf(caption),end=rows.findIndex((t,i)=>i>start&&t.textContent.trim().startsWith('['));
 if(start<0||!caption.textContent.trim().startsWith('['))throw Error('condition start missing');
 const captions=rows.slice(start,end<0?undefined:end);
 if(captions.some(t=>t.getAttribute('data-zg-sequence-caption')!=='identifier'))throw Error('unrecognised caption group');
 const textNodes=[...svg.querySelectorAll('text')];
 const captionTextIndices=captions.map(t=>textNodes.indexOf(t));
 const captionGroup=captions.map(t=>{const b=t.getBBox(),m=svg.getCTM().inverse().multiply(t.getCTM());return {textIndex:textNodes.indexOf(t),text:t.textContent,localBBox:{x:b.x,y:b.y,width:b.width,height:b.height},matrix:[m.a,m.b,m.c,m.d,m.e,m.f],rootBBox:rootBounds(t)};});
 let obstacle;
 if(kind==='text') {
  obstacle=caption.cloneNode(true);
  obstacle.removeAttribute('data-zg-sequence-caption');
  obstacle.setAttribute('class','messageText');
  obstacle.textContent='CONTROL';
 } else {
  obstacle=document.createElementNS(svg.namespaceURI,'rect');
  for(const [name,value] of Object.entries({x:box.x+box.width/3,y:box.y+box.height/3,width:box.width/3,height:box.height/3}))obstacle.setAttribute(name,String(value));
  obstacle.setAttribute('class','note');
  obstacle.style.fill='black';obstacle.style.stroke='none';
  if(kind==='hidden-note')obstacle.style.display='none';
 }
 obstacle.setAttribute('data-zg-proof-obstacle',kind);
 svg.append(obstacle);
 const captionBBox=rootBounds(caption),obstacleBBox=rootBounds(obstacle),obstacleDisplay=getComputedStyle(obstacle).display;
 const obstacleAttributes=Object.fromEntries([...obstacle.attributes].map(a=>[a.name,a.value]));
 const legacyInkClear=SequenceLaneProbe.sequenceCaptionsAvoidSequenceInk(svg,captions);
 const allInkClear=SequenceLaneProbe.sequenceCaptionsAvoidSequenceInk(svg,captions,captions);
 const mutationSVG=svg.outerHTML;
 obstacle.remove();
 const originalClear=SequenceLaneProbe.sequenceCaptionsAvoidSequenceInk(svg,captions,captions);
 return {kind,captionTextIndex,captionTextIndices,captionGroup,captionLocalBBox,captionMatrix,captionBBox,obstacleBBox,obstacleDisplay,obstacleAttributes,mutationSVG,unchangedAfterRemoval:svg.outerHTML===originalSVG,legacyInkClear,allInkClear,originalClear};
}'''


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    records, failures, errors = {}, [], []
    def digest(path):
        return sha256(path.read_bytes()).hexdigest()
    core = digest(args.dist / 'zugumi.js')
    with tempfile.TemporaryDirectory(prefix='zugumi-recovery-controls-') as tmp:
        probe = Path(tmp) / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_lanes.ts'), '--target', 'browser', '--outfile', str(probe)], check=True, capture_output=True, text=True)
        saved_probe = args.output / f'recovery-control-probe-{args.browser}.js'
        saved_probe.write_bytes(probe.read_bytes())
        with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
            with clean_consumer(ctx, dist=args.dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.add_script_tag(url=probe.as_uri())
                for id_, folder in [('seq-lane-japanese-control', 'sequence-lane-cases'), ('seq-height-par-branches', 'sequence-height-cases')]:
                    source_path = ROOT / 'fixtures' / folder / (id_ + '.mmd')
                    source = source_path.read_text()
                    row = page.evaluate(MEASURE, dict(source=source, paper='A5'))
                    assert row['native']['considered'] <= 4
                    original = args.output / f'{id_}-ink-control-original-{args.browser}.svg'
                    original.write_text(page.evaluate("document.querySelector('svg').outerHTML"))
                    controls = [page.evaluate(CONTROL, dict(kind=kind)) for kind in ('text', 'note', 'hidden-note')]
                    for control in controls:
                        mutation = args.output / f'{id_}-ink-control-{control["kind"]}-{args.browser}.svg'
                        mutation.write_text(control.pop('mutationSVG'))
                        control.update(svgFile=mutation.name,svgSHA256=digest(mutation))
                        if not control['originalClear'] or not control['legacyInkClear'] or not control['unchangedAfterRemoval']:
                            failures.append([id_, control['kind'], 'invalid-control'])
                        if control['allInkClear'] is not (control['kind'] == 'hidden-note'):
                            failures.append([id_, control['kind'], 'all-ink-guard'])
                    records[id_] = dict(sourcePath=source_path.relative_to(ROOT).as_posix(),sourceSHA256=sha256(source.encode()).hexdigest(),release=page.evaluate('Zugumi.version'),request=dict(paper='A5',paperFit='auto',nativeOrientation='preserve',theme='sumikei'),originalSVGFile=original.name,originalSVGSHA256=digest(original),considered=row['native']['considered'], controls=controls)
            if network or errors:
                failures.append(['environment', network, errors])
    assert digest(args.dist / 'zugumi.js') == core
    write_json(args.output / f'recovery-controls-{args.browser}.json', dict(kind='sequence-caption-all-ink-controls', environment=environment, strictEnvironment=True, probeFile=saved_probe.name, probeSHA256=digest(saved_probe), coreSHA256=core, cases=records, generatorSHA256=digest(Path(__file__)), moduleSHA256={name:digest(ROOT/name) for name in ('src/native-sequence-caption.ts','src/native-sequence-caption-ink.ts','src/native-sequence-caption-lane.ts','src/native-sequence-caption-columns.ts','tests/browser_sequence_lanes.ts','tests/inspect_sequence_lanes.py','scripts/browser_env.py')}, measurementSHA256=sha256((MEASURE+'\n'+CONTROL).encode()).hexdigest(), pageErrors=errors, externalRequests=network, failures=failures, passed=not failures))
    assert not failures, failures
    print(args.browser, '6 caption ink controls passed')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=('chromium','webkit'),default='chromium')
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--output',type=Path,default=ROOT/'evidence/rc25/sequence')
    run(parser.parse_args())
