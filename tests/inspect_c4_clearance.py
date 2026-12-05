"""Verify C4 caption clearance from frame ink separately from label collisions."""

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_c4_caption_groups import MEASURE, same_caption_geometry, technology_words

CLEARANCE = r'''() => {
 const svg=document.querySelector('svg'),scale=svg.getScreenCTM().a;
 const frames=[...svg.querySelectorAll('g > rect[width]')].filter(r=>!r.closest('.c4-shape,defs')&&r.getAttribute('data-zg-role')!=='paper'&&getComputedStyle(r).stroke!=='none');
 const heads=frames.flatMap(r=>[...r.parentElement.querySelectorAll(':scope > text[x][y]')]);
 const links=[...svg.querySelectorAll('line[marker-end],path[marker-end],line[marker-start],path[marker-start]')].filter(r=>!r.closest('defs'));
 const rectGap=(a,b)=>Math.hypot(Math.max(a.left-b.right,b.left-a.right,0),Math.max(a.top-b.bottom,b.top-a.bottom,0));
 const frameEdges=frames.flatMap(r=>{
   const b=r.getBoundingClientRect();
   return [{left:b.left,right:b.right,top:b.top,bottom:b.top},
     {left:b.left,right:b.right,top:b.bottom,bottom:b.bottom},
     {left:b.left,right:b.left,top:b.top,bottom:b.bottom},
     {left:b.right,right:b.right,top:b.top,bottom:b.bottom}];
 });
 return links.flatMap((link,relation)=>{
   const out=[];
   for(let node=link.nextElementSibling;node;node=node.nextElementSibling){
     if(links.includes(node))break;
     if(node.tagName!=='text')continue;
     const box=node.getBoundingClientRect();
     out.push({relation,text:node.textContent.replace(/\s+/gu,''),
       frameGap:frameEdges.length?Math.min(...frameEdges.map(edge=>rectGap(box,edge)))/scale:null,
       headingGap:heads.length?Math.min(...heads.map(h=>rectGap(box,h.getBoundingClientRect())))/scale:null});
   }
   return out;
 });
}'''

HEADERS = r'''() => {
 const svg=document.querySelector('svg'),inverse=svg.getScreenCTM().inverse();
 const box=e=>{
   const b=e.getBoundingClientRect(),a=new DOMPoint(b.left,b.top).matrixTransform(inverse),z=new DOMPoint(b.right,b.bottom).matrixTransform(inverse);
   return {left:a.x,top:a.y,right:z.x,bottom:z.y};
 };
 const shapes=[...svg.querySelectorAll('.c4-shape')].map(e=>({text:e.textContent.replace(/\s+/gu,''),box:box(e)}));
 const frames=[...svg.querySelectorAll('g > rect[width]')].filter(r=>!r.closest('.c4-shape,defs')&&r.getAttribute('data-zg-role')!=='paper'&&getComputedStyle(r).stroke!=='none');
 const gap=(a,b)=>Math.hypot(Math.max(a.left-b.right,b.left-a.right,0),Math.max(a.top-b.bottom,b.top-a.bottom,0));
 return frames.flatMap(r=>[...r.parentElement.querySelectorAll(':scope > text[x][y]')].map(t=>({
   text:t.textContent.replace(/\s+/gu,''),box:box(t),
   contacts:shapes.map(s=>({node:s.text,gap:gap(box(t),s.box)})).filter(s=>s.gap<2-.001)
 })));
}'''


def run(args):
    names=['c4-authenticated-read','c4-regional-backup','c4-author-position',
           'c4-nested-boundaries','c4-reverse-relations','c4-bidirectional-stream','c4-directional-monitoring']
    sources={name:(ROOT/f'fixtures/paper-cases/{name}.mmd').read_text() for name in names}
    for name in ['c4-long-description','c4-search-containers','c4-zone-deployment']:
        sources[name]=(ROOT/f'fixtures/quality-cases/{name}.mmd').read_text()
    for path in sorted((ROOT/'fixtures/readability-cases').glob('c4-readable-*.mmd')):
        sources[path.stem]=path.read_text()
    args.output.mkdir(parents=True,exist_ok=True)
    cases={}; failures=[]; controls={}; negative={}; errors=[]
    with browser_session(engine=args.browser,strict=True) as (ctx,env,network):
      for version,dist in [('before',args.previous_dist),('after',args.dist)]:
       with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
        page.on('pageerror',lambda error: errors.append(str(error)))
        for name,source in sources.items():
         for paper in ['A4','A5']:
          key=f'{name}-{paper}'
          row=page.evaluate(MEASURE,{'source':source,'paper':paper,'fit':'auto'})
          svg=row.pop('svg',None)
          row['captionClearance']=page.evaluate(CLEARANCE) if svg else []
          row['boundaryHeaders']=page.evaluate(HEADERS) if svg else []
          cases.setdefault(key,{})[version]=row
          if version!='after':continue
          old=cases[key]['before']
          if not row['ok'] or not old['ok']:
            failures.append(f'{key}: render failure');continue
          checks=[
            (row['fits'] or not old['fits'],'previous successful paper still fits'),
            (row['sourcePreserved'] and row['text']==old['text'],'original source and all text'),
            (row['markers']==old['markers'] and row['shapes']==old['shapes'],'markers and shape count'),
            (len(row['groups'])==len(old['groups']),'relation count'),
            ([[c['text'] for c in g['captions']] for g in row['groups']]==[[c['text'] for c in g['captions']] for g in old['groups']],'caption association'),
            (all(a['owners']==b['owners'] and a['markerStart']==b['markerStart'] and a['markerEnd']==b['markerEnd'] for a,b in zip(row['groups'],old['groups'])),'endpoints and markers'),
            (all(g['relationContacts']==0 for g in row['groups']),'unrelated node crossings'),
            (all(not words or (len(g['captions'])>=2 and all(any(word in line for line in g['captions'][1]['lines']) for word in words)) for g,words in zip(row['groups'],technology_words(source))),'unbroken technology words'),
            (row['native']['smallestTextPt']>=8-.001,'minimum type'),
          ]
          if 'UpdateRelStyle' in source:
            checks.append((same_caption_geometry(old,row),'author fixed caption positions'))
          else:
            checks += [
              (all(c['frameGap'] is None or c['frameGap']>=3-.1 for c in row['captionClearance']),'caption frame clearance >= 3 SVG px'),
              (all(c['headingGap'] is None or c['headingGap']>=4-.1 for c in row['captionClearance']),'caption heading clearance >= 4 SVG px'),
              (all(c['contacts']==0 for g in row['groups'] for c in g['captions']),'caption avoids nodes'),
              (all(not h['contacts'] for h in row['boundaryHeaders']),'boundary title and stereotype avoid nodes'),
              (all(g['groupDistance']<=32 or (g['association'] and g['association']['endDistance']<=2 and g['association']['startDistance']<=5 and g['association']['nodeContacts']==0 and not g['association']['marker']) for g in row['groups']),'caption remains associated'),
            ]
          failures.extend(f'{key}: {message}' for ok,message in checks if not ok)
          if svg:
            (args.output/f'{key}-{args.browser}.svg').write_text(svg)
            page.locator('svg').screenshot(path=args.output/f'{key}-{args.browser}.png')
        for name in ['c4-authenticated-read','c4-directional-monitoring']:
         for paper in ['A4','A5']:
          key=f'{name}-fixed-{paper}'
          row=page.evaluate(MEASURE,{'source':sources[name],'paper':paper,'fit':'fixed'})
          row['boundaryHeaders']=page.evaluate(HEADERS)
          row.pop('svg',None)
          controls.setdefault(key,{})[version]=row
          if version=='after' and not same_caption_geometry(controls[key]['before'],row):failures.append(key+': fixed geometry changed')
          if version=='after' and controls[key]['before']['boundaryHeaders']!=row['boundaryHeaders']:failures.append(key+': fixed boundary headings changed')
        if version=='after':
         source=sources['c4-authenticated-read']
         for target in ['frame','heading']:
          page.evaluate(MEASURE,{'source':source,'paper':'A5','fit':'auto'})
          caption=page.evaluate(r'''kind=>{
           const svg=document.querySelector('svg');
           const frame=[...svg.querySelectorAll('g > rect[width]')].find(r=>!r.closest('.c4-shape,defs')&&r.getAttribute('data-zg-role')!=='paper'&&getComputedStyle(r).stroke!=='none');
           const link=[...svg.querySelectorAll('line[marker-end],path[marker-end]')].find(r=>!r.closest('defs'));
           let label=link.nextElementSibling;while(label&&label.tagName!=='text')label=label.nextElementSibling;
           const box=label.getBoundingClientRect(),matrix=label.getScreenCTM();
           const obstacle=kind==='frame'?frame:frame.parentElement.querySelector(':scope > text[x][y]');
           const b=obstacle.getBoundingClientRect();
           const dx=(b.left+5-box.left)/matrix.a,dy=(b.top-(kind==='frame'?box.height/2:0)-box.top)/matrix.d;
           label.setAttribute('transform',`translate(${dx} ${dy}) ${label.getAttribute('transform')??''}`);
           return label.textContent.replace(/\s+/gu,'');
          }''',target)
          measured=page.evaluate(CLEARANCE)
          item=next(v for v in measured if v['text']==caption)
          gap=item['frameGap' if target=='frame' else 'headingGap']
          negative[target]={'gap':gap,'detected':gap<.1}
          if gap>=.1:failures.append(f'negative control: {target} contact missed')
         page.evaluate(MEASURE,{'source':source,'paper':'A5','fit':'auto'})
         page.evaluate(r'''()=>{
          const svg=document.querySelector('svg'),shape=svg.querySelector('.c4-shape');
          const frame=[...svg.querySelectorAll('g > rect[width]')].find(r=>!r.closest('.c4-shape,defs')&&r.getAttribute('data-zg-role')!=='paper'&&getComputedStyle(r).stroke!=='none');
          const label=frame.parentElement.querySelector(':scope > text[x][y]'),b=shape.getBoundingClientRect(),a=label.getBoundingClientRect(),m=label.getScreenCTM();
          label.setAttribute('transform',`translate(${(b.left+2-a.left)/m.a} ${(b.top+2-a.top)/m.d}) ${label.getAttribute('transform')??''}`);
         }''')
         contacts=sum(len(h['contacts']) for h in page.evaluate(HEADERS))
         negative['headingNode']={'contacts':contacts,'detected':contacts>0}
         if not contacts:failures.append('negative control: heading/node contact missed')
      assert not network and not errors, (network,errors)
      record={'browser':env,'coreSHA256':hashlib.sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),
              'beforeSHA256':hashlib.sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest(),
              'sourceSHA256':{name:hashlib.sha256(source.encode()).hexdigest() for name,source in sources.items()},
              'cases':cases,'controls':controls,'negativeControls':negative,'failures':failures,'externalRequests':network,'pageErrors':errors}
      write_json(args.output/f'caption-clearance-{args.browser}.json',record)
      print(args.browser,len(cases),'C4 clearance:',failures)
      assert not failures,failures


if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
 p.add_argument('--dist',type=Path,default=ROOT/'dist')
 p.add_argument('--previous-dist',type=Path,required=True)
 p.add_argument('--output',type=Path,default=ROOT/'evidence/rc15/c4')
 run(p.parse_args())
