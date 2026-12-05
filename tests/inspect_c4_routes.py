"""A deployment relation must bypass an intermediate terminal without changing endpoints."""
import argparse,hashlib,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json
MEASURE=r'''async source=>{
 const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,paper:Zugumi.paperPreset('A5'),availableFonts:['Noto Sans CJK JP']});
 if(!r.ok)throw Error(JSON.stringify(r.diagnostics));document.body.innerHTML=r.svg;const svg=document.querySelector('svg');
 const boxes=[...svg.querySelectorAll('.c4-shape')].map(n=>({name:n.querySelector('.c4-name')?.textContent.replace(/\s/g,''),b:n.getBoundingClientRect()}));
 const inside=(p,b,g=0)=>p.x>b.left-g&&p.x<b.right+g&&p.y>b.top-g&&p.y<b.bottom+g;
 const endpoint=p=>{const ordered=boxes.map(n=>({name:n.name,d:Math.hypot(Math.max(n.b.left-p.x,0,p.x-n.b.right),Math.max(n.b.top-p.y,0,p.y-n.b.bottom)),x:(p.x-n.b.left)/n.b.width,y:(p.y-n.b.top)/n.b.height})).sort((a,b)=>a.d-b.d);return ordered[0];};
 const links=[...svg.querySelectorAll('line[marker-end],path[marker-end]')].filter(l=>!l.closest('defs')).map(l=>{
  const m=l.getScreenCTM(),length=l.getTotalLength();const points=Array.from({length:Math.ceil(length/2)+1},(_,i,all)=>l.getPointAtLength(i*length/Math.ceil(length/2)).matrixTransform(m));
  const from=endpoint(points[0]),to=endpoint(points.at(-1));
  const hits=boxes.filter(n=>n.name!==from.name&&n.name!==to.name&&points.some(p=>inside(p,n.b,-1))).map(n=>n.name);
  const labelHits=[...svg.querySelectorAll('text')].filter(t=>!t.closest('.c4-shape,defs')).filter(t=>points.some(p=>inside(p,t.getBoundingClientRect(),-1))).map(t=>t.textContent);
  return {from,to,hits,labelHits,detour:l.getAttribute('data-zg-c4-detour')==='true',marker:l.getAttribute('marker-end')};
 });
 return {fits:r.fits,native:r.nativeLayout,links,svg:r.svg};
}'''
def run(a):
 source=(ROOT/'fixtures/quality-cases/c4-zone-deployment.mmd').read_text();records={};a.output.mkdir(parents=True,exist_ok=True)
 with browser_session(engine=a.browser,strict=False) as (ctx,env,network):
  for name,dist in [('before',a.previous_dist),('after',a.dist)]:
   with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
    row=page.evaluate(MEASURE,source);svg=row.pop('svg');records[name]=row
    if name=='after':
     assert row['fits'];assert row['native']['smallestTextPt']>=8-1e-5
     assert not any(l['hits'] for l in row['links']),row['links']
     assert not any(l['labelHits'] for l in row['links']),row['links']
     assert any(l['detour'] for l in row['links']),row['links']
     assert len(row['links'])==len(records['before']['links'])
     for old,new in zip(records['before']['links'],row['links']):
      for side in ['from','to']:
       assert new[side]['name']==old[side]['name']
       assert abs(new[side]['x']-old[side]['x'])<.05
       assert abs(new[side]['y']-old[side]['y'])<.05
     (a.output/f'c4-route-{a.browser}.svg').write_text(svg);page.locator('svg').screenshot(path=str(a.output/f'c4-route-{a.browser}.png'))
  assert not network
  write_json(a.output/f'c4-route-{a.browser}.json',{'browser':env[a.browser],'environment':env,'coreSHA256':hashlib.sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(),'beforeSHA256':hashlib.sha256((a.previous_dist/'zugumi.js').read_bytes()).hexdigest(),'cases':records,'externalRequests':network})
 print(a.browser+': C4 intermediate-shape routing passed')
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=['chromium','webkit'],default='chromium');p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True);p.add_argument('--output',type=Path,default=ROOT/'evidence/rc13/c4');run(p.parse_args())
