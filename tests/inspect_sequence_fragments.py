"""Compare bounded sequence fragment-width candidates with actual RC17 SVG paint."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json
from inspect_sequence_density import MEASURE
from inspect_native_refinements import EXTRA

STRUCTURE=r'''() => {
 const svg=document.querySelector('svg');
 const fragments=[...svg.querySelectorAll("g[data-et='control-structure']")].map(g=>({
   label:g.querySelector('.labelText')?.textContent,
   captions:[...g.querySelectorAll('text.loopText,text.sectionTitle')].map(t=>t.textContent).join('').replace(/\s/gu,''),
   sections:[...g.querySelectorAll('line.loopLine')].filter(l=>getComputedStyle(l).strokeDasharray!=='none').length
 }));
 const activations=[...svg.querySelectorAll('rect[class^="activation"]')].map(n=>n.getAttribute('class'));
 const actorNames=[...svg.querySelectorAll("g[data-et='participant']")].map(g=>({id:g.getAttribute('data-id'),name:[...g.querySelectorAll('text.actor')].map(t=>t.textContent).join('')}));
 return {fragments,activations,actorNames,fragmentRows:[...svg.querySelectorAll('text.loopText,text.sectionTitle')].map(t=>t.textContent)};
}'''


def manuscripts():
    cases=[]
    for folder in ['paper-cases','quality-cases','readability-cases','native-refinement-cases','sequence-refinement-cases']:
        for row in json.loads((ROOT/'fixtures'/folder/'manifest.json').read_text())['cases']:
            path=ROOT/'fixtures'/folder/(row['id']+'.mmd')
            source=path.read_text()
            if not source.lstrip().startswith('sequenceDiagram') or row['id']=='sequence-orientation-unsupported':continue
            cases.append({**row,'source':source,'path':str(path.relative_to(ROOT))})
    return cases


def inspect_pair(before,after,key,fixed=False):
    assert after['sourcePreserved'],(key,'source')
    for field in ('text','messages','actors','fragments','activations','actorNames'):
        assert before[field]==after[field],(key,field)
    assert not before['fits'] or after['fits'],(key,'fit-regression')
    for field in ('outsideLabels','overfullLabels','overlappingLabels'):
        assert after['native'][field]<=before['native'][field],(key,field)
        assert after['native'][field]==0,(key,field)
    assert after['minPaintPt']>=8-.001,(key,'actual-font-floor')
    assert after['minPaintPt']>=before['minPaintPt']-.1,(key,'font-regression')
    assert after['native']['considered']<=(1 if fixed else 4),(key,'candidate-budget')
    if fixed:assert after['geometry']==before['geometry'],(key,'fixed-geometry')


def run(a):
    a.output.mkdir(parents=True,exist_ok=True);(a.output/'svg').mkdir(exist_ok=True)
    corpus=manuscripts();records={};fixed={};floors={};errors=[]
    with browser_session(engine=a.browser,strict=True) as(ctx,env,network):
        for phase,dist in [('before',a.previous_dist),('after',a.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                page.on('pageerror',lambda e:errors.append(str(e)))
                for case in corpus:
                    for paper in ('A4','A5'):
                        key=case['id']+'-'+paper
                        row=page.evaluate(MEASURE,dict(source=case['source'],paper=paper));row.update(page.evaluate(EXTRA));row.update(page.evaluate(STRUCTURE))
                        svg=row.pop('svg');stem=key+'-'+phase+'-'+a.browser
                        path=a.output/'svg'/(stem+'.svg');path.write_text(svg)
                        row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(),sourcePath=case['path'],svgFile='svg/'+path.name,svgSHA256=sha256(svg.encode()).hexdigest())
                        records.setdefault(key,{})[phase]=row
                        if phase=='after':
                            inspect_pair(records[key]['before'],row,key)
                            if case['id'] in ('seq-explicit-twelve','native-twelve-explicit'):
                                assert records[key]['before']['actorRows']==row['actorRows'],(key,'authored-actor-breaks')
                        if a.artwork and paper=='A5' and ('refinement-cases' in case['path']):page.locator('svg').screenshot(path=a.output/(stem+'.png'))
                    row=page.evaluate(MEASURE,dict(source=case['source'],paper='A5',fit='fixed'));row.update(page.evaluate(EXTRA));row.update(page.evaluate(STRUCTURE));row.pop('svg')
                    fixed.setdefault(case['id'],{})[phase]=row
                    if phase=='after':inspect_pair(fixed[case['id']]['before'],row,case['id'],fixed=True)
                if phase=='after':
                    target=next(c for c in corpus if c['id']=='native-twelve-fragments')
                    row=page.evaluate(MEASURE,dict(source=target['source'],paper='A5',changes={'minFontSizePt':10}));row.update(page.evaluate(EXTRA));row.update(page.evaluate(STRUCTURE));row.pop('svg')
                    assert row['minPaintPt']>=10-.001,('custom-minimum',row)
                    assert row['sourcePreserved'] and row['diagnostics'] and not row['fits'],('custom-minimum-limits',row)
                    floors['native-twelve-fragments']=row
        assert not errors and not network,(errors,network)
    target=records['native-twelve-fragments-A5']['after']
    assert target['fits'] and not target['diagnostics'] and target['minPaintPt']>=8.3
    assert target['dimensions']['heightPt']<=510.236220472441
    assert len(target['actorRows'])==12 and all(len(r['lines'])==2 and all(len(s)==2 for s in r['lines']) for r in target['actorRows'])
    old=records['native-twelve-fragments-A5']['before']
    assert len(target['fragmentRows'])<len(old['fragmentRows'])
    write_json(a.output/f'sequence-fragments-{a.browser}.json',{'environment':env,'coreSHA256':sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(),'beforeSHA256':sha256((a.previous_dist/'zugumi.js').read_bytes()).hexdigest(),'cases':records,'fixed':fixed,'customFloor':floors,'externalRequests':network,'pageErrors':errors})
    print(a.browser,len(records),'sequence conditions and',len(fixed),'fixed passed; target rows',len(old['fragmentRows']),'to',len(target['fragmentRows']))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=['chromium','webkit'],default='chromium');p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True);p.add_argument('--output',type=Path,default=ROOT/'evidence/rc18/sequence');p.add_argument('--artwork',action='store_true');run(p.parse_args())
