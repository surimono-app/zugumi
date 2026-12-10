"""Independent analytic clearance and boundary-aware marker observations."""
from pathlib import Path
from hashlib import sha256
import json,math,sys
ROOT=Path('/tmp/zugumi-er-20261210');WORK=Path('/tmp/zugumi-four-staggered-exploration-20261210')
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'tests')]
from browser_env import browser_session,clean_consumer
PAINT=(WORK/'paint-boundary-audit.js').read_text()

def box_from_xywh(b):return {'left':b['x'],'top':b['y'],'right':b['x']+b['width'],'bottom':b['y']+b['height']}
def expanded(b,p):return {k:v+(p if k in ['right','bottom'] else -p) for k,v in b.items() if k in ['left','right','top','bottom']}
def xy(x,y):return {'x':x,'y':y}
def rect_segments(b):
 ps=[xy(b['left'],b['top']),xy(b['right'],b['top']),xy(b['right'],b['bottom']),xy(b['left'],b['bottom'])]
 return list(zip(ps,ps[1:]+ps[:1]))
def point_distance(p,a,b):
 vx=b['x']-a['x'];vy=b['y']-a['y'];q=vx*vx+vy*vy
 t=0 if q==0 else max(0,min(1,((p['x']-a['x'])*vx+(p['y']-a['y'])*vy)/q))
 return math.hypot(p['x']-a['x']-t*vx,p['y']-a['y']-t*vy)
def segments_distance(a,b,c,d):
 # The tested paths and rectangle sides are exactly axis-aligned.
 if abs(a['x']-b['x'])<1e-6 and abs(c['y']-d['y'])<1e-6:
  if min(c['x'],d['x'])<=a['x']<=max(c['x'],d['x']) and min(a['y'],b['y'])<=c['y']<=max(a['y'],b['y']):return 0
 if abs(a['y']-b['y'])<1e-6 and abs(c['x']-d['x'])<1e-6:
  if min(a['x'],b['x'])<=c['x']<=max(a['x'],b['x']) and min(c['y'],d['y'])<=a['y']<=max(c['y'],d['y']):return 0
 return min(point_distance(a,c,d),point_distance(b,c,d),point_distance(c,a,b),point_distance(d,a,b))
def segment_rect(a,b,box):
 if any(box['left']<=p['x']<=box['right'] and box['top']<=p['y']<=box['bottom'] for p in [a,b]):return 0
 return min(segments_distance(a,b,c,d) for c,d in rect_segments(box))
def boxes_distance(a,b):
 return math.hypot(max(a['left']-b['right'],b['left']-a['right'],0),max(a['top']-b['bottom'],b['top']-a['bottom'],0))
def minimum(items):
 return min(items,key=lambda v:v['distancePt'])
def clearance(row):
 factor=.75*row['scale'];geo=row['geometry'];paths=geo['paths']
 segs=[dict(edge=path['id'],index=i,a=a,b=b,stroke=path['stroke']) for path in paths for i,(a,b) in enumerate(zip(path['points'],path['points'][1:]))]
 tables={t['name']:expanded(t,t['stroke']/2) for t in geo['nodes']}
 captions=[dict(id=i,text=c['text'],box=box_from_xywh(c['box'])) for i,c in enumerate(row['tablesObservation']['captions'])]
 markers=[dict(edge=m['edgeId'],side=m['side'],box=box_from_xywh(part['box']),index=i) for m in row['visibility']['markers'] for i,part in enumerate(m['parts'])]
 viewport=box_from_xywh(geo['viewBox'])
 all_ink=[*tables.values(),*[c['box'] for c in captions],*[m['box'] for m in markers]]
 all_ink.extend(expanded(dict(left=min(s['a']['x'],s['b']['x']),right=max(s['a']['x'],s['b']['x']),top=min(s['a']['y'],s['b']['y']),bottom=max(s['a']['y'],s['b']['y'])),s['stroke']/2) for s in segs)
 outside=min(min(b['left']-viewport['left'],b['top']-viewport['top'],viewport['right']-b['right'],viewport['bottom']-b['bottom'])*factor for b in all_ink)
 result={'outsideInkPt':outside}
 result['routePair']=minimum([dict(edges=[s['edge'],t['edge']],segments=[s['index'],t['index']],distancePt=(segments_distance(s['a'],s['b'],t['a'],t['b'])-(s['stroke']+t['stroke'])/2)*factor) for i,s in enumerate(segs) for t in segs[i+1:] if s['edge']!=t['edge']])
 result['captionToRoute']=minimum([dict(caption=c['id'],edge=s['edge'],segment=s['index'],distancePt=(segment_rect(s['a'],s['b'],c['box'])-s['stroke']/2)*factor) for c in captions for s in segs])
 result['captionToTable']=minimum([dict(caption=c['id'],table=name,distancePt=boxes_distance(c['box'],b)*factor) for c in captions for name,b in tables.items()])
 result['captionToMarker']=minimum([dict(caption=c['id'],edge=m['edge'],side=m['side'],part=m['index'],distancePt=boxes_distance(c['box'],m['box'])*factor) for c in captions for m in markers])
 result['markerToUnrelatedRoute']=minimum([dict(markerEdge=m['edge'],side=m['side'],part=m['index'],otherEdge=s['edge'],segment=s['index'],distancePt=(segment_rect(s['a'],s['b'],m['box'])-s['stroke']/2)*factor) for m in markers for s in segs if m['edge']!=s['edge'] or s['index'] not in [0,4]])
 result['markerPair']=minimum([dict(edges=[m['edge'],n['edge']],distancePt=boxes_distance(m['box'],n['box'])*factor) for i,m in enumerate(markers) for n in markers[i+1:] if m['edge']!=n['edge']])
 result['tablePair']=minimum([dict(tables=[a,b],distancePt=boxes_distance(tables[a],tables[b])*factor) for i,a in enumerate(tables) for b in list(tables)[i+1:]])
 result['allAtLeast2Pt']=all(v>=1.98 if isinstance(v,(float,int)) else v['distancePt']>=1.98 for k,v in result.items() if k!='allAtLeast2Pt')
 return result

def compare_parts(before,after):
 result=[]
 for a,b in zip(before['parts'],after['parts']):
  values={field:a[field]==b[field] for field in ['edge','side','part','sourceOwner','samples','boundarySamples','stableVisible','stableOwnOccluded','stableVisibleSamples','stableOwnOccludedSamples']}
  aa=a['ownedMaskClip'];bb=b['ownedMaskClip']
  delta=max(abs(aa[k]-bb[k]) for k in aa) if aa is not None and bb is not None else 0 if aa is bb else None
  scale=max(a['rootUnitsPerMarkerUnit'],b['rootUnitsPerMarkerUnit'])
  root_delta=None if delta is None else delta*scale
  values['maskClipWithin1e4']=root_delta is not None and root_delta<=.0001
  boundary=lambda p:{f"{v['x']},{v['y']}" for v in p['boundarySamples']}
  differences=(set(a['visibleSamples'])^set(b['visibleSamples'])) | (set(a['ownOccludedSamples'])^set(b['ownOccludedSamples']))
  values['allDifferencesInBothBoundaryBands']=differences <= boundary(a) & boundary(b)
  result.append(dict(edge=a['edge'],side=a['side'],part=a['part'],checks=values,maxMaskClipDelta=delta,
   beforeRawVisible=a['visible'],afterRawVisible=b['visible'],boundarySamples=a['boundarySamples'],
   differenceSamples=sorted(differences),maxMaskClipRootDelta=root_delta,maxMaskClipDeltaPt=root_delta*max(a['physicalPtPerRootUnit'],b['physicalPtPerRootUnit']) if root_delta is not None else None,
   stableVisible=a['stableVisible'],stableOwnOccluded=a['stableOwnOccluded']))
 return dict(passed=all(all(p['checks'].values()) for p in result),parts=result,maxMaskClipDelta=max(p['maxMaskClipDelta'] or 0 for p in result))

def run():
 source=WORK/'initial/results.json';data=json.loads(source.read_text());out={}
 for engine in ['chromium','webkit']:
  with browser_session(engine=engine,strict=True) as(context,env,network):
   with clean_consumer(context,dist=ROOT/'dist',with_beautiful=False) as page:
    for key,row in data['cases'].items():
     if not key.startswith(engine+'-'):continue
     inp=data['inputs'][row['inputKey']]
     before=page.evaluate(PAINT,(source.parent/inp['svgFile']).read_text())
     after=page.evaluate(PAINT,(source.parent/row['svgFile']).read_text())
     compared=compare_parts(before,after);measured=clearance(row)
     out[key]=dict(before=before,after=after,comparison=compared,clearance=measured)
     print(json.dumps({'case':key,'markerBoundaryPassed':compared['passed'],'maxMaskClipDelta':compared['maxMaskClipDelta'],
      'clearance':measured}),flush=True)
   assert not network
 receipt=dict(kind='independent-four-band-marker-boundary-and-clearance-observation',productionPolicyChanged=False,
  inputReceiptSHA256=sha256(source.read_bytes()).hexdigest(),observerSHA256=sha256(PAINT.encode()).hexdigest(),
  scriptSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),epsilonSvgUnits=.0001,cases=out)
 (WORK/'initial/ink-boundary-and-clearance.json').write_text(json.dumps(receipt,indent=2)+'\n')
if __name__=='__main__':run()
