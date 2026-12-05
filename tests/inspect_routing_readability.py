"""Compare flowchart ports and routes against authored meaning and actual SVG paint.

The common SVG probe supplies ink/marker hit tests. The measurements below are
independent of the routing implementation: they inspect the returned polylines,
then verify their serialized SVG paths and the final physical typography.
"""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json

FOLDER = ROOT / 'fixtures/routing-readability-cases'
BASE_PROBE = (ROOT / 'scripts/inspect_route_manuscript.js').read_text()
EPS = .003

SVG_PROBE = r'''async svgText => {
 document.body.innerHTML=svgText;
 await document.fonts.ready;
 const svg=document.querySelector('svg');
 const texts=[...svg.querySelectorAll('text')].filter(n=>!n.closest('defs')&&n.getBBox().width>0);
 const glyphs=[...svg.querySelectorAll('text,tspan')].filter(n=>!n.closest('defs')&&[...n.childNodes].some(c=>c.nodeType===3&&c.textContent.trim())&&n.getBBox().width>0);
 const pt=n=>{const m=n.getScreenCTM();return parseFloat(getComputedStyle(n).fontSize)*Math.hypot(m.c,m.d)*.75};
 const typeByRole={};for(const n of glyphs){const role=n.closest('[data-zg-role]')?.getAttribute('data-zg-role')??'other';typeByRole[role]=Math.min(typeByRole[role]??Infinity,pt(n))}
 const ids=new Set([svg.id,...[...svg.querySelectorAll('[id]')].map(n=>n.id)]),broken=[];
 const markerType=id=>{if(!id)return 'none';const shape=svg.getElementById(id)?.firstElementChild;return !shape?'missing':shape.tagName==='circle'?'arrow_circle':shape.getAttribute('d')?.trim().endsWith('Z')?'arrow_point':'arrow_cross'};
 const outsideEdges=[],viewBox=svg.viewBox.baseVal;
 const edges=[...svg.querySelectorAll('[data-edge]')].map(group=>{
  const p=group.querySelector('[data-zg-rule="edge"]');
  const marker=start=>{const value=p.getAttribute(start?'marker-start':'marker-end');if(!value)return null;const id=value.match(/#([^)]*)/)?.[1];if(!ids.has(id))broken.push(id);return id};
  const startMarker=marker(true),endMarker=marker(false);
  const strokeWidth=parseFloat(getComputedStyle(p).strokeWidth),b=p.getBBox(),h=strokeWidth/2;
  const bounds={x:b.x-h,y:b.y-h,width:b.width+2*h,height:b.height+2*h};
  if(bounds.x<viewBox.x-.01||bounds.y<viewBox.y-.01||bounds.x+bounds.width>viewBox.x+viewBox.width+.01||bounds.y+bounds.height>viewBox.y+viewBox.height+.01)outsideEdges.push(group.getAttribute('data-edge'));
  return {id:group.getAttribute('data-edge'),path:p.getAttribute('d'),dash:p.getAttribute('stroke-dasharray'),strokeWidth,bounds,startMarker,endMarker,startMarkerType:markerType(startMarker),endMarkerType:markerType(endMarker)};
 });
 const frame=svg.getBoundingClientRect();
 const outside=glyphs.filter(n=>{const b=n.getBoundingClientRect();return Math.max(frame.left-b.left,b.right-frame.right,frame.top-b.top,b.bottom-frame.bottom)>1}).map(n=>n.textContent);
 const nodePaint=[...svg.querySelectorAll('[data-node]')].map(n=>{const s=n.querySelector('[data-zg-rule="node"]'),p=getComputedStyle(s);return {id:n.getAttribute('data-node'),tag:s.tagName,strokeWidth:parseFloat(p.strokeWidth),stroke:p.stroke,fill:p.fill}}).sort((a,b)=>a.id.localeCompare(b.id));
 return {text:texts.map(n=>n.textContent.replace(/\s/gu,'')).filter(Boolean).sort(),minTextPt:Math.min(...glyphs.map(pt)),typeByRole,fontFamilies:[...new Set(glyphs.map(n=>getComputedStyle(n).fontFamily))].sort(),edges,broken,outside,outsideEdges,viewBox:[viewBox.x,viewBox.y,viewBox.width,viewBox.height],nodePaint,shapeCount:svg.querySelectorAll('[data-node]').length};
}'''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def original_specs():
    sources = [
        ('request-path', 'system-design', '購入リクエストの境界',
         {'client':'購入画面','edge':'受付','order':'注文API','save':'注文と通知予定を保存','done':'受付完了','worker':'配送ワーカー','notify':'発送通知'},
         [('client','edge',''),('edge','order',''),('order','save',''),('save','done',''),('save','worker','通知予定を取得'),('worker','notify','')],
         [('save','done'),('save','worker'),('worker','notify')], []),
        ('japanese-review-labels', 'quality-cases', '長い日本語の工程名を折り返す',
         {'audit':'既存の取引を照合して差分を確認','review':'差異の原因を説明できる','pilot':'一部の組織に新版を適用','inspect':'対象期間と更新履歴を再調査','observe':'問い合わせと失敗率を継続観測','final':'すべての組織へ切替を確定'},
         [('audit','review',''),('review','pilot','説明できる'),('review','inspect','追加の調査が必要'),('inspect','audit',''),('pilot','observe',''),('observe','final','')],
         [('observe','final')], [('inspect','audit','TB')]),
    ]
    rows=[]
    for name,folder,title,labels,edges,straight,returns in sources:
        rows.append({'id':name,'title':title,'type':'flowchart','direction':'TB','anchors':list(labels.values()),'nodeLabels':labels,
                     'nodeShapes':{id_:('diamond' if id_=='review' else 'rect') for id_ in labels},'parents':{},
                     'edges':[[a,b,'none','arrow_point',label] for a,b,label in edges],
                     'edgeStrokes':['dotted' if name=='request-path' and a=='save' and b=='worker' else 'normal' for a,b,_ in edges],
                     'heavy':{},'routing':{'straightEdges':[list(p) for p in straight],'returnExits':[{'start':a,'end':b,'direction':d} for a,b,d in returns],'requireFold':False,'scope':'reported'},
                     'path':f'fixtures/{folder}/{name}.mmd','allowPaperOverflow':[]})
    return rows


def documents():
    rows=original_specs()
    for row in json.loads((FOLDER/'manifest.json').read_text())['cases']:
        rows.append({**row,'path':f'fixtures/routing-readability-cases/{row["id"]}.mmd'})
    return rows


def conditions(specs=None):
    """Return the exact manuscript, paper and public-API options inventory.

    The extra eight rows reproduce the explicit automatic and two-lane UI
    choices for the two reported sources. They are conditions of the original
    source, not additional manuscripts in the gallery.
    """
    result=[]
    for spec in documents() if specs is None else specs:
        for paper in ('A4','A5'):
            result.append({'key':spec['id']+'-'+paper,'spec':spec,'paper':paper,
                           'options':{},'requiredDiagnostics':[],'forbidFold':False})
            if spec['id'] in ('request-path','japanese-review-labels'):
                for label,options in (
                    ('ui-auto',{'mode':'view','paperFit':'auto','paperFold':'auto','paperFoldStyle':'return'}),
                    ('ui-lanes2',{'mode':'view','paperFit':'auto','paperFold':'branches','paperFoldLanes':2,'paperFoldStyle':'return'}),
                ):
                    result.append({'key':spec['id']+'-'+paper+'-'+label,'spec':spec,'paper':paper,
                                   'options':options,
                                   'requiredDiagnostics':['paper-fold-unavailable'] if label=='ui-lanes2' else [],
                                   'forbidFold':label=='ui-lanes2'})
    return result


def vector_side(a,b):
    dx,dy=b['x']-a['x'],b['y']-a['y']
    if abs(dx)<EPS and abs(dy)<EPS:return 'zero'
    if abs(dx)>EPS and abs(dy)>EPS:return 'diagonal'
    if abs(dx)>EPS:return 'right' if dx>0 else 'left'
    return 'bottom' if dy>0 else 'top'


def length(a,b):
    return math.hypot(b['x']-a['x'],b['y']-a['y'])


def route_metrics(layout,spec):
    nodes={n['id']:n for n in layout['nodes']}
    direction=spec['direction']
    cross='x' if direction in ('TB','BT') else 'y'
    marker=layout['markerSize']
    focused={tuple(p) for p in spec['routing']['straightEdges']}
    returns={(r['start'],r['end']):r['direction'] for r in spec['routing']['returnExits']}
    safe_fallbacks={(r['start'],r['end']):r for r in spec['routing'].get('safeFallbackEdges',[])}
    rows=[]
    for edge in layout['edges']:
        points=edge['points'];n=nodes[edge['start']];t=nodes[edge['end']]
        lengths=[length(a,b) for a,b in zip(points,points[1:])]
        sides=[vector_side(a,b) for a,b in zip(points,points[1:])]
        moving_sides=[side for side in sides if side!='zero']
        bends=sum(a!=b for a,b in zip(moving_sides,moving_sides[1:]))
        pair=(edge['start'],edge['end'])
        cross_size='width' if cross=='x' else 'height'
        inset=max(n['paint']['strokeWidth']/2,t['paint']['strokeWidth']/2,marker/2)
        overlap=min(n[cross]+n[cross_size]-inset,t[cross]+t[cross_size]-inset)-max(n[cross]+inset,t[cross]+inset)
        # A jog is a short cross-axis leg between two parallel main-axis legs.
        # This measures visible complexity; it does not assert all such bends are unnecessary.
        main_sides={'top','bottom'} if cross=='x' else {'left','right'}
        jogs=[]
        for i in range(1,len(sides)-1):
            if sides[i-1] in main_sides and sides[i+1] in main_sides and sides[i] not in main_sides and lengths[i] <= max(marker*3,12.01):
                jogs.append({'segment':i+1,'lengthPx':lengths[i]})
        row={'id':edge['id'],'start':edge['start'],'end':edge['end'],'bends':bends,'lengthPx':sum(lengths),'shortestSegmentPx':min(lengths),'microJogs':jogs,'exitSide':sides[0],'entrySide':{'top':'bottom','bottom':'top','left':'right','right':'left'}.get(sides[-1],sides[-1]),'straight':len(set(moving_sides))==1,'usableCrossOverlapPx':overlap,'focusedStraight':pair in focused}
        if pair in returns:
            row['requiredExitSide']={'TB':'bottom','BT':'top','LR':'right','RL':'left'}[returns[pair]]
            row['returnExitCorrect']=row['exitSide']==row['requiredExitSide']
            row['returnExitRequired']=pair not in safe_fallbacks
            if pair in safe_fallbacks:
                half=n['paint']['strokeWidth']/2
                row['expectedSafeFallback']=True
                row['retainedExitCorrect']=row['exitSide']==safe_fallbacks[pair]['preserveExitSide']
                row['availableDepartureMarginPx']={'left':n['x']-half,'right':layout['width']-n['x']-n['width']-half,'top':n['y']-half,'bottom':layout['height']-n['y']-n['height']-half}[row['requiredExitSide']]
                row['existingDepartureLeadPx']=lengths[0]
        rows.append(row)
    return {'bends':sum(e['bends'] for e in rows),'microJogs':sum(len(e['microJogs']) for e in rows),'edgeMetrics':rows,'focusedStraightCount':sum(e['focusedStraight'] and e['straight'] for e in rows),'requiredStraightCount':len(focused),'returnExitCount':sum(e.get('returnExitCorrect',False) and e.get('returnExitRequired',False) for e in rows),'requiredReturnExitCount':len(returns)-len(safe_fallbacks),'safeFallbackCount':len(safe_fallbacks)}


def check_row(row,spec,*,expect_improvement):
    failures=[]
    if not row['ok']:
        return ['render did not return a layout']
    layout=row['layout'];actual=row['svgAudit']
    if not row.get('sourcePreserved'):failures.append('authored source changed')
    if row['issues']:failures.append('paint/route findings: '+str(row['issues']))
    if not row['fits'] and row['paper'] not in spec.get('allowPaperOverflow',[]):failures.append('paper overflow')
    nodes={n['id']:n for n in layout['nodes']}
    if set(nodes)!=set(spec['nodeLabels']):failures.append('node identity changed')
    for id_,expected in spec['nodeShapes'].items():
        if nodes.get(id_,{}).get('shape')!=expected:failures.append('node shape changed: '+id_)
    paint={n['id']:n for n in actual['nodePaint']}
    for id_,width in spec['heavy'].items():
        if abs(nodes[id_]['paint']['strokeWidth']-width)>.001 or abs(paint[id_]['strokeWidth']-width)>.001:failures.append('authored local outline changed: '+id_)
    if [e['stroke'] for e in layout['edges']]!=spec['edgeStrokes']:failures.append('edge stroke changed')
    if len(actual['edges'])!=len(layout['edges']) or actual['shapeCount']!=len(nodes):failures.append('SVG semantic counts')
    if actual['broken'] or actual['outside']:failures.append('SVG broken refs/outside text')
    if actual['outsideEdges']:failures.append('SVG route ink outside viewport')
    text=''.join(actual['text'])
    if any(re.sub(r'\s+','',anchor) not in text for anchor in spec['anchors']):failures.append('SVG missing manuscript text')
    if actual['minTextPt']<7.49:failures.append('minimum physical type')
    svg_edges={e['id']:e for e in actual['edges']}
    for edge in layout['edges']:
        saved=svg_edges.get(edge['id'])
        if saved is None:continue
        if saved['startMarkerType']!=edge['arrowStart'] or saved['endMarkerType']!=edge['arrowEnd']:failures.append('SVG marker meaning: '+edge['id'])
        if (saved['dash'] not in (None,'','none'))!=(edge['stroke']=='dotted'):failures.append('SVG dashed meaning: '+edge['id'])
        # The default finish serializes orthogonal M/L paths to three decimals.
        tokens=re.findall(r'-?(?:\d*\.\d+|\d+)(?:e[-+]?\d+)?',saved['path'],re.I)
        expected=[v for p in edge['points'] for v in (p['x'],p['y'])]
        if len(tokens)!=len(expected) or any(abs(float(a)-b)>.0011 for a,b in zip(tokens,expected)):failures.append('SVG path differs from inspected polyline: '+edge['id'])
    if spec['routing'].get('requireFold') and not layout.get('fold'):failures.append('authored folding not applied')
    if expect_improvement:
        metrics=row['metrics']
        if metrics['focusedStraightCount']!=metrics['requiredStraightCount']:failures.append('avoidable bends remain on required straight edges')
        if metrics['returnExitCount']!=metrics['requiredReturnExitCount']:failures.append('return leaves through the wrong face')
        for edge in metrics['edgeMetrics']:
            if edge.get('expectedSafeFallback'):
                if not edge['retainedExitCorrect']:failures.append('safe fallback exit changed: '+edge['id'])
                if edge['availableDepartureMarginPx']>=edge['existingDepartureLeadPx']:failures.append('safe fallback no longer has the documented margin constraint: '+edge['id'])
    return failures


def measure(page,spec,paper,options=None):
    page.evaluate('()=>{document.body.innerHTML=""}')
    request={**spec,'source':(ROOT/spec['path']).read_text(),'labels':spec['nodeLabels'],'paper':paper,'theme':'sumikei','inspectLayout':True,'inspectOutput':True,**(options or {})}
    row=page.evaluate(BASE_PROBE,request)
    row['paper']=paper
    if not row['ok']:return row,None
    svg=row.pop('svg')
    row['svgAudit']=page.evaluate(SVG_PROBE,svg)
    row['metrics']=route_metrics(row['layout'],spec)
    row['svgSHA256']=sha256(svg.encode()).hexdigest()
    return row,svg


def negative_controls(cases,specs):
    result={}
    source=cases['request-path-A5']['after']
    if source['ok']:
        damaged=deepcopy(source);edge=next(e for e in damaged['layout']['edges'] if (e['start'],e['end'])==('worker','notify'))
        p=edge['points'];first,last=p[0],p[-1];mid=(first['y']+last['y'])/2
        edge['points']=[first,{'x':first['x'],'y':mid-2},{'x':first['x']+4,'y':mid-2},{'x':first['x']+4,'y':mid+2},{'x':last['x'],'y':mid+2},last]
        damaged['metrics']=route_metrics(damaged['layout'],specs['request-path'])
        failures=check_row(damaged,specs['request-path'],expect_improvement=True)
        result['insertedJog']={'detected':any('avoidable bends' in e for e in failures),'failures':failures,'metrics':damaged['metrics']}
    source=cases['japanese-review-labels-A5']['after']
    if source['ok']:
        damaged=deepcopy(source);edge=next(e for e in damaged['layout']['edges'] if (e['start'],e['end'])==('inspect','audit'))
        p=edge['points'];p[1]={'x':p[0]['x']+8,'y':p[0]['y']}
        damaged['metrics']=route_metrics(damaged['layout'],specs['japanese-review-labels'])
        failures=check_row(damaged,specs['japanese-review-labels'],expect_improvement=True)
        result['wrongReturnExit']={'detected':any('wrong face' in e for e in failures),'failures':failures,'metrics':damaged['metrics']}
    source=cases['request-path-A5']['after']
    if source['ok']:
        damaged=deepcopy(source)
        damaged['svgAudit']['edges'][0]['endMarkerType']='arrow_cross'
        failures=check_row(damaged,specs['request-path'],expect_improvement=True)
        result['wrongDrawnMarker']={'detected':any('SVG marker meaning' in e for e in failures),'failures':failures}
    return result


def run(args):
    all_specs=documents();specs=[s for s in all_specs if not args.only or s['id'] in args.only]
    if args.only and set(args.only)!={s['id'] for s in specs}:raise ValueError('Unknown source selection')
    inventory=conditions(specs)
    paths={'before':args.previous_dist,'after':args.dist}
    hashes={v:digest(p/'zugumi.js') for v,p in paths.items()}
    args.output.mkdir(parents=True,exist_ok=True)
    cases={};failures=[];errors=[]
    with browser_session(engine=args.browser,strict=True) as (ctx,env,network):
        for phase in ('before',) if args.baseline_only else ('before','after'):
            with clean_consumer(ctx,dist=paths[phase],with_beautiful=False) as page:
                page.on('pageerror',lambda e:errors.append(str(e)))
                for condition in inventory:
                    spec=condition['spec'];paper=condition['paper'];key=condition['key']
                    row,svg=measure(page,spec,paper,condition['options'])
                    record=cases.setdefault(key,{**condition,'sourceSHA256':digest(ROOT/spec['path'])})
                    record[phase]=row
                    problems=check_row(row,spec,expect_improvement=phase=='after')
                    if any(code not in row['diagnostics'] for code in condition['requiredDiagnostics']):problems.append('expected manual-fold diagnostic missing')
                    if condition['forbidFold'] and row.get('layout',{}).get('fold'):problems.append('manual-fold fallback unexpectedly folded')
                    row['findings']=problems
                    if phase=='after':failures.extend(key+': '+p for p in problems)
                    if svg and args.artwork:
                        name=f'{key}-{phase}-{args.browser}'
                        (args.output/(name+'.svg')).write_text(svg)
                        page.locator('svg').screenshot(path=str(args.output/(name+'.png')))
                        row['svgFile']=name+'.svg'
                        row['pngFile']=name+'.png'
                    print(args.browser,phase,key,flush=True)
        if not args.baseline_only:
            for key,pair in cases.items():
                a,b=pair['before'],pair['after']
                if a['ok'] and b['ok']:
                    if a['fits'] and not b['fits']:failures.append(key+': previously fitting source now overflows')
                    old_type=a['svgAudit']['typeByRole'];new_type=b['svgAudit']['typeByRole']
                    smaller=b['svgAudit']['minTextPt']+0.01<a['svgAudit']['minTextPt']
                    normal_size=old_type.get('node',0)>9.01 and new_type.get('node',0)>=8.99 and new_type.get('edge',7.5)>=7.49
                    pair['typeComparison']={'beforePt':old_type,'afterPt':new_type,'classification':'normal-size-selection' if smaller and normal_size else 'smaller-than-prior' if smaller else 'unchanged-or-larger'}
                    if smaller and not normal_size:failures.append(key+': physical text below the prior normal-size result shrank')
                    if a['svgAudit']['text']!=b['svgAudit']['text']:failures.append(key+': displayed text changed')
                    if a['svgAudit']['nodePaint']!=b['svgAudit']['nodePaint']:failures.append(key+': authored node paint changed')
                    if b['crossings']>a['crossings']:failures.append(key+': unrelated crossings increased')
                    if a['diagnostics']!=b['diagnostics']:failures.append(key+': diagnostics changed')
                    pair['safeFallbackComparison']=[]
                    for expected in pair['spec']['routing'].get('safeFallbackEdges',[]):
                        find=lambda row:next(e for e in row['layout']['edges'] if e['start']==expected['start'] and e['end']==expected['end'])
                        old_edge,new_edge=find(a),find(b)
                        same=old_edge['points']==new_edge['points']
                        pair['safeFallbackComparison'].append({'start':expected['start'],'end':expected['end'],'pointsUnchanged':same,'beforePoints':old_edge['points'],'afterPoints':new_edge['points']})
                        if not same:failures.append(key+': safe fallback route changed')
        controls={}
        if not args.baseline_only and not args.only:
            controls=negative_controls(cases,{s['id']:s for s in specs})
            if not all(r['detected'] for r in controls.values()):failures.append('negative control missed')
        for phase in paths:assert hashes[phase]==digest(paths[phase]/'zugumi.js'),'bundle changed during capture'
        record={'browser':env,'strictEnvironment':True,'coreSHA256':hashes['after'],'beforeSHA256':hashes['before'],'sourceSHA256':{s['id']:digest(ROOT/s['path']) for s in specs},'baselineOnly':args.baseline_only,'cases':cases,'negativeControls':controls,'externalRequests':network,'pageErrors':errors,'failures':failures}
        write_json(args.output/f'routing-readability-{args.browser}.json',record)
    print('conditions',len(cases),'failures',failures,flush=True)
    assert not errors and not network,(errors,network)
    if not args.baseline_only:assert not failures,failures
    return record


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
    p.add_argument('--dist',type=Path,default=ROOT/'dist')
    p.add_argument('--previous-dist',type=Path,required=True)
    p.add_argument('--output',type=Path,default=ROOT/'evidence/rc16/routing')
    p.add_argument('--baseline-only',action='store_true')
    p.add_argument('--artwork',action='store_true')
    p.add_argument('--only',action='append',default=[])
    run(p.parse_args())
