"""Preserve class signatures, ER attributes and endpoints while respecting paper limits."""
import argparse,hashlib,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json

MEASURE=r'''async ({source,paper})=>{
 const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP']});
 if(!r.ok)throw Error(JSON.stringify(r.diagnostics));
 document.body.innerHTML=r.svg;
 const svg=document.querySelector('svg');
 const norm=s=>s.replace(/\s+/gu,'');
 const edges=[...svg.querySelectorAll('path[marker-start],path[marker-end]')].map(p=>({start:p.getAttribute('marker-start')?.replace(/zg-[^)#]+-(?=[a-zA-Z])/gu,''),end:p.getAttribute('marker-end')?.replace(/zg-[^)#]+-(?=[a-zA-Z])/gu,'')}));
 return {sourcePreserved:r.source===source,fits:r.fits,native:r.nativeLayout,diagnostics:r.diagnostics,dimensions:r.placement.after,
 text:[...svg.querySelectorAll('text')].filter(t=>!t.closest('defs')).map(t=>norm(t.textContent)).filter(Boolean).sort(),
 centers:Object.fromEntries([...svg.querySelectorAll('g.node')].map(n=>{const name=n.querySelector('.label.name text,.label-group text')?.textContent;const b=n.getBoundingClientRect();return [name,{x:b.x+b.width/2,y:b.y+b.height/2}]})),
 markers:[...svg.querySelectorAll('marker')].map(m=>m.innerHTML.replace(/id="[^"]*"/gu,'')).sort(), edgeCount:edges.length, svg:r.svg};
}'''

def run(a):
 cases={'er-long-comments':(ROOT/'fixtures/quality-cases/er-long-comments.mmd').read_text(),'class-long-signatures':(ROOT/'fixtures/regressions/class-long-signatures.mmd').read_text()}
 cases['er-explicit-lr']=cases['er-long-comments'].replace('erDiagram','erDiagram\n direction LR')
 cases['class-explicit-rl']=cases['class-long-signatures'].replace('classDiagram','classDiagram\n direction RL')
 records={};a.output.mkdir(parents=True,exist_ok=True)
 with browser_session(engine=a.browser,strict=False) as (ctx,env,network):
  for version,dist in [('before',a.previous_dist),('after',a.dist)]:
   with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
    for name,source in cases.items():
     for paper in ('A4','A5'):
      row=page.evaluate(MEASURE,{'source':source,'paper':paper});svg=row.pop('svg')
      records.setdefault(name+'-'+paper,{})[version]=row
      if version=='after':
       previous=records[name+'-'+paper]['before']
       assert row['sourcePreserved']
       assert row['text']==previous['text'],(name,paper,row['text'],previous['text'])
       assert row['edgeCount']==previous['edgeCount']
       if name=='er-explicit-lr': assert row['centers']['ORDER']['x']<row['centers']['CUSTOMER']['x']
       if name=='class-explicit-rl': assert row['centers']['OrderApplicationService']['x']>row['centers']['OrderRepository']['x']
       assert row['markers']==previous['markers']
       assert row['native']['smallestTextPt']>=8-1e-5
       assert row['native']['considered']<=(4 if name.startswith('er-') else 3)
       assert row['native']['overlappingLabels']==0
       if name in ('er-long-comments','class-long-signatures','class-explicit-rl'):
        assert row['fits'],(name,paper,row)
       if paper=='A5' and name in ('er-long-comments','class-long-signatures'):
        (a.output/f'{name}-{a.browser}.svg').write_text(svg)
        page.set_viewport_size({'width':1050,'height':700})
        page.locator('svg').screenshot(path=str(a.output/f'{name}-{a.browser}.png'))
  assert not network
  write_json(a.output/f'long-members-{a.browser}.json',{'browser':env[a.browser],'environment':env,'coreSHA256':hashlib.sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(),'beforeSHA256':hashlib.sha256((a.previous_dist/'zugumi.js').read_bytes()).hexdigest(),'cases':records,'externalRequests':network})
 print(f'{a.browser}: {len(records)} long-member cases passed')

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=('chromium','webkit'),default='chromium');p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True);p.add_argument('--output',type=Path,default=ROOT/'evidence/rc14/native');run(p.parse_args())
