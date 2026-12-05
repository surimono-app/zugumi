"""Prove the RC24 horizontal adapter independently of caption/height placement."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json
from inspect_sequence_lanes import INK

TARGETS=(('seq-clearance-critical-both-six','sequence-clearance-cases'),('seq-clearance-critical-long-six','sequence-clearance-cases'),('seq-identifier-authored-blank','sequence-identifier-cases'))
CAPTURE=r'''async source=>{
 const captures=[];let config;
 const api={initialize:c=>{config=JSON.parse(JSON.stringify(c));return mermaid.initialize(c)},parse:(...a)=>mermaid.parse(...a),render:async(...a)=>{const r=await mermaid.render(...a);captures.push({svg:r.svg,renderSource:a[1],config});return r},mermaidAPI:mermaid.mermaidAPI};
 const result=await Zugumi.renderDiagram({source,mermaid:api,engine:'print',mode:'view',allowOverflow:true,paper:Zugumi.paperPreset('A5'),paperFit:'auto',availableFonts:['Noto Sans CJK JP']});
 if(!result.ok)throw Error(JSON.stringify(result.diagnostics));return captures.at(-1);
}'''
PREPARE=r'''async ({svg,source})=>{document.body.innerHTML=svg;const root=document.querySelector('svg');SequenceLaneProbe.restoreSequenceBlankLines(root,source);SequenceLaneProbe.preserveSequenceFragmentText(root,source);await document.fonts.ready;return root.outerHTML;}'''
SNAPSHOT=r'''()=>{const svg=document.querySelector('svg');const elements=[...svg.querySelectorAll('text,tspan,rect,line,polygon')].filter(e=>!e.closest('defs,marker'));return{svg:svg.outerHTML,productInkClear:SequenceLaneProbe.sequenceCaptionsAvoidSequenceInk(svg),text:elements.filter(e=>e.tagName==='text').map(e=>e.textContent),timeGeometry:elements.map(e=>[e.tagName,e.getAttribute('class'),...['y','y1','y2','dy','height'].map(a=>e.getAttribute(a)),e.tagName==='polygon'?(e.getAttribute('points')??'').trim().split(/[\s,]+/u).filter((v,i)=>i%2).join(' '):null]),paint:elements.map(e=>[e.tagName,e.getAttribute('class'),...['font-size','font-family','stroke','stroke-width','fill'].map(a=>getComputedStyle(e).getPropertyValue(a))])};}'''
TRANSFORM=r'''({source,caption})=>{const svg=document.querySelector('svg');if(caption){SequenceLaneProbe.reflowSequenceFragmentCaptions(svg,source,'#ffffff');return null;}return SequenceLaneProbe.redistributeSequenceCaptionColumns(svg,source,446,true);}'''
UNKNOWN=r'''({svg,source,kind})=>{document.body.innerHTML=svg;const root=document.querySelector('svg');if(kind==='path'){const p=document.createElementNS(root.namespaceURI,'path');p.setAttribute('d','M 30 20 L 40 20');root.append(p);}else if(kind==='css-transform'){root.querySelector('[data-et="participant"]').style.transform='translateX(1px)';}else if(kind==='foreign-object'){const f=document.createElementNS(root.namespaceURI,'foreignObject');f.setAttribute('width','20');f.setAttribute('height','20');root.append(f);}else if(kind==='implicit-actors'){source=source.replace(/^participant[^\n]+\n/gmu,'');}else if(kind==='metadata-source'){source='%%{init:{}}%%\n'+source;}const before=root.outerHTML;const changed=SequenceLaneProbe.redistributeSequenceCaptionColumns(root,source,446,true);return{changed,unchanged:root.outerHTML===before,source,beforeSVG:before,afterSVG:root.outerHTML};}'''

INK_CONTROL=r'''({svg,kind})=>{document.body.innerHTML=svg;const root=document.querySelector('svg');const caption=root.querySelector('text.loopText');const target=root.querySelector(kind==='activation'||kind==='background'?'rect[class^="activation"]':kind==='message'?'line.messageLine0':kind==='border'?'line.loopLine':'text.labelText');const b=target.getBBox();if(kind==='background'){const r=document.createElementNS(root.namespaceURI,'rect');for(const [a,v] of Object.entries({x:b.x,y:b.y,width:Math.max(2,b.width),height:Math.max(2,b.height)}))r.setAttribute(a,String(v));r.setAttribute('data-zg-sequence-caption-background','paper');caption.before(r);}else{const c=caption.getBBox();caption.setAttribute('x',String(Number(caption.getAttribute('x'))+b.x+b.width/2-c.x-c.width/2));caption.setAttribute('y',String(Number(caption.getAttribute('y'))+b.y+b.height/2-c.y-c.height/2));}return{svg:root.outerHTML,clear:SequenceLaneProbe.sequenceCaptionsAvoidSequenceInk(root)};}'''

def digest(path):return sha256(path.read_bytes()).hexdigest()

def run(args):
    args.output.mkdir(parents=True,exist_ok=True)
    saved=args.output/'direct-svg';saved.mkdir(exist_ok=True)
    records,controls,ink_controls,errors,failures={},{},{},[],[]
    core=digest(args.dist/'zugumi.js')
    with tempfile.TemporaryDirectory(prefix='zugumi-lane-direct-') as tmp:
        probe=Path(tmp)/'probe.js'
        subprocess.run(['bun','build',str(ROOT/'tests/browser_sequence_lanes.ts'),'--target','browser','--outfile',str(probe)],check=True,capture_output=True,text=True)
        saved_probe=args.output/('direct-probe-'+args.browser+'.js');saved_probe.write_bytes(probe.read_bytes())
        with browser_session(engine=args.browser,strict=True) as(ctx,environment,network):
            with clean_consumer(ctx,dist=args.dist,with_beautiful=False) as page:
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.add_script_tag(url=probe.as_uri())
                for id_,folder in TARGETS:
                    path=ROOT/'fixtures'/folder/(id_+'.mmd');source=path.read_text()
                    raw=page.evaluate(CAPTURE,source)
                    assert raw['config']['sequence']['width']<37,'last candidate must use the explicit fragment columns'
                    original=page.evaluate(PREPARE,dict(svg=raw['svg'],source=source))
                    before=page.evaluate(SNAPSHOT);before.update(page.evaluate(INK))
                    changed=page.evaluate(TRANSFORM,dict(source=source,caption=False))
                    columns=page.evaluate(SNAPSHOT);columns.update(page.evaluate(INK))
                    page.evaluate(TRANSFORM,dict(source=source,caption=True))
                    after=page.evaluate(SNAPSHOT);after.update(page.evaluate(INK))
                    check=dict(changed=changed,timeCoordinatesPreserved=before['timeGeometry']==columns['timeGeometry'],textPreserved=before['text']==columns['text'],paintPreserved=before['paint']==columns['paint'],eventIdentityPreserved=before['semanticEvents']==columns['semanticEvents'],frameMembershipPreserved=before['semanticFrames']==columns['semanticFrames'],beforeGoalFails=bool(before['allCaptionContacts']),afterGoalPasses=not after['allCaptionContacts'],beforeProductGuardFails=before['productInkClear'] is False,afterProductGuardPasses=after['productInkClear'] is True)
                    for field,passed in check.items():
                        if not passed:failures.append([id_,field])
                    good_svg=after['svg']
                    for name,row in [('before',before),('columns',columns),('after',after)]:
                        svg=row.pop('svg');file=saved/(id_+'-'+name+'-'+args.browser+'.svg');file.write_text(svg);row.update(svgFile=file.relative_to(args.output).as_posix(),svgSHA256=digest(file))
                    raw_file=saved/(id_+'-native-'+args.browser+'.svg');raw_file.write_text(raw.pop('svg'))
                    records[id_]=dict(sourcePath=path.relative_to(ROOT).as_posix(),sourceSHA256=digest(path),request=dict(paper='A5',paperFit='auto',nativeOrientation='preserve',theme='sumikei'),nativeInput=dict(**raw,svgFile=raw_file.relative_to(args.output).as_posix(),svgSHA256=digest(raw_file)),before=before,columns=columns,after=after,checks=check)
                    if id_==TARGETS[0][0]:
                        for kind in ('path','css-transform','foreign-object','implicit-actors','metadata-source'):
                            row=page.evaluate(UNKNOWN,dict(svg=original,source=source,kind=kind))
                            for stage in ('before','after'):
                                file=saved/('unknown-'+kind+'-'+stage+'-'+args.browser+'.svg');file.write_text(row.pop(stage+'SVG'));row[stage+'SVGFile']=file.relative_to(args.output).as_posix();row[stage+'SVGSHA256']=digest(file)
                            input_source=saved/('unknown-'+kind+'-'+args.browser+'.mmd');input_source.write_text(row.pop('source'));row.update(sourceFile=input_source.relative_to(args.output).as_posix(),sourceSHA256=digest(input_source),baseSVGFile=before['svgFile'],baseSVGSHA256=before['svgSHA256'],baseSourcePath=path.relative_to(ROOT).as_posix(),baseSourceSHA256=digest(path));controls[kind]=row
                            if row['changed'] or not row['unchanged']:failures.append(['unknown',kind])
                        for kind in ('activation','message','border','tab','background'):
                            row=page.evaluate(INK_CONTROL,dict(svg=good_svg,kind=kind));row.update(page.evaluate(INK));mutated=row.pop('svg');file=saved/('ink-control-'+kind+'-'+args.browser+'.svg');file.write_text(mutated);row.update(svgFile=file.relative_to(args.output).as_posix(),svgSHA256=digest(file));ink_controls[kind]=row
                            if row['clear'] is not False or not row['allCaptionContacts']:failures.append(['ink-control',kind])
                if errors or network:failures.append(['environment',errors,network])
    receipt=dict(release=json.loads((ROOT/'package.json').read_text())['version'],kind='horizontal-sequence-adapter',environment=environment,coreSHA256=core,probeFile=saved_probe.relative_to(args.output).as_posix(),probeSHA256=digest(saved_probe),generatorSHA256=digest(Path(__file__)),measurementSHA256=sha256((CAPTURE+'\n'+PREPARE+'\n'+SNAPSHOT+'\n'+TRANSFORM+'\n'+UNKNOWN+'\n'+INK_CONTROL+'\n'+INK).encode()).hexdigest(),helperSHA256={p:digest(ROOT/p) for p in ('tests/browser_sequence_lanes.ts','tests/inspect_sequence_lanes.py','src/native-sequence-caption-columns.ts','src/native-sequence-caption.ts','src/native-sequence-caption-ink.ts','src/native-sequence-caption-frame.ts','src/native-sequence-caption-lane.ts','src/native-sequence-identifier.ts','src/native-sequence.ts','src/native-sequence-blank-lines.ts','src/layout/measure.ts','scripts/browser_env.py')},cases=records,unknownControls=controls,inkControls=ink_controls,pageErrors=errors,externalRequests=network,failures=failures,passed=not failures)
    assert core==digest(args.dist/'zugumi.js')
    write_json(args.output/f'direct-lanes-{args.browser}.json',receipt)
    assert not failures,failures
    print(args.browser,len(records),'horizontal transformations and',len(controls),'unknown controls passed')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=('chromium','webkit'),default='chromium')
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--output',type=Path,default=ROOT/'evidence/rc24/sequence')
    run(parser.parse_args())
