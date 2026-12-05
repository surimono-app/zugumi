"""Exercise bounded ER caption adapter on actual saved RC21 SVGs, including refusal and rollback."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,write_json

CONTROLS={
 'clearance-above':2,'colored-background':2,'author-text-color':2,'clearance-below':2,'one-caption-blocked':1,
 'both-directions-blocked':0,'missing-edge-id':0,'duplicate-edge-id':0,'missing-label-id':0,'duplicate-label-id':0,
 'unknown-label-id':0,'missing-node-id':0,'duplicate-node-id':0,'unknown-marker-path':0,'marker-viewbox':0,
 'marker-transform':0,'marker-css-transform':0,'marker-unknown-units':0,'marker-ref':0,'relative-route':0,
 'curved-route':0,'middle-marker':0,'label-css-transform':0,'ancestor-filter':0,'foreign-object':0,
 'nested-svg':0,'fractional-scale':0,'fractional-skew':0,'missing-viewbox':0,'late-measurement-rollback':0,
 'unknown-foreign-marker':0,'bounded-height-growth':2,'height-budget-blocked':0,'height-growth-rollback':0,
}
PROBE=r'''async ({source,control})=>{
 const doc=new DOMParser().parseFromString(source,'image/svg+xml');
 document.body.replaceChildren(document.importNode(doc.documentElement,true));await document.fonts.ready;
 const svg=document.querySelector('svg'),labels=[...svg.querySelectorAll('g.edgeLabel')],edges=[...svg.querySelectorAll('path.relationshipLine')],nodes=[...svg.querySelectorAll('g.node')];
 const marker=svg.querySelector('marker'),path=marker.querySelector('path'),label=labels[0],inner=label.querySelector('g.label[data-id]');
 const root=svg.getScreenCTM().inverse();
 const box=el=>{const b=el.getBBox(),m=root.multiply(el.getScreenCTM());return {x:b.x+m.e,y:b.y+m.f,width:b.width,height:b.height}};
 const b=box(label),edgeBox=box(edges[0]),vb=svg.viewBox.baseVal;
 const rectangle=(x,y,width,height)=>{const r=document.createElementNS(svg.namespaceURI,'rect');r.setAttribute('x',x);r.setAttribute('y',y);r.setAttribute('width',width);r.setAttribute('height',height);r.setAttribute('fill','#f8f8f8');r.setAttribute('data-control-obstacle',control);svg.append(r)};
 let mutation='none';
 if(control==='colored-background'){for(const r of svg.querySelectorAll('g.edgeLabel rect.background'))r.setAttribute('fill','#f4ecd8');mutation='existing label backgrounds fill=#f4ecd8'}
 if(control==='author-text-color'){for(const t of svg.querySelectorAll('g.edgeLabel text,g.edgeLabel tspan'))t.setAttribute('fill','#31708a');mutation='existing label text and spans fill=#31708a'}
 if(control==='clearance-below'){rectangle(vb.x,vb.y,vb.width,edgeBox.y-vb.y-2);mutation='opaque obstacle across upper half of viewport'}
 if(control==='one-caption-blocked'){rectangle(b.x-2,vb.y,b.width+4,vb.height);mutation='opaque obstacle spanning first caption column'}
 if(control==='both-directions-blocked'){rectangle(vb.x,vb.y,vb.width,vb.height);mutation='opaque obstacle spanning whole viewport'}
 if(control==='missing-edge-id'){edges[0].removeAttribute('data-id');mutation='remove first relationship data-id'}
 if(control==='duplicate-edge-id'){edges[1].setAttribute('data-id',edges[0].getAttribute('data-id'));mutation='duplicate relationship data-id'}
 if(control==='missing-label-id'){inner.removeAttribute('data-id');mutation='remove first label data-id'}
 if(control==='duplicate-label-id'){labels[1].querySelector('[data-id]').setAttribute('data-id',inner.getAttribute('data-id'));mutation='duplicate label data-id'}
 if(control==='unknown-label-id'){inner.setAttribute('data-id','unowned-control-label');mutation='replace label data-id with unknown ID'}
 if(control==='missing-node-id'){nodes[0].removeAttribute('id');mutation='remove first table id'}
 if(control==='duplicate-node-id'){nodes[1].id=nodes[0].id;mutation='duplicate table id'}
 if(control==='unknown-marker-path'){path.setAttribute('d',path.getAttribute('d')+' L100,100');mutation='append unknown segment to used marker'}
 if(control==='marker-viewbox'){marker.setAttribute('viewBox','0 0 18 18');mutation='add marker viewBox'}
 if(control==='marker-transform'){marker.setAttribute('transform','translate(1,0)');mutation='add marker transform attribute'}
 if(control==='marker-css-transform'){path.style.transform='translateX(1px)';mutation='add CSS transform to marker path'}
 if(control==='marker-unknown-units'){marker.setAttribute('markerUnits','unknown');mutation='unknown markerUnits value'}
 if(control==='marker-ref'){marker.setAttribute('refX','1');mutation='change marker refX'}
 if(control==='relative-route'){const p=edges[0],l=p.getTotalLength(),a=p.getPointAtLength(0),z=p.getPointAtLength(l);p.setAttribute('d',`M${a.x},${a.y} l${z.x-a.x},${z.y-a.y}`);mutation='equivalent relative route command'}
 if(control==='curved-route'){const p=edges[0],l=p.getTotalLength(),a=p.getPointAtLength(0),z=p.getPointAtLength(l);p.setAttribute('d',`M${a.x},${a.y} Q${(a.x+z.x)/2},${a.y-5} ${z.x},${z.y}`);mutation='bend relationship route by 5px'}
 if(control==='middle-marker'){edges[0].setAttribute('marker-mid',edges[0].getAttribute('marker-start'));mutation='add marker-mid'}
 if(control==='label-css-transform'){label.style.transform='translateY(1px)';mutation='add authored CSS label transform'}
 if(control==='ancestor-filter'){label.parentElement.style.filter='blur(1px)';mutation='add filter to label ancestor'}
 if(control==='foreign-object'){const element=document.createElementNS(svg.namespaceURI,'foreignObject');element.setAttribute('width','1');element.setAttribute('height','1');svg.append(element);mutation='add unknown foreignObject'}
 if(control==='nested-svg'){const element=document.createElementNS(svg.namespaceURI,'svg');element.setAttribute('width','100');element.setAttribute('height','100');svg.append(element);mutation='add nested SVG viewport'}
 if(control==='fractional-scale'){edges[0].setAttribute('transform','scale(1.0005)');mutation='near-identity scale that older relative helper tolerated'}
 if(control==='fractional-skew'){edges[0].setAttribute('transform','matrix(1,0.0005,0,1,0,0)');mutation='near-identity skew that older relative helper tolerated'}
 if(control==='missing-viewbox'){svg.removeAttribute('viewBox');mutation='remove original viewport'}
 if(control==='unknown-foreign-marker'){const extra=document.createElementNS(svg.namespaceURI,'path');extra.setAttribute('d','M100,70L150,70');extra.setAttribute('marker-end',edges[0].getAttribute('marker-end'));extra.setAttribute('stroke','#303437');svg.append(extra);mutation='add unclassified path with a referenced cardinality marker'}
 let request;
 if(['bounded-height-growth','height-budget-blocked','height-growth-rollback'].includes(control)){for(const background of svg.querySelectorAll('g.edgeLabel rect.background')){const m=root.multiply(background.getScreenCTM());background.setAttribute('y',String(vb.y+4-m.f));background.setAttribute('height',String(vb.height-8))}request={widthPt:1000,heightPt:control==='height-budget-blocked'?vb.height*.75:1000,plannedScale:1};mutation='enlarge only existing background heights to viewport height minus 8px, with explicit vertical paper budget'}
 let trips=0;
 if(['late-measurement-rollback','height-growth-rollback'].includes(control)){const native=svg.getBBox.bind(svg);svg.getBBox=()=>{if(svg.querySelector('[data-zg-er-label-clearance]')){trips++;throw Error('controlled late geometry failure')}return native()};mutation='throw on final root getBBox only after a caption has moved'}
 const before=svg.outerHTML,beforeInner=svg.innerHTML,viewBox=svg.getAttribute('viewBox');
 const count=zugumiErVisibilityProbe.apply(svg,request),after=svg.outerHTML;
 const second=zugumiErVisibilityProbe.apply(svg,request),stable=after===svg.outerHTML;
 return {count,second,stable,trips,unchanged:before===after,contentRestored:beforeInner===svg.innerHTML,viewportUnchanged:viewBox===svg.getAttribute('viewBox'),mutation,request,
  moved:[...svg.querySelectorAll('[data-zg-er-label-clearance]')].map(g=>({id:g.querySelector('[data-id]')?.getAttribute('data-id'),text:g.textContent,direction:g.getAttribute('data-zg-er-label-clearance'),transform:g.getAttribute('transform')})),before,after};
}'''

def run(args):
 args.output.mkdir(parents=True,exist_ok=True);(args.output/'svg').mkdir(exist_ok=True)
 probe_file=args.output/('er-visibility-controls-probe-'+args.browser+'.js')
 subprocess.run(['bun','build',str(ROOT/'tests/browser_er_visibility.ts'),'--target=browser','--format=iife','--outfile='+str(probe_file)],check=True,capture_output=True)
 receipt_path=ROOT/'evidence/rc21/er'/('er-paper-fit-'+args.browser+'.json');receipt_bytes=receipt_path.read_bytes();receipt=json.loads(receipt_bytes)
 core=sha256((args.dist/'zugumi.js').read_bytes()).hexdigest();cases={};errors=[]
 with browser_session(engine=args.browser,strict=True) as(ctx,environment,network):
  assert environment==receipt['environment']
  page=ctx.new_page();page.on('pageerror',lambda error:errors.append(str(error)));page.set_content('<html lang="ja"><body></body></html>');page.add_script_tag(path=str(probe_file))
  for case in ('er-audit-lr-preserve','er-fit-audit-rl'):
   row=receipt['cases'][case+'-A5']['after'];source_file=ROOT/'evidence/rc21/er'/row['svgFile'];source=source_file.read_bytes();assert sha256(source).hexdigest()==row['svgSHA256']
   for control,expected in CONTROLS.items():
    result=page.evaluate(PROBE,dict(source=source.decode(),control=control));key=case+'-'+control
    assert result['count']==expected,(key,result['count'],expected)
    assert result['second']==0 and result['stable'] and (result['viewportUnchanged'] or control=='bounded-height-growth'),(key,'idempotence or viewport')
    if not expected:assert result['unchanged'],(key,'refusal changed SVG')
    if control in ('late-measurement-rollback','height-growth-rollback'):assert result['trips']==2 and result['contentRestored'],(key,'late rollback did not execute')
    for phase in ('before','after'):
     artwork=result.pop(phase);file=args.output/'svg'/(key+'-'+phase+'-'+args.browser+'.svg');file.write_text(artwork);result[phase]={'svgFile':'svg/'+file.name,'svgSHA256':sha256(artwork.encode()).hexdigest()}
    result.update(sourceFile=row['sourceFile'],sourceSHA256=row['sourceSHA256'],inputSVGFile=str(source_file.relative_to(ROOT)),inputSVGSHA256=row['svgSHA256'],inputCoreSHA256=receipt['coreSHA256'],expectedMoved=expected)
    cases[key]=result
  assert not errors and not network
 write_json(args.output/('visibility-controls-'+args.browser+'.json'),dict(environment=environment,coreSHA256=core,inputReceiptSHA256=sha256(receipt_bytes).hexdigest(),generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),probeSHA256=sha256(probe_file.read_bytes()).hexdigest(),probeFile=probe_file.name,measurementSHA256=sha256(PROBE.encode()).hexdigest(),modulesSHA256={path:sha256((ROOT/path).read_bytes()).hexdigest() for path in ('src/native-er-clearance.ts','src/native-er-visibility.ts','src/engines/class-reflow.ts','tests/browser_er_visibility.ts')},cases=cases,pageErrors=errors,externalRequests=network))
 print(args.browser,len(cases),'ER visibility controls passed',flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=('chromium','webkit'),required=True);p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--output',type=Path,default=ROOT/'evidence/rc22/er-controls');run(p.parse_args())
