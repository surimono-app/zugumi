"""Replay actual RC20/RC21 SVG for activation lanes and authored blank audits."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, write_json

ACTIVATION_CONTROLS = ('available', 'right-activation', 'scaled-activation', 'both-activation', 'near-lifeline', 'parent-frame',
                       'foreign-note', 'transformed-note', 'message-in-lane', 'activation-in-lane',
                       'transformed-frame', 'coloured-paper', 'transparent-paper')
BLANK_CONTROLS = ('valid', 'remove-marker', 'remove-row', 'add-row', 'move-row', 'marker-on-word',
                  'wrong-marker', 'source-no-blank', 'author-zero-width', 'whitespace-source',
                  'unsupported-source', 'ambiguous-source')

PROBE = r'''({svg,source,kind,control})=>{
 document.body.innerHTML=svg;const root=document.querySelector('svg');
 const wrapper=[...root.children].find(e=>e.tagName==='g'&&/^scale\([\d.e+-]+\)$/u.test(e.getAttribute('transform')??''));
 let inputLayoutScale=1;if(wrapper){inputLayoutScale=Number(wrapper.getAttribute('transform').slice(6,-1));wrapper.removeAttribute('transform');root.setAttribute('viewBox',root.getAttribute('viewBox').split(/\s+/u).map(Number).map(n=>n/inputLayoutScale).join(' '));}
 const make=(tag,attrs)=>{const e=document.createElementNS(root.namespaceURI,tag);for(const[k,v]of Object.entries(attrs))e.setAttribute(k,String(v));return e;};
 let paperColor;
 if(kind==='activation'){
  const frame=root.querySelector('g[data-et="control-structure"]'),lines=[...frame.querySelectorAll('line.loopLine')];
  const left=Number(lines[0].getAttribute('x1')),right=Number(lines[0].getAttribute('x2')),top=Number(lines[0].getAttribute('y1')),bottom=Number(lines[2].getAttribute('y1'));
  const bar=root.querySelector('rect[class^="activation"]');
  if(control==='right-activation')bar.setAttribute('x',String(right-16));
  if(control==='scaled-activation'){const center=Number(bar.getAttribute('x'))+Number(bar.getAttribute('width'))/2;bar.setAttribute('transform','matrix(2 0 0 1 '+(-center)+' 0)');}
  if(control==='both-activation'){const extra=bar.cloneNode(true);extra.setAttribute('x',String(right-16));bar.after(extra);}
  if(control==='near-lifeline')root.append(make('line',{x1:right+2,x2:right+2,y1:top,y2:bottom,class:'actor-line',name:'outside-right',stroke:'#333'}));
  if(control==='parent-frame'){
   const parent=make('g',{'data-et':'control-structure'});
   for(const[x1,y1,x2,y2]of[[left-3,top-5,right+3,top-5],[right+3,top-5,right+3,bottom+5],[left-3,bottom+5,right+3,bottom+5],[left-3,top-5,left-3,bottom+5]])parent.append(make('line',{x1,y1,x2,y2,class:'loopLine',stroke:'#333','stroke-width':2}));
   frame.before(parent);parent.append(frame);
  }
  if(control==='foreign-note'||control==='transformed-note'){
   const shift=control==='transformed-note'?100:0,group=make('g',shift?{transform:'translate(100 0)'}:{});
   group.append(make('rect',{x:right+3-shift,y:top+25,width:80,height:80,class:'note',fill:'#ddd'}));root.append(group);
  }
  if(control==='message-in-lane')root.append(make('line',{x1:left+45,x2:right+60,y1:top+38,y2:top+38,class:'messageLine0',stroke:'#333','stroke-width':2}));
  if(control==='activation-in-lane'){const extra=bar.cloneNode(true);extra.setAttribute('x',String(left+22));extra.setAttribute('width','190');bar.after(extra);}
  if(control==='transformed-frame')frame.setAttribute('transform','translate(1 0)');
  if(control==='coloured-paper'||control==='transparent-paper'){paperColor=control==='coloured-paper'?'#18212b':'transparent';const paper=root.querySelector('[data-zg-role="paper"]');paper.setAttribute('fill',paperColor);paper.style.fill=paperColor;}
 }else{
  const leaf=root.querySelector('[data-zg-sequence-blank]');if(!leaf)throw new Error('missing generated blank provenance');
  const row=leaf.closest('text'),first=root.querySelector('text.loopText');
  if(control==='remove-marker')leaf.removeAttribute('data-zg-sequence-blank');
  if(control==='remove-row')row.remove();
  if(control==='add-row')row.after(row.cloneNode(true));
  if(control==='move-row')first.before(row);
  if(control==='marker-on-word'){leaf.removeAttribute('data-zg-sequence-blank');first.setAttribute('data-zg-sequence-blank','normalized');}
  if(control==='wrong-marker')leaf.setAttribute('data-zg-sequence-blank','untrusted');
  if(control==='source-no-blank')source=source.replace('<br/><br/>','<br/>');
  if(control==='author-zero-width')source=source.replace('<br/><br/>','<br/>\u200b<br/>');
  if(control==='whitespace-source')source=source.replace('Authentication<br/><br/>Service is ready','   ');
  if(control==='unsupported-source')source=source.replace('Authentication','<b>Authentication</b>');
  if(control==='ambiguous-source')source+='\nopt Authentication<br/><br/><br/>Service is ready\nend\n';
 }
 const matrix=e=>root.getCTM().inverse().multiply(e.getCTM());
 const scale=e=>{const m=matrix(e),sum=m.a*m.a+m.b*m.b+m.c*m.c+m.d*m.d,det=m.a*m.d-m.b*m.c;return Math.sqrt((sum+Math.sqrt(Math.max(0,sum*sum-4*det*det)))/2);};
 const box=e=>{const b=e.getBBox(),m=matrix(e),points=[[b.x,b.y],[b.x+b.width,b.y],[b.x,b.y+b.height],[b.x+b.width,b.y+b.height]].map(([x,y])=>({x:m.a*x+m.c*y+m.e,y:m.b*x+m.d*y+m.f})),x=Math.min(...points.map(p=>p.x)),y=Math.min(...points.map(p=>p.y));return{x,y,width:Math.max(...points.map(p=>p.x))-x,height:Math.max(...points.map(p=>p.y))-y};};
 const frames=()=>[...root.querySelectorAll('g[data-et="control-structure"]')].map(g=>{const lines=[...g.querySelectorAll('line.loopLine')].filter(l=>l.closest('g[data-et="control-structure"]')===g);if(lines.length<4)return null;const l=Number(lines[0].getAttribute('x1')),r=Number(lines[0].getAttribute('x2'));return{left:l,right:r,y:lines.map(n=>[n.getAttribute('y1'),n.getAttribute('y2')]),participants:[...root.querySelectorAll('line.actor-line')].filter(n=>Number(n.getAttribute('x1'))>=l&&Number(n.getAttribute('x1'))<=r).map(n=>n.getAttribute('name')).sort(),style:lines.map(n=>[n.getAttribute('stroke'),n.getAttribute('stroke-width'),n.getAttribute('stroke-dasharray')])};});
 const snapshot=()=>{
  const clone=root.cloneNode(true);for(const r of clone.querySelectorAll('[data-zg-sequence-caption-background]'))r.remove();
  return{svg:root.outerHTML,backgroundStrippedSVG:clone.outerHTML,frames:frames(),text:root.textContent.replace(/[\s\u200b]/gu,''),staticInk:[...root.querySelectorAll('text,line,path,rect,polygon,circle,ellipse')].filter(e=>!e.closest('g[data-et="control-structure"]')).map(e=>e.outerHTML),activations:[...root.querySelectorAll('rect[class^="activation"]')].map(e=>({svg:e.outerHTML,box:box(e),stroke:(Number.parseFloat(getComputedStyle(e).strokeWidth)||0)*scale(e)})),backgrounds:[...root.querySelectorAll('[data-zg-sequence-caption-background]')].map(e=>({...box(e),fill:getComputedStyle(e).fill})),audit:ZugumiSequenceCaptionProbe.readability(root,'sequenceDiagram',source)};
 };
 const before=snapshot();if(kind==='activation')ZugumiSequenceCaptionProbe.reflow(root,source,paperColor);const after=snapshot();
 const serial=root.outerHTML;if(kind==='activation')ZugumiSequenceCaptionProbe.reflow(root,source,paperColor);
 return{source,inputLayoutScale,before,after,idempotent:serial===root.outerHTML};
}'''


def run(args):
    args.output.parent.mkdir(parents=True, exist_ok=True)
    saved = args.output.parent / 'clearance-controls-svg'
    saved.mkdir(exist_ok=True)
    records, inputs, errors = {}, {}, []
    with tempfile.TemporaryDirectory(prefix='zugumi-clearance-controls-') as temporary:
        directory = Path(temporary)
        probe = directory / 'probe.js'
        subprocess.run(['bun','build',str(ROOT/'tests/browser_sequence_caption.ts'),'--target','browser','--outfile',str(probe)],check=True,capture_output=True,text=True)
        (directory/'host.html').write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><script src="probe.js"></script><body></body></html>')
        with browser_session(engine=args.browser,strict=True) as (ctx, env, network):
            page=ctx.new_page();page.on('pageerror',lambda error:errors.append(str(error)));page.goto((directory/'host.html').as_uri())
            for kind, identifier, directory, phase, controls in (
                ('activation','seq-caption-critical-six',args.previous_svg,'after',ACTIVATION_CONTROLS),
                ('blank','seq-caption-authored-six',args.current_svg,'after',BLANK_CONTROLS),
            ):
                source=(ROOT/'fixtures/sequence-caption-cases'/f'{identifier}.mmd').read_text()
                for paper in ('A4','A5'):
                    path=directory/f'{identifier}-{paper}-{phase}-{args.browser}.svg'
                    key=kind+'-'+paper
                    input_path=path.resolve().relative_to(ROOT).as_posix() if path.resolve().is_relative_to(ROOT) else str(path.resolve())
                    inputs[key]={'id':identifier,'paper':paper,'inputSVGPath':input_path,'inputSVGSHA256':sha256(path.read_bytes()).hexdigest(),'sourceSHA256':sha256(source.encode()).hexdigest()}
                    for control in controls:
                        name=key+'-'+control
                        row=page.evaluate(PROBE,dict(svg=path.read_text(),source=source,kind=kind,control=control))
                        before,after=row['before'],row['after'];assert row['idempotent'],name
                        assert before['staticInk']==after['staticInk'] and before['activations']==after['activations'],(name,'activation/message ink changed')
                        assert before['text']==after['text'],(name,'visible text changed')
                        for old,new in zip(before['frames'],after['frames']):
                            if old is None: assert new is None;continue
                            for field in ('participants','y','style'): assert old[field]==new[field],(name,field)
                        if kind=='activation':
                            if control in ('available','right-activation','scaled-activation','coloured-paper','transparent-paper'):
                                assert before['audit']['wordSplits']==1 and after['audit']['complete'] and after['audit']['wordSplits']==0,(name,'missing safe clearance improvement')
                                if control=='transparent-paper': assert after['backgrounds']==[],name
                                else:
                                    wanted='rgb(24, 33, 43)' if control=='coloured-paper' else 'rgb(255, 255, 255)'
                                    assert after['backgrounds'] and all(r['fill']==wanted for r in after['backgrounds']),name
                            else:
                                assert after['backgroundStrippedSVG']==before['backgroundStrippedSVG'],(name,'unsafe movement')
                            for rect in after['backgrounds']:
                                for bar in after['activations']:
                                    b,s=bar['box'],bar['stroke']/2
                                    assert not(rect['x']<b['x']+b['width']+s and rect['x']+rect['width']>b['x']-s and rect['y']<b['y']+b['height']+s and rect['y']+rect['height']>b['y']-s),(name,'paper hides activation')
                        elif control=='valid':
                            assert after['audit']['complete'] and after['audit']['measuredLabels']==1 and after['audit']['details'][0]['lines']==['Authentication','','Service is ready'],name
                        else:
                            assert not after['audit']['complete'] and after['audit']['reasons'],(name,'invalid blank accepted as measured zero')
                        row.update(kind=kind,control=control,sourceSHA256=sha256(row['source'].encode()).hexdigest())
                        for phase, snap in (('before',before),('after',after)):
                            svg=snap.pop('svg');file=saved/f'{name}-{phase}-{args.browser}.svg';file.write_text(svg)
                            snap.update(svgFile=str(file.relative_to(args.output.parent)),svgSHA256=sha256(svg.encode()).hexdigest(),staticInkSHA256=sha256('\n'.join(snap.pop('staticInk')).encode()).hexdigest(),backgroundStrippedSVGSHA256=sha256(snap.pop('backgroundStrippedSVG').encode()).hexdigest())
                        records[name]=row
            assert not errors and not network,(errors,network)
            modules=('native-sequence-caption.ts','native-sequence-caption-frame.ts','native-sequence-caption-lane.ts','native-sequence-caption-ink.ts','native-sequence-blank-lines.ts','native-sequence-readability.ts','native-label-readability.ts')
            write_json(args.output,dict(environment=env,inputs=inputs,controls=records,coreSHA256=sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),beforeSHA256=sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest(),generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),probeSHA256=sha256(probe.read_bytes()).hexdigest(),moduleSHA256={n:sha256((ROOT/'src'/n).read_bytes()).hexdigest() for n in modules},pageErrors=errors,externalRequests=network))
    print(args.browser,len(records),'activation/blank clearance controls passed')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--previous-dist',type=Path,required=True)
    parser.add_argument('--previous-svg',type=Path,default=ROOT/'evidence/rc20/sequence/svg')
    parser.add_argument('--current-svg',type=Path,default=ROOT/'evidence/rc21/sequence/svg')
    parser.add_argument('--output',type=Path,default=ROOT/'evidence/rc21/sequence/clearance-controls-chromium.json')
    run(parser.parse_args())
