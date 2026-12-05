"""Separate authored actor lines from genuine actor/message collisions."""
import argparse,hashlib,shutil,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json

SOURCE='sequenceDiagram\nparticipant A as 開発<br>受付\nparticipant B as 注文<br />確認\nparticipant C as 台帳<BR/>記録\nparticipant D as 配送<br/>受付\nA->>B: 入力を確認\nB->>C: 記録を依頼\nC-->>B: 完了\nB->>D: 配送を依頼\n'
MEASURE=r'''async ({source,paper})=>{
 const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,paperFit:'auto',paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP']});
 if(!r.ok)throw Error(JSON.stringify(r.diagnostics));
 const reset=()=>{document.body.innerHTML=r.svg;return document.querySelector('svg')};
 let svg=reset();const normal=ZugumiNativeGeometryProbe(svg,'sequenceDiagram');
 const groups=[...svg.querySelectorAll("g[data-et='participant'][data-id]")].filter(g=>g.querySelector('text.actor'));
 const first=groups[0].querySelector('text.actor'),second=groups[1].querySelector('text.actor');
 groups[1].setAttribute('transform',`translate(${Number(first.getAttribute('x'))-Number(second.getAttribute('x'))} 0)`);
 const actorCollision=ZugumiNativeGeometryProbe(svg,'sequenceDiagram');
 svg=reset();const messages=[...svg.querySelectorAll('text.messageText')];
 for(const name of ['x','y','dy','transform']){const value=messages[0].getAttribute(name);if(value===null)messages[1].removeAttribute(name);else messages[1].setAttribute(name,value)}
 const messageCollision=ZugumiNativeGeometryProbe(svg,'sequenceDiagram');
 return{normal,actorCollision,messageCollision,native:r.nativeLayout,diagnostics:r.diagnostics,sourcePreserved:r.source===source};
}'''

def run(a):
 a.output.mkdir(parents=True,exist_ok=True);cases={}
 with tempfile.TemporaryDirectory(prefix='zugumi-native-geometry-') as temp:
  probe=Path(temp)/'probe.js'
  subprocess.run([a.bun,'build',str(ROOT/'tests/browser_native_geometry.ts'),'--target','browser','--format','iife','--outfile',str(probe)],check=True,capture_output=True,text=True)
  with browser_session(engine=a.browser,strict=True) as(ctx,env,network):
   with clean_consumer(ctx,dist=a.dist,with_beautiful=False) as p:
    p.add_script_tag(url=probe.as_uri())
    for paper in ['A4','A5']:
     row=p.evaluate(MEASURE,dict(source=SOURCE,paper=paper));cases[paper]=row
     assert row['sourcePreserved'] and not row['diagnostics']
     assert row['native']['overlappingLabels']==0 and row['normal']['overlappingLabels']==0
     assert row['actorCollision']['overlappingLabels']>0 and row['messageCollision']['overlappingLabels']>0
     assert row['normal']['textKey']==row['actorCollision']['textKey']==row['messageCollision']['textKey']
   assert not network
   write_json(a.output/f'actor-label-geometry-{a.browser}.json',dict(browser=env[a.browser],environment=env,coreSHA256=hashlib.sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(),probeSHA256=hashlib.sha256(probe.read_bytes()).hexdigest(),cases=cases,externalRequests=network))
   print(a.browser,'authored lines 0 / real actor and message overlaps detected', {k:[v['actorCollision']['overlappingLabels'],v['messageCollision']['overlappingLabels']] for k,v in cases.items()})

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=('chromium','webkit'),default='chromium');p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--output',type=Path,default=ROOT/'evidence/rc14/sequence');p.add_argument('--bun',default=shutil.which('bun') or 'bun');run(p.parse_args())
