"""Fit explicit multi-party sequences while preserving chronological message endpoints."""
import argparse,hashlib,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json

MEASURE=r'''async ({source,paper,fit='auto'})=>{
 const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,paperFit:fit,
  paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP']});
 if(!r.ok)throw Error(JSON.stringify(r.diagnostics));document.body.innerHTML=r.svg;
 const svg=document.querySelector('svg'),norm=s=>s.replace(/\s/gu,'');
 const point=(p,l)=>p.getPointAtLength(l).matrixTransform(p.getScreenCTM());
 const actors=[...svg.querySelectorAll('line.actor-line')].map(l=>point(l,0).x).sort((a,b)=>a-b);
 const closest=x=>actors.map((v,i)=>({i,d:Math.abs(v-x)})).sort((a,b)=>a.d-b.d)[0]?.i;
 const marker=p=>{const id=p?.match(/#([^)]*)/)?.[1];return id?document.getElementById(id)?.innerHTML.replace(/id="[^"]*"/gu,''):null};
 const messages=[...svg.querySelectorAll('line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1')].map(l=>({
  from:closest(point(l,0).x),to:closest(point(l,l.getTotalLength()).x),
  start:marker(l.getAttribute('marker-start')),end:marker(l.getAttribute('marker-end')),
  dash:getComputedStyle(l).strokeDasharray
 }));
 return {sourcePreserved:r.source===source,fits:r.fits,native:r.nativeLayout,diagnostics:r.diagnostics,
  dimensions:r.placement.after,text:norm([...svg.querySelectorAll('text')].map(t=>t.textContent).join('')),
  actors:actors.length,messages,svg:r.svg};
}'''

def run(a):
 a.output.mkdir(parents=True,exist_ok=True)
 cases={name:(ROOT/f'fixtures/paper-cases/{name}.mmd').read_text() for name in ['sequence-five-stage','sequence-eight-handoff']}
 cases['fragments']='sequenceDiagram\n participant A as 受付\n participant B as API\n participant C as 確認\n participant D as 記録\n participant E as 配布\n A->>B: 入力を確認する\n activate B\n alt 処理を継続できる\n B->>C: 対象を確認\n C-->>B: 結果\n else 条件を満たさない\n B-->>A: 理由を伝える\n end\n par 並行して実行する\n B->>D: 台帳を更新\n and 配信する\n B->>E: 結果を配信\n end\n deactivate B\n'
 cases['authored-breaks']='sequenceDiagram\nparticipant A as 開発<br>受付\nparticipant B as 注文<br />確認\nparticipant C as 台帳<BR/>記録\nparticipant D as 配送<br/>受付\nA->>B: 入力を確認\nB->>C: 記録を依頼\nC-->>B: 完了\nB->>D: 配送を依頼\n'
 records={};errors=[]
 with browser_session(engine=a.browser,strict=True) as(ctx,env,network):
  for version,dist in [('before',a.previous_dist),('after',a.dist)]:
   with clean_consumer(ctx,dist=dist,with_beautiful=False) as p:
    p.on('pageerror',lambda e:errors.append(str(e)))
    for name,source in cases.items():
     for paper in ['A4','A5']:
      key=name+'-'+paper;r=p.evaluate(MEASURE,dict(source=source,paper=paper));svg=r.pop('svg');records.setdefault(key,{})[version]=r
      assert r['sourcePreserved']
      if version=='after':
       old=records[key]['before'];assert r['text']==old['text'],(key,'text');assert r['messages']==old['messages'],(key,'messages',r['messages'],old['messages']);assert r['actors']==old['actors']
       assert r['fits'] and not r['diagnostics'],(key,r)
       assert r['native']['smallestTextPt']>=8-.001;assert r['native']['considered']<=4
       assert r['native']['overlappingLabels']==0 and r['native']['outsideLabels']==0 and r['native']['overfullLabels']==0,(key,r['native'])
      if paper=='A5':
       (a.output/f'{name}-{version}-{a.browser}.svg').write_text(svg);p.locator('svg').screenshot(path=a.output/f'{name}-{version}-{a.browser}.png')
    if version=='after':
     fixed=p.evaluate(MEASURE,dict(source=cases['sequence-eight-handoff'],paper='A5',fit='fixed'));fixed.pop('svg');assert fixed['native']['considered']==1
  assert not errors and not network
  write_json(a.output/f'sequence-columns-{a.browser}.json',dict(browser=env[a.browser],environment=env,coreSHA256=hashlib.sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(),beforeSHA256=hashlib.sha256((a.previous_dist/'zugumi.js').read_bytes()).hexdigest(),cases=records,fixed=fixed,knownPaperLimits=[],externalRequests=network,pageErrors=errors))
  print(a.browser,len(records),'sequence column cases passed')

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=('chromium','webkit'),default='chromium');p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True);p.add_argument('--output',type=Path,default=ROOT/'evidence/rc14/sequence');run(p.parse_args())
