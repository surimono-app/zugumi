"""Check reduced-scale ER comment density against the accepted RC39 renderer.

The required improvement is a shorter final drawing, not merely fewer comment
rows inside already expanded tables. Reopen every saved SVG and retain the
fixed, explicit-padding, authored-direction and semantic controls.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import unquote, urlparse

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'scripts'), str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_er_cell_padding import MEASURE, PADDING
from inspect_er_horizontal_clearance import NAME_BOUNDS, inspect_names, inspect_visibility
from inspect_er_paper_fit import TABLES, actual_floor, inspect_pair, same_geometry
from inspect_er_visibility import PROBE
from er_evidence_inputs import er_input_hashes
from er_comment_branch_contract import (TEXT_FLOORS, RECORD_GUTTERS, BRANCH_ROUTES, inspect_comment_branch_pair)

BASELINE_CORE = '9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2'
BASELINE_VERSION = '0.1.0-rc.39'
IDENTIFIER = 'paymentattemptidentifier'
TARGET_COMMENT = '決済を再照会するための受付番号'
DONOR_COMMENT = '購入を行った利用者の識別子'

def cases(target_only=False):
    path = 'fixtures/rc31-er-cases/unbroken-name-control.mmd'
    source = (ROOT / path).read_text()
    rows = [dict(id='reduced-A5', source=source, sourceFile=path, paper='A5', fit='auto', orientation='auto', plannedScale=.8, improve=True)]
    if target_only:
        return rows
    rows += [
        dict(id='reduced-A4', paper='A4', plannedScale=.8),
        dict(id='normal-A5', paper='A5', plannedScale=1),
        dict(id='fixed-A5', paper='A5', fit='fixed', plannedScale=.8, retain=True),
        dict(id='padding-A5', paper='A5', plannedScale=.8, appearance={'paddingPt': 12}, retain=True),
        dict(id='required-padding-A5', paper='A5', plannedScale=.8,
             theme={'schemaVersion': 1, 'id': 'density-padding-control', 'version': '1',
                    'sizes': {'paddingPt': 12}, 'requiredProperties': ['sizes.paddingPt']}, retain=True),
        dict(id='body-floor-A5', paper='A5', plannedScale=.8, minFontSizePt=10),
        dict(id='authored-LR-A5', paper='A5', plannedScale=.8, orientation='preserve',
             source=(ROOT / 'fixtures/rc36-er-cases/unbroken-lr.mmd').read_text(),
             sourceFile='fixtures/rc36-er-cases/unbroken-lr.mmd', commentBranch=True),
        dict(id='authored-TB-A5', paper='A5', plannedScale=.8, orientation='preserve',
             source=(ROOT / 'fixtures/rc36-er-cases/unbroken-tb.mmd').read_text(),
             sourceFile='fixtures/rc36-er-cases/unbroken-tb.mmd', improve=True),
        dict(id='renamed-A5', paper='A5', plannedScale=.8,
             source=(ROOT / 'fixtures/rc40-er-cases/renamed-comment-density.mmd').read_text(),
             sourceFile='fixtures/rc40-er-cases/renamed-comment-density.mmd'),
        dict(id='authored-comment-A5', paper='A5', plannedScale=.8,
             source=(ROOT / 'fixtures/rc40-er-cases/authored-comment-density-control.mmd').read_text(),
             sourceFile='fixtures/rc40-er-cases/authored-comment-density-control.mmd', retain=True),
    ]
    return [dict(source=source, sourceFile=path, fit='auto', orientation='auto') | row for row in rows]


def direct_controls(page, output, source):
    """Replay a real unpadded renderer input, then fail after joint writes.

    The interception records existing root measurements without changing their
    return values. It has no production hook and does not fabricate table boxes.
    The chosen input must actually reach the new joint-width path on replay.
    """
    capture = r'''async request=>{
      const inputs=[],seen=new Set(),native=SVGGraphicsElement.prototype.getBBox;
      SVGGraphicsElement.prototype.getBBox=function(...args){
        if(this.localName==='svg'&&this.querySelectorAll('g.node').length===3&&!this.querySelector('foreignObject,[data-zg-er-cell-padding],[data-zg-er-row-padding],[data-zg-er-reflow]')){
          const raw=new XMLSerializer().serializeToString(this);
          if(inputs.length<40&&!seen.has(raw)){inputs.push(raw);seen.add(raw)}
        }
        return native.apply(this,args);
      };
      try{await (''' + MEASURE + r''')(request)}finally{SVGGraphicsElement.prototype.getBBox=native}
      return inputs;
    }'''
    snapshots = page.evaluate(capture, dict(source=source, paper='A5', fit='auto', orientation='auto', plannedScale=.8))
    probe = output / 'er-comment-density-probe.js'
    subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_er_cell_padding.ts'), '--target=browser', '--format=iife', '--outfile=' + str(probe)], check=True, capture_output=True)
    local = Path(unquote(urlparse(page.url).path)).parent / probe.name
    local.write_bytes(probe.read_bytes())
    page.add_script_tag(url=local.as_uri())
    selection = r'''({raw,source})=>{
      document.body.innerHTML=raw;const svg=document.querySelector('svg'),view=svg.viewBox.baseVal;
      svg.setAttribute('width',view.width+'px');svg.setAttribute('height',view.height+'px');
      const before=new XMLSerializer().serializeToString(svg);
      const accepted=ZugumiErCellPaddingProbe(svg,source,{...Zugumi.paperPreset('A5'),plannedScale:.8});
      return {accepted,joint:svg.querySelectorAll('[data-zg-er-joint-width]').length,before};
    }'''
    baseline = None
    for raw in snapshots:
        selected = page.evaluate(selection, dict(raw=raw, source=source))
        if selected['accepted'] and selected['joint'] == 2:
            baseline = selected['before']
            break
    assert baseline is not None, 'No real unpadded input reached the joint-width implementation'
    controls_dir = output / 'direct-controls'
    controls_dir.mkdir()
    raw_file = controls_dir / 'original.svg'
    raw_file.write_text(baseline)
    script = r'''({raw,source,control})=>{
      document.body.innerHTML=raw;const svg=document.querySelector('svg'),path=svg.querySelector('path.relationshipLine'),node=svg.querySelector('g.node');
      if(control==='mismatched-record')source=source.replace('paymentattemptidentifier','differentIdentifier');
      if(control==='authored-comment')source=source.replace('決済を再照会するための受付番号','決済を再照会する<br/>ための受付番号');
      if(control==='unknown-transform')node.setAttribute('transform',node.getAttribute('transform')+' rotate(5)');
      if(control==='unknown-filter')node.style.filter='drop-shadow(40px 0px 0px rgb(0, 0, 0))';
      if(control==='ancestor-filter')node.parentElement.style.filter='drop-shadow(40px 0px 0px rgb(0, 0, 0))';
      if(control==='root-clip')svg.style.clipPath='circle(30%)';
      if(control==='root-mask')svg.style.mask='linear-gradient(black, transparent)';
      if(control==='unknown-clip')node.style.clipPath='circle(30%)';
      if(control==='unknown-mask')node.style.mask='linear-gradient(black, transparent)';
      if(control==='unknown-text-shadow')node.style.textShadow='20px 0px rgb(0, 0, 0)';
      if(control==='unknown-route')path.setAttribute('d',path.getAttribute('d').replace(/^M/u,'m'));
      if(control==='unknown-marker'){
        const id=/url\(#([^)]*)\)/u.exec(path.getAttribute('marker-start'))[1];svg.querySelector('[id="'+id+'"]').remove();
      }
      if(control==='row-dependent-paint'||control==='uniform-comment-paint'){
        const style=document.createElementNS(svg.namespaceURI,'style');
        const rows=control==='row-dependent-paint'?'tspan.row:nth-child(2)':'tspan.row';
        style.textContent='.attribute-comment text > '+rows+' > tspan { fill: rgb(255, 0, 0) !important; }';
        svg.append(style);
      }
      if(control==='row-dependent-opacity'||control==='uniform-comment-opacity'){
        const style=document.createElementNS(svg.namespaceURI,'style');
        const rows=control==='row-dependent-opacity'?'tspan.row:nth-child(2)':'tspan.row';
        style.textContent='.attribute-comment text > '+rows+' { opacity: .2 !important; }';
        svg.append(style);
      }
      if(['row-dependent-decoration','uniform-comment-decoration','row-dependent-display'].includes(control)){
        const style=document.createElementNS(svg.namespaceURI,'style');
        const rows=control==='uniform-comment-decoration'?'tspan.row':'tspan.row:nth-child(2)';
        const declaration=control==='row-dependent-display'?'display: none':control==='uniform-comment-decoration'?'text-decoration: underline rgb(128, 0, 0) dotted 2px':'text-decoration: underline';
        style.textContent='.attribute-comment text > '+rows+' { '+declaration+' !important; }';
        svg.append(style);
      }
      if(['row-dependent-decoration-color','row-dependent-decoration-style','row-dependent-decoration-thickness'].includes(control)){
        const style=document.createElementNS(svg.namespaceURI,'style');
        style.textContent='.attribute-comment text > tspan.row { text-decoration-line: underline !important; text-decoration-color: rgb(0,0,0) !important; text-decoration-style: solid !important; text-decoration-thickness: 1px !important; }';
        const property=control.slice('row-dependent-decoration-'.length),value={color:'rgb(255,0,0)',style:'dotted',thickness:'3px'}[property];
        style.textContent+='.attribute-comment text > tspan.row:nth-child(2) { text-decoration-'+property+': '+value+' !important; }';
        svg.append(style);
      }
      if(control==='occupied-growth-strip'){
        const table=[...svg.querySelectorAll('g.node')].find(n=>n.querySelector('g.label.name')?.textContent==='PAYMENT_ATTEMPT'),outer=table.querySelector('g.outer-path'),b=outer.getBBox(),m=svg.getScreenCTM().inverse().multiply(outer.getScreenCTM());
        const group=document.createElementNS(svg.namespaceURI,'g'),text=document.createElementNS(svg.namespaceURI,'text');
        group.setAttribute('class','edgeLabel');text.textContent='X';text.setAttribute('x',String(b.x+m.e+b.width+1));text.setAttribute('y',String(b.y+m.f+b.height/2));group.append(text);svg.append(group);
      }
      if(control==='namespace-rollback')svg.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#retained');
      const serialize=()=>new XMLSerializer().serializeToString(svg),attributes=()=>[...svg.attributes].map(a=>[a.name,a.value,a.namespaceURI]).sort();
      const opacity=span=>{let value=1;for(let element=span;element&&element!==svg.parentElement;element=element.parentElement)value*=Number(getComputedStyle(element).opacity);return value;};
      const inheritedPaint=span=>{const rows=[];for(let element=span;element&&element!==svg.parentElement;element=element.parentElement){const style=getComputedStyle(element);rows.push([style.display,style.textDecorationLine,style.textDecorationColor,style.textDecorationStyle,style.textDecorationThickness]);}return rows;};
      const characterPaint=()=>[...svg.querySelectorAll('g.label.attribute-comment text')].map(text=>[...text.querySelectorAll('tspan')].filter(span=>!span.children.length).flatMap(span=>[...span.textContent].map(character=>[character,getComputedStyle(span).fill,opacity(span),inheritedPaint(span)])));
      const before=serialize(),beforeAttrs=attributes(),beforePaint=characterPaint(),native=SVGGraphicsElement.prototype.getBBox,write=Element.prototype.setAttribute;
      let trips=0,accepted;
      if(control==='late-measurement-rollback'||control==='namespace-rollback')SVGGraphicsElement.prototype.getBBox=function(...args){
        if(this===svg&&svg.querySelector('[data-zg-er-joint-width]')){trips++;throw Error('Injected joint ER final measurement failure')}
        return native.apply(this,args);
      };
      if(control==='nonfinite-cell-rollback')SVGGraphicsElement.prototype.getBBox=function(...args){
        const box=native.apply(this,args);if(this.localName==='text'&&svg.querySelector('[data-zg-er-joint-width]')){trips++;return {x:box.x,y:box.y,width:NaN,height:box.height}}return box;
      };
      if(['late-comment-rollback','late-root-opacity-rollback','late-marker-definition-rollback'].includes(control))SVGGraphicsElement.prototype.getBBox=function(...args){
        const box=native.apply(this,args);
        if(this===svg&&svg.querySelector('[data-zg-er-joint-width]')){
          trips++;
          if(control==='late-comment-rollback'){
            const leaf=svg.querySelector('g.label.attribute-comment text tspan.row > tspan');
            leaf.textContent='改'+leaf.textContent.slice(1);
          }
          if(control==='late-root-opacity-rollback')svg.setAttribute('opacity','0');
          if(control==='late-marker-definition-rollback')svg.querySelector('marker').setAttribute('refX','999');
        }
        return box;
      };
      if(control==='write-rollback')Element.prototype.setAttribute=function(...args){
        const result=write.apply(this,args);if(args[0]==='data-zg-er-joint-width'){trips++;throw Error('Injected joint ER write failure')}return result;
      };
      if(control==='late-viewbox-rollback')Element.prototype.setAttribute=function(...args){
        const result=write.apply(this,args);
        if(this===svg&&args[0]==='viewBox'&&svg.querySelector('[data-zg-er-joint-width]')){trips++;write.call(this,'viewBox','0 0 1 1')}
        return result;
      };
      try{accepted=ZugumiErCellPaddingProbe(svg,source,{...Zugumi.paperPreset('A5'),plannedScale:.8})}
      finally{SVGGraphicsElement.prototype.getBBox=native;Element.prototype.setAttribute=write}
      const after=serialize(),result={accepted,jointTableCount:svg.querySelectorAll('[data-zg-er-joint-width]').length,unchanged:before===after,attributesRestored:JSON.stringify(beforeAttrs)===JSON.stringify(attributes()),paintPreserved:JSON.stringify(beforePaint)===JSON.stringify(characterPaint()),trips,beforeSVG:before,afterSVG:after};
      if(['positive','uniform-comment-paint','uniform-comment-opacity','uniform-comment-decoration'].includes(control)){
        result.secondAccepted=ZugumiErCellPaddingProbe(svg,source,{...Zugumi.paperPreset('A5'),plannedScale:.8});result.secondUnchanged=after===serialize();
      }
      return result;
    }'''
    records = {}
    names = ['positive', 'uniform-comment-paint', 'uniform-comment-opacity', 'uniform-comment-decoration',
             'row-dependent-paint', 'row-dependent-opacity', 'row-dependent-decoration', 'row-dependent-display',
             'row-dependent-decoration-color', 'row-dependent-decoration-style', 'row-dependent-decoration-thickness',
             'mismatched-record', 'authored-comment', 'unknown-transform', 'unknown-route', 'unknown-marker',
             'unknown-filter', 'unknown-clip', 'unknown-mask', 'unknown-text-shadow',
             'ancestor-filter', 'root-clip', 'root-mask',
             'occupied-growth-strip', 'late-measurement-rollback', 'namespace-rollback', 'nonfinite-cell-rollback', 'write-rollback',
             'late-comment-rollback', 'late-root-opacity-rollback', 'late-marker-definition-rollback', 'late-viewbox-rollback']
    for name in names:
        row = page.evaluate(script, dict(raw=baseline, source=source, control=name))
        for phase in ('before', 'after'):
            svg = row.pop(phase + 'SVG')
            target = controls_dir / f'{name}-{phase}.svg'
            target.write_text(svg)
            row[phase + 'SVGFile'] = target.relative_to(output).as_posix()
            row[phase + 'SVGSHA256'] = sha256(svg.encode()).hexdigest()
        assert row['paintPreserved'], (name, 'Character paint was not restored')
        if name in ('positive', 'uniform-comment-paint', 'uniform-comment-opacity', 'uniform-comment-decoration'):
            assert row['accepted'] and row['jointTableCount'] == 2 and not row['unchanged'], (name, row)
            assert not row['secondAccepted'] and row['secondUnchanged'], (name, 'idempotence')
        else:
            assert not row['accepted'] and row['unchanged'] and row['attributesRestored'], (name, row)
            if name.endswith('rollback'):
                assert row['trips'] > 0, (name, 'fault never reached joint writes')
        records[name] = row
    return records, dict(probeFile=probe.name, probeSHA256=sha256(probe.read_bytes()).hexdigest(),
                        rawSVGFile=raw_file.relative_to(output).as_posix(), rawSVGSHA256=sha256(baseline.encode()).hexdigest(),
                        sourceSHA256=sha256(source.encode()).hexdigest(),
                        captureSHA256=sha256(capture.encode()).hexdigest(), controlSHA256=sha256(script.encode()).hexdigest())


def comment_rows(row, comment):
    cells = [c for t in row['tables'] for record in t['rows'] for c in record['cells']
             if c['kind'] == 'attribute-comment' and c['text'] == comment]
    assert len(cells) == 1, 'Comment source association is ambiguous'
    return len(cells[0]['lines'])


def compare(before, after, case):
    if case.get('commentBranch'):
        inspect_comment_branch_pair(before, after, floor=case.get('minFontSizePt', 8), require_improvement=True)
        assert before['sourceSHA256'] == after['sourceSHA256'], 'Source identity changed'
        assert not after['jointTableCount'], 'LR branch entered the separate sibling-width path'
        return
    inspect_pair(before, after, case['id'], fixed=case['fit'] == 'fixed')
    inspect_visibility(before, after)
    inspect_names(after, [IDENTIFIER])
    assert before['sourceSHA256'] == after['sourceSHA256'], 'Source identity changed'
    assert before['native']['sourceDirection'] == after['native']['sourceDirection'], 'Authored direction changed'
    assert after['diagnostics'] == before['diagnostics'], 'Diagnostics changed'
    assert abs(after['widthPt'] - before['widthPt']) < .02, 'Outer width changed'
    assert actual_floor(after) >= actual_floor(before) - .01, 'Body type became smaller'
    for text in after['textFloors']:
        floor = 7.5 if text['role'] == 'relationship' else case.get('minFontSizePt', 8)
        assert text['fontPt'] >= floor - .01, (text['role'], 'physical type floor', text['fontPt'], floor)
    if case.get('retain'):
        for field in ('tables', 'captions', 'routes', 'dimensions', 'fits'):
            assert same_geometry(before[field], after[field]), 'Protected geometry changed: ' + field
    if case.get('improve'):
        assert comment_rows(before, TARGET_COMMENT) >= 8, 'Baseline does not reproduce the tall comment'
        assert comment_rows(after, TARGET_COMMENT) <= 5, 'Target comment still exceeds five rows'
        assert comment_rows(after, DONOR_COMMENT) <= 4, 'Sibling wrapping cost exceeds one row'
        assert after['heightPt'] <= before['heightPt'] - 20, 'Final drawing did not become materially shorter'
        assert after['jointTableCount'] == 2, 'Joint width plan was not retained'
        assert after['fits'], 'Compact drawing no longer fits'
    if after['jointTableCount']:
        assert after['heightPt'] < before['heightPt'] - .5, 'Joint plan did not reduce final height'
        assert after['padding']['complete'], 'Incomplete final cell measurement'
        for key, value in after['padding']['minimumClearancePt'].items():
            assert value >= 1.48, ('cell', key, value)
        for key, value in after['padding']['minimumTitleClearancePt'].items():
            assert value >= 1.48, ('title', key, value)


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'svg').mkdir()
    before_core = sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    assert before_core == BASELINE_CORE, 'Expected the immutable RC39 renderer'
    before_module = sha256((args.previous_dist / 'index.js').read_bytes()).hexdigest()
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    module = sha256((args.dist / 'index.js').read_bytes()).hexdigest()
    producer = sha256(Path(__file__).read_bytes()).hexdigest()
    rows, failures, errors, versions, controls, control_inputs = {}, [], [], {}, {}, {}
    conditions = cases(args.target_only)
    input_hashes = er_input_hashes(ROOT, [case['sourceFile'] for case in conditions])
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                versions[phase] = page.evaluate('Zugumi.version')
                if phase == 'after':
                    assert versions[phase] == json.loads((ROOT / 'package.json').read_text())['version'], 'Candidate runtime version differs from package metadata'
                if phase == 'before':
                    assert versions[phase] == BASELINE_VERSION
                for case in conditions:
                    key = case['id']
                    request = {k: v for k, v in case.items() if k not in ('id', 'sourceFile', 'improve', 'retain', 'commentBranch')}
                    row = page.evaluate(MEASURE, request)
                    if not row['ok']:
                        failures.append(dict(case=key, phase=phase, reason='Render failed', diagnostics=row['diagnostics']))
                        rows.setdefault(key, {})[phase] = row
                        continue
                    svg = row.pop('svg')
                    row.update(page.evaluate(TABLES))
                    row.update(padding=page.evaluate(PADDING), visibility=page.evaluate(PROBE, svg),
                               identifierBounds=page.evaluate(NAME_BOUNDS), textFloors=page.evaluate(TEXT_FLOORS),
                               jointTableCount=page.locator('[data-zg-er-joint-width]').count())
                    row.update(page.evaluate("() => {const b=document.querySelector('svg').getBoundingClientRect();return {widthPt:b.width*.75,heightPt:b.height*.75}}"))
                    if case.get('commentBranch'):
                        row.update(recordGutters=page.evaluate(RECORD_GUTTERS), branchRoutes=page.evaluate(BRANCH_ROUTES),
                                   commentBranchTableCount=page.locator('[data-zg-er-comment-branch]').count())
                        row.update(page.evaluate("paper => {const p=Zugumi.paperPreset(paper);return {paperWidthPt:p.widthPt,paperHeightPt:p.heightPt}}", request['paper']))
                    path = args.output / 'svg' / f'{key}-{phase}.svg'
                    path.write_text(svg)
                    row.update(sourceSHA256=sha256(case['source'].encode()).hexdigest(),
                               sourceFile=case['sourceFile'], request={k: v for k, v in request.items() if k != 'source'},
                               svgFile=path.relative_to(args.output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest())
                    with context.new_page() as saved:
                        saved.goto(path.resolve().as_uri())
                        saved.evaluate('document.fonts.ready')
                        row['reopenedPadding'] = saved.evaluate(PADDING)
                        assert same_geometry(row['padding'], row['reopenedPadding']), (key, phase, 'Saved gutters changed')
                        row['reopenedTables'] = saved.evaluate(TABLES)
                        assert same_geometry({field: row[field] for field in row['reopenedTables']}, row['reopenedTables']), (key, phase, 'Saved table geometry changed')
                        row['reopenedIdentifierBounds'] = saved.evaluate(NAME_BOUNDS)
                        assert same_geometry(row['identifierBounds'], row['reopenedIdentifierBounds']), (key, phase, 'Saved identifier measurement changed')
                        row['reopenedTextFloors'] = saved.evaluate(TEXT_FLOORS)
                        assert same_geometry(row['textFloors'], row['reopenedTextFloors']), (key, phase, 'Saved physical type changed')
                        if case.get('commentBranch'):
                            row['reopenedRecordGutters'] = saved.evaluate(RECORD_GUTTERS)
                            assert same_geometry(row['recordGutters'], row['reopenedRecordGutters']), (key, phase, 'Saved record gutters changed')
                            row['reopenedBranchRoutes'] = saved.evaluate(BRANCH_ROUTES)
                            assert same_geometry(row['branchRoutes'], row['reopenedBranchRoutes']), (key, phase, 'Saved branch route geometry changed')
                        if key in ('reduced-A4', 'reduced-A5'):
                            image = args.output / f'{key}-{phase}.png'
                            saved.locator('svg').screenshot(path=str(image))
                            row.update(pngFile=image.name, pngSHA256=sha256(image.read_bytes()).hexdigest())
                    rows.setdefault(key, dict(source=case['source'], sourceFile=case['sourceFile'],
                                               sourceSHA256=sha256(case['source'].encode()).hexdigest(),
                                               request={k: v for k, v in request.items() if k != 'source'}))[phase] = row
                    if phase == 'after':
                        try:
                            compare(rows[key]['before'], row, case)
                        except AssertionError as error:
                            failures.append(dict(case=key, reason=str(error)))
                if phase == 'after' and not args.target_only:
                    controls, control_inputs = direct_controls(page, args.output, conditions[0]['source'])
    assert sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest() == core, 'Candidate changed during verification'
    assert sha256((args.dist / 'index.js').read_bytes()).hexdigest() == module, 'Candidate module changed during verification'
    assert sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest() == before_core, 'Baseline changed during verification'
    assert sha256((args.previous_dist / 'index.js').read_bytes()).hexdigest() == before_module, 'Baseline module changed during verification'
    assert sha256(Path(__file__).read_bytes()).hexdigest() == producer, 'Producer changed during verification'
    assert er_input_hashes(ROOT, [case['sourceFile'] for case in conditions]) == input_hashes, 'Measurement/runtime inputs changed during verification'
    if control_inputs:
        assert sha256((args.output / control_inputs['probeFile']).read_bytes()).hexdigest() == control_inputs['probeSHA256'], 'Compiled probe changed during verification'
    for case in conditions:
        assert (ROOT / case['sourceFile']).read_text() == case['source'], 'Fixture changed during verification'
    result = dict(kind='er-comment-density-comparison', version=versions['after'], baselineVersion=versions['before'],
                  coreSHA256=core, moduleSHA256=module, baselineCoreSHA256=before_core, producerSHA256=producer,
                  baselineModuleSHA256=before_module,
                  inputSHA256=input_hashes,
                  measurementSHA256=sha256((MEASURE + PADDING + TABLES + NAME_BOUNDS + PROBE + TEXT_FLOORS + RECORD_GUTTERS + BRANCH_ROUTES).encode()).hexdigest(),
                  browser=environment, strictEnvironment=True, conditions=len(conditions), targetOnly=args.target_only,
                  passed=not failures and not errors and not network, cases=rows, failures=failures,
                  pageErrors=errors, externalRequests=network, directControls=controls, directControlInputs=control_inputs)
    write_json(args.output / f'er-comment-density-{args.browser}.json', result)
    print(json.dumps(dict(browser=args.browser, conditions=len(conditions), controls=len(controls), passed=result['passed'], failures=failures)), flush=True)
    assert result['passed'], failures or errors or network


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--target-only', action='store_true')
    parser.add_argument('--strict-environment', action='store_true', help='Accepted for release runners; the environment is always strict')
    run(parser.parse_args())
