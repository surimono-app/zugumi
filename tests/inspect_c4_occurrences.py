"""Verify bounded C4 dynamic call occurrences against the actual RC33 renderer."""

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json

BASELINE = '0b99a61b840257b20966d8cbe95cfe7ad238dcd9270113808a56eeaefdfd4598'

MEASURE = r'''async ({source,paper,fit='auto',engine='print'}) => {
  const r=await Zugumi.renderDiagram({source,mermaid,engine,mode:'proof',
    paper:Zugumi.paperPreset(paper),paperFit:fit,availableFonts:['Noto Sans CJK JP']});
  if(!r.ok)return {ok:false,sourcePreserved:r.source===source,diagnostics:r.diagnostics};
  document.body.innerHTML=r.svg;
  const svg=document.querySelector('svg'),root=svg.getScreenCTM().inverse();
  const point=p=>({x:p.x,y:p.y});
  const box=e=>{const b=e.getBoundingClientRect(),a=new DOMPoint(b.left,b.top).matrixTransform(root),z=new DOMPoint(b.right,b.bottom).matrixTransform(root);return {x:a.x,y:a.y,width:z.x-a.x,height:z.y-a.y}};
  const links=[...svg.querySelectorAll('line[marker-end],path[marker-end],line[marker-start],path[marker-start]')].filter(e=>!e.closest('defs,marker'));
  const captions=link=>{const found=[];for(let e=link.nextElementSibling;e;e=e.nextElementSibling){if(e.hasAttribute('marker-end')||e.hasAttribute('marker-start'))break;if(e.localName==='text')found.push(e.textContent)}return found;};
  const texts=[...svg.querySelectorAll('text')].filter(e=>!e.closest('defs'));
  return {ok:true,sourcePreserved:r.source===source,diagnostics:r.diagnostics,fits:r.fits,native:r.nativeLayout,
    widthPt:r.placement.after.widthPt,heightPt:r.placement.after.heightPt,
    actualSmallestTextPt:Math.min(...texts.map(t=>parseFloat(getComputedStyle(t).fontSize)*Math.min(t.getScreenCTM().a,t.getScreenCTM().d)*.75)),
    text:texts.map(t=>t.textContent.replace(/\s/gu,'')),
    shapes:[...svg.querySelectorAll('.c4-shape')].map(e=>({alias:e.getAttribute('data-zg-c4-alias'),name:e.querySelector('.c4-name')?.textContent,box:box(e.querySelector(':scope > rect.label-container'))})),
    relations:links.map(e=>({occurrence:e.getAttribute('data-zg-c4-occurrence'),from:e.getAttribute('data-zg-c4-from'),to:e.getAttribute('data-zg-c4-to'),captions:captions(e),start:point(e.getPointAtLength(0).matrixTransform(root.multiply(e.getScreenCTM()))),end:point(e.getPointAtLength(e.getTotalLength()).matrixTransform(root.multiply(e.getScreenCTM()))),markerStart:e.hasAttribute('marker-start'),markerEnd:e.hasAttribute('marker-end')})),
    svg:r.svg};
}'''

REOPEN = r'''source=>{
  const svg=document.querySelector('svg'),plan=ZugumiC4OccurrenceProbe.plan(source);
  try{ZugumiC4OccurrenceProbe.assert(svg,plan);return {accepted:true,relations:svg.querySelectorAll('[data-zg-c4-occurrence]').length};}
  catch(error){return {accepted:false,message:String(error)};}
}'''

RAW = r'''async source=>{
  mermaid.initialize({startOnLoad:false,securityLevel:'strict',suppressErrorRendering:true,theme:'base',
    fontFamily:'Noto Sans CJK JP',c4:{useMaxWidth:false,wrap:true,width:155,messageFontSize:14,messageFontFamily:'Noto Sans CJK JP'}});
  const plan=ZugumiC4OccurrenceProbe.plan(source);
  const holder=document.createElement('div');document.body.append(holder);
  const r=await ZugumiC4OccurrenceProbe.transaction(mermaid,()=>ZugumiC4OccurrenceProbe.render(mermaid,'occurrence-probe',source,holder,plan));
  holder.remove();return r.svg;
}'''

DIRECT = r'''({raw,source,control})=>{
  document.body.innerHTML=raw;const svg=document.querySelector('svg'),plan=ZugumiC4OccurrenceProbe.plan(source);
  const links=[...svg.querySelectorAll('line[marker-end],path[marker-end]')].filter(e=>!e.closest('defs'));
  const shapes=[...svg.querySelectorAll('.c4-shape')];
  if(control==='missing-relation')links[1].remove();
  if(control==='wrong-caption')links[0].nextElementSibling.querySelector('tspan').textContent='1: Wrong call';
  if(control==='wrong-name')shapes[0].querySelector('.c4-name text').textContent='Wrong shape';
  if(control==='wrong-technology')shapes[0].querySelector('.c4-type text').textContent='[Container: Wrong]';
  if(control==='wrong-description')shapes[0].querySelector('.c4-descr text').textContent='Wrong description';
  if(control==='duplicate-shape-id')shapes[1].id=shapes[0].id;
  if(control==='missing-outline')shapes[0].querySelector(':scope > rect.label-container').remove();
  if(control==='rotated-shape')shapes[0].setAttribute('transform','rotate(3)');
  if(control==='unknown-route')links[links.length-1].setAttribute('d',links[links.length-1].getAttribute('d').replace('M','m'));
  if(control==='curved-route'){const link=links[links.length-1],a=link.getPointAtLength(0),b=link.getPointAtLength(link.getTotalLength());link.setAttribute('d',`M${a.x},${a.y} Q${a.x+30},${(a.y+b.y)/2} ${b.x},${b.y}`)}
  if(control==='multiple-quadratics'){const link=links[links.length-1],a=link.getPointAtLength(0),b=link.getPointAtLength(link.getTotalLength());link.setAttribute('d',`M${a.x},${a.y} Q${a.x},${a.y+10} ${a.x},${a.y+20} ${b.x},${b.y-10} ${b.x},${b.y}`)}
  if(control==='missing-marker')links[0].setAttribute('marker-end','url(#missing)');
  if(control==='start-marker')links[0].setAttribute('marker-start',links[0].getAttribute('marker-end'));
  if(control==='reverse-endpoints'){const link=links[0];for(const axis of ['x','y']){const a=link.getAttribute(axis+'1'),b=link.getAttribute(axis+'2');link.setAttribute(axis+'1',b);link.setAttribute(axis+'2',a)}}
  const before=new XMLSerializer().serializeToString(svg),oldReplace=Element.prototype.replaceWith,oldLength=SVGGeometryElement.prototype.getTotalLength;let trips=0;
  if(control==='late-write-rollback')Element.prototype.replaceWith=function(...args){if(this.hasAttribute('marker-end')&&++trips===2)throw Error('Injected second occurrence route write');return oldReplace.apply(this,args)};
  if(control==='late-check-rollback')SVGGeometryElement.prototype.getTotalLength=function(...args){if(this.hasAttribute('data-zg-c4-occurrence')&&this.localName==='path'&&this.getAttribute('d').includes(' L')&&++trips===2)throw Error('Injected final occurrence check');return oldLength.apply(this,args)};
  let accepted;try{accepted=ZugumiC4OccurrenceProbe.prepare(svg,plan)}finally{Element.prototype.replaceWith=oldReplace;SVGGeometryElement.prototype.getTotalLength=oldLength}
  const after=new XMLSerializer().serializeToString(svg),result={accepted,unchanged:before===after,trips};
  if(control==='positive'){ZugumiC4OccurrenceProbe.assert(svg,plan);result.secondAccepted=ZugumiC4OccurrenceProbe.prepare(svg,plan);result.secondUnchanged=after===new XMLSerializer().serializeToString(svg)}
  return result;
}'''

ISOLATION = r'''async source=>{
  const unique=source.replace(/\n\s*Rel\(api, stock, "在庫を確定"\)/u,'');
  const request=(text,extra={})=>Zugumi.renderDiagram({source:text,mermaid,engine:'print',mode:'proof',paper:Zugumi.paperPreset('A5'),availableFonts:['Noto Sans CJK JP'],...extra});
  const db=(await mermaid.mermaidAPI.getDiagramFromText(source)).db;
  const keys=['addRel','getRels','clear'],original=keys.map(key=>db[key]);
  const restored=()=>keys.every((key,i)=>db[key]===original[i]);
  const oldRender=mermaid.render;
  let failed;
  try{mermaid.render=async()=>{throw Error('Injected occurrence provider error')};failed=await request(source);}
  finally{mermaid.render=oldRender;}
  const afterError=restored();
  let release,started;const gate=new Promise(resolve=>release=resolve),ready=new Promise(resolve=>started=resolve);
  let secondStarted=false,first=true;
  mermaid.render=async(...args)=>{if(first){first=false;const r=await oldRender.apply(mermaid,args);started();await gate;return r;}secondStarted=true;return oldRender.apply(mermaid,args);};
  const controller=new AbortController();let aborted,second;
  try{
    const pending=request(source,{signal:controller.signal});await ready;controller.abort();aborted=await pending;
    const next=request(unique);await new Promise(resolve=>setTimeout(resolve,20));const queued=!secondStarted;
    release();second=await next;
    return {providerErrorRejected:!failed.ok,providerErrorSource:failed.source===source,afterError,
      aborted:!aborted.ok&&aborted.diagnostics.some(d=>d.code==='aborted'),abortSource:aborted.source===source,
      queued,afterAbort:restored(),nextOk:second.ok,nextSource:second.source===unique,
      nextHasOccurrences:second.ok&&second.svg.includes('data-zg-c4-occurrence')};
  }finally{release();mermaid.render=oldRender;}
}'''


def manuscripts():
    specs = {'reservation': 'fixtures/quality-cases/c4-reservation-dynamic.mmd'}
    specs.update({path.stem: path.relative_to(ROOT).as_posix()
                  for path in sorted((ROOT / 'fixtures/c4-occurrence-cases').glob('*.mmd'))})
    return {name: {'sourceFile': path, 'source': (ROOT / path).read_text()} for name, path in specs.items()}


def install_probe(page, probe):
    local = Path(unquote(urlparse(page.url).path)).parent / probe.name
    local.write_bytes(probe.read_bytes())
    page.add_script_tag(url=local.as_uri())


def input_hashes(args):
    files = list((ROOT / 'src').rglob('*.ts'))
    files += [ROOT / spec['sourceFile'] for spec in manuscripts().values()]
    files += [ROOT / path for path in ['package.json', 'scripts/browser-lock.json',
                                      'scripts/browser_env.py', 'tests/browser_c4_occurrences.ts',
                                      'tests/inspect_c4_occurrences.py']]
    result = {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in files}
    for phase, directory in [('before', args.previous_dist), ('after', args.dist)]:
        for path in directory.glob('*.js'):
            result[f'{phase}-distribution/{path.name}'] = sha256(path.read_bytes()).hexdigest()
    return result


def run(args):
    if args.output.exists():
        raise ValueError('Choose a new output directory; earlier evidence must remain unchanged')
    args.output.mkdir(parents=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    initial_inputs = input_hashes(args)
    before_core = sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    assert before_core == BASELINE, 'Expected the actual RC33 renderer'
    probe = args.output / 'c4-occurrences-probe.js'
    subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_c4_occurrences.ts'), '--target=browser',
                    '--format=iife', '--outfile=' + str(probe)], check=True, capture_output=True)
    records, failures, controls, isolation = {}, [], {}, {}
    sources = manuscripts()
    if args.target_only:
        sources = {'reservation': sources['reservation']}
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                if phase == 'after': install_probe(page, probe)
                for name, spec in sources.items():
                    for paper in ('A4', 'A5'):
                        key = f'{name}-{paper}'
                        row = page.evaluate(MEASURE, dict(source=spec['source'], paper=paper))
                        row.update(sourceFile=spec['sourceFile'], sourceSHA256=sha256(spec['source'].encode()).hexdigest())
                        svg = row.pop('svg', None)
                        records.setdefault(key, {})[phase] = row
                        if phase == 'before':
                            if row['ok'] or not row['sourcePreserved'] or not any(d['code'] == 'c4-repeated-relation' for d in row['diagnostics']):
                                failures.append(dict(case=key, phase=phase, reason='Baseline must preserve the repeated-relation refusal'))
                            continue
                        try:
                            assert row['ok'] and row['sourcePreserved'], row.get('diagnostics')
                            assert row['fits'] and not row['diagnostics'], row.get('diagnostics')
                            assert row['actualSmallestTextPt'] >= 8 - .01, 'Physical type floor'
                            assert row['native']['overlappingLabels'] == 0, 'Caption overlap'
                            audit = row['native']['c4Geometry']
                            assert audit['complete'] and not any(value for key, value in audit.items() if key != 'complete'), audit
                            plan = page.evaluate('source=>ZugumiC4OccurrenceProbe.plan(source)', spec['source'])
                            assert len(row['relations']) == len(plan['relations']), 'Relation count'
                            for index, (actual, expected) in enumerate(zip(row['relations'], plan['relations']), 1):
                                assert actual['occurrence'] == str(index) and actual['from'] == expected['from'] and actual['to'] == expected['to'], 'Ordered endpoint identity'
                                expected_captions = [f"{index}: {expected['label']}"] + ([f"[{expected['technology']}]"] if expected['technology'] else [])
                                assert [''.join(value.split()) for value in actual['captions']] == [''.join(value.split()) for value in expected_captions], 'Complete captions and technology'
                                assert actual['markerEnd'] and not actual['markerStart'], 'Arrow direction'
                            path = args.output / 'svg' / f'{key}.svg'
                            path.write_text(svg)
                            row.update(svgFile=path.relative_to(args.output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest())
                            saved = context.new_page()
                            try:
                                saved.goto(path.resolve().as_uri())
                                saved.evaluate('document.fonts.ready')
                                # Recheck the final namespaced and physically fitted
                                # saved SVG, rather than only the connected draft.
                                saved.evaluate(probe.read_text())
                                row['reopened'] = saved.evaluate(REOPEN, spec['source'])
                                assert row['reopened']['accepted'], row['reopened']
                                image = args.output / f'{key}.png'
                                saved.locator('svg').screenshot(path=str(image))
                                row.update(pngFile=image.name, pngSHA256=sha256(image.read_bytes()).hexdigest())
                            finally:
                                saved.close()
                        except AssertionError as error:
                            failures.append(dict(case=key, phase=phase, reason=str(error)))
        with clean_consumer(context, dist=args.dist, with_beautiful=False) as page:
            install_probe(page, probe)
            main = manuscripts()['reservation']['source']
            for name, source, options in [
                ('fixed', main, {'fit': 'fixed'}),
                ('official', main, {'engine': 'mermaid'}),
                ('authored-offset', main + '\nUpdateRelStyle(api, stock, $offsetX="0")', {}),
                ('authored-colour', main + '\nUpdateRelStyle(api, stock, $lineColor="red")', {}),
                ('numbered', main.replace('Rel(api, stock, "在庫を確定")', 'RelIndex(3, api, stock, "在庫を確定")'), {}),
                ('directional', main.replace('Rel(api, stock, "在庫を確定")', 'Rel_D(api, stock, "在庫を確定")'), {}),
                ('bidirectional', main.replace('Rel(api, stock, "在庫を確定")', 'BiRel(api, stock, "在庫を確定")'), {}),
                ('markup', main.replace('"在庫を確定"', '"在庫を<br/>確定"'), {}),
            ]:
                row = page.evaluate(MEASURE, dict(source=source, paper='A5', **options))
                controls[name] = row
                if row['ok'] or not row['sourcePreserved'] or not any(d['code'] == 'c4-repeated-relation' for d in row['diagnostics']):
                    failures.append(dict(case=name, reason='Unsupported or protected source was not refused'))
            if not args.target_only:
                raw = page.evaluate(RAW, main)
                for name in ['positive', 'missing-relation', 'wrong-caption', 'wrong-name', 'wrong-technology',
                             'wrong-description', 'duplicate-shape-id', 'missing-outline', 'rotated-shape',
                             'unknown-route', 'curved-route', 'multiple-quadratics', 'missing-marker', 'start-marker', 'reverse-endpoints',
                             'late-write-rollback', 'late-check-rollback']:
                    row = page.evaluate(DIRECT, dict(raw=raw, source=main, control=name))
                    controls['svg-' + name] = row
                    if name == 'positive':
                        good = row['accepted'] and not row['unchanged'] and not row['secondAccepted'] and row['secondUnchanged']
                    else:
                        good = not row['accepted'] and row['unchanged'] and (not name.endswith('rollback') or row['trips'] > 0)
                    if not good: failures.append(dict(case=name, reason=row))
                isolation = page.evaluate(ISOLATION, main)
                if not all(value for key, value in isolation.items() if key != 'nextHasOccurrences') or isolation['nextHasOccurrences']:
                    failures.append(dict(case='request-isolation', reason=isolation))
        assert not network, network
        final_inputs = input_hashes(args)
        if initial_inputs != final_inputs:
            failures.append(dict(case='input-freeze', reason='Source, probe, fixture, or distribution changed during verification'))
        record = dict(environment=environment, coreSHA256=sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest(),
                      beforeSHA256=before_core, cases=records, controls=controls, isolation=isolation,
                      externalRequests=network, failures=failures, partial=args.target_only,
                      inputsBefore=initial_inputs, inputsAfter=final_inputs,
                      macOSWKWebViewChecked=False, physicalPrinterChecked=False)
        write_json(args.output / f'c4-occurrences-{args.browser}.json', record)
        print(f'{args.browser}: {len(records)} C4 occurrence conditions; {len(controls)} controls; failures={failures}')
        assert not failures, failures


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--target-only', action='store_true')
    run(parser.parse_args())
