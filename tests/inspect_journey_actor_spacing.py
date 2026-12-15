"""Reopen the browser-ready SVG and check that only crowded journey actor centers change."""
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys
from xml.etree import ElementTree as ET
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
parser.add_argument("--baseline-dist", type=Path, required=True)
parser.add_argument("--candidate-dist", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
clone, dist1, dist2, out = args.root, args.baseline_dist, args.candidate_dist, args.output
sys.path.insert(0,str(clone/'scripts'))
from browser_env import browser_session,clean_consumer,render
out.mkdir(exist_ok=True)
files={
 'handoff':clone/'fixtures/quality-cases/journey-oncall-handoff.mmd',
 'review':clone/'fixtures/development-formats/review-journey.mmd',
}
matrix=[
 ('handoff-A5','handoff','A5','auto',None),('handoff-proof-A5','handoff','A5','auto','proof'),('review-A5','review','A5','auto',None),
 ('handoff-A4','handoff','A4','auto',None),('fixed-A5','handoff','A5','fixed',None),('explicit-pad-A5','handoff','A5','auto','padding'),
 ('single-A5','handoff','A5','auto','single'),('three-A4','handoff','A4','auto','three'),('raised-face-A4','handoff','A4','auto','raised'),
]
def normalize(text):
 q=ET.fromstring(text)
 stem=q.attrib.get('id')
 if stem:
  return ET.fromstring(text.replace(stem.rsplit("-",1)[0],'zugumi-shared-id'))
 return q
def keydoc(q):
 return [(e.tag,sorted(e.attrib.items()),e.text,e.tail) for e in q.iter()]
def active(q):
 for g in q.findall('.//{*}g'):
  cells=[c for c in g.findall('./{*}rect') if 'task' in c.get('class','').split()]
  actors=[c for c in g.findall('./{*}circle') if re.fullmatch('actor-[0-9]+',c.get('class',''))]
  if len(cells)==1 and len(actors)==2:
   yield sorted(actors,key=lambda c:float(c.get('cx')))
def gap(pair):
 a,b=pair
 radius=lambda c:float(c.get('r'))+float(c.get('stroke-width','0').removesuffix('px'))/2
 return float(b.get('cx'))-float(a.get('cx'))-radius(a)-radius(b)
reports=[]
for engine in ('chromium','webkit'):
 with browser_session(engine=engine,strict=True) as (ctx,meta,net):
  observed={}; failures=[]
  for version,dist in [('baseline',dist1),('candidate',dist2)]:
   with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
    page.on('pageerror',lambda x:failures.append(str(x)))
    for label,fixture,paper,fit,variant in matrix:
     source=files[fixture].read_text()
     if variant=='single':
      source=source.replace('当番, 次担当','当番')
     if variant=='three':
      source=source.replace('当番, 次担当','当番, 次担当, 承認者')
     if variant=='raised':
      source=source.replace('残作業を確認: 2:', '残作業を確認: 10:').replace('次の操作に合意: 4:', '次の操作に合意: 10:')
     got=render(page,source,engine='print',paper=paper,mode='proof' if variant=='proof' else 'view',allowOverflow=variant!='proof',paperFit=fit,**({'appearance':{'paddingPt':10}} if variant=='padding' else {}))
     assert got['source']==source and got.get('svg'), (engine,version,label,got.get('diagnostics'))
     svg=got['svg']
     summary={k:got.get(k) for k in ('fits','diagnostics','nativeLayout','placement','mode')}
     rootid=ET.fromstring(svg).attrib.get('id')
     if rootid:
      summary=json.loads(json.dumps(summary).replace(rootid.rsplit("-",1)[0], 'zugumi-shared-id'))
     observed[(version,label)]=(normalize(svg),summary)
     if label=='handoff-A5':
      (out/f'{engine}-{version}.svg').write_text(svg)
      page.locator('body').evaluate('(element, text) => {element.innerHTML=text; element.style.margin=0; element.style.background="white"}',svg)
      page.locator('svg').screenshot(path=out/f'{engine}-{version}.png')
  for label,fixture,_,fit,variant in matrix:
   a, ainfo=observed[('baseline',label)]
   b, binfo=observed[('candidate',label)]
   assert ainfo==binfo,(engine,label,'placement, layout, or diagnostics',[k for k in ainfo if ainfo[k]!=binfo[k]])
   record={'engine':engine,'case':label,'pairs':[],'fits':binfo['fits'],'after':(binfo['placement'] or {}).get('after')}
   if fit=='auto' and variant in (None,'proof'):
    la=list(active(a)); lb=list(active(b)); assert len(la)==len(lb)==(2 if fixture=='handoff' else 1)
    for old,new in zip(la,lb):
     assert [x.get('class') for x in old]==[y.get('class') for y in new]
     assert sum(float(x.get('cx')) for x in old)==sum(float(x.get('cx')) for x in new)
     assert gap(old)<0<gap(new),(engine,label,gap(old),gap(new))
     record['pairs'].append([gap(old),gap(new)])
     for x,y in zip(old,new): y.set('cx',x.get('cx'))
   if keydoc(a)!=keydoc(b):
    (out/f'{engine}-{label}-before-diff.svg').write_text(ET.tostring(a,encoding='unicode'))
    (out/f'{engine}-{label}-after-diff.svg').write_text(ET.tostring(b,encoding='unicode'))
    assert False,(engine,label,'unexpected SVG change')

   reports.append(record)
  with clean_consumer(ctx,dist=dist2,with_beautiful=False) as live:
   # Exercise an actual connected SVG with a host-level CSS lock. Placement's
   # normal renderer isolates some outer host styles by design, so a request
   # comparison by itself does not exercise the mutation transaction.
   probe_path=out/'journey-actor-spacing-probe.js'
   if not probe_path.exists():
    subprocess.run(['bun','build',str(clone/'tests/browser_journey_actor_spacing.ts'),
                    '--target','browser','--format','iife','--outfile',str(probe_path)],check=True)
   live.evaluate(probe_path.read_text()+'\n;0')
   css_lock = r'''async (source) => {
      const body=document.body; body.innerHTML=source;
      const svg=body.querySelector('svg');
      const tasks=[...svg.querySelectorAll('g')].filter(g=>g.querySelectorAll(':scope > circle.actor-0,:scope > circle.actor-1').length===2 && !!g.querySelector(':scope > rect.task'));
      const before=tasks.map(g=>[...g.querySelectorAll(':scope > circle.actor-0,:scope > circle.actor-1')].map(c=>({attr:+c.getAttribute('cx'),x:c.getBBox().x + c.getBBox().width / 2})));
      tasks.forEach((g,i)=>g.setAttribute('data-lock-probe',String(i)));
      const lock=body.appendChild(document.createElement('style'));
      lock.textContent='[data-lock-probe="0"] > circle.actor-1 {cx:'+before[0][1].attr+'px !important;}';
      const a=tasks[0].querySelector('circle.actor-1');
      const actualStyle=getComputedStyle(a).cx;
      a.setAttribute('cx',String(before[0][1].attr+2));
      const lockWorks=Math.abs(a.getBBox().x+a.getBBox().width/2-before[0][1].x)<0.01;
      a.setAttribute('cx',String(before[0][1].attr));
      globalThis.separateJourneyActorPairs(svg);
      const after=tasks.map(g=>[...g.querySelectorAll(':scope > circle.actor-0,:scope > circle.actor-1')].map(c=>({attr:+c.getAttribute('cx'),x:c.getBBox().x+c.getBBox().width/2})));
      return {before,after,lockWorks,actualStyle};
   }'''
   css_result=live.evaluate(css_lock,(out/f'{engine}-baseline.svg').read_text())
   assert css_result['lockWorks'] and css_result['before'][0]==css_result['after'][0], (engine,css_result)
   assert css_result['before'][1]!=css_result['after'][1], (engine,'unlocked neighbor failed to move',css_result)
   reports.append(dict(engine=engine,case='live-css-lock',result=css_result))
  assert not net and not failures,(net,failures)
(out/'comparison.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2))
print(json.dumps(reports,ensure_ascii=False))
