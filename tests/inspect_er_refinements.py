"""Compare bounded ER table/caption refinements without changing model semantics."""
import argparse,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json
from inspect_orientation_routes import MEASURE

TABLES=r'''() => [...document.querySelectorAll('g.node')].map(node=>{
 const outer=node.querySelector(':scope > g.outer-path')?.getBoundingClientRect();
 const rows=[...node.querySelectorAll(':scope > g.row-rect-even,:scope > g.row-rect-odd')].map(g=>g.getBoundingClientRect());
 const cuts=[...new Set([...node.querySelectorAll(':scope > g.divider > path')].map(p=>p.getBoundingClientRect()).filter(b=>b.height>2&&b.width<1).map(b=>b.left))];
 const groups=[...node.querySelectorAll(':scope > g.label')];
 const cells=groups.map((g,index)=>{
  const text=g.querySelector('text'), b=text?.getBoundingClientRect(), m=text?.getScreenCTM();
  const row=index===0?outer:rows[Math.floor((index-1)/4)];
  const outside=!!(b&&row&&b.width>0&&(b.left<row.left-1||b.right>row.right+1||b.top<row.top-1||b.bottom>row.bottom+1));
  const columnCrossing=index>0&&b&&b.width>0&&cuts.some(x=>b.left<x-1&&b.right>x+1);
  return {kind:g.getAttribute('class'),columnCrossing:!!columnCrossing,text:g.textContent,lines:[...g.querySelectorAll('text > tspan.row')].map(t=>t.textContent),outside,
   fontPt:b?.width&&m?parseFloat(getComputedStyle(text).fontSize)*Math.hypot(m.c,m.d)*.75:null};
 });
 return {name:cells[0]?.text,reflow:node.getAttribute('data-zg-er-reflow')==='true',cells,
  colors:[...new Set([...node.querySelectorAll('path')].map(p=>JSON.stringify([getComputedStyle(p).fill,getComputedStyle(p).stroke,getComputedStyle(p).strokeDasharray])))].sort()};
})'''


def cases():
 rows=[]
 for group,ids in [('paper-cases',['er-audit-lr-preserve','er-fulfillment-lr-preserve']),('er-refinement-cases',None)]:
  folder=ROOT/'fixtures'/group
  if not folder.exists():continue
  for row in json.loads((folder/'manifest.json').read_text())['cases']:
   if ids is None or row['id'] in ids:rows.append({**row,'source':(folder/(row['id']+'.mmd')).read_text()})
 return rows

def run(a):
 a.output.mkdir(parents=True,exist_ok=True);(a.output/'svg').mkdir(exist_ok=True)
 records={};fixed={};controls={};errors=[]
 with browser_session(engine=a.browser,strict=True) as(ctx,env,network):
  for phase,dist in [('before',a.previous_dist),('after',a.dist)]:
   with clean_consumer(ctx,dist=dist,with_beautiful=False) as p:
    p.on('pageerror',lambda e:errors.append(str(e)))
    for case in cases():
     for paper in ['A4','A5']:
      key=case['id']+'-'+paper
      r=p.evaluate(MEASURE,dict(source=case['source'],paper=paper,orientation='preserve'))
      svg=r.pop('svg',None)
      assert r['ok'] and r['sourcePreserved'] and not r['broken'],(key,phase,r)
      r['tables']=p.evaluate(TABLES)
      filename=f'{key}-{phase}-{a.browser}.svg';(a.output/'svg'/filename).write_text(svg)
      r.update(sourceSHA256=hashlib.sha256(case['source'].encode()).hexdigest(),svgFile='svg/'+filename,svgSHA256=hashlib.sha256(svg.encode()).hexdigest())
      records.setdefault(key,{})[phase]=r
      if a.artwork:p.locator('svg').screenshot(path=a.output/f'{key}-{phase}-{a.browser}.png')
      if phase=='after':
       old=records[key]['before']
       assert old['text']==r['text'],(key,'text')
       tables=lambda row:sorted([(t['name'],[[c['kind'],c['text']] for c in t['cells']],t['colors']) for t in row['tables']])
       assert tables(old)==tables(r),(key,'attribute cells or colors')
       assert not [c for t in r['tables'] for c in t['cells'] if c['outside']],(key,'cell crosses row boundary')
       assert not [c for t in r['tables'] for c in t['cells'] if c['columnCrossing']],(key,'cell crosses column boundary')
       assert min(c['fontPt'] for t in r['tables'] for c in t['cells'] if c['fontPt'])>=8-.01,(key,'actual font')
       assert old['edges']==r['edges'],(key,'edge semantics')
       assert old['routes']['endpoints']==r['routes']['endpoints'],(key,'endpoints')
       assert len(r['routes']['crossingPairs'])<=len(old['routes']['crossingPairs']),(key,'crossings')
       assert len(r['routes']['nodeTraversals'])<=len(old['routes']['nodeTraversals']),(key,'node traversals')
       assert r['native']['selectedDirection']==r['native']['sourceDirection'],(key,'direction')
       assert not r['native']['overfullLabels'] and not r['native']['outsideLabels'],(key,'label overflow')
       assert r['native']['overlappingLabels']<=old['native']['overlappingLabels'],(key,'overlap')
       assert r['native']['considered']<=4,(key,'candidate limit')
       assert r['native']['smallestTextPt']>=8-.001,(key,'font floor')
       if old['fits']:assert r['fits'],(key,'fit regression')
     r=p.evaluate(MEASURE,dict(source=case['source'],paper='A5',orientation='preserve',fit='fixed'));r.pop('svg',None)
     fixed.setdefault(case['id'],{})[phase]=r
     if phase=='after':
      assert r['native']['considered']==1
      for field in ['text','edges','routes','fits','dimensions']:assert r[field]==fixed[case['id']]['before'][field],(case['id'],'fixed',field)
   if phase=='after':
    measure=MEASURE.replace('minFontSizePt,failSecondary=false','minFontSizePt,appearance,theme,failSecondary=false').replace('paperFit:fit,minFontSizePt,paper:', 'paperFit:fit,minFontSizePt,appearance,theme,paper:')
    with clean_consumer(ctx,dist=dist,with_beautiful=False) as p:
     for name,extra in [
      ('explicit-padding',{'appearance':{'paddingPt':12}}),
      ('required-padding',{'theme':{'schemaVersion':1,'id':'er-pad','version':'1','sizes':{'paddingPt':12},'requiredProperties':['sizes.paddingPt']}}),
      ('custom-floor',{'minFontSizePt':10})]:
      source=(ROOT/'fixtures/paper-cases/er-audit-lr-preserve.mmd').read_text()
      row=p.evaluate(measure,dict(source=source,paper='A4',**extra));row.pop('svg',None)
      assert row['ok'] and row['sourcePreserved'],(name,row)
      row['tables']=p.evaluate(TABLES)
      if name.endswith('padding'):assert not any(t['reflow'] for t in row['tables']),(name,'padding was overridden')
      if name=='custom-floor':assert min(c['fontPt'] for t in row['tables'] for c in t['cells'] if c['fontPt'])>=10-.01,(name,'actual font')
      controls[name]=row
     fallback='async args=>{const original=SVGGraphicsElement.prototype.getBBox;let trips=0;SVGGraphicsElement.prototype.getBBox=function(...values){if(this instanceof SVGSVGElement&&this.querySelector("[data-zg-er-reflow]")){trips++;throw Error("late ER metric failure")}return original.apply(this,values)};try{const row=await ('+MEASURE+')(args);return {...row,trips}}finally{SVGGraphicsElement.prototype.getBBox=original}}'
     row=p.evaluate(fallback,dict(source=source,paper='A4'));row.pop('svg',None)
     assert row['ok'] and row['trips']>0,("late measurement fallback",row)
     assert not any(t['reflow'] for t in p.evaluate(TABLES)),"partial table change survived fallback"
     old=records['er-audit-lr-preserve-A4']['before']
     for field in ['text','edges','routes','fits','dimensions']:assert row[field]==old[field],('fallback',field)
     controls['late-measurement-fallback']=row
     scaled=measure.replace('paper:Zugumi.paperPreset(paper)', 'paper:{...Zugumi.paperPreset(paper),plannedScale:.8}')
     row=p.evaluate(scaled,dict(source=source,paper='A4',minFontSizePt=10));row.pop('svg',None)
     assert row['ok'] and row['sourcePreserved'],('planned scale',row)
     row['tables']=p.evaluate(TABLES)
     assert min(c['fontPt'] for t in row['tables'] for c in t['cells'] if c['fontPt'])>=10-.01,('planned scale','actual font')
     controls['planned-scale-floor']=row
     for name,count,attributes in [('seven-tables',7,1),('thirteen-attributes',2,13)]:
      large='erDiagram\n direction LR\n'+'\n'.join(f' T{i} ||--o{{ T{i+1} : records' for i in range(count-1))+'\n'+'\n'.join(f' T{i} {{\n'+''.join(f' string originalIdentifier{j} PK\n' for j in range(attributes))+' }' for i in range(count))
      row=p.evaluate(MEASURE,dict(source=large,paper='A5'));row.pop('svg',None)
      assert row['ok'] and row['sourcePreserved'] and row['native']['considered']>1,(name,'candidate not exercised',row)
      assert not any(t['reflow'] for t in p.evaluate(TABLES)),(name,'bounded table admission')
      controls[name]=row
     p.evaluate(MEASURE,dict(source=source,paper='A4'))
     before=p.evaluate(TABLES)
     transform=p.evaluate("() => {const g=document.querySelector('g.label.attribute-name'),value=g.getAttribute('transform');g.setAttribute('transform','translate(10000,10000)');return value}")
     assert any(c['outside'] for t in p.evaluate(TABLES) for c in t['cells']),'row-boundary negative control'
     p.evaluate("value=>document.querySelector('g.label.attribute-name').setAttribute('transform',value)",transform)
     assert p.evaluate(TABLES)==before,'negative control restoration'
     controls['rowBoundaryNegativeControl']=True
     p.evaluate('''()=>{const node=document.querySelector('g.node[data-zg-er-reflow]'),cell=node.querySelector('g.attribute-name'),t=cell.querySelector('text'),r=t.getBoundingClientRect(),cut=[...node.querySelectorAll('g.divider > path')].map(p=>p.getBoundingClientRect()).filter(b=>b.height>2&&b.width<1).sort((a,b)=>a.left-b.left)[0].left;const d=(cut-3-r.left)/cell.getScreenCTM().a;cell.setAttribute('transform','translate('+d+',0) '+cell.getAttribute('transform'))}''')
     broken=p.evaluate(TABLES)
     assert any(c['columnCrossing'] for t in broken for c in t['cells']),'column-boundary negative control'
     assert not any(c['outside'] for t in broken for c in t['cells']),'column control must stay inside its row'
     p.evaluate("value=>document.querySelector('g.label.attribute-name').setAttribute('transform',value)",transform)
     assert p.evaluate(TABLES)==before,'column negative control restoration'
     controls['columnBoundaryNegativeControl']=True
 assert not errors and not network,(errors,network)
 for name in ['er-display-explicit-labels','er-display-cycle','er-caption-branch-tb','er-caption-relation-only']:
  for paper in ['A4','A5']:assert not any(t['reflow'] for t in records[name+'-'+paper]['after']['tables']),(name,paper,'unsupported table shape changed')
 for name in ['er-audit-lr-preserve','er-fulfillment-lr-preserve']:
  r=records[name+'-A4']['after'];assert r['fits'],(name,'A4 must fit')
  assert any(t['reflow'] for t in r['tables']),(name,'table reflow')
 write_json(a.output/f'er-refinements-{a.browser}.json',dict(environment=env,coreSHA256=hashlib.sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(),beforeSHA256=hashlib.sha256((a.previous_dist/'zugumi.js').read_bytes()).hexdigest(),cases=records,fixed=fixed,controls=controls,pageErrors=errors,externalRequests=network))
 print(a.browser,len(records),'ER refinements passed',flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=['chromium','webkit'],default='chromium');p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--artwork',action='store_true');run(p.parse_args())
