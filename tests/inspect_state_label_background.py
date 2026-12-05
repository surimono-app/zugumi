"""Protect state label text against its own edge without hiding unrelated ink."""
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


SOURCES = {'three-lines': 'state-fit-edge-lr', 'single-line': 'state-fit-description-lr'}
CONTROLS = ('available', 'coloured-paper', 'short-paper', 'transparent-paper', 'authored-fill',
            'authored-opacity', 'authored-default-opacity', 'authored-source-style',
            'other-edge', 'other-shape', 'unknown-marker', 'missing-owner',
            'duplicate-owner', 'transformed-label', 'arrowhead-under-text', 'arrow-stroke-under-text', 'css-marker', 'marker-css-transform')

PROBE = r'''({svg,source,control}) => {
 document.body.innerHTML=svg;
 const root=document.querySelector('svg');
 // The counterfactual keeps the existing native background and all original
 // ink; only this feature's new, tagged paper patches are removed.
 for(const patch of root.querySelectorAll('[data-zg-state-label-background]'))patch.remove();
 const label=[...root.querySelectorAll('g.edgeLabel')].find(g=>g.textContent.trim());
 const background=label.querySelector('rect.background'),text=label.querySelector('text');
 const ownerId=label.querySelector('[data-id]').getAttribute('data-id');
 const owner=[...root.querySelectorAll('path[data-edge="true"]')].find(p=>p.getAttribute('data-id')===ownerId);
 let paper='#ffffff';
 if(control==='coloured-paper'||control==='short-paper'||control==='transparent-paper') {
  paper=control==='coloured-paper'?'#edf2f7':control==='short-paper'?'#eef':'transparent';
  background.setAttribute('fill',paper);
  const sheet=root.querySelector('[data-zg-role="paper"]');sheet.setAttribute('fill',paper);
 }
 if(control==='authored-fill')background.setAttribute('fill','#ffeedd');
 if(control==='authored-opacity')background.setAttribute('opacity','0.25');
 if(control==='authored-default-opacity')background.style.opacity='0.5';
 if(control==='authored-source-style')source+='\nclassDef custom fill:#ffeedd\nclass A custom';
 if(control==='other-edge'||control==='duplicate-owner') {
  const other=owner.cloneNode(true);other.removeAttribute('id');
  if(control==='other-edge')other.setAttribute('data-id','unrelated-edge');
  owner.after(other);
 }
 if(control==='other-shape') {
  const obstacle=background.cloneNode(true);obstacle.removeAttribute('class');
  obstacle.setAttribute('fill','#999999');obstacle.setAttribute('opacity','1');
  const parent=background.parentElement, group=parent.cloneNode(false);
  group.append(obstacle);parent.after(group);
 }
 if(control==='unknown-marker') {
  const marker=root.querySelector('marker path');marker.setAttribute('d','M0,0L20,0L20,20Z');
 }
 if(control==='css-marker') {
  const marker=root.querySelector('marker').cloneNode(true);marker.id='probe-custom-marker';
  marker.firstElementChild.setAttribute('d','M-100,-20L20,0L-100,20Z');
  root.querySelector('defs').append(marker);owner.style.setProperty('marker-end','url(#probe-custom-marker)');
 }
 if(control==='marker-css-transform')root.querySelector('marker').style.transform='translateX(-30px)';
 if(control==='missing-owner')owner.removeAttribute('data-id');
 if(control==='transformed-label')label.setAttribute('transform',label.getAttribute('transform')+' rotate(3)');
 if(control==='arrowhead-under-text'||control==='arrow-stroke-under-text') {
  const rows=[...text.querySelectorAll('tspan.row')],row=rows[Math.floor(rows.length/2)]||text;
  const first=row.getExtentOfChar(0),last=row.getExtentOfChar(row.getNumberOfChars()-1);
  const b={x:first.x,y:first.y,width:last.x+last.width-first.x,height:first.height};
  const matrix=owner.getCTM().inverse().multiply(row.getCTM());
  const end=new DOMPoint(control==='arrowhead-under-text'?b.x+b.width/2:b.x+b.width+10.75,b.y+b.height/2).matrixTransform(matrix);
  owner.setAttribute('d',`M ${end.x-80},${end.y} L ${end.x},${end.y}`);
 }
 const staticInk=()=>{const copy=root.cloneNode(true);for(const patch of copy.querySelectorAll('[data-zg-state-label-background]'))patch.remove();return copy.outerHTML;};
 const before={svg:root.outerHTML,staticInk:staticInk(),geometry:ZugumiStateLabelBackgroundProbe.audit(root)};
 const protectedLabels=ZugumiStateLabelBackgroundProbe.protect(root,source,paper);
 const after={svg:root.outerHTML,staticInk:staticInk(),geometry:ZugumiStateLabelBackgroundProbe.audit(root),
  patches:[...root.querySelectorAll('[data-zg-state-label-background]')].map(r=>({
   fill:getComputedStyle(r).fill,opacity:getComputedStyle(r).opacity,
   x:Number(r.getAttribute('x')),y:Number(r.getAttribute('y')),
   width:Number(r.getAttribute('width')),height:Number(r.getAttribute('height')),
   owner:r.closest('[data-id]')?.getAttribute('data-id'),
  }))};
 const once=root.outerHTML;ZugumiStateLabelBackgroundProbe.protect(root,source,paper);
 return {before,after,protectedLabels,idempotent:once===root.outerHTML,controlSource:source};
}'''


def save_row(row, output, stem):
    svg = row.pop('svg')
    path = output.parent / 'label-background-svg' / (stem + '.svg')
    path.parent.mkdir(exist_ok=True)
    path.write_text(svg)
    row.update(svgFile=path.relative_to(output.parent).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest())
    if 'staticInk' in row:
        row['staticInkSHA256'] = sha256(row.pop('staticInk').encode()).hexdigest()


def run(args):
    args.output.parent.mkdir(parents=True, exist_ok=True)
    records, inputs, fixed, errors = {}, {}, {}, []
    with tempfile.TemporaryDirectory(prefix='zugumi-state-label-') as tmp:
        probe = Path(tmp) / 'probe.js'
        subprocess.run(['bun','build',str(ROOT / 'tests/browser_state_label_background.ts'),'--target','browser','--outfile',str(probe)], check=True, capture_output=True)
        with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
            with clean_consumer(ctx, dist=args.dist, with_beautiful=False) as page:
                page.add_script_tag(url=probe.as_uri())
                page.on('pageerror', lambda error: errors.append(str(error)))
                for kind, name in SOURCES.items():
                    source = (ROOT / 'fixtures/state-identifier-fit-cases' / (name + '.mmd')).read_text()
                    row = page.evaluate(MEASURE, dict(source=source, paper='A5', fit='auto'))
                    assert row['ok'] and row['sourcePreserved'], (kind, row)
                    raw_svg = row['svg']
                    row['sourceSHA256'] = sha256(source.encode()).hexdigest()
                    row['paperPatches'] = raw_svg.count('data-zg-state-label-background=')
                    if args.require_integrated:
                        assert row['paperPatches'] > 0, (kind, 'renderer did not apply paper protection')
                    save_row(row, args.output, kind + '-input-' + args.browser)
                    inputs[kind] = row
                    for control in CONTROLS:
                        result = page.evaluate(PROBE, dict(svg=raw_svg, source=source, control=control))
                        before, after = result['before'], result['after']
                        assert before['staticInk'] == after['staticInk'], (kind, control, 'existing ink changed')
                        assert before['geometry'] == after['geometry'], (kind, control, 'geometry changed')
                        assert result['idempotent'], (kind, control, 'not idempotent')
                        if control in ('available','coloured-paper','short-paper'):
                            assert result['protectedLabels'] > 0 and after['patches'], (kind, control, 'own edge still crosses text')
                            assert before['geometry']['complete'], (kind, control, 'unmeasured source geometry')
                            assert len(after['patches']) == 1, (kind, control, 'paper protection extends beyond the intersecting text row')
                            wanted = 'rgb(237, 242, 247)' if control == 'coloured-paper' else 'rgb(238, 238, 255)' if control == 'short-paper' else 'rgb(255, 255, 255)'
                            assert all(p['fill'] == wanted and p['opacity'] == '1' for p in after['patches']), (kind, control, 'paper appearance')
                        else:
                            assert not after['patches'] and before['svg'] == after['svg'], (kind, control, 'unsafe/default override')
                        for phase in ('before','after'):
                            save_row(result[phase], args.output, '-'.join((kind,control,phase,args.browser)))
                        result['sourceSHA256'] = sha256(source.encode()).hexdigest()
                        result['controlSourceSHA256'] = sha256(result.pop('controlSource').encode()).hexdigest()
                        records[kind + '-' + control] = result
                for phase, dist in [('before',args.previous_dist),('after',args.dist)]:
                    with clean_consumer(ctx, dist=dist, with_beautiful=False) as fixed_page:
                        fixed_page.on('pageerror', lambda error: errors.append(str(error)))
                        for kind, name in SOURCES.items():
                            source=(ROOT / 'fixtures/state-identifier-fit-cases' / (name+'.mmd')).read_text()
                            row=fixed_page.evaluate(MEASURE,dict(source=source,paper='A5',fit='fixed'))
                            assert row['ok'] and row['sourcePreserved']
                            row.update(fixed_page.evaluate(STATE_EXTRA))
                            row['backgrounds']=fixed_page.evaluate("[...document.querySelectorAll('svg g.edgeLabel rect')].map(r=>({class:r.getAttribute('class'),fill:getComputedStyle(r).fill,opacity:getComputedStyle(r).opacity}))")
                            assert 'data-zg-state-label-background=' not in row['svg'], (kind,'fixed background changed')
                            row['sourceSHA256']=sha256(source.encode()).hexdigest()
                            save_row(row,args.output,kind+'-fixed-'+phase+'-'+args.browser)
                            fixed.setdefault(kind,{})[phase]=row
                            if phase=='after':
                                for field in ('geometry','text','edges','dimensions','backgrounds'):
                                    assert fixed[kind]['before'][field]==row[field],(kind,'fixed',field)
            assert not errors and not network,(errors,network)
        output=dict(environment=env,coreSHA256=sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),
                    beforeSHA256=sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest(),
                    moduleSHA256=sha256((ROOT/'src/native-state-label-background.ts').read_bytes()).hexdigest(),
                    probeSHA256=sha256(probe.read_bytes()).hexdigest(),generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),inputs=inputs,controls=records,fixed=fixed,
                    externalRequests=network,pageErrors=errors)
        write_json(args.output,output)
    print(json.dumps({'browser':args.browser,'controls':len(records),'fixed':len(fixed)}),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
    p.add_argument('--dist',type=Path,default=ROOT/'dist')
    p.add_argument('--previous-dist',type=Path,required=True)
    p.add_argument('--output',type=Path,default=ROOT/'evidence/rc20/state/label-background-chromium.json')
    p.add_argument('--require-integrated',action='store_true')
    run(p.parse_args())
