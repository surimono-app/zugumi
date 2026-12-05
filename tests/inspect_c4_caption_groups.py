"""Keep C4 relation captions associated with their own relation on small paper."""

import argparse
import hashlib
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json

MEASURE = r'''async ({source,paper,fit}) => {
  const began=performance.now();
  const result=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,
    paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP'],paperFit:fit});
  const renderMs=performance.now()-began;
  if(!result.ok) return {ok:false,diagnostics:result.diagnostics};
  document.body.innerHTML=result.svg;const svg=document.querySelector('svg');
  const links=[...svg.querySelectorAll('line[marker-end],path[marker-end],line[marker-start],path[marker-start]')].filter(l=>!l.closest('defs'));
  const shapes=[...svg.querySelectorAll('.c4-shape')].map(s=>s.getBoundingClientRect());
  const groups=links.map((line,index)=>{
    const matrix=line.getScreenCTM(),length=line.getTotalLength();
    const points=Array.from({length:129},(_,i)=>line.getPointAtLength(length*i/128).matrixTransform(matrix));
    const captions=[];
    for(let label=line.nextElementSibling;label;label=label.nextElementSibling){
      if(links.includes(label))break;
      if(label.tagName!=='text')continue;
      const box=label.getBoundingClientRect();
      const lt=new DOMPoint(box.left,box.top).matrixTransform(matrix.inverse()),rb=new DOMPoint(box.right,box.bottom).matrixTransform(matrix.inverse());
      const distance=Math.min(...points.map(p=>Math.hypot(Math.max(box.left-p.x,0,p.x-box.right),Math.max(box.top-p.y,0,p.y-box.bottom))))/matrix.a;
      const contacts=shapes.filter(s=>Math.min(s.right,box.right)-Math.max(s.left,box.left)>.5&&Math.min(s.bottom,box.bottom)-Math.max(s.top,box.top)>.5).length;
      captions.push({text:label.textContent.replace(/\s+/gu,''),lines:[...label.querySelectorAll('tspan')].map(t=>t.textContent),geometry:[lt.x,lt.y,rb.x,rb.y],distance,contacts,box:box.toJSON()});
    }
    const block={left:Math.min(...captions.map(c=>c.box.left)),right:Math.max(...captions.map(c=>c.box.right)),
      top:Math.min(...captions.map(c=>c.box.top)),bottom:Math.max(...captions.map(c=>c.box.bottom))};
    const distanceToBlock=p=>Math.hypot(Math.max(block.left-p.x,0,p.x-block.right),Math.max(block.top-p.y,0,p.y-block.bottom))/matrix.a;
    const groupDistance=Math.min(...points.map(distanceToBlock));
    const leader=svg.querySelector(`[data-zg-c4-caption-leader="${index}"]`);
    let association=null;
    if(leader){
      const lm=leader.getScreenCTM(),ll=leader.getTotalLength();
      const lp=Array.from({length:257},(_,i)=>leader.getPointAtLength(ll*i/256).matrixTransform(lm));
      association={
        endDistance:Math.min(...points.map(p=>Math.hypot(p.x-lp.at(-1).x,p.y-lp.at(-1).y)))/matrix.a,
        startDistance:distanceToBlock(lp[0]),
        nodeContacts:shapes.filter(s=>lp.some(p=>p.x>s.left+.1&&p.x<s.right-.1&&p.y>s.top+.1&&p.y<s.bottom-.1)).length,
        marker:leader.hasAttribute('marker-start')||leader.hasAttribute('marker-end'),
      };
    }
    const start=line.getPointAtLength(0),end=line.getPointAtLength(length);
    const owner=p=>shapes.map((box,index)=>({index,d:Math.hypot(Math.max(box.left-p.x,0,p.x-box.right),Math.max(box.top-p.y,0,p.y-box.bottom))})).sort((a,b)=>a.d-b.d)[0]?.index;
    const owners=[owner(points[0]),owner(points.at(-1))];
    const relationContacts=shapes.filter((box,i)=>!owners.includes(i)&&points.some(p=>p.x>box.left+.5&&p.x<box.right-.5&&p.y>box.top+.5&&p.y<box.bottom-.5)).length;
    return {captions,index,groupDistance,association,owners,relationContacts,
      stackGaps:captions.slice(1).map((c,i)=>(c.box.top-captions[i].box.bottom)/matrix.a),
      start:[start.x,start.y],end:[end.x,end.y],
      markerStart:line.getAttribute('marker-start')?.replace(/#[^)]+/,'#marker'),markerEnd:line.getAttribute('marker-end')?.replace(/#[^)]+/,'#marker')};
  });
  return {ok:true,fits:result.fits,sourcePreserved:result.source===source,groups,renderMs,
    text:[...svg.querySelectorAll('text')].filter(t=>!t.closest('defs')).map(t=>t.textContent.replace(/\s+/gu,'')).sort(),
    shapes:shapes.length,markers:[...svg.querySelectorAll('marker path')].map(p=>p.getAttribute('d')).sort(),
    native:result.nativeLayout,svg:result.svg};
}'''


def technology_words(source):
    words=[]
    for line in source.splitlines():
        if re.match(r'\s*(?:BiRel|Rel(?:Index|_\w+)?)\(',line):
            quoted=re.findall(r'"([^"]*)"',line)
            words.append(re.findall(r'[A-Za-z0-9][A-Za-z0-9._:+-]*',quoted[-1]) if len(quoted)>=2 else [])
    return words


def same_caption_geometry(before,after):
    return len(before['groups'])==len(after['groups']) and all(
        old['start']==new['start'] and old['end']==new['end'] and
        len(old['captions'])==len(new['captions']) and
        all(a['text']==b['text'] and a['lines']==b['lines'] and
            all(math.isclose(x,y,abs_tol=.01) for x,y in zip(a['geometry'],b['geometry']))
            for a,b in zip(old['captions'],new['captions']))
        for old,new in zip(before['groups'],after['groups']))


def run(args):
    sources={name:(ROOT/f'fixtures/quality-cases/{name}.mmd').read_text()
             for name in ['c4-long-description','c4-search-containers','c4-zone-deployment']}
    for name in ['c4-authenticated-read','c4-regional-backup','c4-author-position',
                 'c4-nested-boundaries','c4-reverse-relations','c4-bidirectional-stream','c4-directional-monitoring']:
        path=ROOT/f'fixtures/paper-cases/{name}.mmd'
        if path.exists(): sources[name]=path.read_text()
    cases={}
    controls={}
    failures=[]
    args.output.mkdir(parents=True,exist_ok=True)
    with browser_session(engine=args.browser,strict=True) as (ctx,env,network):
        for version,dist in [('before',args.previous_dist),('after',args.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                for name,source in sources.items():
                    for paper in ['A4','A5']:
                        key=f'{name}-{paper}'
                        row=page.evaluate(MEASURE,{'source':source,'paper':paper,'fit':'auto'})
                        svg=row.pop('svg',None)
                        cases.setdefault(key,{})[version]=row
                        if version=='after':
                            old=cases[key]['before']
                            if not row['ok'] or not old['ok']:
                                failures.append(f'{key}: renderer failed')
                                continue
                            for ok,message in [
                                (row['ok'] and row['fits'],'paper fit'),
                                (row['sourcePreserved'],'original source'),
                                (row['text']==old['text'],'all original text'),
                                (row['markers']==old['markers'],'marker forms'),
                                (row['shapes']==old['shapes'],'shape count'),
                                (len(row['groups'])==len(old['groups']),'relation count'),
                                ([[c['text'] for c in g['captions']] for g in row['groups']]==[[c['text'] for c in g['captions']] for g in old['groups']],'caption association'),
                                ('UpdateRelStyle' in source or all(c['contacts']==0 for g in row['groups'] for c in g['captions']),'caption inside node'),
                                ('UpdateRelStyle' in source or all(g['groupDistance']<=32 or (g['association'] and g['association']['endDistance']<=2 and g['association']['startDistance']<=5 and g['association']['nodeContacts']==0 and not g['association']['marker']) for g in row['groups']),'caption near own relation or explicit leader'),
                                ('UpdateRelStyle' in source or all(all(-.1<=gap<=5 for gap in g['stackGaps']) for g in row['groups']),'caption and technology form one block'),
                                (all(a['owners']==b['owners'] and a['markerStart']==b['markerStart'] and a['markerEnd']==b['markerEnd'] for a,b in zip(row['groups'],old['groups'])),'original relation endpoint owners and markers'),
                                (all(g['relationContacts']==0 for g in row['groups']),'relations avoid intervening nodes'),
                                (all(not words or (len(g['captions'])>=2 and all(any(word in line for line in g['captions'][1]['lines']) for word in words)) for g,words in zip(row['groups'],technology_words(source))),'technology words remain whole'),
                                (row['native']['smallestTextPt']>=8-.001,'minimum type'),
                                ('UpdateRelStyle' not in source or same_caption_geometry(old,row),'author caption position and wrapping'),
                            ]:
                                if not ok:failures.append(f'{key}: {message}')
                            if svg:
                                (args.output/f'{key}-{args.browser}.svg').write_text(svg)
                                page.locator('svg').screenshot(path=args.output/f'{key}-{args.browser}.png')
                for paper in ['A4','A5']:
                    row=page.evaluate(MEASURE,{'source':sources['c4-long-description'],'paper':paper,'fit':'fixed'})
                    row.pop('svg',None)
                    key=f'c4-long-description-fixed-{paper}'
                    controls.setdefault(key,{})[version]=row
                    if version=='after' and (not same_caption_geometry(controls[key]['before'],row) or any(g['association'] for g in row['groups']) or row['native']['considered']!=1):
                        failures.append(f'{key}: fixed keeps native caption positions and relation ends')
        assert not network
        record={'browser':env,'coreSHA256':hashlib.sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),
                'beforeSHA256':hashlib.sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest(),'cases':cases,'controls':controls,'failures':failures}
        write_json(args.output/f'caption-groups-{args.browser}.json',record)
        print(args.browser,len(cases),'C4 caption groups:',failures)
        assert not failures,failures


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--previous-dist',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'evidence/rc14/c4')
    run(parser.parse_args())
