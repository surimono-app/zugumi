"""Verify four-table ER record fit against the actual RC32 renderer."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import unquote, urlparse

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_er_cell_padding import MEASURE, PADDING as COLUMN_PADDING
from inspect_er_paper_fit import TABLES, actual_floor, inspect_pair, same_geometry
from inspect_er_visibility import PROBE, PROBE_PATH
from er_rank_width_receipts import validate_allocation_geometry

BASELINE = '30a878f5e06ce1c8593f4b920da868c2afbb699e2f706f6162ac01ea3291b140'
MIN_CLEARANCE_PT = 1.5

# Unlike the general graph audit, this includes routes sharing their hub. Their
# sampled paint must stay separate outside the table bodies, even at a fork.
BRANCH_ROUTES = r'''() => {
 const svg=document.querySelector('svg'),inverse=svg.getScreenCTM().inverse();
 const point=(p,m)=>new DOMPoint(p.x,p.y).matrixTransform(m);
 const nodes=[...svg.querySelectorAll('g.node > g.outer-path')].map(n=>{const b=n.getBBox(),m=inverse.multiply(n.getScreenCTM()),a=point({x:b.x,y:b.y},m),z=point({x:b.x+b.width,y:b.y+b.height},m);return {left:a.x,top:a.y,right:z.x,bottom:z.y}});
 const paths=[...svg.querySelectorAll('path.relationshipLine')].map(p=>{const length=p.getTotalLength(),m=inverse.multiply(p.getScreenCTM()),count=Math.min(1024,Math.max(2,Math.ceil(length/2))),at=t=>point(p.getPointAtLength(t),m);return {id:p.getAttribute('data-id'),points:Array.from({length:count+1},(_,i)=>at(length*i/count)),start:[at(0),at(Math.min(.1,length))],end:[at(Math.max(0,length-.1)),at(length)]}});
 const inside=p=>nodes.some(n=>p.x>=n.left-2&&p.x<=n.right+2&&p.y>=n.top-2&&p.y<=n.bottom+2);
 const intersection=(a,b,c,d)=>{const rx=b.x-a.x,ry=b.y-a.y,sx=d.x-c.x,sy=d.y-c.y,den=rx*sy-ry*sx;if(Math.abs(den)<1e-6)return null;const t=((c.x-a.x)*sy-(c.y-a.y)*sx)/den,u=((c.x-a.x)*ry-(c.y-a.y)*rx)/den;return t>=0&&t<=1&&u>=0&&u<=1?{x:a.x+t*rx,y:a.y+t*ry}:null};
 const crossings=[];
 for(let i=0;i<paths.length;i++)for(let j=i+1;j<paths.length;j++){let found=false;const a=paths[i].points,b=paths[j].points;for(let x=1;x<a.length&&!found;x++)for(let y=1;y<b.length;y++){const p=intersection(a[x-1],a[x],b[y-1],b[y]);if(p&&!inside(p)){crossings.push([paths[i].id,paths[j].id]);found=true;break}}}
 return {crossings,horizontalTangents:paths.every(p=>[p.start,p.end].every(([a,b])=>Math.abs(a.y-b.y)<.001&&Math.abs(a.x-b.x)>.01)),bands:paths.map(p=>({id:p.id,top:Math.min(...p.points.map(p=>p.y)),bottom:Math.max(...p.points.map(p=>p.y))}))};
}'''


# A stacked record has no internal vertical rules. Measure every cell against
# its actual record boundary and separately check type/key and name/comment gaps.
# Do not infer clearance from a production layout flag or requested padding.
PADDING = COLUMN_PADDING.replace(
    "return {name:title.textContent,columnar,box:bounds",
    "return {name:title.textContent,columnar,recordLayout:vertical.length===0,box:bounds",
).replace(
    "clearancePt:columnar?{left:(b.left-cuts[index]-halfStroke)*.75,right:(cuts[index+1]-b.right-halfStroke)*.75,top:(b.top-row.top-halfStroke)*.75,bottom:(row.bottom-b.bottom-halfStroke)*.75}:null",
    "clearancePt:(columnar||vertical.length===0)?{left:(b.left-(columnar?cuts[index]:row.left)-halfStroke)*.75,right:((columnar?cuts[index+1]:row.right)-b.right-halfStroke)*.75,top:(b.top-row.top-halfStroke)*.75,bottom:(row.bottom-b.bottom-halfStroke)*.75}:null",
).replace("tables.every(t=>t.columnar)", "tables.every(t=>t.columnar||t.recordLayout)")



def manuscripts():
    specs = {
        'foreign-branch-lr': ('fixtures/er-visibility-cases/er-visible-foreign-branch-lr.mmd', 'improve'),
        'foreign-branch-rl': ('fixtures/rc33-er-cases/four-table-rl.mmd', 'improve'),
        'plain-comments': ('fixtures/rc33-er-cases/four-table-comments.mmd', 'improve'),
        'styled-keys': ('fixtures/rc33-er-cases/four-table-styled.mmd', 'improve'),
        'lower-continuation': ('fixtures/rc33-er-cases/four-table-lower-continuation.mmd', 'improve'),
        'spaced-comment-control': ('fixtures/rc33-er-cases/four-table-spaced-comment-control.mmd', 'retain'),
        'authored-break-control': ('fixtures/rc33-er-cases/four-table-authored-break-control.mmd', 'retain'),
        'heavy-rule-control': ('fixtures/rc33-er-cases/four-table-heavy-rule-control.mmd', 'retain'),
        'vertical-control': ('fixtures/rc33-er-cases/four-table-vertical-control.mmd', 'retain'),
        'long-word-control': ('fixtures/rc33-er-cases/four-table-unbroken-control.mmd', 'retain'),
        'five-table-control': ('fixtures/rc33-er-cases/five-table-control.mmd', 'retain'),
        'branch-control': ('fixtures/er-paper-fit-cases/er-fit-branch-lr.mmd', 'retain'),
        'cycle-control': ('fixtures/er-paper-fit-cases/er-fit-cycle-lr.mmd', 'retain'),
        'chain-control': ('fixtures/paper-cases/er-audit-lr-preserve.mmd', 'retain'),
        'unbroken-control': ('fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd', 'retain'),
    }
    return {name:dict(source=(ROOT/path).read_text(),sourceFile=path,expectation=expectation) for name,(path,expectation) in specs.items()}


def direct_controls(page, output, source, baseline_svg):
    probe=output/'er-four-table-fit-probe.js'
    subprocess.run(['bun','build',str(ROOT/'tests/browser_er_four_table_fit.ts'),'--target=browser','--format=iife','--outfile='+str(probe)],check=True,capture_output=True)
    local=Path(unquote(urlparse(page.url).path)).parent/probe.name
    local.write_bytes(probe.read_bytes())
    page.add_script_tag(url=local.as_uri())
    script=r'''({svg:sourceSVG,source,control})=>{
      document.body.innerHTML=sourceSVG;
      const svg=document.querySelector('svg'),root=[...svg.children].find(g=>g.localName==='g'&&/^scale\(/u.test(g.getAttribute('transform')||''));
      if(root){const s=Number(/scale\(([^)]+)\)/u.exec(root.getAttribute('transform'))[1]),v=svg.viewBox.baseVal;svg.setAttribute('viewBox',[v.x/s,v.y/s,v.width/s,v.height/s].join(' '));root.removeAttribute('transform');svg.setAttribute('width',(v.width)+'px');svg.setAttribute('height',(v.height)+'px')}
      // The export paper background is added after native layout, so it is
      // not part of the direct layout-stage input. Remove only that owned shape.
      svg.querySelectorAll('rect[data-zg-role="paper"]').forEach(rect=>rect.remove());
      const path=svg.querySelector('path.relationshipLine'),node=svg.querySelector('g.node');
      if(control==='unknown-route')path.setAttribute('d',path.getAttribute('d').replace(/^M/u,'m'));
      if(control==='unknown-node-child'){const rect=document.createElementNS(svg.namespaceURI,'rect');rect.setAttribute('width','2');node.append(rect)}
      if(control==='unknown-extra-path'){const p=document.createElementNS(svg.namespaceURI,'path');p.setAttribute('d','M0,0 L5,5');node.querySelector('g.outer-path').append(p)}
      if(control==='unknown-row-path')node.querySelector('g.row-rect-odd > path').setAttribute('d','M0,0 L5,5');
      if(control==='unknown-label-path'){const p=document.createElementNS(svg.namespaceURI,'path');p.setAttribute('d','M0,0 L5,5');node.querySelector('g.label.name').append(p)}
      if(control==='unknown-outline-paint')node.querySelector('g.outer-path > path:last-child').style.fill='red';
      if(control==='translucent-outline-paint')node.querySelectorAll('g.outer-path > path').forEach(p=>p.style.fill='rgba(22,75,120,0.5)');
      if(control==='painted-fill-stroke'){const p=node.querySelector('g.outer-path > path:first-child');p.style.stroke='red';p.style.strokeWidth='1px'}
      if(control==='painted-background'){const b=node.querySelector('rect.background');b.style.stroke='red';b.style.strokeWidth='4px'}
      if(control==='unknown-nested-shape'){const rect=document.createElementNS(svg.namespaceURI,'rect');rect.setAttribute('width','2');node.querySelector('g.outer-path').append(rect)}
      if(control==='unknown-css-transform')node.style.transform='translateX(5px)';
      if(control==='root-transform')svg.setAttribute('transform','translate(2,3)');
      if(control==='same-rank-continuation'){const ns=[...svg.querySelectorAll('g.node')];ns[3].setAttribute('transform',ns[1].getAttribute('transform'))}
      if(control==='duplicate-node-id'){const ns=[...svg.querySelectorAll('g.node')];ns[3].id=ns[1].id}
      if(control==='source-type')source=source.replace('datetime reconciledAt','int reconciledAt');
      if(control==='source-key')source=source.replace('accountIdentifier PK','accountIdentifier FK');
      if(control==='source-comment')source=source.replace('accountIdentifier PK','accountIdentifier PK "Different comment"');
      if(control==='unknown-transform')node.setAttribute('transform',node.getAttribute('transform')+' rotate(5)');
      if(control==='unknown-marker'){const id=/url\(#([^)]*)\)/u.exec(path.getAttribute('marker-start'))[1];svg.querySelector('[id="'+id+'"]').remove()}
      if(control==='heavy-relation')path.style.strokeWidth='4px';
      if(control==='heavy-rule')node.querySelectorAll('path').forEach(p=>p.style.strokeWidth='4px');
      if(control==='missing-source')source='';
      if(control==='mismatched-record')source=source.replace('organizationIdentifier','otherOrganizationIdentifier');
      if(control==='source-relation')source=source.replace('LEDGER : records','REVIEW : records');
      if(control==='source-cardinality')source=source.replace('ACCOUNT ||--o{ LEDGER','ACCOUNT |o--o{ LEDGER');
      if(control==='source-caption')source=source.replace('REVIEW : reviewed','REVIEW : discarded');
      if(control==='source-pattern')source=source.replace('LEDGER }o--|| REVIEW','LEDGER }o..|| REVIEW');
      if(control==='duplicate-entity')source+='\n ACCOUNT {\n string anotherIdentifier\n }\n';
      if(control==='duplicate-relation')path.setAttribute('data-id',svg.querySelectorAll('path.relationshipLine')[1].getAttribute('data-id'));
      if(control==='authored-direction')source=source.replace('direction LR','direction TB');
      if(control==='authored-comment')source=source.replace('string accountIdentifier PK','string accountIdentifier PK "Authored<br/>comment"');
      if(control==='namespace-rollback')svg.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#kept');
      const before=new XMLSerializer().serializeToString(svg),attrs=()=>[...svg.attributes].map(a=>[a.name,a.value,a.namespaceURI]).sort(),beforeAttrs=attrs();
      const native=SVGGraphicsElement.prototype.getBBox,attribute=Element.prototype.setAttribute;let trips=0;
      if(control==='late-route-rollback')Element.prototype.setAttribute=function(name,value){if(name==='d'&&this.classList.contains('relationshipLine')&&++trips===2)throw Error('Injected second ER route write failure');return attribute.call(this,name,value)};
      if(['late-measurement-rollback','namespace-rollback'].includes(control))SVGGraphicsElement.prototype.getBBox=function(...a){if(this===svg&&this.querySelector('[data-zg-er-four-table-reflow]')){trips++;throw Error('Injected final ER branch measurement failure')}return native.apply(this,a)};
      let accepted;try{accepted=ZugumiErFourTableProbe(svg,{...Zugumi.paperPreset('A4'),...(control==='height-limit'?{heightPt:30}:control==='invalid-paper'?{heightPt:NaN}:{})},source)}finally{SVGGraphicsElement.prototype.getBBox=native;Element.prototype.setAttribute=attribute}
      const after=new XMLSerializer().serializeToString(svg),result={accepted,unchanged:before===after,attributesRestored:JSON.stringify(beforeAttrs)===JSON.stringify(attrs()),trips};
      if(control==='positive'){const second=ZugumiErFourTableProbe(svg,Zugumi.paperPreset('A4'),source);result.secondAccepted=second;result.secondUnchanged=after===new XMLSerializer().serializeToString(svg)}
      return result;
    }'''
    results={}
    for name in ['positive','missing-source','mismatched-record','source-relation','source-cardinality','source-caption','source-pattern','source-type','source-key','source-comment','authored-comment','authored-direction','duplicate-entity','duplicate-relation','unknown-route','unknown-node-child','unknown-nested-shape','unknown-extra-path','unknown-row-path','unknown-label-path','painted-background','unknown-outline-paint','translucent-outline-paint','painted-fill-stroke','unknown-css-transform','root-transform','same-rank-continuation','duplicate-node-id','unknown-transform','unknown-marker','heavy-rule','heavy-relation','height-limit','invalid-paper','late-route-rollback','late-measurement-rollback','namespace-rollback']:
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
    (args.output/'svg').mkdir(exist_ok=True)
    before_core=sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest()
    assert before_core==BASELINE,'Expected the actual RC32 renderer'
    core=sha256((args.dist/'zugumi.js').read_bytes()).hexdigest()
    records,failures,controls,versions={},[],{},{}
    page_errors=[]
    sources=manuscripts()
    if args.target_only:sources={'foreign-branch-lr':sources['foreign-branch-lr']}
    conditions=[(name,paper,'auto','preserve',{}) for name in sources for paper in ('A4','A5')]
    if not args.target_only:
        conditions += [(name,paper,'fixed','preserve',{}) for name in sources for paper in ('A4','A5')]
        conditions += [('foreign-branch-lr','A5','auto','auto',{})]
        conditions += [('foreign-branch-lr','A5','auto','preserve',extra) for extra in [
            {'appearance':{'paddingPt':12}},
            {'theme':{'schemaVersion':1,'id':'required-er-branch-padding','version':'1','sizes':{'paddingPt':12},'requiredProperties':['sizes.paddingPt']}},
            {'minFontSizePt':10},
            {'plannedScale':.8},
        ]]
    with browser_session(engine=args.browser,strict=True) as(context,environment,network):
        for phase,dist in [('before',args.previous_dist),('after',args.dist)]:
            with clean_consumer(context,dist=dist,with_beautiful=False) as page:
                page.on('pageerror',lambda error:page_errors.append(str(error)))
                versions[phase]=page.evaluate('Zugumi.version')
                if phase=='before':assert versions[phase]=='0.1.0-rc.32'
                for index,(name,paper,fit,orientation,extra) in enumerate(conditions):
                    spec=sources[name];source=spec['source']
                    key=f'{name}-{paper}'
                    if fit=='fixed':key+='-fixed'
                    elif orientation=='auto':key+='-auto-direction'
                    elif extra:key+='-option-'+str(index)
                    request=dict(source=source,paper=paper,fit=fit,orientation=orientation,**extra)
                    row=page.evaluate(MEASURE,request)
                    if not row['ok']:
                        failures.append(dict(case=key,phase=phase,reason='Render failed',diagnostics=row['diagnostics']))
                        records.setdefault(key,{})[phase]=row
                        continue
                    row.update(page.evaluate(TABLES));row['padding']=page.evaluate(PADDING);row['branchRoutes']=page.evaluate(BRANCH_ROUTES)
                    row['fourTableCount']=page.locator('[data-zg-er-four-table-reflow]').count()
                    row['rankWidthCount']=page.locator('[data-zg-er-rank-width]').count()
                    row['cycleTableCount']=page.locator('[data-zg-er-cycle-reflow]').count()
                    row['request']={k:v for k,v in request.items() if k!='source'}
                    row['actualSmallestTextPt']=actual_floor(row)
                    svg=row.pop('svg');path=args.output/'svg'/f'{key}-{phase}.svg';path.write_text(svg)
                    row.update(sourceFile=spec['sourceFile'],sourceSHA256=sha256(source.encode()).hexdigest(),svgFile=path.relative_to(args.output).as_posix(),svgSHA256=sha256(svg.encode()).hexdigest())
                    row['visibility']=page.evaluate(PROBE,svg)
                    saved=context.new_page();saved.goto(path.resolve().as_uri());saved.evaluate('document.fonts.ready')
                    row['reopenedPadding']=saved.evaluate(PADDING)
                    assert same_geometry(row['padding'],row['reopenedPadding']),(key,phase,'reopened physical spacing')
                    row['reopenedBranchRoutes']=saved.evaluate(BRANCH_ROUTES)
                    assert same_geometry(row['branchRoutes'],row['reopenedBranchRoutes']),(key,phase,'reopened relationship routes')
                    if fit=='auto' and not extra and orientation=='preserve':
                        image=args.output/f'{key}-{phase}.png';saved.locator('svg').screenshot(path=str(image))
                        row.update(pngFile=image.name,pngSHA256=sha256(image.read_bytes()).hexdigest())
                    saved.close();records.setdefault(key,{})[phase]=row
                    if phase!='after':continue
                    old=records[key]['before']
                    try:
                        # Auto orientation may choose the newly readable authored
                        # direction. Reuse all other topology, paint and cell checks.
                        compared=old if orientation=='preserve' else {**old,'native':{**old['native'],'selectedDirection':row['native']['selectedDirection']}}
                        inspect_pair(compared,row,key,fixed=fit=='fixed')
                        assert row['native']['sourceDirection']==old['native']['sourceDirection'],'authored direction metadata changed'
                        assert row['native']['orientationPolicy']==orientation,'orientation policy changed'
                        assert row['native']['smallestTextPt']>=old['native']['smallestTextPt']-.01,'text became smaller'
                        assert row['visibility']['idsUnique'] and row['visibility']['labelsMapped'],'caption mapping'
                        assert not row['visibility']['unknown'],'unknown marker measurement'
                        for metric in ('markerInkTextContacts','opaqueOccludedInkSamples'):
                            assert row['visibility'][metric]<=old['visibility'][metric],metric
                        assert len(row['visibility']['captionConflicts'])<=len(old['visibility']['captionConflicts']),'new caption/route/node contacts'
                        assert len(row['branchRoutes']['crossings'])<=len(old['branchRoutes']['crossings']),'shared-hub routes cross'
                        assert len(row['visibility']['markers'])==len(old['visibility']['markers']),'marker count'
                        for a,b in zip(old['visibility']['markers'],row['visibility']['markers']):
                            for field in ('edgeId','side','markerClass','definition','units','refX','refY'):
                                assert same_geometry(a[field],b[field]),'marker definition '+field
                            assert same_geometry([p['paint'] for p in a['parts']],[p['paint'] for p in b['parts']]),'marker paint changed'
                        # RC33 separately verifies this exact three-table cycle.
                        # Preserve all semantic/paint/marker checks above and only
                        # permit geometry changes after the dedicated adapter fits.
                        cycle = (name == 'cycle-control' and fit == 'auto'
                            and orientation == 'preserve' and not extra and row['cycleTableCount'] == 3)
                        if cycle:
                            assert old['sourcePreserved'] and row['sourcePreserved'], 'cycle source changed'
                            assert old['sourceFile'] == row['sourceFile'] == 'fixtures/er-paper-fit-cases/er-fit-cycle-lr.mmd', 'unexpected cycle manuscript'
                            assert old['sourceSHA256'] == row['sourceSHA256'], 'cycle source hash changed'
                            assert old['native']['selectedDirection'] == row['native']['selectedDirection'] == 'LR', 'cycle direction changed'
                            assert row['fits'] and not row['diagnostics'], 'cycle did not fit cleanly'
                            assert actual_floor(row) >= actual_floor(old) - .01, 'cycle type became smaller'
                            assert all(table['layout'] == 'stacked' for table in row['tables']), 'cycle records not recognized'
                        # RC40 adds one bounded LR rank allocation for this exact
                        # A4 manuscript. Keep every former guard above, require
                        # its independently measured target contract, and leave
                        # A5, fixed and explicit-setting controls unchanged.
                        rank_width = (name == 'long-word-control' and paper == 'A4' and fit == 'auto'
                            and orientation == 'preserve' and not extra and row['rankWidthCount'] == 4)
                        if rank_width:
                            assert old['sourceFile'] == row['sourceFile'] == 'fixtures/rc33-er-cases/four-table-unbroken-control.mmd'
                            assert old['sourceSHA256'] == row['sourceSHA256']
                            def require(condition, message):
                                assert condition, message
                            validate_allocation_geometry(old, row, require)
                        protected=fit=='fixed' or (spec['expectation']=='retain' and not cycle and not rank_width) or 'appearance' in extra or 'theme' in extra
                        if protected:
                            for field in ('tables','captions','routes','dimensions','fits'):
                                assert same_geometry(old[field],row[field]),'protected geometry changed: '+field
                            assert not row['fourTableCount'],'protected manuscript was reflowed'
                        if fit=='auto' and paper=='A5' and orientation=='preserve' and spec['expectation']=='improve' and not extra:
                            assert not old['fits'],'baseline must reproduce the overflow'
                            assert row['fits'] and not row['diagnostics'],'A5 four-table drawing did not fit cleanly'
                            assert row['fourTableCount']==4,'four-table candidate was not applied'
                        if row['fourTableCount']:
                            assert row['padding']['complete'],'incomplete cell geometry'
                            assert min(row['padding']['minimumClearancePt'].values())>=MIN_CLEARANCE_PT-.02,'insufficient physical cell padding'
                            assert min(row['padding']['minimumTitleClearancePt'].values())>=MIN_CLEARANCE_PT-.02,'insufficient heading padding'
                            assert row['branchRoutes']['horizontalTangents'],'cardinality orientation changed'
                            assert not row['branchRoutes']['crossings'],'new branch paths cross'
                        if extra.get('minFontSizePt'):
                            assert row['native']['smallestTextPt']>=extra['minFontSizePt']-.01,'explicit physical type floor'
                    except AssertionError as error:
                        failures.append(dict(case=key,phase=phase,reason=str(error)))
                if phase=='after' and not args.target_only:
                    try:
                        original=(args.output/records['foreign-branch-lr-A5-fixed']['before']['svgFile']).read_text()
                        controls=direct_controls(page,args.output,sources['foreign-branch-lr']['source'],original)
                    except AssertionError as error:
                        failures.append(dict(case='direct-controls',phase=phase,reason=str(error)))
        assert not page_errors and not network,(page_errors,network)
    assert sha256((args.dist/'zugumi.js').read_bytes()).hexdigest()==core,'Build changed during verification'
    result=dict(kind='er-four-table-paper-fit-comparison',version=versions['after'],coreSHA256=core,baselineCoreSHA256=before_core,
        baselineVersion=versions['before'],browser=environment,strictEnvironment=True,minimumClearancePt=MIN_CLEARANCE_PT,passed=not failures,
        conditions=len(records),cases=records,directControls=controls,pageErrors=page_errors,externalRequests=network,failures=failures,
        sourceInventory=[dict(id=name,sourceFile=spec['sourceFile'],sourceSHA256=sha256(spec['source'].encode()).hexdigest(),expectation=spec['expectation']) for name,spec in sources.items()],
        generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),measurementSHA256=sha256((MEASURE+TABLES+PADDING+PROBE+BRANCH_ROUTES).encode()).hexdigest(),visibilityProbeSHA256=sha256(PROBE_PATH.read_bytes()).hexdigest())
    write_json(args.output/f'er-four-table-fit-{args.browser}.json',result)
    print(json.dumps({'browser':args.browser,'conditions':len(records),'directControls':len(controls),'passed':not failures,'failures':failures,
        'improved':[key for key,pair in records.items() if pair.get('after',{}).get('fourTableCount',0)>0]},ensure_ascii=False),flush=True)
    if failures and not args.record_failure:raise SystemExit(1)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
    parser.add_argument('--previous-dist',type=Path,required=True)
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--target-only',action='store_true')
    parser.add_argument('--record-failure',action='store_true')
    run(parser.parse_args())
