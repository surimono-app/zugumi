"""Source, paint, geometry and transactional controls for staggered ER layout."""
from hashlib import sha256
from pathlib import Path
import subprocess
from urllib.parse import unquote, urlparse

NAMES = (
    'positive-8', 'positive-9', 'positive-10',
    'source-empty', 'source-type', 'source-name', 'source-key', 'source-comment',
    'source-relation', 'source-cardinality', 'source-caption', 'source-direction', 'duplicate-entity',
    'unknown-child', 'unknown-route', 'unknown-marker', 'duplicate-node-id', 'duplicate-relation-id',
    'heavy-rule', 'node-opacity', 'outer-opacity', 'node-visibility', 'outer-display', 'body-tspan-stroke', 'caption-tspan-stroke',
    'height-limit', 'width-limit', 'invalid-paper',
    'late-route-throw', 'late-measurement-throw', 'namespace-rollback',
    'late-route-geometry', 'late-node-geometry', 'late-row-geometry', 'late-marker-paint',
    'late-text', 'late-caption', 'late-final-identity',
)

SCRIPT = r'''({drawing,source,control}) => {
 document.body.innerHTML=drawing;
 const svg=document.querySelector('svg'),root=[...svg.children].find(g=>g.localName==='g'&&/^scale\(/u.test(g.getAttribute('transform')||''));
 let scale=1;
 if(root){scale=Number(/scale\(([^)]+)\)/u.exec(root.getAttribute('transform'))[1]);const b=svg.viewBox.baseVal;svg.setAttribute('viewBox',[b.x/scale,b.y/scale,b.width/scale,b.height/scale].join(' '));root.removeAttribute('transform');}
 svg.querySelectorAll('rect[data-zg-role="paper"]').forEach(rect=>rect.remove());
 const view=svg.viewBox.baseVal;
 svg.setAttribute('width',view.width*.75*scale+'pt');svg.setAttribute('height',view.height*.75*scale+'pt');
 const path=svg.querySelector('path.relationshipLine'),node=svg.querySelector('g.node');
 if(control==='source-empty')source='';
 if(control==='source-type')source=source.replace('string operatorIdentifier','int operatorIdentifier');
 if(control==='source-name')source=source.replace('operatorIdentifier','otherIdentifier');
 if(control==='source-key')source=source.replace('operatorIdentifier PK','operatorIdentifier FK');
 if(control==='source-comment')source=source.replace('operatorIdentifier PK','operatorIdentifier PK "Changed comment"');
 if(control==='source-relation')source=source.replace('OPERATOR ||--o{ AUDIT_EVENT','DOCUMENT ||--o{ AUDIT_EVENT');
 if(control==='source-cardinality')source=source.replace('OPERATOR ||--o{','OPERATOR |o--o{');
 if(control==='source-caption')source=source.replace(': executes',': different');
 if(control==='source-direction')source=source.replace('direction LR','direction TB');
 if(control==='duplicate-entity')source+='\nOPERATOR {\n string duplicate\n}\n';
 if(control==='unknown-child'){const el=document.createElementNS(svg.namespaceURI,'rect');el.setAttribute('width','3');node.append(el);}
 if(control==='unknown-route')path.setAttribute('d',path.getAttribute('d').replace(/^M/u,'m'));
 if(control==='unknown-marker')document.getElementById(/#([^)]*)/u.exec(path.getAttribute('marker-start'))[1]).remove();
 if(control==='duplicate-node-id')svg.querySelectorAll('g.node')[1].id=node.id;
 if(control==='duplicate-relation-id')svg.querySelectorAll('path.relationshipLine')[1].setAttribute('data-id',path.getAttribute('data-id'));
 if(control==='heavy-rule')node.querySelectorAll('path').forEach(p=>p.style.strokeWidth='4px');
 if(control==='node-opacity')node.style.opacity='.5';
 if(control==='outer-opacity')node.querySelector('g.outer-path').style.opacity='.5';
 if(control==='node-visibility')node.style.visibility='hidden';
 if(control==='outer-display')node.querySelector('g.outer-path').style.display='none';
 if(control==='body-tspan-stroke'){const t=node.querySelector('g.attribute-name tspan:last-child');t.style.stroke='red';t.style.strokeWidth='20px';}
 if(control==='caption-tspan-stroke'){const t=svg.querySelector('g.edgeLabel tspan:last-child');t.style.stroke='red';t.style.strokeWidth='20px';}
 if(control==='namespace-rollback')svg.setAttributeNS('urn:zugumi:retained','retained:state','original');
 const paper={...Zugumi.paperPreset('A5'),plannedScale:scale};
 if(control==='height-limit')paper.heightPt=40;
 if(control==='width-limit')paper.widthPt=100;
 if(control==='invalid-paper')paper.widthPt=NaN;
 const serialize=()=>new XMLSerializer().serializeToString(svg);
 const before=serialize(),attrs=()=>[...svg.attributes].map(a=>[a.namespaceURI,a.name,a.value]).sort(),beforeAttrs=attrs();
 const attr=Element.prototype.setAttribute,bbox=SVGGraphicsElement.prototype.getBBox,NativeError=globalThis.Error;
 let trips=0,routeWrites=0,done=false;const errors=[];
 globalThis.Error=class extends NativeError{constructor(message,...args){super(message,...args);errors.push(String(message));}};
 Element.prototype.setAttribute=function(name,value){
   if(name==='d'&&this.classList.contains('relationshipLine')){
     routeWrites++;
     if(control==='late-route-throw'&&routeWrites===2){trips++;throw new Error('Injected second route write');}
     if(control==='late-route-geometry'&&!done){done=true;trips++;value+=' L0,0';}
     if(!done&&['late-row-geometry','late-marker-paint','late-text','late-caption'].includes(control)){
       done=true;trips++;
       if(control==='late-row-geometry')attr.call(node.querySelector('g.row-rect-odd path'),'d','M0,0 H400 V400 H0 Z');
       if(control==='late-marker-paint'){const id=/#([^)]*)/u.exec(this.getAttribute('marker-start'))[1];svg.querySelector('[id="'+id+'"] path').style.strokeWidth='9px';}
       if(control==='late-text')node.querySelector('g.attribute-name text').textContent+='changed';
       if(control==='late-caption')svg.querySelector('g.edgeLabel text').textContent+='changed';
     }
   }
   if(control==='late-node-geometry'&&!done&&name==='transform'&&this===node&&svg.querySelector('[data-zg-er-row-layout="stacked"]')){done=true;trips++;value+=' translate(5,0)';}
   const result=attr.call(this,name,value);
   if(control==='late-final-identity'&&!done&&this===svg&&name==='viewBox'&&svg.querySelector('[data-zg-er-staggered-branch]')){done=true;trips++;attr.call(svg,'data-unexpected','changed');}
   return result;
 };
 SVGGraphicsElement.prototype.getBBox=function(...args){
   if(['late-measurement-throw','namespace-rollback'].includes(control)&&this===svg&&svg.querySelector('[data-zg-er-staggered-branch]')){trips++;throw new Error('Injected final SVG measurement');}
   return bbox.apply(this,args);
 };
 let accepted;try{accepted=ZugumiErStaggeredBranchProbe(svg,paper,source);}
 finally{Element.prototype.setAttribute=attr;SVGGraphicsElement.prototype.getBBox=bbox;globalThis.Error=NativeError;}
 const after=serialize();
 const row={accepted,unchanged:before===after,attributesRestored:JSON.stringify(beforeAttrs)===JSON.stringify(attrs()),trips,routeWrites,errors,source,scale,before,after};
 if(control.startsWith('positive-')){
   row.secondAccepted=ZugumiErStaggeredBranchProbe(svg,paper,source);row.secondUnchanged=after===serialize();
   const b=svg.viewBox.baseVal;svg.setAttribute('width',b.width*.75*scale+'pt');svg.setAttribute('height',b.height*.75*scale+'pt');
   row.delivered=serialize();
 }
 return row;
}'''


def direct_controls(page, output, inputs, root):
    from inspect_er_paper_fit import TABLES, actual_floor, same_geometry, semantic_tables
    from inspect_er_four_table_fit import PADDING, BRANCH_ROUTES
    from inspect_er_visibility import PROBE
    from inspect_er_horizontal_clearance import NAME_BOUNDS
    from er_comment_branch_contract import TEXT_FLOORS
    from inspect_er_plain_branch_width import GEOMETRY
    paint = (root / 'tests/browser_er_staggered_paint.js').read_text()
    staggered = (root / 'tests/browser_er_staggered_geometry.js').read_text()
    folder=output/'direct-controls'
    folder.mkdir(exist_ok=True)
    probe=folder/'staggered-probe.js'
    subprocess.run(['bun','build',str(root/'tests/browser_er_staggered_branch.ts'),'--target=browser',
                    '--outfile='+str(probe)],check=True,capture_output=True)
    local=Path(unquote(urlparse(page.url).path)).parent/probe.name
    local.write_bytes(probe.read_bytes());page.add_script_tag(url=local.as_uri())
    results={};bindings={}
    for name in NAMES:
        floor=int(name.rsplit('-',1)[1]) if name.startswith('positive-') else 9
        drawing,source,input_row=inputs[floor]
        row=page.evaluate(SCRIPT,dict(drawing=drawing,source=source,control=name))
        before=row.pop('before');after=row.pop('after');source=row.pop('source')
        for phase,svg in [('before',before),('after',after)]:
            path=folder/f'{name}-{phase}.svg';path.write_text(svg)
            row[phase+'SVGFile']=path.relative_to(output).as_posix()
            row[phase+'SVGSHA256']=sha256(svg.encode()).hexdigest()
        if 'delivered' in row:
            svg=row.pop('delivered');path=folder/f'{name}-delivered.svg';path.write_text(svg)
            row.update(deliveredSVGFile=path.relative_to(output).as_posix(),deliveredSVGSHA256=sha256(svg.encode()).hexdigest())
            row['paintAuditBefore'] = page.evaluate(paint, before)
            row['tablesBefore'] = page.evaluate(TABLES)
            row['visibilityBefore'] = page.evaluate(PROBE, before)
            row['paintAudit'] = page.evaluate(paint, svg)
            row.update(page.evaluate(TABLES))
            row.update(padding=page.evaluate(PADDING), branchRoutes=page.evaluate(BRANCH_ROUTES),
                       geometry=page.evaluate(GEOMETRY), identifierBounds=page.evaluate(NAME_BOUNDS),
                       textFloors=page.evaluate(TEXT_FLOORS), staggeredGeometry=page.evaluate(staggered),
                       staggeredBranchCount=page.locator('[data-zg-er-staggered-branch]').count(),
                       visibility=page.evaluate(PROBE, svg))
            row['actualSmallestTextPt'] = actual_floor(row)
            with page.context.new_page() as saved:
                saved.goto(path.resolve().as_uri()); saved.evaluate('document.fonts.ready')
                for field, script in (('Tables', TABLES), ('Padding', PADDING), ('BranchRoutes', BRANCH_ROUTES),
                    ('Geometry', GEOMETRY), ('Identifiers', NAME_BOUNDS), ('TextFloors', TEXT_FLOORS),
                    ('StaggeredGeometry', staggered)):
                    row['reopened' + field] = saved.evaluate(script)
                    expected = ({k: row[k] for k in ('coordinateSpace', 'tables', 'captions')} if field == 'Tables' else
                        row['identifierBounds'] if field == 'Identifiers' else row[field[0].lower() + field[1:]])
                    assert same_geometry(row['reopened' + field], expected), (name, 'reopened', field)
                row['reopenedStaggeredBranchCount'] = saved.locator('[data-zg-er-staggered-branch]').count()
                # The paint observer replaces document.body, so execute it in a
                # normal HTML consumer with the exact reopened serialized bytes.
                reopened = saved.locator('svg').evaluate('(svg)=>svg.outerHTML')
            row['reopenedPaintAudit'] = page.evaluate(paint, reopened)
            assert same_geometry(row['paintAudit'], row['reopenedPaintAudit']), (name, 'reopened paint')
            assert semantic_tables(row['tablesBefore']) == semantic_tables(row), (name, 'source ownership')
            assert row['staggeredBranchCount'] == row['reopenedStaggeredBranchCount'] == 3
            assert row['actualSmallestTextPt'] >= floor - .01
            assert row['padding']['complete'] and min(row['padding']['minimumClearancePt'].values()) >= 1.98
            assert min(row['padding']['minimumTitleClearancePt'].values()) >= 1.98
            assert not row['staggeredGeometry']['traversals'] and not row['staggeredGeometry']['tableContacts']
            for field in ('visibleTextContacts', 'visibleOtherRouteContacts', 'visibleOtherMarkerContacts', 'outsideViewBox'):
                assert row['paintAudit'][field] == 0, (name, 'paint', field)
            for previous, current in zip(row['paintAuditBefore']['parts'], row['paintAudit']['parts']):
                for field in ('edge', 'side', 'part', 'samples', 'visible', 'occludedByNode', 'occludedByOtherShape'):
                    assert previous[field] == current[field], (name, 'marker masking', field, previous, current)

        bindings[name]=dict(source=source,sourceSHA256=sha256(source.encode()).hexdigest(),inputSVGFile=input_row['svgFile'],
                            inputSVGSHA256=input_row['svgSHA256'],probeFile=probe.relative_to(output).as_posix(),
                            probeSHA256=sha256(probe.read_bytes()).hexdigest())
        if name.startswith('positive-'):
            assert row['accepted'] and not row['unchanged'] and not row['secondAccepted'] and row['secondUnchanged'],(name,row)
        else:
            assert not row['accepted'] and row['unchanged'] and row['attributesRestored'],(name,row)
            if name.startswith('late-') or name=='namespace-rollback':
                assert row['trips']>0,(name,'injection not reached',row)
        results[name]=row
    return results,bindings
