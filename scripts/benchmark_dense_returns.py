"""Compare complete dense-return rendering, including retained SVG geometry.

Use this driver without concurrent browser jobs. Unlike the single-shot edge
limit check, both 80 and 500 connections get a warmup and seven timed samples.
No SVG audit, transport or file writing is included in the elapsed render time.
"""
import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import median

from benchmark_routing_readability import SVG_AUDIT, digest, stress_sources
from browser_env import ROOT, browser_session, clean_consumer, write_json


RUN = r'''async source => {
 const auditSvg=__SVG_AUDIT__;
 let peak=0,last=performance.now();
 const timer=setInterval(()=>{const now=performance.now();peak=Math.max(peak,now-last);last=now;},16);
 let result,elapsed;
 try{
   const start=performance.now();
   result=await Zugumi.renderDiagram({source,mode:'view',engine:'print',mermaid,
     allowOverflow:true,fallbacks:['mermaid'],theme:Zugumi.builtinThemes.sumikei,
     paper:Zugumi.paperPreset('A5'),paperFit:'auto',availableFonts:['Noto Sans CJK JP']});
   elapsed=performance.now()-start;
   await new Promise(resolve=>setTimeout(resolve,20));
 }finally{clearInterval(timer);}
 if(!result.ok||result.source!==source||!result.layout)throw Error('Dense benchmark lost drawable source');
 const svgInventory=auditSvg(result),layout=result.layout;
 const doc=new DOMParser().parseFromString(result.svg,'image/svg+xml');
 const visibleEdges=new Map([...doc.querySelectorAll('[data-edge]')].map(n=>[n.getAttribute('data-edge'),n]));
 for(const edge of layout.edges){
   const group=visibleEdges.get(edge.id);
   const path=group.querySelector('[data-zg-rule="edge"]').getAttribute('d');
   const numbers=(path.match(/-?(?:\d*\.\d+|\d+)(?:e[-+]?\d+)?/gi)||[]).map(Number);
   const coordinates=edge.points.flatMap(p=>[p.x,p.y]);
   if(numbers.length!==coordinates.length||numbers.some((v,i)=>Math.abs(v-coordinates[i])>.0011))
     throw Error('Dense benchmark SVG route differs from inspected layout');
 }
 const rejectsMissing=selector=>{
   const copy=new DOMParser().parseFromString(result.svg,'image/svg+xml');copy.querySelector(selector).remove();
   try{auditSvg({...result,svg:new XMLSerializer().serializeToString(copy.documentElement)});return false}catch{return true}
 };
 const negativeControls={missingNode:rejectsMissing('[data-node]'),missingEdge:rejectsMissing('[data-edge]')};
 if(!Object.values(negativeControls).every(Boolean))throw Error('Dense SVG negative control missed');
 return {elapsedMs:elapsed,maxTimerGapMs:peak,ok:result.ok,sourcePreserved:result.source===source,
   fits:result.fits,svgInventory,negativeControls,
   diagnostics:result.diagnostics.map(d=>({code:d.code,path:d.path,message:d.message})),
   layoutText:JSON.stringify(layout),smallestTextPt:layout.printFit.smallestTextPt};
}'''.replace('__SVG_AUDIT__', SVG_AUDIT)


def validate_sample(row, count):
    if not row['ok'] or not row['sourcePreserved'] or row['fits']:
        raise ValueError('Dense sample did not retain the expected view/paper diagnostic.')
    if row['svgInventory'] != {'nodes':1,'edges':count,'groups':0}:
        raise ValueError('Dense sample omitted rendered graph elements.')
    if row['negativeControls'] != {'missingNode':True,'missingEdge':True}:
        raise ValueError('Dense SVG missing-element controls did not reject.')
    if {d['code'] for d in row['diagnostics']} != {'paper.overflow'}:
        raise ValueError('Dense sample changed the expected paper diagnostic.')
    if not isfinite(row['smallestTextPt']) or row['smallestTextPt'] < 7.5-.001:
        raise ValueError('Dense sample reduced printed typography below the floor.')
    for key in ('elapsedMs','maxTimerGapMs'):
        if not isinstance(row[key],(int,float)) or not 0 <= row[key] < float('inf'):
            raise ValueError('Invalid dense timing value.')


def layout_identity(text):
    """Keep the complete result hash and a separately auditable drawing hash."""
    layout = json.loads(text)
    assessment = layout.pop('printFit')
    drawing = json.dumps(layout, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return {'layoutSHA256': sha256(text.encode()).hexdigest(),
            'drawingSHA256': sha256(drawing.encode()).hexdigest(), 'printFit': assessment}


def validate_assessment_pair(before, after, count):
    """Only the independently observed Japanese split may change this metadata.

    Both corpora still print 照合 on two lines. RC17 now counts that Japanese
    word split and can try one extra rejected rewrap on the 80-edge source.
    Fit, physical type, selected strategy and all routing metrics stay exact.
    """
    def require(condition, message):
        if not condition:
            raise ValueError('Dense print assessment: ' + message)

    def score_change(old, new):
        require(isfinite(old) and isfinite(new) and abs(new-old-1.25) < .00000001,
                'unexpected score change')

    changed = {'wordSplits', 'score', 'scoreParts', 'candidates', 'trials'}
    require(set(before) == set(after), 'field inventory changed')
    require({key: value for key, value in before.items() if key not in changed} ==
            {key: value for key, value in after.items() if key not in changed},
            'physical, fit, selected strategy or routing metadata changed')
    require(before['wordSplits'] == 0 and after['wordSplits'] == 1, 'expected one Japanese word split')
    score_change(before['score'], after['score'])
    old_parts, new_parts = before['scoreParts'], after['scoreParts']
    require(old_parts['wrapping'] == 0 and new_parts['wrapping'] == 1.25, 'unexpected wrapping penalty')
    require({key: value for key, value in old_parts.items() if key != 'wrapping'} ==
            {key: value for key, value in new_parts.items() if key != 'wrapping'}, 'other score component changed')
    for item in (before, after):
        require(all(isfinite(value) for value in item['scoreParts'].values()) and
                abs(sum(item['scoreParts'].values())-item['score']) < .00000001, 'score does not match its components')
    expected = ['original', 'compact', 'compact-width', 'balanced-type', 'minimum-type'] if count == 80 else ['original', 'minimum-type']
    wanted = [expected[0], 'rewrap', *expected[1:]] if count == 80 else expected
    require(count in (80, 500), 'undeclared dense source')
    require([trial['strategy'] for trial in before['trials']] == expected and
            [trial['strategy'] for trial in after['trials']] == wanted, 'candidate inventory/order changed')
    require(before['candidates'] == len(expected) and after['candidates'] == len(wanted), 'candidate count changed')
    for item in (before, after):
        require([i for i, trial in enumerate(item['trials']) if trial['selected']] == [0], 'selected candidate changed')
    existing = [trial for trial in after['trials'] if trial['strategy'] != 'rewrap']
    for old, new in zip(before['trials'], existing):
        require({key: value for key, value in old.items() if key not in ('score', 'wordSplits')} ==
                {key: value for key, value in new.items() if key not in ('score', 'wordSplits')}, 'existing candidate changed')
        require(old['wordSplits'] == 0 and new['wordSplits'] == 1, 'candidate Japanese word audit changed')
        score_change(old['score'], new['score'])
    if count == 80:
        require(after['trials'][1] == {**after['trials'][0], 'strategy': 'rewrap', 'selected': False},
                'additional rewrap is not the same unselected result')


def validate_identity_pair(before, after, count):
    metadata = {'layoutSHA256', 'printFit'}
    if {key: value for key, value in before.items() if key not in metadata} != \
       {key: value for key, value in after.items() if key not in metadata}:
        raise ValueError('Dense drawing geometry, meaning, physical text or diagnostics changed.')
    if before['layoutSHA256'] == after['layoutSHA256']:
        raise ValueError('Dense full layout hash does not include the changed print assessment.')
    validate_assessment_pair(before['printFit'], after['printFit'], count)


def run(args):
    paths={'before':args.previous_dist.resolve(),'after':args.dist.resolve()}
    frozen={phase:digest(path/'zugumi.js') for phase,path in paths.items()}
    corpus={count:stress_sources()[f'{count}-view']['source'] for count in (80,500)}
    results,errors,versions={},[],{}
    with browser_session(engine=args.browser,strict=True) as (ctx,env,network):
        with (clean_consumer(ctx,dist=paths['before'],with_beautiful=False) as old,
              clean_consumer(ctx,dist=paths['after'],with_beautiful=False) as new):
            pages={'before':old,'after':new}
            for phase,page in pages.items():
                page.on('pageerror',lambda error: errors.append(str(error)))
                versions[phase]=page.evaluate('Zugumi.version')
            for count,source in corpus.items():
                recorded={'before':[],'after':[]}
                identities={}
                for i in range(args.samples+1):
                    order=('before','after') if i%2==0 else ('after','before')
                    for phase in order:
                        row=pages[phase].evaluate(RUN,source)
                        validate_sample(row,count)
                        row.update(layout_identity(row.pop('layoutText')))
                        identity={k:v for k,v in row.items() if k not in ('elapsedMs','maxTimerGapMs')}
                        if phase in identities and identities[phase]!=identity:
                            raise ValueError('Repeated dense render changed geometry, meaning or diagnostics.')
                        identities[phase]=identity
                        if i: recorded[phase].append(row)
                validate_identity_pair(identities['before'], identities['after'], count)
                pair={}
                for phase,rows in recorded.items():
                    times=[r['elapsedMs'] for r in rows]
                    gaps=[r['maxTimerGapMs'] for r in rows]
                    pair[phase]={**identities[phase],'verifiedSvgSamples':args.samples+1,
                                 'elapsedMs':times,'medianMs':median(times),'maxMs':max(times),
                                 'timerGapMs':gaps,'medianTimerGapMs':median(gaps),'maxTimerGapMs':max(gaps)}
                results[str(count)]=pair
                print(args.browser,count,'connections',
                      f"{pair['before']['medianMs']:.1f} -> {pair['after']['medianMs']:.1f} ms",flush=True)
    if network or errors:
        raise ValueError('Dense benchmark made external requests or raised browser errors.')
    if frozen!={phase:digest(path/'zugumi.js') for phase,path in paths.items()}:
        raise ValueError('A renderer changed during dense benchmark.')
    record={'browser':env,'strictEnvironment':True,'coreSHA256':frozen['after'],
            'beforeSHA256':frozen['before'],'versions':versions,'mode':'view','paper':'A5',
            'paperFit':'auto','samples':args.samples,'warmups':1,'timerIntervalMs':16,
            'clock':'browser performance.now()','sourceSHA256':{str(count):sha256(source.encode()).hexdigest() for count,source in corpus.items()},
            'cases':results,'externalRequests':network,'pageErrors':errors}
    write_json(args.output,record)
    return record


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=('chromium','webkit'),default='chromium')
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--previous-dist',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--samples',type=int,default=7)
    args=parser.parse_args()
    if args.samples<1: parser.error('--samples must be positive')
    run(args)
