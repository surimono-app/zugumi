from pathlib import Path
from hashlib import sha256
import argparse,json,sys
HERE=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description='Reopen the saved RC39 SVGs and verify the isolated width-only candidate.')
parser.add_argument('--source',type=Path,default=Path('/workspace/scratch/784c2f156cb9/zugumi'))
parser.add_argument('--output',type=Path)
args=parser.parse_args();ROOT=args.source.resolve();OUT=args.output.resolve() if args.output else HERE
if OUT!=HERE:
 OUT.mkdir(parents=True,exist_ok=False)
 for name in ('probe.html','density-plan.js'):(OUT/name).write_bytes((HERE/name).read_bytes())
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'tests')]
from browser_env import browser_session
from inspect_er_cell_padding import PADDING
from inspect_er_paper_fit import TABLES,actual_floor,semantic_tables,same_geometry,cell_issues
from inspect_er_horizontal_clearance import NAME_BOUNDS,inspect_visibility
from inspect_er_visibility import PROBE
v=json.loads((HERE/'measurement.json').read_text())
protected="() => {const s=document.querySelector('svg'),xml=e=>new XMLSerializer().serializeToString(e);return {root:[...s.attributes].map(a=>[a.name,a.value,a.namespaceURI]),others:[...s.querySelectorAll('defs,g.edgeLabel,path.relationshipLine')].map(xml)}}"
result={'kind':'er-scale-08-width-only-prototype','shippedRendererChanged':False,'acceptedRC39Stage':False,'wholeDiagramCompactionImplemented':False,'donationPt':3,'engines':{}}
for engine,r in v['engines'].items():
 source=(HERE/'manuscript.mmd').read_text();assert sha256(source.encode()).hexdigest()==r['sourceSHA256'];(OUT/'manuscript.mmd').write_text(source)
 raw=(HERE/f'{engine}-after.svg').read_text()
 assert sha256(raw.encode()).hexdigest()==r['after']['svgSHA256']
 with browser_session(engine=engine,strict=True) as (context,environment,network):
  page=context.new_page();page.goto((OUT/'probe.html').as_uri());page.evaluate('(raw)=>document.body.innerHTML=raw',raw);page.evaluate('document.fonts.ready')
  before=page.evaluate(TABLES);before['padding']=page.evaluate(PADDING);before['visibility']=page.evaluate(PROBE,raw);baseline=page.evaluate(protected)
  candidate=page.evaluate('({raw,source})=>ZugumiDensityPlan(raw,source,3,true)',dict(raw=raw,source=source));saved=candidate.pop('savedSVG');target=OUT/f'{engine}-candidate.svg';target.write_text(saved)
  after=page.evaluate(TABLES);all_text=page.evaluate("() => [...document.querySelectorAll('svg text')].filter(t=>t.textContent.trim()).map(t=>({text:t.textContent,table:!!t.closest('g.node'),fontPt:parseFloat(getComputedStyle(t).fontSize)*Math.hypot(t.getScreenCTM().a,t.getScreenCTM().b)*.75}))");after['padding']=page.evaluate(PADDING);after['visibility']=page.evaluate(PROBE,saved)
  assert baseline==page.evaluate(protected),'Root, markers, routes or relationship captions changed'
  assert semantic_tables(before)==semantic_tables(after),'Whole text or source-bound cell identity changed'
  assert abs(actual_floor(before)-actual_floor(after))<.001 and actual_floor(after)>=8
  assert not cell_issues(after),cell_issues(after)
  inspect_visibility(before,after)
  for key in ('left','right','top','bottom'):assert after['padding']['minimumClearancePt'][key]>=1.48,(engine,key,after['padding']['minimumClearancePt'])
  ids=page.evaluate(NAME_BOUNDS);assert next(x for x in ids if x['text']=='paymentattemptidentifier')['lines']==['paymentattemptidentifier']
  with context.new_page() as reopened:
   reopened.goto(target.as_uri());reopened.evaluate('document.fonts.ready');actual=reopened.evaluate(PADDING);assert same_geometry(actual,after['padding'])
  assert not network
 result['engines'][engine]={'browser':environment,'baselineSVGSHA256':sha256(raw.encode()).hexdigest(),'candidateSVGFile':target.name,'candidateSVGSHA256':sha256(saved.encode()).hexdigest(),'widthPlan':candidate,'before':before,'after':after,'rootRoutesMarkersCaptionsUnchanged':True,'wholeSourceBoundTextUnchanged':True,'physicalTextUnchanged':True,'reopenedPaddingUnchanged':True,'minFontSizePt':actual_floor(after),'fontMeasurementScope':'nonempty ER table cells','allText':all_text,'minimumAllTextPt':min(t['fontPt'] for t in all_text),'minimumRelationshipLabelTextPt':min(t['fontPt'] for t in all_text if not t['table']),'completeAlternativeAccepted':False}
 print(engine,after['padding']['minimumClearancePt'],flush=True)
result['producerSHA256']=sha256(Path(__file__).read_bytes()).hexdigest()
result['probeSHA256']=sha256((HERE/'density-plan.js').read_bytes()).hexdigest()
result['measurementSHA256']=sha256((HERE/'measurement.json').read_bytes()).hexdigest()
(OUT/'width-only-prototype.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
