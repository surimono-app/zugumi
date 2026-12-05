"""C4 relation captions remain near their own line and clear of node borders."""
import argparse,hashlib,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json
from inspect_c4_caption_groups import MEASURE as GROUP_MEASURE

# Keep the per-text distance and independently inspect the group leader. A
# complete caption can be farther from its relation when an unmarked leader
# identifies that relation without traversing an unrelated component.
MEASURE = 'async args=>{const r=await (' + GROUP_MEASURE.replace(
    'native:result.nativeLayout', 'diagnostics:result.diagnostics,native:result.nativeLayout'
) + ''')( {...args,fit:'auto'} );return {...r,source:r.sourcePreserved,
 captions:r.groups.flatMap(g=>g.captions.map(c=>({...c,groupDistance:g.groupDistance,association:g.association}))) };}'''

def linked(caption):
 leader=caption['association']
 return bool(leader and leader['endDistance']<=2 and leader['startDistance']<=5 and leader['nodeContacts']==0 and not leader['marker'])
def run(args):
 records={};args.output.mkdir(parents=True,exist_ok=True)
 with browser_session(engine=args.browser,strict=False) as (ctx,env,network):
  for version,dist in [('before',args.previous_dist),('after',args.dist)]:
   with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
    for name in ['c4-search-containers','c4-long-description']:
     for paper in ['A4','A5']:
      row=page.evaluate(MEASURE,{'source':(ROOT/f'fixtures/quality-cases/{name}.mmd').read_text(),'paper':paper});svg=row.pop('svg');key=f'{name}-{paper}';records.setdefault(key,{})[version]=row
      if version=='after':
       old=records[key]['before'];assert row['fits'] and row['source'],(key,row)
       assert row['text']==old['text'] and row['markers']==old['markers'],(key,'semantics')
       assert [c['text'] for c in row['captions']]==[c['text'] for c in old['captions']],(key,'relation association')
       assert all(c['contacts']==0 for c in row['captions']),(key,row['captions'])
       limit=24 if name=='c4-search-containers' else max(24,max(c['distance'] for c in old['captions']))
       assert all(c['distance']<=limit+.1 or linked(c) for c in row['captions']),(key,row['captions'])
       assert row['native']['smallestTextPt']>=8-.001
       if name=='c4-search-containers':
        (args.output/f'{name}-{paper}-{args.browser}.svg').write_text(svg);page.locator('svg').screenshot(path=args.output/f'{name}-{paper}-{args.browser}.png')
  assert not network
  write_json(args.output/f'c4-relation-labels-{args.browser}.json',{'browser':env[args.browser],'environment':env,'coreSHA256':hashlib.sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),'beforeSHA256':hashlib.sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest(),'cases':records,'externalRequests':network})
  print(args.browser,len(records),'C4 relation-caption cases passed')
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=['chromium','webkit'],default='chromium');p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True);p.add_argument('--output',type=Path,default=ROOT/'evidence/rc13/c4');run(p.parse_args())
