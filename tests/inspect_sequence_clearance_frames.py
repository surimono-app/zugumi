"""Retain the RC19 obstacle corpus while proving RC21 activation clearance."""

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, write_json


PROBE = r'''({svg, source, control}) => {
 document.body.innerHTML=svg;
 const root=document.querySelector('svg');
 const frame=[...root.querySelectorAll('g[data-et="control-structure"]')][0];
 const borders=[...frame.querySelectorAll('line.loopLine')];
 const left=Number(borders[0].getAttribute('x1')),right=Number(borders[0].getAttribute('x2'));
 const top=Number(borders[0].getAttribute('y1')),bottom=Number(borders[2].getAttribute('y1'));
 const make=(tag,attrs)=>{const e=document.createElementNS(root.namespaceURI,tag);for(const [k,v]of Object.entries(attrs))e.setAttribute(k,String(v));return e;};
 let paperColor;
 if(control==='coloured-paper'||control==='transparent-paper') {
   paperColor=control==='coloured-paper'?'#edf2f7':'transparent';
   const paper=root.querySelector('[data-zg-role="paper"]');paper.setAttribute('fill',paperColor);paper.style.fill=paperColor;
 }
 if(control==='activation-under-caption'||control==='message-under-caption') {
   const caption=frame.querySelector('text.loopText').getBBox();
   if(control==='activation-under-caption')root.append(make('rect',{x:left+3,y:caption.y,width:8,height:caption.height*2,class:'activation0',fill:'#ddd'}));
   else root.append(make('line',{x1:left+10,x2:right-10,y1:caption.y+caption.height/2,y2:caption.y+caption.height/2,class:'messageLine0',stroke:'#333','stroke-width':2}));
 }
 if(control==='near-lifelines') {
   root.append(make('line',{x1:left-2,x2:left-2,y1:top,y2:bottom,class:'actor-line',name:'outside-left'}));
   root.append(make('line',{x1:right+2,x2:right+2,y1:top,y2:bottom,class:'actor-line',name:'outside-right'}));
 }
 if(control==='near-notes'||control==='transformed-notes') {
   const shift=control==='transformed-notes'?100:0;
   const group=make('g',shift?{transform:'translate(100 0)'}:{});
   group.append(make('rect',{x:left-20-shift,y:top+30,width:18,height:30}));
   group.append(make('rect',{x:right+2-shift,y:top+30,width:18,height:30}));
   root.append(group);
 }
 if(control==='parent-frame') {
   const parent=make('g',{'data-et':'control-structure'});
   for(const [x1,y1,x2,y2]of [[left-3,top-5,right+3,top-5],[right+3,top-5,right+3,bottom+5],[left-3,bottom+5,right+3,bottom+5],[left-3,top-5,left-3,bottom+5]])parent.append(make('line',{x1,y1,x2,y2,class:'loopLine'}));
   frame.before(parent);parent.append(frame);
 }
 if(control==='transformed-frame')frame.setAttribute('transform','translate(1 0)');
 if(control==='unknown-tab') {
   const tab=frame.querySelector('.labelBox');const b=tab.getBBox();
   tab.replaceWith(make('rect',{x:b.x,y:b.y,width:b.width,height:b.height,class:'labelBox'}));
 }
 if(control==='unknown-source')source=source.replace('AuthenticationService is ready','AnotherIdentifier is ready');
 const frames=()=>[...root.querySelectorAll('g[data-et="control-structure"]')].map(g=>{
   const lines=[...g.querySelectorAll('line.loopLine')].filter(l=>l.closest('g[data-et="control-structure"]')===g);
   if(lines.length<4)return null;
   const l=Number(lines[0].getAttribute('x1')),r=Number(lines[0].getAttribute('x2'));
   return {left:l,right:r,y:lines.map(n=>[n.getAttribute('y1'),n.getAttribute('y2')]),participants:[...root.querySelectorAll('line.actor-line')].filter(n=>Number(n.getAttribute('x1'))>=l&&Number(n.getAttribute('x1'))<=r).map(n=>n.getAttribute('name')).sort(),style:lines.map(n=>[n.getAttribute('stroke'),n.getAttribute('stroke-width'),n.getAttribute('stroke-dasharray')])};
 });
 const staticInk=()=>[...root.querySelectorAll('text,line,path,rect,polygon,circle,ellipse')].filter(n=>!n.closest('g[data-et="control-structure"]')).map(n=>n.outerHTML);
 const backgroundStrippedSVG=()=>{const clone=root.cloneNode(true);for(const rect of clone.querySelectorAll('[data-zg-sequence-caption-background]'))rect.remove();return clone.outerHTML;};
 const activations=()=>[...root.querySelectorAll('rect')].filter(e=>[...e.classList].some(c=>/^activation\d*$/u.test(c))).map(e=>{const b=e.getBBox();return{x:b.x,y:b.y,width:b.width,height:b.height,stroke:Number.parseFloat(getComputedStyle(e).strokeWidth)||0,svg:e.outerHTML};});
 const before={activations:activations(),frames:frames(),staticInk:staticInk(),svg:root.outerHTML,backgroundStrippedSVG:backgroundStrippedSVG(),audit:ZugumiSequenceCaptionProbe.readability(root,'sequenceDiagram',source)};
 ZugumiSequenceCaptionProbe.reflow(root,source,paperColor);
 const after={activations:activations(),frames:frames(),staticInk:staticInk(),svg:root.outerHTML,backgroundStrippedSVG:backgroundStrippedSVG(),audit:ZugumiSequenceCaptionProbe.readability(root,'sequenceDiagram',source),captionBackgrounds:[...root.querySelectorAll('[data-zg-sequence-caption-background]')].map(rect=>({fill:getComputedStyle(rect).fill,x:Number(rect.getAttribute('x')),y:Number(rect.getAttribute('y')),width:Number(rect.getAttribute('width')),height:Number(rect.getAttribute('height'))}))};
 const serial=root.outerHTML;ZugumiSequenceCaptionProbe.reflow(root,source,paperColor);
 return {before,after,idempotent:serial===root.outerHTML,expanded:root.querySelectorAll('[data-zg-sequence-frame="caption-space"]').length};
}'''


def run(args):
    source = (ROOT / 'fixtures/sequence-typography-cases/seq-english-six-caption.mmd').read_text()
    records, errors, baseline_hashes = {}, [], {}
    with tempfile.TemporaryDirectory(prefix='zugumi-caption-frame-') as tmp:
        directory = Path(tmp)
        probe = directory / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_sequence_caption.ts'), '--target', 'browser', '--outfile', str(probe)], check=True, capture_output=True, text=True)
        (directory / 'host.html').write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><script src="probe.js"></script><body></body></html>')
        with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
            page = ctx.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto((directory / 'host.html').as_uri())
            for paper in ('A4', 'A5'):
                path = args.baseline_svg / f'seq-english-six-caption-{paper}.svg'
                svg = path.read_text()
                baseline_hashes[paper] = sha256(path.read_bytes()).hexdigest()
                for control in ('available', 'near-lifelines', 'near-notes', 'transformed-notes', 'parent-frame', 'transformed-frame', 'unknown-tab', 'unknown-source', 'coloured-paper', 'transparent-paper', 'activation-under-caption', 'message-under-caption'):
                    result = page.evaluate(PROBE, dict(svg=svg, source=source, control=control))
                    before, after = result['before'], result['after']
                    assert before['staticInk'] == after['staticInk'], (paper, control, 'participant/message/activation geometry changed')
                    assert len(before['frames']) == len(after['frames']), (paper, control, 'frame count')
                    for old, new in zip(before['frames'], after['frames']):
                        if old is None:
                            assert new is None
                            continue
                        for field in ('participants', 'y', 'style'):
                            assert old[field] == new[field], (paper, control, field)
                    assert result['idempotent'], (paper, control, 'not idempotent')
                    if control in ('available', 'coloured-paper', 'transparent-paper') or (control == 'activation-under-caption' and paper == 'A4'):
                        assert result['expanded'] == 1, (paper, control, result['expanded'])
                        assert before['audit']['wordSplits'] == 1 and after['audit']['wordSplits'] == 0, (paper, control, before['audit']['wordSplits'], after['audit']['wordSplits'])
                        assert after['audit']['signature'] == before['audit']['signature']
                        assert after['frames'][0]['left'] <= before['frames'][0]['left']
                        assert after['frames'][0]['right'] >= before['frames'][0]['right']
                        assert after['frames'][0] != before['frames'][0]
                        if control == 'transparent-paper':
                            assert not after['captionBackgrounds'], (paper, 'transparent paper became opaque')
                        else:
                            assert after['captionBackgrounds'], (paper, 'lifelines cross the widened caption without a paper background')
                            wanted = 'rgb(237, 242, 247)' if control == 'coloured-paper' else 'rgb(255, 255, 255)'
                            assert all(row['fill'] == wanted for row in after['captionBackgrounds']), (paper, control, 'paper colour changed')
                    else:
                        assert result['expanded'] == 0, (paper, control, 'unsafe expansion')
                        assert after['backgroundStrippedSVG'] == before['backgroundStrippedSVG'], (paper, control, 'unexpected non-background mutation')
                    assert before['activations'] == after['activations'], (paper, control, 'activation geometry changed')
                    for patch in after['captionBackgrounds']:
                        for bar in after['activations']:
                            stroke = bar['stroke'] / 2
                            assert not (patch['x'] < bar['x'] + bar['width'] + stroke and patch['x'] + patch['width'] > bar['x'] - stroke and patch['y'] < bar['y'] + bar['height'] + stroke and patch['y'] + patch['height'] > bar['y'] - stroke), (paper, control, 'background hides activation')
                    for row in (before, after):
                        row['svgSHA256'] = sha256(row.pop('svg').encode()).hexdigest()
                        row['backgroundStrippedSVGSHA256'] = sha256(row.pop('backgroundStrippedSVG').encode()).hexdigest()
                        row['staticInkSHA256'] = sha256('\n'.join(row.pop('staticInk')).encode()).hexdigest()
                    records[paper + '-' + control] = result
            assert not network and not errors, (network, errors)
            write_json(args.output, dict(environment=env, sourceSHA256=sha256(source.encode()).hexdigest(), baselineSVGSHA256=baseline_hashes, generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(), probeSHA256=sha256(probe.read_bytes()).hexdigest(), moduleSHA256={name:sha256((ROOT / 'src' / name).read_bytes()).hexdigest() for name in ('native-sequence-caption.ts','native-sequence-caption-frame.ts','native-sequence-caption-lane.ts','native-sequence-caption-ink.ts')}, controls=records, externalRequests=network, pageErrors=errors))
    print(args.browser, len(records), 'caption-frame controls passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--baseline-svg', type=Path, default=ROOT / 'evidence/rc19/cases/current-svg')
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc21/sequence/caption-frames-chromium.json')
    run(parser.parse_args())
