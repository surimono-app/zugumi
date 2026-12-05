"""Compare native label/column alternatives against RC16 and actual saved SVG paint."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json
from inspect_sequence_density import MEASURE as SEQUENCE
from inspect_native_orientation import MEASURE as STATE

EXTRA=r'''() => {
 const svg=document.querySelector('svg');
 const attrs=['d','points','x','y','x1','y1','x2','y2','width','height','rx','ry','cx','cy','r','transform'];
 // Mermaid's classic note outline uses random control points on straight
 // sides even in the same build. Canonicalize only provably identical lines.
 const notePath=n=>{
  const raw=n.getAttribute('d');if(!n.closest('.statediagram-note')||!raw||/[^MC\d\s.,e+\-]/.test(raw))return raw;
  const parts=[...raw.matchAll(/([MC])([^MC]*)/g)];let point;const result=[];
  for(const [,command,values] of parts){
   const v=values.trim().split(/[\s,]+/).map(Number);if(v.some(x=>!Number.isFinite(x)))return raw;
   if(command==='M'&&v.length===2){point=v;result.push(['M',...v]);continue;}
   if(command!=='C'||v.length!==6||!point)return raw;
   const end=v.slice(4),delta=end.map((x,i)=>x-point[i]),square=delta[0]**2+delta[1]**2;
   if(square===0)return raw;
   const projections=[];
   for(const q of [v.slice(0,2),v.slice(2,4)]){
    const off=q.map((x,i)=>x-point[i]);if(Math.abs(delta[0]*off[1]-delta[1]*off[0])>1e-7)return raw;
    const t=(delta[0]*off[0]+delta[1]*off[1])/square;if(t<0||t>1)return raw;projections.push(t);
   }
   if(projections[0]>projections[1])return raw;
   result.push(['L',...end]);point=end;
  }
  return JSON.stringify(result);
 };
 const geometry=[...svg.querySelectorAll('path,rect,line,polygon,polyline,circle,ellipse')].filter(n=>!n.closest('defs')).map(n=>[n.tagName,...attrs.map(a=>a==='d'?notePath(n):n.getAttribute(a))]);
 const actorRows=[...svg.querySelectorAll("g[data-et='participant']")].map(g=>({id:g.getAttribute('data-id'),lines:[...g.querySelectorAll('text.actor')].map(t=>t.textContent)})).sort((a,b)=>a.id.localeCompare(b.id));
 const fonts=[...svg.querySelectorAll('text,tspan')].filter(n=>!n.closest('defs')&&n.getBBox().width>0&&[...n.childNodes].some(c=>c.nodeType===3&&c.data.trim())).map(n=>{const m=n.getScreenCTM();return parseFloat(getComputedStyle(n).fontSize)*Math.hypot(m.c,m.d)*.75});
 return {geometry,actorRows,minPaintPt:Math.min(...fonts),labelCount:fonts.length};
}'''


def manuscripts():
    rows=[]
    for folder,ids in [('readability-cases',['sequence-readable-twelve-limit']),('paper-cases',['state-review-lr-preserve','state-inventory-rl-preserve']),('native-refinement-cases',None)]:
        directory=ROOT/'fixtures'/folder
        for row in json.loads((directory/'manifest.json').read_text())['cases']:
            if ids is None or row['id'] in ids:rows.append({**row,'source':(directory/(row['id']+'.mmd')).read_text()})
    return rows


def state_alternative_allowed(source):
    code=[line for line in source.splitlines() if not line.lstrip().startswith('%%')]
    return len(source)<=8192 and not any('{' in line or '}' in line or line.lstrip().lower().startswith('note ') for line in code) and sum('-->' in line for line in code)<=32


def inspect_pair(before,after,key,*,fixed=False,state_alternative=False):
    assert after['sourcePreserved'],(key,'source')
    for field in ('text','messages','actors') if 'messages' in after else ('text','edges'):
        assert before[field]==after[field],(key,field)
    assert not before['fits'] or after['fits'],(key,'fit-regression')
    for field in ('outsideLabels','overfullLabels','overlappingLabels'):
        assert after['native'][field]==0,(key,field)
    assert after['minPaintPt']>=8-.01,(key,'actual-font-floor')
    assert after['native']['considered']<=(1 if fixed else 3+int('messages' in after or (state_alternative and after['native'].get('stateGeometry',{}).get('complete',False)))),(key,'candidate-budget')
    if 'orientationPolicy' in after['native']:
        assert after['native']['selectedDirection']==after['native']['sourceDirection'],(key,'direction')
    if fixed:assert after['geometry']==before['geometry'],(key,'fixed-geometry')


def run(a):
    a.output.mkdir(parents=True,exist_ok=True);(a.output/'svg').mkdir(exist_ok=True)
    corpus=manuscripts();records={};fixed={};floors={};errors=[]
    with browser_session(engine=a.browser,strict=True) as(ctx,env,network):
        for phase,dist in [('before',a.previous_dist),('after',a.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                page.on('pageerror',lambda e:errors.append(str(e)))
                for case in corpus:
                    measure=SEQUENCE if case['type']=='sequenceDiagram' else STATE
                    for paper in ('A4','A5'):
                        key=case['id']+'-'+paper
                        row=page.evaluate(measure,dict(source=case['source'],paper=paper));row.update(page.evaluate(EXTRA))
                        svg=row.pop('svg'); stem=key+'-'+phase+'-'+a.browser
                        path=a.output/'svg'/(stem+'.svg');path.write_text(svg)
                        row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(),type=case['type'],svgFile='svg/'+path.name,svgSHA256=sha256(svg.encode()).hexdigest())
                        records.setdefault(key,{})[phase]=row
                        if phase=='after':inspect_pair(records[key]['before'],row,key,state_alternative=case['type']=='stateDiagram-v2' and state_alternative_allowed(case['source']))
                        if a.artwork and paper=='A5':page.locator('svg').screenshot(path=a.output/(stem+'.png'))
                    row=page.evaluate(measure,dict(source=case['source'],paper='A5',fit='fixed'));row.update(page.evaluate(EXTRA));row.pop('svg')
                    fixed.setdefault(case['id'],{})[phase]=row
                    if phase=='after':inspect_pair(fixed[case['id']]['before'],row,case['id'],fixed=True)
                if phase=='after':
                    for case in (corpus[0],corpus[1]):
                        measure=SEQUENCE if case['type']=='sequenceDiagram' else STATE
                        row=page.evaluate(measure,dict(source=case['source'],paper='A5',changes={'minFontSizePt':10},minFontSizePt=10));row.update(page.evaluate(EXTRA));row.pop('svg')
                        assert row['minPaintPt']>=10-.01,(case['id'],'custom-minimum')
                        floors[case['id']]=row
        assert not errors and not network,(errors,network)
    twelve=records['sequence-readable-twelve-limit-A5']['after']
    assert twelve['fits'] and not twelve['diagnostics'] and twelve['minPaintPt']>=9-.01
    assert len(twelve['actorRows'])==12 and all(len(r['lines'])==2 and all(len(s)==2 for s in r['lines']) for r in twelve['actorRows'])
    review=records['state-review-lr-preserve-A4']['after']
    assert review['fits'] and not review['diagnostics'] and review['minPaintPt']>=9-.01
    write_json(a.output/f'native-refinements-{a.browser}.json',{'environment':env,'coreSHA256':sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(),'beforeSHA256':sha256((a.previous_dist/'zugumi.js').read_bytes()).hexdigest(),'cases':records,'fixed':fixed,'customFloor':floors,'externalRequests':network,'pageErrors':errors})
    print(a.browser,len(records),'native refinements and',len(fixed),'fixed cases passed')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=['chromium','webkit'],default='chromium');p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True);p.add_argument('--output',type=Path,default=ROOT/'evidence/rc17/native');p.add_argument('--artwork',action='store_true');run(p.parse_args())
