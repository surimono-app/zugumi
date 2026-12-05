"""Compare real RC20/RC21 state drawings and verify marker paint with native SVG hit testing."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_native_orientation import MEASURE
from inspect_state_refinements import STATE_EXTRA
EXISTING_GEOMETRY = STATE_EXTRA.replace(".filter(n=>!n.closest('defs'))", ".filter(n=>!n.closest('defs')&&!n.hasAttribute('data-zg-state-label-background'))")
TEXT_GEOMETRY = "[...document.querySelectorAll('svg text,svg tspan')].filter(t=>!t.closest('defs')).map(t=>({text:t.textContent,attributes:['x','y','dx','dy','text-anchor','transform','font-size'].map(k=>t.getAttribute(k)),matrix:[t.getCTM().a,t.getCTM().b,t.getCTM().c,t.getCTM().d,t.getCTM().e,t.getCTM().f]}))"

SOURCES = [('state-refinement-cases', 'state-compact-identifiers'), ('state-identifier-fit-cases', 'state-fit-edge-lr')]
CONTROLS = ('available', 'bevel', 'thick-stroke', 'round-join', 'non-scaling-stroke', 'unbounded-miter', 'curved-tail')


def manuscripts():
    rows = [(ROOT / 'fixtures' / folder / (name + '.mmd')) for folder, name in SOURCES]
    folder = ROOT / 'fixtures/state-marker-clearance-cases'
    rows.extend(folder / (row['id'] + '.mmd') for row in json.loads((folder / 'manifest.json').read_text())['cases'])
    return rows


MARKER_PROBE = r'''({svg,source,control}) => {
 document.body.innerHTML=svg;const root=document.querySelector('svg');
 for(const patch of root.querySelectorAll('[data-zg-state-label-background]'))patch.remove();
 const tips=[...root.querySelectorAll('marker path')];
 if(control==='bevel')for(const tip of tips)tip.style.strokeLinejoin='bevel';
 if(control==='thick-stroke')for(const tip of tips)tip.style.strokeWidth='8px';
 if(control==='round-join')for(const tip of tips)tip.style.strokeLinejoin='round';
 if(control==='non-scaling-stroke')for(const tip of tips)tip.style.vectorEffect='non-scaling-stroke';
 if(control==='unbounded-miter')for(const tip of tips)tip.style.strokeMiterlimit='99';
 if(control==='curved-tail')root.querySelector('path[data-edge="true"]').setAttribute('d','M0,0 C10,1 20,2 30,4');
 const staticInk=()=>{const copy=root.cloneNode(true);for(const patch of copy.querySelectorAll('[data-zg-state-label-background]'))patch.remove();return copy.outerHTML;};
 const before=root.outerHTML,original=staticInk();
 const protectedLabels=ZugumiStateMarkerProbe.protect(root,source,'#ffffff');
 const target=[...root.querySelectorAll('g.edgeLabel')].find(g=>g.querySelector('text')?.textContent.replace(/\s+/g,'')==='tokenreceived');
 const patches=[...target.querySelectorAll('[data-zg-state-label-background]')].map(p=>({x:+p.getAttribute('x'),y:+p.getAttribute('y'),width:+p.getAttribute('width'),height:+p.getAttribute('height')}));
 const after=root.outerHTML,once=root.outerHTML;ZugumiStateMarkerProbe.protect(root,source,'#ffffff');
 return {before,after,staticInkUnchanged:original===staticInk(),idempotent:once===root.outerHTML,protectedLabels,targetPatches:patches};
}'''

NATIVE_AGREEMENT = r'''() => {
 document.body.innerHTML='<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><path d="M19,7 L9,13 L14,7 L9,1 Z" fill="black" stroke="black"/></svg>';
 const path=document.querySelector('path'),records=[];
 for(const width of [0,1,4,8])for(const join of ['miter','bevel'])for(const limit of [1,4]) {
  path.style.strokeWidth=String(width);path.style.strokeLinejoin=join;path.style.strokeMiterlimit=String(limit);
  const paint=ZugumiStateMarkerProbe.paint(width,join,limit);let tested=0,painted=0,missed=0;
  for(let y=-12;y<=26;y+=.5)for(let x=-10;x<=40;x+=.5) {
   const p=new DOMPoint(x,y),native=path.isPointInFill(p)||path.isPointInStroke(p);
   const planned=paint.some(poly=>ZugumiStateMarkerProbe.touches(poly,{left:x,top:y,right:x,bottom:y},0));
   tested++;if(native)painted++;if(native&&!planned)missed++;
  }
  records.push({strokeWidth:width,join,miterLimit:limit,tested,painted,missed});
 }
 return records;
}'''


def save_svg(row, output, stem):
    raw=row.pop('svg');path=output.parent/'marker-clearance-svg'/(stem+'.svg');path.parent.mkdir(exist_ok=True)
    path.write_text(raw);row.update(svgFile=path.relative_to(output.parent).as_posix(),svgSHA256=sha256(raw.encode()).hexdigest())


def run(args):
    args.output.parent.mkdir(parents=True,exist_ok=True)
    cases={};fixed={};controls={};errors=[];baseline_svg=None
    with tempfile.TemporaryDirectory(prefix='zugumi-state-marker-') as tmp:
        probe=Path(tmp)/'probe.js'
        subprocess.run(['bun','build',str(ROOT/'tests/browser_state_marker_clearance.ts'),'--target','browser','--outfile',str(probe)],check=True,capture_output=True)
        with browser_session(engine=args.browser,strict=True) as (ctx,env,network):
            for phase,dist in [('before',args.previous_dist),('after',args.dist)]:
                with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    for path in manuscripts():
                        source=path.read_text();name=path.stem
                        for paper in ['A4','A5']:
                            row=page.evaluate(MEASURE,dict(source=source,paper=paper,fit='auto'));row.update(page.evaluate(EXISTING_GEOMETRY))
                            assert row['ok'] and row['sourcePreserved'],(name,phase,paper,row)
                            row['sourceSHA256']=sha256(source.encode()).hexdigest();row['textGeometry']=page.evaluate(TEXT_GEOMETRY)
                            row['labelPatches']=page.evaluate("[...document.querySelectorAll('svg g.edgeLabel')].filter(g=>g.querySelector('text')?.textContent.trim()).map(g=>({text:g.querySelector('text').textContent,patches:g.querySelectorAll('[data-zg-state-label-background]').length}))")
                            if name=='state-compact-identifiers' and paper=='A5' and phase=='before':baseline_svg=row['svg']
                            save_svg(row,args.output,'-'.join([name,paper,phase,args.browser]));cases.setdefault(name,{}).setdefault(paper,{})[phase]=row
                            if phase=='after':
                                for field in ['geometry','text','edges','dimensions','textGeometry']:
                                    assert cases[name][paper]['before'][field]==row[field],(name,paper,field,'existing geometry changed')
                        row=page.evaluate(MEASURE,dict(source=source,paper='A5',fit='fixed'));row.update(page.evaluate(EXISTING_GEOMETRY));row['sourceSHA256']=sha256(source.encode()).hexdigest();row['textGeometry']=page.evaluate(TEXT_GEOMETRY)
                        assert row['ok'] and row['sourcePreserved'] and 'data-zg-state-label-background=' not in row['svg']
                        save_svg(row,args.output,'-'.join([name,'fixed',phase,args.browser]));fixed.setdefault(name,{})[phase]=row
                        if phase=='after':
                            for field in ['geometry','text','edges','dimensions','textGeometry']:assert fixed[name]['before'][field]==row[field],(name,'fixed',field)
            with clean_consumer(ctx,dist=args.dist,with_beautiful=False) as page:
                page.add_script_tag(url=probe.as_uri());page.on('pageerror',lambda error:errors.append(str(error)))
                agreement=page.evaluate(NATIVE_AGREEMENT)
                assert all(row['missed']==0 and row['painted']>0 for row in agreement),agreement
                source=(ROOT/'fixtures/state-refinement-cases/state-compact-identifiers.mmd').read_text()
                for control in CONTROLS:
                    row=page.evaluate(MARKER_PROBE,dict(svg=baseline_svg,source=source,control=control))
                    assert row['staticInkUnchanged'] and row['idempotent'],control
                    if control in ['available','bevel']:assert len(row['targetPatches'])==1,(control,row['targetPatches'])
                    else:assert not row['targetPatches'],(control,row['targetPatches'])
                    for phase in ['before','after']:
                        saved={'svg':row.pop(phase)};save_svg(saved,args.output,'-'.join(['control',control,phase,args.browser]));row[phase]=saved
                    row['sourceSHA256']=sha256(source.encode()).hexdigest();row['inputSVGSHA256']=sha256(baseline_svg.encode()).hexdigest()
                    controls[control]=row
            assert not errors and not network,(errors,network)
        before=cases['state-compact-identifiers']['A5']['before']['labelPatches'];after=cases['state-compact-identifiers']['A5']['after']['labelPatches']
        target=lambda rows:next(row['patches'] for row in rows if row['text'].replace(' ','')=='tokenreceived')
        assert target(before)==0 and target(after)==1,(before,after)
        result=dict(environment=env,coreSHA256=sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),beforeSHA256=sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest(),generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),probeSHA256=sha256(probe.read_bytes()).hexdigest(),moduleSHA256={name:sha256((ROOT/name).read_bytes()).hexdigest() for name in ['src/native-marker-ink.ts','src/native-state-label-background.ts']},measurementModulesSHA256={name:sha256((ROOT/name).read_bytes()).hexdigest() for name in ['tests/inspect_native_orientation.py','tests/inspect_state_refinements.py','tests/inspect_native_refinements.py']},cases=cases,fixed=fixed,markerControls=controls,nativeStrokeAgreement=agreement,externalRequests=network,pageErrors=errors)
        write_json(args.output,result)
    print(json.dumps(dict(browser=args.browser,auto=len(cases)*2,fixed=len(fixed),markerControls=len(controls),nativeStrokeVariants=len(agreement))),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=['chromium','webkit'],default='chromium');p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True);p.add_argument('--output',type=Path,required=True);run(p.parse_args())
