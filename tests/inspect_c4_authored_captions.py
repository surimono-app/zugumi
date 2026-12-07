"""Compare bounded authored C4 caption candidates with the immutable RC33 bundle.

Offsets remain native and row counts remain authored. Each selected alternative
must retain the raw provider's locked caption coordinates/styles, source-bound
shapes and endpoints, while fitting at the preceding physical text size.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from verify_rc24 import canonical_svg_signature
from inspect_c4_occurrences import BASELINE, install_probe


MEASURE = r'''async ({source,paper,fit='auto',padding,scale=1,minFontSizePt,fault})=>{
 const probe=ZugumiC4AuthoredProbe,plan=probe.plan(source),originals=[];
 const initialize=mermaid.initialize,render=mermaid.render,set=Element.prototype.setAttribute;
 let margin,active=false,trips=0;
 mermaid.initialize=function(config){margin=config.c4?.c4ShapeMargin;return initialize.call(this,config)};
 mermaid.render=async function(...args){
  active=!!plan&&margin===plan.marginPx&&args[1]===plan.displaySource;
  if(active&&fault==='render-failure'){trips++;throw Error('Controlled authored C4 candidate failure')}
  const r=await render.apply(this,args);
  originals.push({source:args[1],svg:r.svg,margin});
  if(active&&fault==='post-render-failure'){trips++;throw Error('Controlled authored C4 post-render failure')}
  if(active&&fault==='unknown-marker'){trips++;r.svg=r.svg.replace(/refX="9"/u,'refX="8"')}
  return r;
 };
 Element.prototype.setAttribute=function(name,value){
  const result=set.call(this,name,value);
  if(active&&fault==='late-anchor-change'&&!trips&&name==='data-zg-c4-authored-relation'&&value===String(plan.locked.index)){
   const label=this.nextElementSibling;
   if(label?.localName==='text'){trips++;set.call(label,'x',String(Number(label.getAttribute('x'))+2))}
  }
  return result;
 };
 let r;
 try{r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,paper:Zugumi.paperPreset(paper,15,scale),paperFit:fit,minFontSizePt,
   ...(padding===undefined?{}:{appearance:{paddingPt:padding}}),availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP']})}
 finally{mermaid.initialize=initialize;mermaid.render=render;Element.prototype.setAttribute=set}
 if(!r.ok)return {ok:false,sourcePreserved:r.source===source,diagnostics:r.diagnostics,trips};
 document.body.innerHTML=r.svg;
 const svg=document.querySelector('svg'),root=svg.getScreenCTM().inverse(),texts=[...svg.querySelectorAll('text')].filter(e=>!e.closest('defs')&&e.textContent?.trim());
 const point=p=>({x:p.x,y:p.y});
 const links=[...svg.querySelectorAll('line[marker-end],path[marker-end],line[marker-start],path[marker-start]')].filter(e=>!e.closest('defs,marker'));
 const captions=link=>{const labels=[];for(let e=link.nextElementSibling;e;e=e.nextElementSibling){if(e.hasAttribute('marker-end')||e.hasAttribute('marker-start'))break;if(e.localName==='text')labels.push(e.textContent)}return labels};
 const selected=r.nativeLayout.trials.findIndex(t=>t.selected),trial=r.nativeLayout.trials[selected];
 const raw=originals[selected];
 return {ok:true,sourcePreserved:r.source===source,diagnostics:r.diagnostics,fits:r.fits,native:r.nativeLayout,
   widthPt:r.placement.after.widthPt,heightPt:r.placement.after.heightPt,
   actualSmallestTextPt:Math.min(...texts.map(t=>parseFloat(getComputedStyle(t).fontSize)*Math.min(t.getScreenCTM().a,t.getScreenCTM().d)*.75)),
   text:texts.map(t=>t.textContent.replace(/\s/gu,'')),
   relations:links.map((e,i)=>({from:plan?.relations[i]?.from,to:plan?.relations[i]?.to,captions:captions(e),start:point(e.getPointAtLength(0).matrixTransform(root.multiply(e.getScreenCTM()))),end:point(e.getPointAtLength(e.getTotalLength()).matrixTransform(root.multiply(e.getScreenCTM()))),markerEnd:e.getAttribute('marker-end'),markerStart:e.getAttribute('marker-start')})),
   selectedAuthored:trial.strategy==='c4-authored-captions',trips,raw:raw?.svg,rawSource:raw?.source,rawMargin:raw?.margin,svg:r.svg};
}'''

REOPEN = r'''({source,raw,selectedAuthored,layoutScale})=>{
 const probe=ZugumiC4AuthoredProbe,original=probe.plan(source),svg=document.querySelector('svg');
 if(!original)return {complete:false,reason:'no-source-plan'};
 const plan={...original,columns:selectedAuthored?original.columns:2};
 const shapes=[...svg.querySelectorAll('.c4-shape')];
 const key=text=>text?.replace(/\s/gu,'');
 for(const node of plan.nodes){const matches=shapes.filter(e=>key(e.querySelector('.c4-name')?.textContent)===key(node.name));if(matches.length!==1)return {complete:false,reason:'node-match'};matches[0].setAttribute('data-zg-c4-authored-node',node.alias)}
 const links=[...svg.querySelectorAll('line[marker-end],path[marker-end]')].filter(e=>!e.closest('defs,marker'));
 links.forEach((e,i)=>e.setAttribute('data-zg-c4-authored-relation',String(i)));
 const final=probe.capture(svg,plan),native=raw&&probe.native(raw,source,plan.columns);
 const coordinates=rows=>rows.map(row=>row.map(value=>value*layoutScale));
 const normalized=native&&{...native,nodes:coordinates(native.nodes),endpoints:coordinates(native.endpoints),locked:{...native.locked,relativeAnchors:coordinates(native.locked.relativeAnchors)}};
 return {complete:!!final,source:!!final,rows:final?.rows,relations:links.length,
   lockedNativeAnchor:!!final&&!!normalized&&probe.same(normalized,final),lockedStyle:!!final&&!!native&&native.locked.signature===final.locked.signature,
   audit:final,nativeAudit:native,nativeScale:layoutScale,normalizedNativeAudit:normalized};
}'''

DIRECT = r'''({svg:markup,source,control})=>{
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiC4AuthoredProbe,plan=probe.plan(source),before=probe.capture(svg,plan);
 if(!before)throw Error('Direct authored control needs a source-bound candidate');
 const links=[...svg.querySelectorAll('line[marker-end],path[marker-end]')].filter(e=>!e.closest('defs,marker'));
 const label=links[plan.locked.index].nextElementSibling,shapes=[...svg.querySelectorAll('.c4-shape')];
 if(control==='locked-x')label.setAttribute('x',String(Number(label.getAttribute('x'))+2));
 if(control==='locked-y')label.setAttribute('y',String(Number(label.getAttribute('y'))+2));
 if(control==='locked-style')label.style.setProperty('fill','red','important');
 if(control==='locked-text')label.textContent='Changed source label';
 if(control==='wrong-shape')shapes[0].querySelector('.c4-name text').textContent='Different node';
 if(control==='wrong-node-owner')shapes[0].setAttribute('data-zg-c4-authored-node','unknown');
 if(control==='missing-relation')links[0].remove();
 if(control==='unknown-marker')links[0].setAttribute('marker-end','url(#unknown)');
 if(control==='marker-transform')svg.querySelector('marker path').setAttribute('transform','translate(2 0)');
 if(control==='marker-paint')svg.querySelector('marker path').style.setProperty('fill','red','important');
 if(control==='reverse-arrow')links[0].setAttribute('marker-start',links[0].getAttribute('marker-end'));
 if(control==='row-order')shapes[0].setAttribute('transform','translate(0 700)');
 const changed=svg.outerHTML,after=probe.capture(svg,plan),accepted=probe.same(before,after);
 return {accepted,unmodifiedByAudit:changed===svg.outerHTML,complete:!!after};
}'''

ISOLATION = r'''async source=>{
 const plan=ZugumiC4AuthoredProbe.plan(source),initialize=mermaid.initialize,render=mermaid.render;
 const unique='C4Container\nContainer(a,"First","Web","Accept")\nContainer(b,"Second","Web","Save")\nRel(a,b,"Send")';
 const request=(text,extra={})=>Zugumi.renderDiagram({source:text,mermaid,engine:'print',mode:'proof',paper:Zugumi.paperPreset('A5'),availableFonts:['Noto Sans CJK JP'],...extra});
 let margin,release,started,nextStarted=false,delayed=false;
 const gate=new Promise(resolve=>release=resolve),ready=new Promise(resolve=>started=resolve);
 const saved=JSON.stringify(mermaid.mermaidAPI.getSiteConfig());
 mermaid.initialize=function(config){margin=config.c4?.c4ShapeMargin;return initialize.call(this,config)};
 mermaid.render=async function(...args){
  if(args[1]===unique)nextStarted=true;
  const result=await render.apply(this,args);
  if(!delayed&&margin===plan.marginPx&&args[1]===plan.displaySource){delayed=true;started();await gate}
  return result;
 };
 const controller=new AbortController();
 try{
  const first=request(source,{signal:controller.signal});
  await Promise.race([ready,new Promise((_,reject)=>setTimeout(()=>reject(Error('Candidate delay not reached')),10000))]);
  controller.abort();const aborted=await first;
  const next=request(unique);await new Promise(resolve=>setTimeout(resolve,20));const queued=!nextStarted;
  release();const following=await next;
  return {delayed,aborted:!aborted.ok&&aborted.diagnostics.some(d=>d.code==='aborted'),abortSource:aborted.source===source,queued,
    nextOk:following.ok,nextSource:following.source===unique,nextHasAuthored:following.ok&&following.svg.includes('data-zg-c4-authored'),siteRestored:JSON.stringify(mermaid.mermaidAPI.getSiteConfig())===saved};
 }finally{release();mermaid.initialize=initialize;mermaid.render=render}
}'''


def manuscripts():
    specs = {'c4-author-position': 'fixtures/paper-cases/c4-author-position.mmd',
             'c4-one-authored-caption': 'fixtures/c4-refinement-cases/c4-one-authored-caption.mmd',
             'c4-safe-authored-caption': 'fixtures/c4-refinement-cases/c4-safe-authored-caption.mmd',
             'c4-colour-with-auto-caption': 'fixtures/c4-refinement-cases/c4-colour-with-auto-caption.mmd'}
    return {name: dict(sourceFile=path, source=(ROOT / path).read_text()) for name, path in specs.items()}


def input_hashes(args):
    paths = list((ROOT / 'src').rglob('*.ts'))
    paths += [ROOT / row['sourceFile'] for row in manuscripts().values()]
    paths += [ROOT / path for path in ['package.json', 'scripts/browser-lock.json', 'scripts/browser_env.py',
              'scripts/verify_rc24.py', 'tests/browser_c4_authored_captions.ts',
              'tests/inspect_c4_authored_captions.py', 'tests/inspect_c4_occurrences.py']]
    result = {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in paths}
    for phase, directory in [('before', args.previous_dist), ('after', args.dist)]:
        result.update({f'{phase}-distribution/{path.name}': sha256(path.read_bytes()).hexdigest() for path in directory.glob('*.js')})
    return result


def canonical(svg):
    return sha256(json.dumps(canonical_svg_signature(svg), ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def run(args):
    if args.output.exists() or args.output.is_symlink():
        raise ValueError('Choose a new output directory; previous evidence remains immutable')
    (args.output / 'svg').mkdir(parents=True)
    inputs_before = input_hashes(args)
    before_hash = sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    assert before_hash == BASELINE, 'Expected the immutable RC33 distribution'
    probe = args.output / 'c4-authored-captions-probe.js'
    subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_c4_authored_captions.ts'), '--target=browser',
                    '--format=iife', '--outfile=' + str(probe)], check=True, capture_output=True)
    sources, records, controls, failures, errors = manuscripts(), {}, {}, [], []
    targets = ['c4-author-position', 'c4-one-authored-caption']
    conditions = [(name, paper, 1) for name in targets for paper in ['A4', 'A5']]
    conditions += [(name, 'A5', scale) for name in targets for scale in [.75, 1.25]]

    def check(value, *reason):
        if not value:
            failures.append(list(reason))

    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        saved = context.new_page()
        saved.on('pageerror', lambda error: errors.append(str(error)))
        saved.set_content('<!doctype html><body></body>')
        saved.add_script_tag(path=str(probe))
        for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                install_probe(page, probe)
                page.on('pageerror', lambda error: errors.append(str(error)))

                def capture(spec, key, request, audit=True):
                    row = page.evaluate(MEASURE, dict(source=spec['source'], **request))
                    row.update(sourceFile=spec['sourceFile'], sourceSHA256=sha256(spec['source'].encode()).hexdigest())
                    check(row['ok'] and row['sourcePreserved'], key, phase, 'source-preserved')
                    if not row['ok']:
                        return row
                    check(abs(row['actualSmallestTextPt'] - row['native']['smallestTextPt']) <= .01,
                          key, phase, 'final-physical-text-matches-receipt')
                    svg = row.pop('svg')
                    path = args.output / 'svg' / (key + '-' + phase + '.svg')
                    path.write_text(svg)
                    row.update(svgFile=path.relative_to(args.output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest(), canonicalSHA256=canonical(svg))
                    raw = row.pop('raw', None)
                    if raw:
                        raw_path = args.output / 'svg' / (key + '-' + phase + '-native.svg')
                        raw_path.write_text(raw)
                        row.update(nativeSvgFile=raw_path.relative_to(args.output).as_posix(), nativeSvgSHA256=sha256(raw.encode()).hexdigest())
                    if audit:
                        saved.set_content('<!doctype html><body>' + path.read_text())
                        saved.evaluate(probe.read_text())
                        row['reopened'] = saved.evaluate(REOPEN, dict(source=spec['source'], raw=raw, selectedAuthored=row['selectedAuthored'], layoutScale=row['native']['layoutScale']))
                        check(row['reopened']['complete'] and row['reopened']['lockedNativeAnchor'] and row['reopened']['lockedStyle'], key, phase, 'saved-native-source-offset-style')
                    return row

                for name, paper, scale in conditions:
                    suffix = '' if scale == 1 else '-scale-' + str(scale).replace('.', '')
                    key = name + '-' + paper + suffix
                    spec = sources[name]
                    row = capture(spec, key, dict(paper=paper, scale=scale))
                    if scale == 1 and row['ok']:
                        png = args.output / (key + '-' + phase + '.png')
                        page.locator('svg').screenshot(path=str(png))
                        row.update(pngFile=png.name, pngSHA256=sha256(png.read_bytes()).hexdigest())
                    pair = records.setdefault(key, dict(sourceFile=spec['sourceFile'], sourceSHA256=sha256(spec['source'].encode()).hexdigest(), request=dict(paper=paper, scale=scale)))
                    pair[phase] = row
                    if phase == 'after':
                        before = pair['before']
                        check(row['fits'] and row['actualSmallestTextPt'] >= before['actualSmallestTextPt'] - .01, key, 'paper-and-type')
                        check(row['text'] == before['text'], key, 'source-text')
                        for field in ['overlappingLabels', 'outsideLabels', 'overfullLabels']:
                            check(row['native'][field] <= before['native'][field], key, field)
                        check(row['native']['c4Geometry']['complete'], key, 'complete-geometry')
                        for field, value in before['native']['c4Geometry'].items():
                            if field != 'complete':
                                check(row['native']['c4Geometry'][field] <= value, key, field)
                        if scale == 1:
                            expected = name == 'c4-author-position' or paper == 'A4' or getattr(args, 'allow_grouped_paper_fit', False)
                            check(row['selectedAuthored'] == expected, key, 'bounded-candidate-selection')
                            check((not row['diagnostics']) if expected else row['canonicalSHA256'] == before['canonicalSHA256'], key, 'improvement-or-protected-baseline')
                        if scale == .75:
                            check(not row['selectedAuthored'] and row['canonicalSHA256'] == before['canonicalSHA256'], key, 'below-floor-candidate-retained')
                            check(any(item['code'] == 'paper.below-minimum' for item in row['diagnostics']), key, 'below-floor-warning-retained')
                        if row['selectedAuthored']:
                            check(not row['diagnostics'] and row['native']['layoutScale'] == 1, key, 'clean-unscaled-candidate')
                            check(row['actualSmallestTextPt'] >= 8 - .01, key, 'candidate-physical-floor')
                            check(row['rawSource'] == (spec['source'] if name == 'c4-one-authored-caption' else spec['source'] + '\nUpdateLayoutConfig($c4ShapeInRow="1", $c4BoundaryInRow="1")'), key, 'authored-source-controls')
                    print(args.browser, phase, key, 'captured', flush=True)

                protected = [(name, paper, 'fixed', None) for name in targets for paper in ['A4', 'A5']]
                protected += [(name, paper, 'auto', 8) for name in targets for paper in ['A4', 'A5']]
                protected += [(name, paper, 'auto', None) for name in ['c4-safe-authored-caption', 'c4-colour-with-auto-caption'] for paper in ['A4', 'A5']]
                for name, paper, fit, padding in protected:
                    key = name + '-' + paper + '-' + ('padding' if padding is not None else fit)
                    request = dict(paper=paper, fit=fit)
                    if padding is not None:
                        request['padding'] = padding
                    row = capture(sources[name], 'protected-' + key, request, audit=False)
                    pair = controls.setdefault(key, dict(kind='protected'))
                    pair[phase] = row
                    if phase == 'after':
                        check(row['canonicalSHA256'] == pair['before']['canonicalSHA256'] and not row['selectedAuthored'], key, 'protected-final-svg')

                custom = capture(sources['c4-author-position'], 'custom-body-floor', dict(paper='A5', scale=.875, minFontSizePt=7))
                pair = controls.setdefault('custom-body-floor', dict(kind='custom-floor', request=dict(paper='A5', scale=.875, minFontSizePt=7)))
                pair[phase] = custom
                default = capture(sources['c4-author-position'], 'default-body-floor', dict(paper='A5', scale=.875))
                pair[phase + 'Default'] = default
                if phase == 'after':
                    check(custom['selectedAuthored'] and custom['fits'] and not custom['diagnostics'] and
                          custom['actualSmallestTextPt'] >= 7 - .01 and
                          custom['actualSmallestTextPt'] >= pair['before']['actualSmallestTextPt'] - .01,
                          'custom-body-floor', 'configured-floor-retained')
                    check(not default['selectedAuthored'] and default['canonicalSHA256'] == pair['beforeDefault']['canonicalSHA256'] and
                          any(item['code'] == 'paper.below-minimum' for item in default['diagnostics']),
                          'custom-body-floor', 'default-floor-remains-distinct')

                strict = page.evaluate(r'''async source=>{
                    const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'proof',
                      paper:Zugumi.paperPreset('A5',15,.75),availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP']});
                    return {ok:r.ok,sourcePreserved:r.source===source,diagnostics:r.diagnostics};
                }''', sources['c4-author-position']['source'])
                pair = controls.setdefault('strict-below-floor', dict(kind='proof-diagnostic'))
                pair[phase] = strict
                check(not strict['ok'] and strict['sourcePreserved'] and
                      any(item['code'] == 'paper.below-minimum' for item in strict['diagnostics']),
                      'strict-below-floor', phase, 'proof-refuses-with-original-source')

                if phase == 'after':
                    source = sources['c4-author-position']
                    baseline = records['c4-author-position-A5']['before']
                    for fault in ['render-failure', 'post-render-failure', 'unknown-marker', 'late-anchor-change']:
                        row = capture(source, 'failure-' + fault, dict(paper='A5', fault=fault), audit=False)
                        controls[fault] = dict(kind='candidate-failure', result=row)
                        check(row['trips'] == 1 and row['canonicalSHA256'] == baseline['canonicalSHA256'], fault, 'previous-candidate-retained')
                    isolation = page.evaluate(ISOLATION, source['source'])
                    check(all(value for key, value in isolation.items() if key != 'nextHasAuthored') and not isolation['nextHasAuthored'], 'cancelled-candidate-isolation')

        sample = records['c4-author-position-A5']['after']
        markup = (args.output / sample['svgFile']).read_text()
        for control in ['positive', 'locked-x', 'locked-y', 'locked-style', 'locked-text', 'wrong-shape',
                        'wrong-node-owner', 'missing-relation', 'unknown-marker', 'marker-transform', 'marker-paint', 'reverse-arrow', 'row-order']:
            result = saved.evaluate(DIRECT, dict(svg=markup, source=sources['c4-author-position']['source'], control=control))
            controls['native-' + control] = dict(kind='final-svg-preservation', **result)
            check(result['accepted'] == (control == 'positive') and result['unmodifiedByAudit'], control, 'final-preservation')

    inputs_after = input_hashes(args)
    check(inputs_before == inputs_after, 'source-or-distribution-changed')
    check(not network and not errors, 'environment', network, errors)
    write_json(args.output / ('c4-authored-captions-' + args.browser + '.json'), dict(
        environment=environment, beforeSHA256=before_hash,
        allowGroupedPaperFit=getattr(args, 'allow_grouped_paper_fit', False),
        coreSHA256=sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest(),
        cases=records, controls=controls, isolation=isolation, failures=failures,
        externalRequests=network, pageErrors=errors, inputsBefore=inputs_before, inputsAfter=inputs_after,
        macOSWKWebViewChecked=False, physicalPrinterChecked=False))
    assert not failures, failures
    print(args.browser, len(records), 'authored C4 conditions and', len(controls), 'controls passed', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--allow-grouped-paper-fit', action='store_true',
                        help='Require the later A5 grouped-caption improvement; preserve the RC34 expectation by default')
    run(parser.parse_args())
