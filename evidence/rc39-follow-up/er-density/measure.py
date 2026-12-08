from pathlib import Path
from hashlib import sha256
import json,sys
ROOT=Path('/workspace/scratch/784c2f156cb9/zugumi')
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'scripts'))
from browser_env import browser_session

def digest(p):return sha256(p.read_bytes()).hexdigest()
summary={'kind':'er-scale-08-next-candidate-measurement','version':'0.1.0-rc.39','shippedRendererChanged':False,'acceptedRC39Stage':False,'scope':'Saved-SVG width feasibility only; no changed renderer or complete alternative diagram is certified.','engines':{}}
for engine in ('chromium','webkit'):
 path=ROOT/f'evidence/rc39/acceptance-2/er-horizontal-clearance/{engine}/er-horizontal-clearance-{engine}.json'
 final=path.is_file()
 assert final, 'Final 9ac RC39 SVG is required'
 receipt=json.loads(path.read_text());assert receipt['coreSHA256']==digest(ROOT/'dist/zugumi.js');row=receipt['cases']['unbroken-auto-A5-auto-option-23']; after=row['after'];raw=(path.parent/after['svgFile']).read_text()
 assert sha256(raw.encode()).hexdigest()==after['svgSHA256']
 for phase in ('before','after'):
  original=path.parent/row[phase]['svgFile']; target=OUT/f'{engine}-{phase}.svg';target.write_bytes(original.read_bytes());assert digest(target)==row[phase]['svgSHA256']
 with browser_session(engine=engine,strict=True) as (context,environment,network):
  page=context.new_page();page.goto((OUT/'probe.html').as_uri());page.evaluate('(raw)=>document.body.innerHTML=raw',raw);page.evaluate('document.fonts.ready')
  trials=[page.evaluate('({raw,source,donationPt})=>ZugumiDensityPlan(raw,source,donationPt)',dict(raw=raw,source=row['source'],donationPt=n/4)) for n in range(25)]
  assert not network
 summary['engines'][engine]={'browser':environment,'fromFinalAcceptance':final,'primaryRecord':str(path),'primaryRecordSHA256':digest(path),'recordedCoreSHA256':receipt['coreSHA256'],'currentSourceCoreSHA256':digest(ROOT/'dist/zugumi.js'),'sourceSHA256':row['sourceSHA256'],'request':row['request'],'before':row['before'],'after':after,'trials':trials}
 print(engine,'final',final,'trials',len(trials),flush=True)
 for trial in trials:
  print(trial['donationPt'],[(t['table'],t['minimumHeightPt'],[len(r[3]['lines']) for r in t['rows']]) for t in trial['tables']], 'paint',trial['expandedStripPaintContacts'],flush=True)
summary['filesSHA256']={p.name:digest(p) for p in OUT.iterdir() if p.is_file() and (p.name in ('density-plan.ts','density-plan.js','probe.html','measure.py') or p.name.endswith('-before.svg') or p.name.endswith('-after.svg'))}
summary['productionPlannerSHA256']=digest(ROOT/'src/engines/er-cell-padding.ts')
(OUT/'measurement.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
