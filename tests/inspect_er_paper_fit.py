"""Verify ER record layout, source semantics and physical paper fit against RC20."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import subprocess
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_orientation_routes import MEASURE

TABLES = r'''() => {
 const svg=document.querySelector('svg'), inverse=svg.getScreenCTM().inverse();
 const box=el=>{const b=el.getBBox(),m=inverse.multiply(el.getScreenCTM()),ps=[[b.x,b.y],[b.x+b.width,b.y],[b.x,b.y+b.height],[b.x+b.width,b.y+b.height]].map(([x,y])=>new DOMPoint(x,y).matrixTransform(m));const x=Math.min(...ps.map(p=>p.x)),y=Math.min(...ps.map(p=>p.y));return {x,y,width:Math.max(...ps.map(p=>p.x))-x,height:Math.max(...ps.map(p=>p.y))-y}};
 const kinds=['attribute-type','attribute-name','attribute-keys','attribute-comment'];
 const cell=(g,rowIndex,kind)=>{const t=g.querySelector('text'),b=box(t),m=t.getScreenCTM();return {rowIndex,kind,elementClass:g.getAttribute('class'),text:t.textContent,lines:[...t.querySelectorAll(':scope > tspan.row')].map(r=>r.textContent),box:b,fontPt:b.width>0?parseFloat(getComputedStyle(t).fontSize)*Math.hypot(m.c,m.d)*.75:null,paint:[...t.querySelectorAll('tspan')].filter(t=>!t.children.length&&t.textContent).map(t=>{const s=getComputedStyle(t);return [t.textContent,s.fill,s.fontFamily,s.fontWeight,s.fontStyle,s.textDecorationLine]})}};
 return {coordinateSpace:'svg-root',tables:[...svg.querySelectorAll('g.node')].map(n=>{
  const outer=n.querySelector(':scope > g.outer-path'),titleGroup=n.querySelector(':scope > g.label.name');
  if(!outer||!titleGroup)return {unknown:true};
  const title=cell(titleGroup,-1,'name'),fills=[...n.querySelectorAll(':scope > g.row-rect-even,:scope > g.row-rect-odd')];
  const columns=kinds.map(k=>[...n.querySelectorAll(':scope > g.label.'+k)]);
  return {nodeId:n.id,name:title.text,title,box:box(outer),layout:n.getAttribute('data-zg-er-row-layout')||'columns',reflow:n.hasAttribute('data-zg-er-reflow'),rows:fills.map((g,i)=>({index:i,box:box(g),cells:kinds.map((k,j)=>cell(columns[j][i],i,k))})),dividers:[...n.querySelectorAll(':scope > g.divider > path')].map(box),colors:[...new Set([...n.querySelectorAll('path')].map(p=>{const s=getComputedStyle(p);return JSON.stringify([s.fill,s.stroke,s.strokeDasharray])}))].sort()};
 }),captions:[...svg.querySelectorAll('g.edgeLabel')].filter(g=>g.textContent?.trim()).map(g=>({text:g.textContent,box:box(g)}))};
}'''


def manuscripts():
    rows = []
    for group, identifiers in [('paper-cases', ['er-audit-lr-preserve', 'er-fulfillment-lr-preserve']), ('er-paper-fit-cases', None)]:
        folder = ROOT / 'fixtures' / group
        for row in json.loads((folder / 'manifest.json').read_text())['cases']:
            if identifiers is None or row['id'] in identifiers:
                rows.append({**row, 'source': (folder / (row['id'] + '.mmd')).read_text(),
                             'sourceFile': (folder / (row['id'] + '.mmd')).relative_to(ROOT).as_posix(),
                             'expectA5Fit': True if identifiers else row.get('expectA5Fit', False)})
    return rows


def semantic_tables(row):
    return sorted((table['name'], [[(c['rowIndex'], c['kind'], c['text']) for c in r['cells']] for r in table['rows']], table['colors']) for table in row['tables'])


def cell_issues(row):
    issues = []
    for table in row['tables']:
        for record in table['rows']:
            box = record['box']
            for c in record['cells']:
                b = c['box']
                if not c['text'].strip():
                    continue
                if b['x'] < box['x'] - 1 or b['y'] < box['y'] - 1 or b['x']+b['width'] > box['x']+box['width']+1 or b['y']+b['height'] > box['y']+box['height']+1:
                    issues.append({'table':table['name'],'row':record['index'],'kind':c['kind'],'issue':'wrong-row'})
                for divider in table['dividers']:
                    x=divider['x']
                    if divider['width'] < .2 and divider['height'] > 2 and b['x'] < x-1 and b['x']+b['width'] > x+1:
                        issues.append({'table':table['name'],'row':record['index'],'kind':c['kind'],'issue':'crossed-column'})
            cells=[c for c in record['cells'] if c['text'].strip()]
            for i,a in enumerate(cells):
                for b in cells[i+1:]:
                    x,y=a['box'],b['box']
                    if min(x['x']+x['width'],y['x']+y['width'])-max(x['x'],y['x'])>1 and min(x['y']+x['height'],y['y']+y['height'])-max(x['y'],y['y'])>1:
                        issues.append({'table':table['name'],'row':record['index'],'kind':[a['kind'],b['kind']],'issue':'cell-overlap'})
    return issues


def actual_floor(row):
    return min(c['fontPt'] for t in row['tables'] for r in t['rows'] for c in r['cells'] if c['fontPt'])


def same_geometry(a, b):
    # Native straight rules contain random collinear Bezier controls. Browser
    # bounds can differ at floating-point precision without moving the ink.
    if isinstance(a, (int, float)) and not isinstance(a, bool) and isinstance(b, (int, float)) and not isinstance(b, bool):
        return abs(a-b) <= .0001
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(k == 'nodeId' or same_geometry(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same_geometry(x, y) for x, y in zip(a, b))
    return a == b


def inspect_pair(before, after, key, fixed=False):
    assert after['sourcePreserved'] and not after['broken'], (key, 'source or marker')
    for field in ('text', 'edges'):
        assert before[field] == after[field], (key, field)
    assert semantic_tables(before) == semantic_tables(after), (key, 'table/attribute/role association or paint')
    def paints(row):
        def cell_paint(c):
            return [(char, *run[1:]) for run in c['paint'] for char in run[0]]
        return sorted((t['name'], [[cell_paint(c) for c in r['cells']] for r in t['rows']]) for t in row['tables'])
    assert paints(before)==paints(after),(key,'attribute text style')
    headers=lambda row: {t['name']:sum(1 for b in t['dividers'] if b['width']>2 and b['height']<.2) for t in row['tables']}
    assert headers(before)==headers(after),(key,'duplicated header ink changed')
    assert before['routes']['endpoints'] == after['routes']['endpoints'], (key, 'relationship endpoint association')
    assert len(after['routes']['crossingPairs']) <= len(before['routes']['crossingPairs']), (key, 'relationship crossing')
    assert len(after['routes']['nodeTraversals']) <= len(before['routes']['nodeTraversals']), (key, 'relationship crosses another table')
    assert after['native']['selectedDirection'] == before['native']['selectedDirection'], (key, 'direction changed')
    assert not cell_issues(after), (key, 'attribute row/column geometry', cell_issues(after))
    if fixed:
        for field in ('tables', 'captions', 'routes', 'dimensions', 'fits'):
            assert same_geometry(before[field], after[field]), (key, 'fixed geometry', field)
        assert after['native']['considered'] == 1, (key, 'fixed alternatives')
    else:
        assert actual_floor(after) >= 8 - .01, (key, 'physical font floor')
        if before['fits']:
            assert after['fits'], (key, 'fit regression')
        for field in ('outsideLabels','overfullLabels','overlappingLabels'):
            assert (after['native'][field] or 0) <= (before['native'][field] or 0), (key, field)


BASELINES = {
    'rc22': ('0.1.0-rc.22', '1ee2ecf34a3a02fd7ddbfb2ad75f921e26316ccb25609618a16309f9ba80ad94'),
    'rc20': ('0.1.0-rc.20', '22dd778adc489861fcd73725ce838cccb82c5696a9f0f96ee6cee304fb39c3a3'),
    'rc21': ('0.1.0-rc.21', 'd18d65609194276808168d1b627ebd3da0d09c0ca0ef52d2e4f16a3ead4f5b49'),
}


def validate_baseline(release, checksum, runtime_version=None):
    if release not in BASELINES:
        raise ValueError('Unknown ER comparison baseline: ' + release)
    version, expected = BASELINES[release]
    if checksum != expected:
        raise ValueError('Expected actual ' + release.upper() + ' bundle')
    if runtime_version is not None and runtime_version != version:
        raise ValueError('ER baseline runtime version differs: ' + runtime_version)
    return version


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output/'svg').mkdir(exist_ok=True)
    cases, fixed, controls, errors = {}, {}, {}, []
    probe_file=args.output/('er-paper-fit-probe-'+args.browser+'.js')
    subprocess.run(['bun','build',str(ROOT/'tests/browser_er_paper_fit.ts'),'--target=browser','--format=iife','--outfile='+str(probe_file)],check=True,capture_output=True)
    probe=probe_file.read_text()
    corpus = manuscripts()
    if args.case:
        corpus = [case for case in corpus if case['id'] in args.case]
    core=sha256((args.dist/'zugumi.js').read_bytes()).hexdigest()
    baseline=sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest()
    baseline_release = getattr(args, 'baseline_release', 'rc20')
    before_version = validate_baseline(baseline_release, baseline)
    current_version = json.loads((ROOT/'package.json').read_text())['version']
    def save(row, case, stem):
        svg=row.pop('svg')
        file=args.output/'svg'/(stem+'.svg');file.write_text(svg)
        row.update(sourceFile=case['sourceFile'],sourceSHA256=sha256(case['source'].encode()).hexdigest(),svgFile='svg/'+file.name,svgSHA256=sha256(svg.encode()).hexdigest())
    with browser_session(engine=args.browser,strict=True) as(ctx,env,network):
        for phase,dist in [('before',args.previous_dist),('after',args.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as p:
                p.on('pageerror',lambda e:errors.append(str(e)))
                runtime_version = p.evaluate('Zugumi.version')
                if phase == 'before':
                    validate_baseline(baseline_release, baseline, runtime_version)
                else:
                    assert runtime_version == current_version, 'Current ER runtime version differs'
                for case in corpus:
                    for paper,fit in [('A4','auto'),('A5','auto'),('A5','fixed')]:
                        key=case['id']+'-'+paper
                        row=p.evaluate(MEASURE,dict(source=case['source'],paper=paper,orientation='preserve',fit=fit))
                        assert row['ok'],(key,phase,fit,row)
                        row.update(p.evaluate(TABLES));row['cellIssues']=cell_issues(row)
                        row['request']=dict(paper=paper,paperFit=fit,nativeOrientation='preserve')
                        save(row,case,'-'.join((key,fit,phase,args.browser)))
                        target=fixed if fit=='fixed' else cases
                        target.setdefault(key,{})[phase]=row
                        if phase=='after':
                            inspect_pair(target[key]['before'],row,key,fit=='fixed')
                            if args.artwork and fit=='auto':
                                p.locator('svg').screenshot(path=args.output/('-'.join((key,phase,args.browser))+'.png'))
                            if paper=='A5' and fit=='auto' and case['expectA5Fit']:
                                assert row['fits'] and not row['diagnostics'],(key,'A5 must fit without diagnostics',row['diagnostics'])
                if phase=='after' and not args.case:
                    enhanced=MEASURE.replace('minFontSizePt,failSecondary=false','minFontSizePt,appearance,theme,failSecondary=false').replace('paperFit:fit,minFontSizePt,paper:', 'paperFit:fit,minFontSizePt,appearance,theme,paper:')
                    case=corpus[0]
                    for name,extra in [('explicit-padding',{'appearance':{'paddingPt':12}}),('required-padding',{'theme':{'schemaVersion':1,'id':'er-pad','version':'1','sizes':{'paddingPt':12},'requiredProperties':['sizes.paddingPt']}}),('custom-floor',{'minFontSizePt':10})]:
                        row=p.evaluate(enhanced,dict(source=case['source'],paper='A5',orientation='preserve',**extra));row.update(p.evaluate(TABLES))
                        assert row['ok'] and row['sourcePreserved'] and not cell_issues(row),(name,row)
                        if name.endswith('padding'):
                            assert not any(t['reflow'] for t in row['tables']),(name,'author padding changed')
                        else:assert actual_floor(row)>=10-.01,(name,'actual font')
                        row['request']=dict(paper='A5',nativeOrientation='preserve',**extra)
                        save(row,case,name+'-'+args.browser);controls[name]=row
                    scaled=enhanced.replace('paper:Zugumi.paperPreset(paper)','paper:{...Zugumi.paperPreset(paper),plannedScale:.8}')
                    row=p.evaluate(scaled,dict(source=case['source'],paper='A5',orientation='preserve',minFontSizePt=10));row.update(p.evaluate(TABLES));assert actual_floor(row)>=10-.01
                    row['request']=dict(paper='A5',nativeOrientation='preserve',minFontSizePt=10,plannedScale=.8)
                    save(row,case,'planned-scale-floor-'+args.browser);controls['planned-scale-floor']=row
                    # Swapping a key's geometry into a neighboring attribute must fail,
                    # despite identical text, table, key counts and font size.
                    row=p.evaluate(MEASURE,dict(source=case['source'],paper='A5',orientation='preserve'))
                    p.evaluate(r'''()=>{const n=document.querySelector('g.node'),keys=[...n.querySelectorAll('g.attribute-keys')],rows=[...n.querySelectorAll('g.row-rect-even,g.row-rect-odd')];const dy=rows[1].getBBox().y-rows[0].getBBox().y;keys[0].setAttribute('transform','translate(0,'+dy+') '+keys[0].getAttribute('transform'))}''')
                    row.update(p.evaluate(TABLES));row['cellIssues']=cell_issues(row)
                    assert any(v['issue']=='wrong-row' and v['kind']=='attribute-keys' for v in row['cellIssues']), 'row association negative control did not fail'
                    row['svg']=p.locator('svg').evaluate('(svg)=>new XMLSerializer().serializeToString(svg)')
                    row['request']=dict(paper='A5',nativeOrientation='preserve')
                    row['mutation']=dict(kind='translate-key-to-next-record',tableIndex=0,fromRow=0,toRow=1,cellRole='attribute-keys')
                    save(row,case,'key-row-negative-'+args.browser);controls['key-row-negative']=row
                    # Reflow the declared historical fixed SVG, then force the
                    # last root measurement to fail after all record changes.
                    row=json.loads(json.dumps(fixed[case['id']+'-A5']['before']))
                    baseline_svg=(args.output/row['svgFile']).read_text()
                    p.evaluate('(svg)=>{document.body.innerHTML=svg}',baseline_svg)
                    consumer_probe=Path(unquote(urlparse(p.url).path)).parent/'er-paper-fit-probe.js'
                    consumer_probe.write_text(probe)
                    p.add_script_tag(url=consumer_probe.as_uri())
                    failure=p.evaluate(r'''()=>{const svg=document.querySelector('svg'),before=svg.innerHTML,viewBox=svg.getAttribute('viewBox'),original=SVGGraphicsElement.prototype.getBBox;let trips=0;const input=new XMLSerializer().serializeToString(svg);SVGGraphicsElement.prototype.getBBox=function(...args){if(this===svg&&this.querySelector('[data-zg-er-row-layout=stacked]')){trips++;throw Error('injected late ER metric failure')}return original.apply(this,args)};let accepted;try{accepted=ZugumiErReflowProbe(svg,Zugumi.paperPreset('A5'))}finally{SVGGraphicsElement.prototype.getBBox=original}return {accepted,trips,restored:svg.innerHTML===before&&svg.getAttribute('viewBox')===viewBox,input,svg:new XMLSerializer().serializeToString(svg)}}''')
                    assert failure['trips']>0 and not failure['accepted'] and failure['restored'],('late metric rollback',failure)
                    input_record={'svg':failure.pop('input'),'coreSHA256':baseline}
                    save(input_record,case,'late-failure-input-'+args.browser)
                    row['svg']=failure.pop('svg');row.update(p.evaluate(TABLES));row['rollback']=failure;row['input']=input_record
                    row['request']=dict(paper='A5',paperFit='fixed',nativeOrientation='preserve',adapterPaper='A5')
                    row['mutation']=dict(kind='throw-from-final-root-getBBox')
                    save(row,case,'late-measurement-fallback-'+args.browser);controls['late-measurement-fallback']=row
        assert not errors and not network,(errors,network)
        assert core==sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),'core changed during collection'
    for name in ['er-fit-authored-break-lr','er-fit-branch-lr','er-fit-cycle-lr']:
        for paper in ['A4','A5']:
            row=cases.get(name+'-'+paper,{}).get('after')
            if row:assert not any(t['layout']=='stacked' for t in row['tables']),(name,'guard was bypassed')
    unknown=cases.get('er-fit-unbroken-lr-A5',{}).get('after')
    if unknown:assert not unknown['fits'] and any(d['code']=='paper.overflow' for d in unknown['diagnostics']),'unbroken field lost its diagnosis'
    result=dict(environment=env,coreSHA256=core,beforeSHA256=baseline,probeSHA256=sha256(probe.encode()).hexdigest(),probeFile=probe_file.name,generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),moduleSHA256=sha256((ROOT/'src/engines/er-reflow.ts').read_bytes()).hexdigest(),measurementSHA256=sha256((MEASURE+'\n'+TABLES).encode()).hexdigest(),measurementModulesSHA256={p:sha256((ROOT/p).read_bytes()).hexdigest() for p in ['tests/inspect_orientation_routes.py','tests/inspect_native_orientation.py']},cases=cases,fixed=fixed,controls=controls,pageErrors=errors,externalRequests=network)
    result.update(beforeRelease=before_version, release=current_version)
    write_json(args.output/('er-paper-fit-'+args.browser+'.json'),result)
    print(json.dumps({'browser':args.browser,'cases':len(cases),'fixed':len(fixed),'controls':len(controls)},ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--previous-dist',type=Path,required=True)
    parser.add_argument('--baseline-release', choices=tuple(BASELINES), default='rc20',
                        help='Historical build, checked against exact bytes and runtime version (default: rc20)')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--artwork',action='store_true')
    parser.add_argument('--case',action='append')
    run(parser.parse_args())
