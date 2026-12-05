"""Compare the bounded public state layout alternative against the previous release."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json
from inspect_native_orientation import MEASURE
from inspect_native_refinements import EXTRA
# Mermaid also varies control points along the straight sides of a choice node.
# The existing strict collinearity, bounds and monotonicity proof applies here;
# actual curves retain their raw path. Saved SVG bytes remain unmodified.
STATE_EXTRA=EXTRA.replace("!n.closest('.statediagram-note')", "!n.closest('.statediagram-note,g.node')")


CONTROL = MEASURE.replace("minFontSizePt,failSecondary=false", "minFontSizePt,fault='',failSecondary=false")
_start=CONTROL.index(' const engine=');_end=CONTROL.index(' const r=',_start)
CONTROL=CONTROL[:_start]+r''' let alternate=false;
 const engine={initialize:c=>{alternate=c.state?.layout==='dagre';return mermaid.initialize(c)},parse:s=>mermaid.parse(s),mermaidAPI:mermaid.mermaidAPI,
 render:async(...args)=>{
  if(alternate&&fault==='unavailable')throw Error('optional layout unavailable');
  const drawing=await mermaid.render(...args);
  if(!alternate||!fault)return drawing;
  const doc=new DOMParser().parseFromString(drawing.svg,'image/svg+xml'),svg=doc.documentElement;
  const edge=svg.querySelector('path[data-edge="true"]');
  if(fault==='arrow')edge.removeAttribute('marker-end');
  if(fault==='endpoints'){
   const points=JSON.parse(atob(edge.getAttribute('data-points'))),a=points[0],b=points[points.length-1];
   edge.setAttribute('d',`M${b.x},${b.y}L${a.x},${a.y}`);
  }
  if(fault==='text')svg.querySelector('text').textContent='欠落した表示';
  return {...drawing,svg:new XMLSerializer().serializeToString(svg)};
 }};
'''+CONTROL[_end:]


def manuscripts():
    rows=[]
    for folder,ids in [('paper-cases',['state-review-lr-preserve','state-inventory-rl-preserve']),('native-refinement-cases',['native-state-review-lr','native-state-retry-note','native-state-nested']),('state-refinement-cases',None)]:
        directory=ROOT/'fixtures'/folder
        if not directory.exists():continue
        for row in json.loads((directory/'manifest.json').read_text())['cases']:
            if ids is None or row['id'] in ids:rows.append({**row,'source':(directory/(row['id']+'.mmd')).read_text()})
    return rows


def inspect_pair(before,after,key,*,fixed=False):
    assert after['ok'] and after['sourcePreserved'] and not after['broken'],(key,'source-svg')
    for field in ('text','edges'):assert before[field]==after[field],(key,field)
    assert not before['fits'] or after['fits'],(key,'fit-regression')
    for field in ('outsideLabels','overfullLabels','overlappingLabels'):
        assert after['native'][field]<=before['native'][field],(key,field)
    assert after['minPaintPt']>=before['minPaintPt']-.01,(key,'actual-font-floor')
    assert after['native']['selectedDirection']==after['native']['sourceDirection'],(key,'direction')
    assert after['native']['considered']<=(1 if fixed else 4),(key,'candidate-budget')
    if fixed:assert after['geometry']==before['geometry'],(key,'fixed-geometry')


def run(a):
    a.output.mkdir(parents=True,exist_ok=True);(a.output/'svg').mkdir(exist_ok=True)
    corpus=manuscripts();records={};fixed={};errors=[];controls={};floor={}
    with browser_session(engine=a.browser,strict=True) as(ctx,env,network):
        for phase,dist in [('before',a.previous_dist),('after',a.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                page.on('pageerror',lambda e:errors.append(str(e)))
                for case in corpus:
                    for paper in ('A4','A5'):
                        key=case['id']+'-'+paper
                        row=page.evaluate(MEASURE,dict(source=case['source'],paper=paper));row.update(page.evaluate(STATE_EXTRA));row['rows']=page.evaluate("[...document.querySelectorAll('svg tspan.row')].map(t=>t.textContent)");row['labelRows']=page.evaluate("Object.fromEntries([...document.querySelectorAll('svg text')].map(t=>[t.textContent.replace(/\\s+/gu,''),[...t.querySelectorAll('tspan.row')].map(r=>r.textContent)]))")
                        svg=row.pop('svg');stem=key+'-'+phase+'-'+a.browser;path=a.output/'svg'/(stem+'.svg');path.write_text(svg)
                        row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(),svgFile='svg/'+path.name,svgSHA256=sha256(svg.encode()).hexdigest())
                        records.setdefault(key,{})[phase]=row
                        if phase=='after':
                            inspect_pair(records[key]['before'],row,key)
                            if case['id']=='state-compact-explicit':
                                for label,expected in {
                                    '申請内容を確認中':['申請内容を','確認中'],
                                    '公開の承認待ち':['公開の','承認待ち'],
                                    '公開済みの原稿':['公開済みの','原稿'],
                                    '内容の確認が完了':['内容の確認が','完了'],
                                    '修正箇所を差し戻す':['修正箇所を','差し戻す'],
                                }.items():
                                    assert row['labelRows'][label]==records[key]['before']['labelRows'][label]==expected,(key,label,'authored-line-breaks')
                            if case['id'].endswith('-control'):
                                assert row['geometry']==records[key]['before']['geometry'],(key,'control-geometry')
                        if a.artwork and paper=='A5':page.locator('svg').screenshot(path=a.output/(stem+'.png'))
                    row=page.evaluate(MEASURE,dict(source=case['source'],paper='A5',fit='fixed'));row.update(page.evaluate(STATE_EXTRA));row['rows']=page.evaluate("[...document.querySelectorAll('svg tspan.row')].map(t=>t.textContent)");row['labelRows']=page.evaluate("Object.fromEntries([...document.querySelectorAll('svg text')].map(t=>[t.textContent.replace(/\\s+/gu,''),[...t.querySelectorAll('tspan.row')].map(r=>r.textContent)]))");row.pop('svg')
                    fixed.setdefault(case['id'],{})[phase]=row
                    if phase=='after':inspect_pair(fixed[case['id']]['before'],row,case['id'],fixed=True)
        with clean_consumer(ctx,dist=a.dist,with_beautiful=False) as page:
            source=corpus[0]['source'];old=records[corpus[0]['id']+'-A5']['before']
            for fault in ('unavailable','arrow','endpoints','text'):
                row=page.evaluate(CONTROL,dict(source=source,paper='A5',fault=fault));row.update(page.evaluate(STATE_EXTRA));row['rows']=page.evaluate("[...document.querySelectorAll('svg tspan.row')].map(t=>t.textContent)");row['labelRows']=page.evaluate("Object.fromEntries([...document.querySelectorAll('svg text')].map(t=>[t.textContent.replace(/\\s+/gu,''),[...t.querySelectorAll('tspan.row')].map(r=>r.textContent)]))");row.pop('svg')
                assert not row['native'].get('stateLayout') and row['native']['considered']==4,(fault,'accepted-corrupt-candidate')
                assert row['geometry']==old['geometry'] and row['text']==old['text'] and row['edges']==old['edges'],(fault,'fallback-changed')
                controls[fault]=row
            floor=page.evaluate(MEASURE,dict(source=source,paper='A5',minFontSizePt=10));floor.update(page.evaluate(STATE_EXTRA));floor.pop('svg')
            assert floor['minPaintPt']>=10-.01 and not any(d['code']=='paper.below-minimum' for d in floor['diagnostics'])
        assert not errors and not network,(errors,network)
    assert 'AuthenticationService' in records['state-compact-identifiers-A5']['after']['rows'], 'identifier split by native wrap'
    target=records['state-review-lr-preserve-A5']['after']
    assert target['fits'] and not target['diagnostics'] and target['minPaintPt']>=9-.01,('A5-state-review-target',target['dimensions'],target['diagnostics'])
    write_json(a.output/f'state-refinements-{a.browser}.json',{'environment':env,'coreSHA256':sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(),'beforeSHA256':sha256((a.previous_dist/'zugumi.js').read_bytes()).hexdigest(),'cases':records,'fixed':fixed,'controls':controls,'customFloor':floor,'externalRequests':network,'pageErrors':errors})
    print(a.browser,len(records),'state refinements and',len(fixed),'fixed cases passed')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=['chromium','webkit'],default='chromium');p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True);p.add_argument('--output',type=Path,default=ROOT/'evidence/rc18/state');p.add_argument('--artwork',action='store_true');run(p.parse_args())
