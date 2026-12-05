"""Protect existing native conditions without changing their text or geometry."""

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, write_json


CONTROLS = ('available', 'coloured-paper', 'transparent-paper', 'styled-caption',
            'activation-under-caption', 'message-under-caption', 'sibling-frame',
            'own-frame-edge', 'transformed-caption', 'unknown-source', 'ambiguous-source')
PROBE = r'''({svg,source,label,control})=>{
 document.body.innerHTML=svg;
 const root=document.querySelector('svg');
 // The adapter runs before nativePlacement applies its final paper scale.
 // Undo only that recorded outer wrapper when replaying a saved final SVG.
 let inputLayoutScale=1;
 const wrapper=[...root.children].find(e=>e.tagName==='g'&&/^scale\([\d.e+-]+\)$/u.test(e.getAttribute('transform')??''));
 if(wrapper){inputLayoutScale=Number(wrapper.getAttribute('transform').slice(6,-1));if(!Number.isFinite(inputLayoutScale)||inputLayoutScale<=0)throw new Error('invalid native placement scale');wrapper.removeAttribute('transform');root.setAttribute('viewBox',root.getAttribute('viewBox').split(/\s+/u).map(Number).map(n=>n/inputLayoutScale).join(' '));}
 const compact=t=>t.replace(/[\s\u200b]/gu,'');
 const make=(tag,attrs)=>{const e=document.createElementNS(root.namespaceURI,tag);for(const[k,v]of Object.entries(attrs))e.setAttribute(k,String(v));return e;};
 const groups=()=>{const out=[];for(const frame of root.querySelectorAll('g[data-et="control-structure"]')){let pending=[];for(const text of frame.querySelectorAll('text.loopText,text.sectionTitle')){if(text.closest('g[data-et="control-structure"]')!==frame)continue;if(text.textContent.trim().startsWith('['))pending=[];pending.push(text);if(text.textContent.trim().endsWith(']')){out.push(pending);pending=[];}}}return out;};
 const target=groups().find(texts=>compact(texts.map(t=>t.textContent).join(''))===compact('['+label+']'));
 if(!target)throw new Error('missing native condition '+label);
 const frame=target[0].closest('g[data-et="control-structure"]');
 const owned=e=>e.closest('g[data-et="control-structure"]')===frame;
 const first=target[0],box=first.getBBox();
 let paperColor;
 if(control==='coloured-paper'||control==='transparent-paper'){
   paperColor=control==='coloured-paper'?'#18212b':'transparent';
   const paper=root.querySelector('[data-zg-role="paper"]');paper.setAttribute('fill',paperColor);paper.style.fill=paperColor;
 }
 if(control==='styled-caption')for(const text of target){text.style.fill='#604080';text.style.opacity='0.75';}
 if(control==='activation-under-caption')root.append(make('rect',{x:box.x+box.width/2,y:box.y,width:4,height:box.height,class:'activation0',fill:'#888'}));
 if(control==='message-under-caption')root.append(make('line',{x1:box.x,x2:box.x+box.width,y1:box.y+box.height/2,y2:box.y+box.height/2,class:'messageLine0',stroke:'#333','stroke-width':2}));
 if(control==='sibling-frame'){
   const other=make('g',{'data-et':'control-structure'});
   other.append(make('line',{x1:box.x+box.width/2,x2:box.x+box.width/2,y1:box.y,y2:box.y+box.height,class:'loopLine',stroke:'#333','stroke-width':2}));root.append(other);
 }
 if(control==='own-frame-edge'){
   const left=Number([...frame.querySelectorAll('line.loopLine')].find(owned).getAttribute('x1'));
   for(const text of target){text.setAttribute('x',String(left));for(const span of text.querySelectorAll('tspan'))span.setAttribute('x',String(left));}
 }
 if(control==='transformed-caption')for(const text of target)text.setAttribute('transform','translate(1 0)');
 if(control==='unknown-source')source=source.replace(label,'Another condition');
 if(control==='ambiguous-source')source+='\nopt '+label.replace(' ','<br/>')+'\nend\n';
 const bounds=e=>{const b=e.getBBox();return{x:b.x,y:b.y,width:b.width,height:b.height};};
 const patch=t=>{const r=t.previousElementSibling;if(!r?.matches('[data-zg-sequence-caption-background]'))return null;return{...bounds(r),fill:getComputedStyle(r).fill,opacity:getComputedStyle(r).opacity,style:r.getAttribute('style')};};
 const snapshot=()=>({
   svg:root.outerHTML,
   caption:target.map(t=>({text:t.textContent,svg:t.outerHTML,box:bounds(t),fill:getComputedStyle(t).fill,opacity:getComputedStyle(t).opacity,patch:patch(t)})),
   frameInk:[...frame.querySelectorAll('line,path,rect,polygon,polyline,circle,ellipse')].filter(e=>owned(e)&&!e.hasAttribute('data-zg-sequence-caption-background')).map(e=>e.outerHTML),
   staticInk:[...root.querySelectorAll('text,line,path,rect,polygon,circle,ellipse')].filter(e=>!e.closest('g[data-et="control-structure"]')).map(e=>e.outerHTML),
   lifelines:[...root.querySelectorAll('line.actor-line')].map(bounds),
   audit:ZugumiSequenceCaptionProbe.readability(root,'sequenceDiagram',source),
 });
 const before=snapshot();ZugumiSequenceCaptionProbe.reflow(root,source,paperColor);const after=snapshot();
 const serial=root.outerHTML;ZugumiSequenceCaptionProbe.reflow(root,source,paperColor);
 return {source,inputLayoutScale,before,after,idempotent:serial===root.outerHTML};
}'''


def run(args):
    records, errors, inputs = {}, [], {}
    cases = (
        ('seq-caption-nested-six', 'sequence-caption-cases', 'processing remains'),
        ('seq-english-six-caption', 'sequence-typography-cases', 'pre-approved records remain'),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    artwork = args.output.parent / 'ink-svg'
    artwork.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='zugumi-caption-ink-') as tmp:
        directory = Path(tmp)
        probe = directory / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_caption.ts'), '--target', 'browser', '--outfile', str(probe)], check=True, capture_output=True, text=True)
        (directory / 'host.html').write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><script src="probe.js"></script><body></body></html>')
        with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
            page = ctx.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto((directory / 'host.html').as_uri())
            for identifier, folder, label in cases:
                source_path = ROOT / 'fixtures' / folder / (identifier + '.mmd')
                source = source_path.read_text()
                for paper in ('A4', 'A5'):
                    path = args.baseline_svg / f'{identifier}-{paper}-before-{args.browser}.svg'
                    key = identifier + '-' + paper
                    inputs[key] = dict(id=identifier, paper=paper, inputSVGPath=str(path.relative_to(ROOT)), inputSVGSHA256=sha256(path.read_bytes()).hexdigest(), sourceSHA256=sha256(source.encode()).hexdigest())
                    for control in CONTROLS:
                        result = page.evaluate(PROBE, dict(svg=path.read_text(), source=source, label=label, control=control))
                        before, after = result['before'], result['after']
                        assert before['staticInk'] == after['staticInk'], (key, control, 'non-fragment ink changed')
                        assert before['frameInk'] == after['frameInk'], (key, control, 'existing frame geometry changed')
                        assert before['lifelines'] == after['lifelines'], (key, control, 'lifelines moved')
                        assert result['idempotent'], (key, control, 'not idempotent')
                        assert len(before['caption']) == len(after['caption']), (key, control, 'condition row count')
                        for old, new in zip(before['caption'], after['caption']):
                            for field in ('text', 'svg', 'box', 'fill', 'opacity'):
                                assert old[field] == new[field], (key, control, 'condition changed', field)
                        patches = [row['patch'] for row in after['caption'] if row['patch']]
                        if control in ('available', 'coloured-paper', 'styled-caption'):
                            assert patches, (key, control, 'existing condition is crossed by lifelines without a paper patch')
                            wanted = 'rgb(24, 33, 43)' if control == 'coloured-paper' else 'rgb(255, 255, 255)'
                            for row in after['caption']:
                                patch, box = row['patch'], row['box']
                                if not patch:
                                    continue
                                assert patch['fill'] == wanted and patch['opacity'] == '1', (key, control, 'paper fill/opacity')
                                assert patch['x'] <= box['x'] and patch['x'] + patch['width'] >= box['x'] + box['width'], (key, control, 'patch width')
                                assert box['y'] <= patch['y'] <= box['y'] + box['height'] * 0.25 + 0.01 and patch['y'] + patch['height'] >= box['y'] + box['height'] - 0.01, (key, control, 'patch height/top border clearance')
                        else:
                            assert not patches, (key, control, 'unsafe/unknown condition was masked')
                        for phase, row in (('before', before), ('after', after)):
                            svg = row.pop('svg')
                            saved = artwork / f'{key}-{control}-{phase}-{args.browser}.svg'
                            saved.write_text(svg)
                            row['svgFile'] = str(saved.relative_to(args.output.parent))
                            row['svgSHA256'] = sha256(svg.encode()).hexdigest()
                            row['staticInkSHA256'] = sha256('\n'.join(row.pop('staticInk')).encode()).hexdigest()
                            row['frameInkSHA256'] = sha256('\n'.join(row.pop('frameInk')).encode()).hexdigest()
                        result['sourceSHA256'] = sha256(result['source'].encode()).hexdigest()
                        records[key + '-' + control] = result
            assert not network and not errors, (network, errors)
            write_json(args.output, dict(environment=env, inputs=inputs, generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), probeSHA256=sha256(probe.read_bytes()).hexdigest(), moduleSHA256={name:sha256((ROOT / 'src' / name).read_bytes()).hexdigest() for name in ('native-sequence-caption.ts','native-sequence-caption-frame.ts','native-sequence-caption-ink.ts')}, controls=records, externalRequests=network, pageErrors=errors))
    print(args.browser, len(records), 'stationary-caption ink controls passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--baseline-svg', type=Path, default=ROOT / 'evidence/rc20/sequence/svg')
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc20/sequence/caption-ink-chromium.json')
    run(parser.parse_args())
