"""Reflow long class members without changing the authored graph or its direction."""
import argparse, hashlib, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json
from check_generated_native import cases as generated

MEASURE=r'''async ({source,paper,fixed})=>{
 const started=performance.now();
 const originals=[];
 const official={...mermaid,render:async(...args)=>{const r=await mermaid.render(...args);originals.push(r.svg);return r}};
 const r=await Zugumi.renderDiagram({source,mermaid:official,engine:'print',mode:'view',allowOverflow:true,paperFit:fixed?'fixed':'auto',paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP']});
 if(!r.ok)throw Error(JSON.stringify(r.diagnostics));
 document.body.innerHTML=r.svg;
 const svg=document.querySelector('svg'), norm=s=>s.replace(/\s+/gu,'');
 const nodes=[...svg.querySelectorAll('g.node')].map(n=>{
  const outer=n.querySelector(':scope > .label-container')?.getBoundingClientRect(), b=n.getBoundingClientRect();
  const name=norm(n.querySelector('.label-group')?.textContent||n.id);
  const limits=outer?[outer.top,...[...n.querySelectorAll(':scope > .divider')].map(d=>d.getBoundingClientRect().top).sort((a,b)=>a-b),outer.bottom]:[];
  let intrusion=0;
  for(const [i,selector] of ['.annotation-group text,.label-group text','.members-group text','.methods-group text'].entries()){
   for(const text of n.querySelectorAll(selector)){
    const t=text.getBoundingClientRect(); if(t.top<limits[i]-1||t.bottom>limits[i+1]+1||t.left<outer.left-1||t.right>outer.right+1)intrusion++;
   }
  }
  return {name,x:b.x+b.width/2,y:b.y+b.height/2,b:{x:b.x,y:b.y,width:b.width,height:b.height},
   members:n.querySelectorAll('.members-group text').length,methods:n.querySelectorAll('.methods-group text').length,intrusion,
   modified:n.hasAttribute('data-zg-class-reflow')};
 });
 const marker=p=>{const id=p?.match(/#([^)]*)/)?.[1];return id?document.getElementById(id)?.innerHTML.replace(/id="[^"]*"/gu,''):null};
 const nearest=p=>nodes.map(n=>({name:n.name,d:Math.hypot(Math.max(n.b.x-p.x,0,p.x-n.b.x-n.b.width),Math.max(n.b.y-p.y,0,p.y-n.b.y-n.b.height))})).sort((a,b)=>a.d-b.d)[0]?.name;
 const edges=[...svg.querySelectorAll('path.relation')].map(p=>{
  const m=p.getScreenCTM(),start=p.getPointAtLength(0).matrixTransform(m),end=p.getPointAtLength(p.getTotalLength()).matrixTransform(m);
  return {id:p.getAttribute('data-id'),start:nearest(start),end:nearest(end),markerStart:marker(p.getAttribute('marker-start')),markerEnd:marker(p.getAttribute('marker-end')),dash:p.getAttribute('stroke-dasharray'),direction:Math.abs(end.x-start.x)>Math.abs(end.y-start.y)?(end.x>start.x?'LR':'RL'):(end.y>start.y?'TB':'BT')};
 }).sort((a,b)=>a.id.localeCompare(b.id));
 const cardinality=[...svg.querySelectorAll('g.edgeTerminals')].map(t=>{
  const b=t.getBoundingClientRect();return {value:norm(t.textContent),endpoint:nearest({x:b.x+b.width/2,y:b.y+b.height/2})};
 }).sort((a,b)=>a.value.localeCompare(b.value));
 const rawText=[...svg.querySelectorAll('text')].filter(t=>!t.closest('defs')).map(t=>t.textContent).filter(Boolean).sort();
 const text=rawText.map(norm).sort();
 const owner=t=>norm(t.closest('g.node')?.querySelector('.label-group')?.textContent||'');
 const styles=[...svg.querySelectorAll('.members-group text,.methods-group text')].map(t=>({owner:owner(t),text:norm(t.textContent),runs:[...t.querySelectorAll('tspan:not(:has(tspan))')].map(s=>({text:norm(s.textContent),italic:getComputedStyle(s).fontStyle,weight:getComputedStyle(s).fontWeight,decoration:getComputedStyle(s).textDecorationLine}))}));
 const original=new DOMParser().parseFromString(originals[0],'image/svg+xml');
 const declaredModifiers=[...original.querySelectorAll('.members-group > g.label,.methods-group > g.label')].filter(l=>l.style.fontStyle==='italic'||l.style.textDecorationLine.includes('underline')).map(l=>({owner:owner(l),text:norm(l.textContent),italic:l.style.fontStyle==='italic',underline:l.style.textDecorationLine.includes('underline')}));
 let overlaps=0;
 for(let i=0;i<nodes.length;i++)for(let j=i+1;j<nodes.length;j++){const a=nodes[i].b,b=nodes[j].b;if(Math.min(a.x+a.width,b.x+b.width)-Math.max(a.x,b.x)>1&&Math.min(a.y+a.height,b.y+b.height)-Math.max(a.y,b.y)>1)overlaps++;}
 return {sourcePreserved:r.source===source,fits:r.fits,native:r.nativeLayout,diagnostics:r.diagnostics,dimensions:r.placement.after,
 text,rawText,nodes,edges,cardinality,styles,declaredModifiers,nodeOverlaps:overlaps,elapsedMs:performance.now()-started,svg:r.svg,originalSvg:originals[0]};
}'''

STYLE='''classDiagram
direction LR
class OrderRepository {
 <<interface>>
 +findOutstandingOrdersByCustomerIdentifier(customerIdentifier) Order[]*
 +saveOrderWith**Optimistic**Lock(order, expectedRevision) void$
}
class SqlOrderRepository {
 +findOutstanding*Orders*ByCustomerIdentifier(customerIdentifier) Order[]
 +saveOrderWithOptimisticLock(order, expectedRevision) void
}
OrderRepository <|.. SqlOrderRepository : 実装する
'''
MULTIPLICITY='''classDiagram
direction RL
class PurchaseDocument {
 +String purchasingCustomerIdentifier
 +String permanentDocumentReference
}
class PurchaseDocumentItem {
 +String catalogProductReference
 +String purchasedProductDescription
}
PurchaseDocument "1" *-- "1..*" PurchaseDocumentItem : owns
'''

def flatten_styles(row,repair_declared=False):
 result=[]
 for item in row['styles']:
  modifier=next((m for m in row['declaredModifiers'] if m['owner']==item['owner'] and m['text']==item['text']),None) if repair_declared else None
  text='';runs=[]
  for run in item['runs']:
   italic='italic' if modifier and modifier['italic'] and run['italic']=='normal' else run['italic']
   decoration=' '.join(sorted(set(run['decoration'].split())-{'none'}|{'underline'})) if modifier and modifier['underline'] else run['decoration']
   for character in run['text']:
    runs.append([character,italic,run['weight'],decoration])
  result.append([item['owner'],item['text'],runs])
 return sorted(result)

def sources():
 long=(ROOT/'fixtures/regressions/class-long-signatures.mmd').read_text()
 result={f'long-{d.lower()}':long.replace('classDiagram',f'classDiagram\n direction {d}') for d in ['TB','BT','LR','RL']}
 result.update({c['id']:c['source'] for c in generated() if c['id'] in ['class-3-lr','class-5-lr']})
 result['long-signature-paragraph']=(ROOT/'fixtures/paper-cases/class-signature-paragraph.mmd').read_text()
 result.update({'abstract-static':STYLE,'multiplicity':MULTIPLICITY})
 result['branch-preserved']='''classDiagram\nA <|-- B\nA <|-- C\nclass A {\n +longMethodNameWithParameters(customerIdentifier, shippingAddress) Result\n}\n'''
 result['loop-preserved']='''classDiagram\nclass C {\n +longMethodNameWithParameters(customerIdentifier, shippingAddress) Result\n}\nC --> C : 次の版\n'''
 result['namespace-preserved']='''classDiagram\nnamespace App {\n class A {\n +longMethodNameWithParameters(customerIdentifier, shippingAddress) Result\n }\n class B\n}\nA --> B\n'''
 return result

def run(a):
 a.output.mkdir(parents=True,exist_ok=True)
 core_hash=hashlib.sha256((a.dist/'zugumi.js').read_bytes()).hexdigest()
 previous_hash=hashlib.sha256((a.previous_dist/'zugumi.js').read_bytes()).hexdigest()
 records={}
 with browser_session(engine=a.browser,strict=True) as(ctx,env,network):
  for version,dist in [('before',a.previous_dist),('after',a.dist)]:
   with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
    for name,source in sources().items():
     for paper in ['A4','A5']:
      row=page.evaluate(MEASURE,dict(source=source,paper=paper,fixed=False));svg=row.pop('svg');original=row.pop('originalSvg')
      records.setdefault(name+'-'+paper,{})[version]=row
      if version=='after':
       before=records[name+'-'+paper]['before']
       assert row['sourcePreserved']
       assert row['text']==before['text'],(name,paper,'text')
       assert row['rawText']==before['rawText'],(name,paper,'exact displayed characters')
       assert row['edges']==before['edges'],(name,paper,'edges',row['edges'],before['edges'])
       assert row['cardinality']==before['cardinality'],(name,paper,'cardinality endpoint')
       assert sorted((n['name'],n['members'],n['methods']) for n in row['nodes'])==sorted((n['name'],n['members'],n['methods']) for n in before['nodes'])
       assert row['declaredModifiers']==before['declaredModifiers'],(name,paper,'original modifier intent')
       assert flatten_styles(row)==flatten_styles(before,True),(name,paper,'painted styles')
       assert row['nodeOverlaps']==0 and not any(n['intrusion'] for n in row['nodes']),(name,paper,'class geometry',row)
       assert row['native']['overlappingLabels']==0 and row['native']['outsideLabels']==0,(name,paper,'label geometry')
       if name.startswith('long-') or name=='class-3-lr' or (name=='class-5-lr' and paper=='A4'):
        assert row['fits'],(name,paper,'fit',row)
       if name.endswith('-preserved'):
        assert not any(n['modified'] for n in row['nodes']),(name,paper,'unsupported reflow')
       if name in ('abstract-static','multiplicity') and paper=='A5':
        assert all(n['modified'] for n in row['nodes']),(name,paper,'reflow was not exercised')
       if name=='abstract-static':
        assert any(r['weight']=='700' for item in row['styles'] for r in item['runs']), 'authored bold must remain'
        assert any(r['italic']=='italic' for item in row['styles'] if item['owner']=='SqlOrderRepository' for r in item['runs']), 'authored emphasis must remain'
       if before['fits']: assert row['fits'],(name,paper,'fit regression')
       if name in ['long-tb','long-rl','class-3-lr','long-signature-paragraph','abstract-static','multiplicity'] and paper=='A5':
        (a.output/(name+'-'+a.browser+'.svg')).write_text(svg)
        page.set_viewport_size({'width':1100,'height':900})
        page.locator('svg').screenshot(path=str(a.output/(name+'-'+a.browser+'.png')))
        if name=='abstract-static':
         (a.output/(name+'-official-'+a.browser+'.svg')).write_text(original)
         page.evaluate('s=>document.body.innerHTML=s',original)
         page.locator('svg').screenshot(path=str(a.output/(name+'-official-'+a.browser+'.png')))
    fixed=page.evaluate(MEASURE,dict(source=sources()['long-tb'],paper='A5',fixed=True));fixed.pop('svg');fixed.pop('originalSvg')
    records.setdefault('fixed-long-A5',{})[version]=fixed
    if version=='after':
     assert not any(n['modified'] for n in fixed['nodes'])
     assert fixed['text']==records['fixed-long-A5']['before']['text']
  assert not network
  assert core_hash==hashlib.sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(), 'core changed during the audit'
  assert previous_hash==hashlib.sha256((a.previous_dist/'zugumi.js').read_bytes()).hexdigest(), 'baseline changed during the audit'
  write_json(a.output/f'class-reflow-{a.browser}.json',{'browser':env[a.browser],'environment':env,'coreSHA256':core_hash,'previousSHA256':previous_hash,'cases':records,'externalRequests':network})
 print(a.browser,len(records),'class reflow cases passed')

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',default='chromium',choices=['chromium','webkit']);p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True);p.add_argument('--output',type=Path,default=ROOT/'evidence/rc14/native');run(p.parse_args())
