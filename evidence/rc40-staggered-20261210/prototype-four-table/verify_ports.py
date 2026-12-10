"""Preserve measured side ports; reject a materially displaced mask boundary."""
from pathlib import Path
from hashlib import sha256
import json,sys
ROOT=Path('/tmp/zugumi-er-20261210');WORK=Path('/tmp/zugumi-four-staggered-exploration-20261210')
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'tests'),str(WORK)]
from browser_env import browser_session,clean_consumer
from analyze_ink import compare_parts
PORTS=(WORK/'port-audit.js').read_text();PAINT=(WORK/'paint-boundary-audit.js').read_text()
MUTATE=r'''({drawing,side,delta})=>{
 document.body.innerHTML=drawing;const svg=document.querySelector('svg');
 const identity=side==='start'?'LEDGER-1_entity-REVIEW-3':'ACCOUNT-0_entity-LEDGER-1';
 const path=[...svg.querySelectorAll('path.relationshipLine')].find(p=>p.getAttribute('data-id').includes(identity));
 const tokens=path.getAttribute('d').match(/[ML]|[-+]?(?:\d*\.)?\d+(?:e[-+]?\d+)?/gi);
 const index=side==='start'?1:tokens.length-2;tokens[index]=String(Number(tokens[index])+delta);
 path.setAttribute('d',tokens.join(' '));return new XMLSerializer().serializeToString(svg);
}'''

def compare_ports(before,after):
 records=[]
 for a,b in zip(before['paths'],after['paths']):
  for old,new in zip(a['ports'],b['ports']):
   gap=abs(old['gap']-new['gap']);vertical=abs(old['relativeY']-new['relativeY'])
   checks=dict(edge=a['id']==b['id'],side=old['side']==new['side'],owner=old['owner']==new['owner'],
    nearest=new['nearest']['name']==new['owner'] and new['secondNearest']['distance']>new['nearest']['distance']+.5,
    gap=gap<=.0001,relativeY=vertical<=.000001,
    horizontalForward=new['tangent']['x']>0 and abs(new['tangent']['y'])<=.000001)
   records.append(dict(edge=a['id'],side=old['side'],owner=new['owner'],gapDelta=gap,relativeYDelta=vertical,
    gapDeltaPt=gap*max(before['physicalPtPerRootUnit'],after['physicalPtPerRootUnit']),checks=checks))
 return dict(passed=all(all(r['checks'].values()) for r in records),ports=records,
  maximumGapDelta=max(r['gapDelta'] for r in records),maximumRelativeYDelta=max(r['relativeYDelta'] for r in records))

def run():
 data=json.loads((WORK/'initial/results.json').read_text());rows={};controls={}
 folder=WORK/'port-controls';folder.mkdir(exist_ok=True)
 for engine in ['chromium','webkit']:
  with browser_session(engine=engine,strict=True) as(context,env,network):
   with clean_consumer(context,dist=ROOT/'dist',with_beautiful=False) as page:
    for key,row in data['cases'].items():
     if not key.startswith(engine+'-'):continue
     drawing=(WORK/'initial'/row['svgFile']).read_text();inp=data['inputs'][row['inputKey']]
     before=page.evaluate(PORTS,(WORK/'initial'/inp['svgFile']).read_text());after=page.evaluate(PORTS,drawing)
     comparison=compare_ports(before,after);rows[key]=dict(before=before,after=after,comparison=comparison)
     print(key,'side ports',comparison['passed'],comparison['maximumGapDelta'],comparison['maximumRelativeYDelta'],flush=True)
     if row['bodyPt']!=10:continue
     base_paint=page.evaluate(PAINT,drawing)
     for side,delta in [('start',.01),('end',-.01)]:
      changed=page.evaluate(MUTATE,dict(drawing=drawing,side=side,delta=delta));name=f'{engine}-{side}-gap-shift-001'
      path=folder/(name+'.svg');path.write_text(changed)
      ports=compare_ports(after,page.evaluate(PORTS,changed));mask=compare_parts(base_paint,page.evaluate(PAINT,changed))
      controls[name]=dict(svgFile=path.relative_to(WORK).as_posix(),svgSHA256=sha256(path.read_bytes()).hexdigest(),
       inputKey=key,mutation=dict(edge='LEDGER->REVIEW' if side=='start' else 'ACCOUNT->LEDGER',side=side,deltaSvgUnits=delta),portComparison=ports,maskComparison=mask,
       correctlyRejected=not ports['passed'] and not mask['passed'])
      print(name,'rejected',controls[name]['correctlyRejected'],flush=True)
      assert controls[name]['correctlyRejected']
   assert not network
 receipt=dict(kind='independent-four-band-side-port-observation',productionPolicyChanged=False,completeAcceptance=False,
  inputReceiptSHA256=sha256((WORK/'initial/results.json').read_bytes()).hexdigest(),portObserverSHA256=sha256(PORTS.encode()).hexdigest(),
  paintObserverSHA256=sha256(PAINT.encode()).hexdigest(),driverSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),cases=rows,negativeControls=controls)
 (WORK/'side-port-results.json').write_text(json.dumps(receipt,indent=2)+'\n')
 assert all(row['comparison']['passed'] for row in rows.values())
if __name__=='__main__':run()
