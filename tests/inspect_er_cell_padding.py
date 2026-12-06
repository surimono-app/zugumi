"""Compare physical ER cell clearance against the actual RC30 renderer."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import unquote, urlparse

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_orientation_routes import MEASURE as BASE_MEASURE
from inspect_er_paper_fit import TABLES, actual_floor, same_geometry, inspect_pair
from inspect_er_visibility import PROBE, PROBE_PATH

BASELINE = 'd566c38989851120d051a3544757e7cde05324495ed7d88da371f61cc81b8aec'
MIN_CLEARANCE_PT = 1.5
MEASURE = BASE_MEASURE.replace(
    'minFontSizePt,failSecondary=false',
    'minFontSizePt,appearance,theme,plannedScale=1,failSecondary=false',
).replace(
    'paper:Zugumi.paperPreset(paper)',
    'paper:{...Zugumi.paperPreset(paper),plannedScale}',
).replace(
    'paperFit:fit,minFontSizePt,paper:',
    'paperFit:fit,minFontSizePt,appearance,theme,paper:',
)

# Read the delivered text, rules and row rectangles at intrinsic SVG size.
# No layout flags, proposed padding or production measurement helpers are used.
PADDING = r'''() => {
 const svg=document.querySelector('svg'),origin=svg.getBoundingClientRect();
 const box=e=>{const b=e.getBBox(),m=e.getScreenCTM(),points=[[b.x,b.y],[b.x+b.width,b.y],[b.x,b.y+b.height],[b.x+b.width,b.y+b.height]].map(([x,y])=>new DOMPoint(x,y).matrixTransform(m));return {left:Math.min(...points.map(p=>p.x))-origin.left,top:Math.min(...points.map(p=>p.y))-origin.top,right:Math.max(...points.map(p=>p.x))-origin.left,bottom:Math.max(...points.map(p=>p.y))-origin.top}};
 const stroke=p=>{const s=getComputedStyle(p),m=p.getScreenCTM();return s.stroke==='none'?0:parseFloat(s.strokeWidth)*Math.hypot(m.a,m.b)};
 const kinds=['attribute-type','attribute-name','attribute-keys','attribute-comment'];
 const tables=[...svg.querySelectorAll('g.node')].map(n=>{
  const outer=n.querySelector(':scope > g.outer-path'),bounds=box(outer),fills=[...n.querySelectorAll(':scope > g.row-rect-even,:scope > g.row-rect-odd')];
  const columns=kinds.map(k=>[...n.querySelectorAll(':scope > g.label.'+k)]);
  const rules=[...n.querySelectorAll(':scope > g.divider path')].map(p=>({box:box(p),stroke:stroke(p)})).filter(r=>r.stroke>0);
  const halfStroke=Math.max(0,...[...n.querySelectorAll('path')].map(stroke))/2;
  const vertical=rules.filter(r=>r.box.right-r.box.left<.1&&r.box.bottom-r.box.top>1).map(r=>(r.box.left+r.box.right)/2).sort((a,b)=>a-b).filter((v,i,a)=>!i||v-a[i-1]>.1);
  const present=columns.map((col,i)=>i<2||col.some(g=>g.textContent.trim())).map((yes,i)=>yes?i:-1).filter(i=>i>=0);
  const cuts=[bounds.left,...vertical,bounds.right],columnar=cuts.length===present.length+1;
  const rows=fills.map((g,i)=>{const row=box(g);return {index:i,box:row,cells:columns.map((col,j)=>{
   const text=col[i]?.querySelector('text');if(!text||!text.textContent.trim())return null;
   const b=box(text),index=present.indexOf(j);
   return {kind:kinds[j],text:text.textContent,box:b,clearancePt:columnar?{left:(b.left-cuts[index]-halfStroke)*.75,right:(cuts[index+1]-b.right-halfStroke)*.75,top:(b.top-row.top-halfStroke)*.75,bottom:(row.bottom-b.bottom-halfStroke)*.75}:null};
  }).filter(Boolean)}});
  const title=n.querySelector(':scope > g.label.name text'),titleBox=box(title),headerBottom=fills.length?box(fills[0]).top:bounds.bottom;
  return {name:title.textContent,columnar,box:bounds,halfStrokePx:halfStroke,rows,title:{text:title.textContent,box:titleBox,clearancePt:{left:(titleBox.left-bounds.left-halfStroke)*.75,right:(bounds.right-titleBox.right-halfStroke)*.75,top:(titleBox.top-bounds.top-halfStroke)*.75,bottom:(headerBottom-titleBox.bottom-halfStroke)*.75}}};
 });
 const cells=tables.flatMap(t=>t.rows.flatMap(r=>r.cells)).filter(c=>c.clearancePt);
 const minimum=key=>cells.length?Math.min(...cells.map(c=>c.clearancePt[key])):null;
 return {units:'pt-at-delivered-svg-size',complete:tables.length>0&&tables.every(t=>t.columnar),tables,minimumClearancePt:Object.fromEntries(['left','right','top','bottom'].map(k=>[k,minimum(k)])),minimumTitleClearancePt:Object.fromEntries(['left','right','top','bottom'].map(k=>[k,Math.min(...tables.map(t=>t.title.clearancePt[k]))]))};
}'''


def manuscripts():
    specs = {
        'comment-branch': ('fixtures/paper-cases/er-comment-direction.mmd', 'improve'),
        'branch-lr': ('fixtures/rc31-er-cases/branch-lr.mmd', 'improve'),
        'branch-cycle': ('fixtures/rc31-er-cases/branch-cycle.mmd', 'observe'),
        'branch-styled': ('fixtures/rc31-er-cases/branch-styled.mmd', 'improve'),
        'plain-branch': ('fixtures/er-paper-fit-cases/er-fit-branch-lr.mmd', 'observe'),
        'long-comments': ('fixtures/quality-cases/er-long-comments.mmd', 'observe'),
        'authored-comment-control': ('fixtures/rc31-er-cases/authored-comment-control.mmd', 'retain'),
        'heavy-rule-control': ('fixtures/rc31-er-cases/heavy-rule-control.mmd', 'retain'),
        'unbroken-name-control': ('fixtures/rc31-er-cases/unbroken-name-control.mmd', 'observe'),
        'chain-control': ('fixtures/paper-cases/er-audit-lr-preserve.mmd', 'retain'),
        'stacked-control': ('fixtures/paper-cases/er-fulfillment-lr-preserve.mmd', 'retain'),
        'parallel-control': ('fixtures/er-spacing-cases/er-spacing-comments-lr.mmd', 'retain'),
    }
    return {name:dict(source=(ROOT/path).read_text(),sourceFile=path,expectation=expectation) for name,(path,expectation) in specs.items()}


def orientation_comparison(before, after, key, fit, orientation, extra):
    """Permit the observed RC32 authored-direction improvement in one control.

    RC30 fits this plain A5 branch by rotating LR to TB. RC32 can keep LR at
    the same physical type size. Only the direction expectation is adjusted;
    recorded observations and all semantic, marker and cell checks stay intact.
    """
    if not (key == 'plain-branch-A5' and fit == 'auto' and orientation == 'auto'
            and not extra and before['native']['selectedDirection'] != after['native']['selectedDirection']):
        return before
    assert before['sourcePreserved'] and after['sourcePreserved'], 'branch source changed'
    assert before['sourceFile'] == after['sourceFile'] == 'fixtures/er-paper-fit-cases/er-fit-branch-lr.mmd', 'unexpected branch manuscript'
    assert before['sourceSHA256'] == after['sourceSHA256'], 'branch manuscript hash changed'
    assert before['native']['orientationPolicy'] == after['native']['orientationPolicy'] == 'auto', 'branch orientation policy changed'
    assert before['native']['sourceDirection'] == after['native']['sourceDirection'] == 'LR', 'authored branch direction changed'
    assert before['native']['selectedDirection'] == 'TB' and after['native']['selectedDirection'] == 'LR', 'unexpected branch direction transition'
    assert before['fits'] and after['fits'], 'branch fit was not retained'
    assert abs(before['native']['smallestTextPt'] - after['native']['smallestTextPt']) <= .01, 'branch type size changed'
    assert abs(actual_floor(before) - actual_floor(after)) <= .01, 'measured branch type size changed'
    return {**before, 'native': {**before['native'], 'selectedDirection': after['native']['selectedDirection']}}


def direct_controls(page, output, source, baseline_svg):
    probe=output/'er-cell-padding-probe.js'
    subprocess.run(['bun','build',str(ROOT/'tests/browser_er_cell_padding.ts'),'--target=browser','--format=iife','--outfile='+str(probe)],check=True,capture_output=True)
    local=Path(unquote(urlparse(page.url).path)).parent/probe.name
    local.write_bytes(probe.read_bytes())
    page.add_script_tag(url=local.as_uri())
    script=r'''({svg:sourceSVG,source,control})=>{
      document.body.innerHTML=sourceSVG;
      const svg=document.querySelector('svg'),root=[...svg.children].find(g=>g.localName==='g'&&/^scale\(/u.test(g.getAttribute('transform')||''));
      if(root){const s=Number(/scale\(([^)]+)\)/u.exec(root.getAttribute('transform'))[1]),v=svg.viewBox.baseVal;svg.setAttribute('viewBox',[v.x/s,v.y/s,v.width/s,v.height/s].join(' '));root.removeAttribute('transform');svg.setAttribute('width',(v.width)+'px');svg.setAttribute('height',(v.height)+'px')}
      const path=svg.querySelector('path.relationshipLine'),node=svg.querySelector('g.node');
      if(control==='unknown-route')path.setAttribute('d',path.getAttribute('d').replace(/^M/u,'m'));
      if(control==='unknown-node-child'){const rect=document.createElementNS(svg.namespaceURI,'rect');rect.setAttribute('width','2');node.append(rect)}
      if(control==='unknown-transform')node.setAttribute('transform',node.getAttribute('transform')+' rotate(5)');
      if(control==='unknown-marker'){const id=/url\(#([^)]*)\)/u.exec(path.getAttribute('marker-start'))[1];svg.querySelector('[id="'+id+'"]').remove()}
      if(control==='heavy-rule')node.querySelectorAll('path').forEach(p=>p.style.strokeWidth='4px');
      if(control==='missing-source')source='';
      if(control==='mismatched-record')source=source.replace('paymentRequestIdentifier','otherRequestIdentifier');
      if(control==='authored-comment')source=source.replace('決済を再照会するための受付番号','決済を再照会する<br/>ための受付番号');
      if(control==='duplicate-entity')source+='\n PURCHASE {\n string anotherIdentifier\n }\n';
      if(control==='namespace-rollback')svg.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#kept');
      const before=new XMLSerializer().serializeToString(svg),attrs=()=>[...svg.attributes].map(a=>[a.name,a.value,a.namespaceURI]).sort(),beforeAttrs=attrs();
      const native=SVGGraphicsElement.prototype.getBBox;let trips=0;
      if(['late-measurement-rollback','namespace-rollback'].includes(control))SVGGraphicsElement.prototype.getBBox=function(...a){if(this===svg&&this.querySelector('[data-zg-er-cell-padding]')){trips++;throw Error('Injected final ER padding measurement failure')}return native.apply(this,a)};
      let accepted;try{accepted=ZugumiErCellPaddingProbe(svg,source,{...Zugumi.paperPreset('A5'),...(control==='height-limit'?{heightPt:30}:{})})}finally{SVGGraphicsElement.prototype.getBBox=native}
      const after=new XMLSerializer().serializeToString(svg),result={accepted,unchanged:before===after,attributesRestored:JSON.stringify(beforeAttrs)===JSON.stringify(attrs()),trips};
      if(control==='positive'){const second=ZugumiErCellPaddingProbe(svg,source,Zugumi.paperPreset('A5'));result.secondAccepted=second;result.secondUnchanged=after===new XMLSerializer().serializeToString(svg)}
      return result;
    }'''
    results={}
    for name in ['positive','missing-source','mismatched-record','authored-comment','duplicate-entity','unknown-route','unknown-node-child','unknown-transform','unknown-marker','heavy-rule','height-limit','late-measurement-rollback','namespace-rollback']:
        row=page.evaluate(script,dict(svg=baseline_svg,source=source,control=name))
        if name=='positive':
            assert row['accepted'] and not row['unchanged'] and not row['secondAccepted'] and row['secondUnchanged'],(name,row)
        else:
            assert not row['accepted'] and row['unchanged'] and row['attributesRestored'],(name,row)
            if name.endswith('rollback'):assert row['trips']>0,(name,row)
        results[name]=row
    return results


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    before_core = sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    assert before_core == BASELINE, 'Expected the actual RC30 renderer'
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    records, errors, failures, controls, versions = {}, [], [], {}, {}
    sources = manuscripts()
    if args.target_only:
        sources = {'comment-branch': sources['comment-branch']}
    conditions = [(name,paper,'auto','auto',{}) for name in sources for paper in ('A4','A5')]
    if not args.target_only:
        conditions += [(name,paper,'fixed','auto',{}) for name in sources for paper in ('A4','A5')]
        conditions += [('comment-branch','A5','auto','preserve',{})]
        conditions += [('comment-branch','A5','auto','auto',extra) for extra in [
            {'appearance':{'paddingPt':12}},
            {'theme':{'schemaVersion':1,'id':'required-er-padding','version':'1','sizes':{'paddingPt':12},'requiredProperties':['sizes.paddingPt']}},
            {'minFontSizePt':10},
            {'plannedScale':.8},
        ]]
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                versions[phase]=page.evaluate('Zugumi.version')
                if phase=='before':assert versions[phase]=='0.1.0-rc.30'
                for index,(name,paper,fit,orientation,extra) in enumerate(conditions):
                    spec=sources[name]
                    source=spec['source']
                    key=f'{name}-{paper}'
                    if fit=='fixed':key+='-fixed'
                    elif orientation=='preserve':key+='-preserve'
                    elif extra:key+='-option-'+str(index)
                    request=dict(source=source,paper=paper,fit=fit,orientation=orientation,**extra)
                    row=page.evaluate(MEASURE,request)
                    if not row['ok']:
                        failures.append(dict(case=key,phase=phase,reason='Render failed',diagnostics=row['diagnostics']))
                        records.setdefault(key,{})[phase]=row
                        continue
                    row.update(page.evaluate(TABLES))
                    row['padding']=page.evaluate(PADDING)
                    row['paddedTableCount']=page.locator('[data-zg-er-cell-padding]').count()
                    row['request']={k:v for k,v in request.items() if k!='source'}
                    svg=row.pop('svg')
                    path=args.output/'svg'/f'{key}-{phase}.svg'
                    path.write_text(svg)
                    row.update(sourceFile=spec['sourceFile'],sourceSHA256=sha256(source.encode()).hexdigest(),svgFile=path.relative_to(args.output).as_posix(),svgSHA256=sha256(svg.encode()).hexdigest())
                    row['visibility']=page.evaluate(PROBE,svg)
                    saved=context.new_page()
                    saved.goto(path.resolve().as_uri())
                    saved.evaluate('document.fonts.ready')
                    row['reopenedPadding']=saved.evaluate(PADDING)
                    assert same_geometry(row['padding'],row['reopenedPadding']),(key,phase,'reopened physical spacing')
                    if fit=='auto' and not extra and orientation=='auto':
                        image=args.output/f'{key}-{phase}.png'
                        saved.locator('svg').screenshot(path=str(image))
                        row.update(pngFile=image.name,pngSHA256=sha256(image.read_bytes()).hexdigest())
                    saved.close()
                    records.setdefault(key,{})[phase]=row
                    if phase!='after':continue
                    old=records[key]['before']
                    try:
                        compared=orientation_comparison(old,row,key,fit,orientation,extra)
                        inspect_pair(compared,row,key,fixed=fit=='fixed')
                        assert row['native']['smallestTextPt']>=old['native']['smallestTextPt']-.01,'text became smaller'
                        assert row['visibility']['idsUnique'] and row['visibility']['labelsMapped'],'relationship caption mapping'
                        assert not row['visibility']['unknown'],'unknown marker measurement'
                        for metric in ('markerInkTextContacts','opaqueOccludedInkSamples'):
                            assert row['visibility'][metric]<=old['visibility'][metric],metric
                        assert len(row['visibility']['captionConflicts'])<=len(old['visibility']['captionConflicts']),'new caption/route/node contacts'
                        assert len(row['visibility']['markers'])==len(old['visibility']['markers']),'marker count'
                        for a,b in zip(old['visibility']['markers'],row['visibility']['markers']):
                            for field in ('edgeId','side','markerClass','definition','units','refX','refY'):
                                assert same_geometry(a[field],b[field]),'marker definition '+field
                            assert same_geometry([p['paint'] for p in a['parts']],[p['paint'] for p in b['parts']]),'marker paint changed'
                        protected=fit=='fixed' or spec['expectation']=='retain' or 'appearance' in extra or 'theme' in extra
                        if protected:
                            for field in ('tables','captions','routes','dimensions','fits'):
                                assert same_geometry(old[field],row[field]),'protected geometry changed: '+field
                        if fit=='auto' and spec['expectation']=='improve' and not extra:
                            assert row['paddedTableCount']>0,'padding candidate was not applied'
                            assert row['padding']['complete'],'incomplete cell geometry'
                            assert min(row['padding']['minimumClearancePt'].values())>=MIN_CLEARANCE_PT-.02,'insufficient physical cell padding'
                        if row['paddedTableCount']:
                            assert abs(row['dimensions']['widthPt']-old['dimensions']['widthPt'])<.02,'width changed'
                            title=row['padding']['minimumTitleClearancePt'];previous_title=old['padding']['minimumTitleClearancePt']
                            assert min(title['top'],title['bottom'])>=MIN_CLEARANCE_PT-.02,'insufficient heading vertical clearance'
                            assert min(title['left'],title['right'])>=min(previous_title['left'],previous_title['right'])-.05,'heading horizontal clearance worsened'
                        if extra.get('minFontSizePt'):
                            assert row['native']['smallestTextPt']>=extra['minFontSizePt']-.01,'explicit physical type floor'
                    except AssertionError as error:
                        failures.append(dict(case=key,phase=phase,reason=str(error)))
                if phase=='after' and not args.target_only:
                    try:
                        original=(args.output/records['comment-branch-A5']['before']['svgFile']).read_text()
                        controls=direct_controls(page,args.output,sources['comment-branch']['source'],original)
                    except AssertionError as error:
                        failures.append(dict(case='direct-controls',phase=phase,reason=str(error)))
        assert not errors and not network,(errors,network)
    assert sha256((args.dist/'zugumi.js').read_bytes()).hexdigest()==core,'Build changed during verification'
    result=dict(kind='er-physical-cell-padding-comparison',version=versions['after'],coreSHA256=core,baselineCoreSHA256=before_core,
        baselineVersion=versions['before'],browser=environment,strictEnvironment=True,minimumClearancePt=MIN_CLEARANCE_PT,passed=not failures,
        conditions=len(records),cases=records,directControls=controls,pageErrors=errors,externalRequests=network,failures=failures,
        sourceInventory=[dict(id=name,sourceFile=spec['sourceFile'],sourceSHA256=sha256(spec['source'].encode()).hexdigest(),expectation=spec['expectation']) for name,spec in sources.items()],
        generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),measurementSHA256=sha256((MEASURE+TABLES+PADDING+PROBE).encode()).hexdigest(),visibilityProbeSHA256=sha256(PROBE_PATH.read_bytes()).hexdigest())
    write_json(args.output/f'er-cell-padding-{args.browser}.json',result)
    print(json.dumps({'browser':args.browser,'conditions':len(records),'directControls':len(controls),'passed':not failures,'failures':failures,
        'improved':[key for key,pair in records.items() if pair.get('after',{}).get('paddedTableCount',0)>0]},ensure_ascii=False),flush=True)
    if failures and not args.record_failure:raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium','webkit'], default='chromium')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--record-failure', action='store_true')
    parser.add_argument('--target-only', action='store_true')
    run(parser.parse_args())
