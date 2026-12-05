"""RC22 acceptance: observe actual final ER marker paint in saved SDK SVGs."""
import argparse
from hashlib import sha256
import json
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_orientation_routes import MEASURE
from inspect_er_paper_fit import TABLES, manuscripts as old_manuscripts, inspect_pair, same_geometry
from PIL import Image, ImageChops

BASELINE_SHA256 = 'd18d65609194276808168d1b627ebd3da0d09c0ca0ef52d2e4f16a3ead4f5b49'
PROBE_PATH = ROOT / 'tests/browser_er_visibility.js'
PROBE = PROBE_PATH.read_text()
OWN_ROUTE_CLEAR_IDS = {'er-visible-long-label-lr'}
PARALLEL_IDS = {'er-visible-parallel-lr','er-visibility-parallel-rl'}
ORIENTATION_IDS = {'er-audit-lr-preserve','er-visible-zero-or-more-rl'}
CLEAR_OLD = {'er-audit-lr-preserve','er-fulfillment-lr-preserve','er-fit-audit-rl','er-fit-fulfillment-rl','er-fit-multiple-keys-lr','er-fit-comments-lr','er-fit-styled-lr','er-fit-unbroken-lr'}


def manuscripts():
    result=[{**row,'visibilityExpectation':'clear' if row['id'] in CLEAR_OLD else 'preserve'} for row in old_manuscripts()]
    folder=ROOT/'fixtures/er-visibility-cases'
    for row in json.loads((folder/'manifest.json').read_text())['cases']:
        source_file=folder/(row['id']+'.mmd')
        result.append({**row,'source':source_file.read_text(),'sourceFile':source_file.relative_to(ROOT).as_posix()})
    return result


def direction_manuscript():
    source_file=ROOT/'tests/fixtures/er-visibility-parallel-rl.mmd'
    original_file=ROOT/'fixtures/er-visibility-cases/er-visible-parallel-lr.mmd'
    source=source_file.read_text()
    assert source==original_file.read_text().replace(' direction LR\n',' direction RL\n',1)
    return dict(id='er-visibility-parallel-rl',type='erDiagram',source=source,sourceFile=source_file.relative_to(ROOT).as_posix(),visibilityExpectation='clear',directionControl=True,derivedFrom=original_file.relative_to(ROOT).as_posix())


def sha_file(path):
    return sha256(path.read_bytes()).hexdigest()


def pixel_difference(first, second, roi, threshold=8):
    diff=ImageChops.difference(first.crop(tuple(roi)),second.crop(tuple(roi))).convert('RGB')
    return sum(max(pixel)>=threshold for pixel in diff.get_flattened_data())


def record_pixels(page, row, output, stem):
    directory=output.parent/'png';directory.mkdir(exist_ok=True)
    page.evaluate("()=>{const s=document.querySelector('svg');s.style.width='1200px';s.style.height='auto'}")
    projection=page.evaluate("()=>{const s=document.querySelector('svg'),m=s.getScreenCTM(),b=s.getBoundingClientRect();return {matrix:[m.a,m.b,m.c,m.d,m.e-b.x,m.f-b.y],width:b.width,height:b.height}}")
    normal=directory/(stem+'-normal.png');hidden=directory/(stem+'-background-hidden.png')
    background_styles=page.evaluate("()=>[...document.querySelectorAll('g.edgeLabel rect.background')].map(b=>b.getAttribute('style'))")
    page.locator('svg').screenshot(path=normal)
    page.evaluate("()=>document.querySelectorAll('g.edgeLabel rect.background').forEach(b=>b.style.visibility='hidden')")
    page.locator('svg').screenshot(path=hidden)
    a=Image.open(normal).convert('RGB');b=Image.open(hidden).convert('RGB');assert a.size==b.size
    from math import floor,ceil
    m=projection['matrix'];parts=[]
    def image_roi(box):
        points=[(m[0]*x+m[2]*y+m[4],m[1]*x+m[3]*y+m[5]) for x in [box['x'],box['x']+box['width']] for y in [box['y'],box['y']+box['height']]]
        roi=[max(0,floor(min(p[0] for p in points))),max(0,floor(min(p[1] for p in points))),min(a.width,ceil(max(p[0] for p in points))),min(a.height,ceil(max(p[1] for p in points)))]
        assert roi[2]>roi[0] and roi[3]>roi[1],(stem,'empty image region',roi)
        return roi
    for mi,marker in enumerate(row['visibility']['markers']):
        for pi,part in enumerate(marker['parts']):
            roi=image_roi(part['box'])
            parts.append(dict(markerIndex=mi,partIndex=pi,kind=part['kind'],roi=roi,differentPixels=pixel_difference(a,b,roi)))
    row['pixelProof']=dict(normal=normal.relative_to(output.parent).as_posix(),normalSHA256=sha_file(normal),backgroundHidden=hidden.relative_to(output.parent).as_posix(),backgroundHiddenSHA256=sha_file(hidden),size=list(a.size),projection=projection,threshold=8,parts=parts,mutation='Only existing g.edgeLabel rect.background visibility is hidden in the second image; both images display the original SVG at 1200 CSS px; saved SVG unchanged.')
    if row.get('ownRouteMustClear'):
        # Re-read original bytes for this control. WebKit may retain an empty
        # style attribute after removeAttribute on an SVG style declaration.
        restored=page.evaluate("async source=>{const doc=new DOMParser().parseFromString(source,'image/svg+xml');document.body.replaceChildren(document.importNode(doc.documentElement,true));await document.fonts.ready;const s=document.querySelector('svg');s.style.width='1200px';s.style.height='auto';return [...s.querySelectorAll('g.edgeLabel rect.background')].map(b=>b.getAttribute('style'))}",(output.parent/row['svgFile']).read_text())
        assert restored==background_styles,(restored,background_styles)
        reprojection=page.evaluate("()=>{const s=document.querySelector('svg'),m=s.getScreenCTM(),b=s.getBoundingClientRect();return {matrix:[m.a,m.b,m.c,m.d,m.e-b.x,m.f-b.y],width:b.width,height:b.height}}")
        assert same_geometry(projection,reprojection),'own-route control projection differs'
        ids=[label['edgeId'] for label in row['visibility']['labels']];assert len(ids)==1
        page.evaluate("ids=>document.querySelectorAll('path.relationshipLine').forEach(p=>{if(ids.includes(p.getAttribute('data-id')))p.style.visibility='hidden'})",ids)
        route_hidden=directory/(stem+'-own-route-hidden.png');page.locator('svg').screenshot(path=route_hidden)
        no_route=Image.open(route_hidden).convert('RGB');assert no_route.size==a.size
        labels=[]
        for label in row['visibility']['labels']:
            chars=label['chars'];x=min(b['x'] for b in chars);y=min(b['y'] for b in chars)
            box=dict(x=x,y=y,width=max(b['x']+b['width'] for b in chars)-x,height=max(b['y']+b['height'] for b in chars)-y)
            roi=image_roi(box);labels.append(dict(edgeId=label['edgeId'],box=box,roi=roi,differentPixels=pixel_difference(a,no_route,roi)))
        row['ownRoutePixelProof']=dict(normal=normal.relative_to(output.parent).as_posix(),normalSHA256=sha_file(normal),ownRouteHidden=route_hidden.relative_to(output.parent).as_posix(),ownRouteHiddenSHA256=sha_file(route_hidden),size=list(a.size),projection=projection,threshold=8,labels=labels,edgesHidden=ids,backgroundAttributesRestored=True,mutation='Restore every original caption-background style, then hide only the owning relationship path (and its attached markers). Compare actual pixels within measured character regions; saved SVG unchanged.')


def parallel_association(observation):
    edge_y={}
    for marker in observation['markers']:
        edge_y.setdefault(marker['edgeId'],[]).append(marker['endpoint']['y'])
    assert len(edge_y)==2 and all(len(values)==2 and abs(values[0]-values[1])<.0001 for values in edge_y.values())
    centers={edge:sum(values)/len(values) for edge,values in edge_y.items()}
    captions=[]
    for label in observation['labels']:
        owner=centers[label['edgeId']]
        other=next(value for edge,value in centers.items() if edge!=label['edgeId'])
        center=label['box']['y']+label['box']['height']/2
        side='above' if owner<other else 'below'
        outer=(label['box']['y']+label['box']['height']<owner) if side=='above' else label['box']['y']>owner
        captions.append(dict(edgeId=label['edgeId'],ownerY=owner,otherY=other,captionCenterY=center,expectedSide=side,actualSide=label['clearance'],nearestOwn=abs(center-owner)<abs(center-other),outerSide=outer))
    ordered=sorted(observation['labels'],key=lambda label:centers[label['edgeId']])
    gap=ordered[1]['box']['y']-(ordered[0]['box']['y']+ordered[0]['box']['height'])
    return dict(captions=captions,verticalGap=gap)


def check_parallel_association(association):
    assert all(row['nearestOwn'] for row in association['captions']), 'parallel caption visually nearer to the other relationship'
    assert all(row['actualSide'] is None or (row['actualSide']==row['expectedSide'] and row['outerSide']) for row in association['captions']), 'parallel upper/lower captions do not follow their own routes'
    assert association['verticalGap']>0, 'parallel caption rows share a vertical band'


def normalized_text_svg(values):
    # Only floating-point roundoff in SDK scale metadata is normalized. All
    # author text, line coordinates, paint and other attributes remain exact.
    return [re.sub(r'data-zg-native-scale="([^\"]+)"', lambda m: 'data-zg-native-scale="'+format(float(m.group(1)), '.12g')+'"', value) for value in values]


def marker_structure(observation):
    fields=['edgeId','edgeIndex','side','markerClass','definition','units','refX','refY','angle','matrix','endpoint']
    parts=['index','kind','attributes','paint','localBox','box']
    return [{**{k:m[k] for k in fields},'parts':[{k:p[k] for k in parts} for p in m['parts']]} for m in observation['markers']]


def unchanged_own_route(conflict, current, previous):
    if not previous or conflict['kind']!='route' or conflict['label']!=conflict['other']:
        return False
    edge=conflict['label']
    a=next((v for v in current['labels'] if v['edgeId']==edge),None)
    b=next((v for v in previous['labels'] if v['edgeId']==edge),None)
    r=next((v for v in current['routes'] if v['edgeId']==edge),None)
    old=next((v for v in previous['routes'] if v['edgeId']==edge),None)
    return bool(a and b and r and old and not a['clearance'] and same_geometry(a,b) and same_geometry(r,old))


def check_visibility(row, expected_clear, previous=None):
    v=row['visibility']
    assert v['svgUnchanged'] and v['idsUnique'] and v['labelsMapped'],'label/edge association is not unique'
    assert len(v['markers'])==2*len(row['edges']) and not v['unknown'],'required marker missing or unmeasured'
    assert all(p['inkSamples']>0 and p['strokeSamples']>0 for m in v['markers'] for p in m['parts']),'marker ink not observed'
    if expected_clear:
        assert not v['opaqueBackgroundBoxContacts'],('opaque background intersects conservative required marker paint bounds',v['opaqueBackgroundBoxContacts'])
        assert v['opaqueOccludedInkSamples']==0,('marker paint hidden',v['opaqueOccludedInkSamples'])
        assert v['markerInkTextContacts']==0,('marker ink meets caption character cells',v['markerInkTextContacts'])
        visible_conflicts=[c for c in v['captionConflicts'] if row.get('ownRouteMustClear') or not unchanged_own_route(c,v,previous['visibility'] if previous else None)]
        assert not visible_conflicts,('caption meets another caption, table or visible route',visible_conflicts)
        if row.get('ownRouteMustClear'):
            assert not v['retainedOwnRouteConflicts'], 'targeted own-route overlap must not use the unchanged exception'
            assert row.get('ownRoutePixelProof') and all(label['differentPixels']==0 for label in row['ownRoutePixelProof']['labels']), 'visible relationship paint remains inside the caption character region'
        if row.get('pixelProof'):
            assert all(p['differentPixels']==0 for p in row['pixelProof']['parts']),('normal marker differs after hiding caption backgrounds',row['pixelProof']['parts'])


def run(args):
    output=args.output.resolve();output.parent.mkdir(parents=True,exist_ok=True);(output.parent/'svg').mkdir(exist_ok=True)
    corpus=manuscripts()+[direction_manuscript()]
    if args.case:corpus=[c for c in corpus if c['id'] in args.case]
    assert corpus
    core=sha_file(args.dist/'zugumi.js');baseline=sha_file(args.previous_dist/'zugumi.js')
    assert baseline==BASELINE_SHA256,'Expected actual RC21 baseline bundle'
    records={};fixed={};orientation_controls={};direction_controls={};direction_fixed={};errors=[];failures=[];releases={}
    def save(row,case,stem):
        svg=row.pop('svg');path=output.parent/'svg'/(stem+'.svg');path.write_text(svg)
        row.update(sourceFile=case['sourceFile'],sourceSHA256=sha256(case['source'].encode()).hexdigest(),svgFile=path.relative_to(output.parent).as_posix(),svgSHA256=sha_file(path))
        if case.get('derivedFrom'):row['sourceDerivation']=dict(sourceFile=case['derivedFrom'],sourceSHA256=sha_file(ROOT/case['derivedFrom']),replaceFrom=' direction LR\n',replaceTo=' direction RL\n',count=1)
        return path
    with browser_session(engine=args.browser,strict=True) as(ctx,environment,network):
        for phase,dist in [('before',args.previous_dist),('after',args.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                page.on('pageerror',lambda e:errors.append(str(e)))
                releases[phase]=page.evaluate('Zugumi.version')
                if phase=='before':assert releases[phase]=='0.1.0-rc.21'
                if phase=='after' and core!=baseline:assert releases[phase]==args.expected_release
                for case in corpus:
                    requests=[('A4','auto','preserve'),('A5','auto','preserve'),('A5','fixed','preserve')]
                    if case['id'] in ORIENTATION_IDS:requests.append(('A5','auto','auto'))
                    for paper,fit,orientation in requests:
                        key=case['id']+'-'+paper;stem='-'.join([key,fit,orientation,phase,args.browser])
                        row=page.evaluate(MEASURE,dict(source=case['source'],paper=paper,orientation=orientation,fit=fit))
                        assert row['ok'],(stem,row)
                        row.update(page.evaluate(TABLES));row['request']=dict(paper=paper,paperFit=fit,nativeOrientation=orientation);row['visibilityExpectation']=case['visibilityExpectation'];row['ownRouteMustClear']=case['id'] in OWN_ROUTE_CLEAR_IDS and fit=='auto'
                        path=save(row,case,stem)
                        # Separate read of the exact saved bytes: no adapter or product geometry helper participates.
                        stored=path.read_text();assert sha256(stored.encode()).hexdigest()==row['svgSHA256']
                        row['visibility']=page.evaluate(PROBE,stored)
                        if case['id'] in PARALLEL_IDS:row['visibility']['parallelAssociation']=parallel_association(row['visibility'])
                        if args.artwork and fit=='auto' and (paper=='A5' or case['id'] in PARALLEL_IDS or case['id']=='er-visible-long-label-lr'):record_pixels(page,row,output,stem)
                        target=(direction_fixed if fit=='fixed' else direction_controls) if case.get('directionControl') else orientation_controls if orientation=='auto' else fixed if fit=='fixed' else records;target.setdefault(key,{})[phase]=row
                        previous=target[key].get('before') if phase=='after' else None
                        row['visibility']['retainedOwnRouteConflicts']=[c for c in row['visibility']['captionConflicts'] if not row['ownRouteMustClear'] and unchanged_own_route(c,row['visibility'],previous['visibility'] if previous else None)]
                        try:
                            if phase=='after' and fit=='auto' and case['id'] in PARALLEL_IDS:check_parallel_association(row['visibility']['parallelAssociation'])
                            check_visibility(row,phase=='after' and fit=='auto' and case['visibilityExpectation']=='clear',target[key].get('before') if phase=='after' else None)
                            if phase=='after':
                                before=target[key]['before'];inspect_pair(before,row,key,fit=='fixed')
                                caption_semantics=lambda v:[(l['edgeId'],l['text'],l['rows'],l['paints'],normalized_text_svg(l['textSVG'])) for l in v['labels']]
                                assert caption_semantics(before['visibility'])==caption_semantics(row['visibility']), 'caption text/author lines/paint/ownership changed'
                                assert same_geometry(marker_structure(before['visibility']),marker_structure(row['visibility'])), 'marker definition, paint, ownership or geometry changed'
                                for field in ['nodes','routes']:
                                    assert same_geometry(before['visibility'][field],row['visibility'][field]),('table or route geometry/paint changed',field)
                                if fit=='fixed':
                                    for field in ['labels','markers','nodes','routes']:
                                        assert same_geometry(before['visibility'][field],row['visibility'][field]),('fixed visibility geometry changed',field)
                                elif case['visibilityExpectation']=='preserve':
                                    assert row['visibility']['opaqueOccludedInkSamples']<=before['visibility']['opaqueOccludedInkSamples'],'guarded manuscript gained obscured ink'
                        except AssertionError as exc:failures.append(dict(case=case['id'],paper=paper,fit=fit,phase=phase,error=str(exc)))
                    print(phase,case['id'],flush=True)
        assert not errors and not network,(errors,network)
        assert core==sha_file(args.dist/'zugumi.js'),'core changed during capture'
        assert baseline==sha_file(args.previous_dist/'zugumi.js'),'baseline changed during capture'
    coverage=sorted({(m['markerClass'].split()[1],m['side']) for pair in records.values() for m in pair['after']['visibility']['markers']})
    if not args.case:assert len(coverage)==8,coverage
    if args.browser=='webkit' and 'er-visible-long-label-lr-A4' in records:
        before=records['er-visible-long-label-lr-A4']['before']
        assert before['visibility']['markerInkTextContacts']==0
        assert any(row['differentPixels']>0 for row in before['ownRoutePixelProof']['labels']), 'baseline visible own-route paint was not observed'
    known_before=[]
    for key,pair in records.items():
        if key.startswith(('er-audit-lr-preserve-','er-fit-audit-rl-')):
            row=pair['before'];circles=[p for m in row['visibility']['markers'] for p in m['parts'] if p['kind']=='circle']
            assert any(sum(p['strokeOcclusions'].values())>0 for p in circles),(key,'baseline circle stroke failure was not observed')
            if row.get('pixelProof'):assert any(p['kind']=='circle' and p['differentPixels']>0 for p in row['pixelProof']['parts']),(key,'baseline circle was not exposed by hiding background')
            known_before.append(key)
    result=dict(environment=environment,strictEnvironment=True,release=releases['after'],beforeRelease=releases['before'],coreSHA256=core,beforeSHA256=baseline,generatorSHA256=sha_file(Path(__file__)),probeSHA256=sha256(PROBE.encode()).hexdigest(),probeFile=PROBE_PATH.relative_to(ROOT).as_posix(),measurementSHA256=sha256((MEASURE+'\n'+TABLES).encode()).hexdigest(),measurementModulesSHA256={p:sha_file(ROOT/p) for p in ['tests/inspect_orientation_routes.py','tests/inspect_native_orientation.py','tests/inspect_er_paper_fit.py']},moduleSHA256={p:sha_file(ROOT/p) for p in ['src/native-er-clearance.ts','src/native-er-visibility.ts','src/engines/er-reflow.ts','src/standard-diagram.ts'] if (ROOT/p).exists()},knownBaselineFailures=known_before,markerCoverage=coverage,cases=records,fixed=fixed,orientationControls=orientation_controls,directionControls=direction_controls,directionFixed=direction_fixed,pageErrors=errors,externalRequests=network,failures=failures,passed=not failures)
    write_json(output,result)
    print(json.dumps(dict(browser=args.browser,cases=len(records),fixed=len(fixed),orientationControls=len(orientation_controls),directionControls=len(direction_controls),directionFixed=len(direction_fixed),failures=failures,output=str(output)),ensure_ascii=False),flush=True)
    assert not failures,'ER visibility acceptance failed; exact saved-SVG observations are in the output receipt'


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--previous-dist',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--expected-release',default='0.1.0-rc.22')
    parser.add_argument('--artwork',action='store_true',default=True)
    parser.add_argument('--case',action='append')
    run(parser.parse_args())
