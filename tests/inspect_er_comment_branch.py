"""Fit a source-bound comment-bearing LR branch without turning its ranks.

Compare against RC39, including fixed and explicit-setting controls. A valid
positive result retains complete records and relationship ownership, fits the
requested width, and keeps independent measured text and record gutters.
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
from inspect_er_cell_padding import MEASURE
from inspect_er_horizontal_clearance import NAME_BOUNDS
from inspect_er_paper_fit import TABLES, inspect_pair, same_geometry
from inspect_er_visibility import PROBE
from er_comment_branch_contract import (TEXT_FLOORS, RECORD_GUTTERS, BRANCH_ROUTES, inspect_comment_branch_pair)
from er_evidence_inputs import er_input_hashes

BASELINE_CORE = '9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2'
BASELINE_VERSION = '0.1.0-rc.39'
SOURCE_FILE = 'fixtures/rc36-er-cases/unbroken-lr.mmd'
IDENTIFIER = 'paymentattemptidentifier'
THREE_LEAF_SOURCE = 'fixtures/rc40-er-cases/lr-comment-three-leaves.mmd'
MIXED_ROW_SOURCE = 'fixtures/rc40-er-cases/lr-comment-mixed-rows.mmd'
MIXED_TABLE_SOURCE = 'fixtures/rc40-er-cases/lr-comment-three-leaves-mixed-comments.mmd'
MIXED_CONTROLS = ['positive', 'disabled', 'mismatched-record', 'mismatched-comment',
                  'invented-empty-comment', 'late-empty-comment-rollback',
                  'late-comment-rollback', 'last-write-route-rollback']

def cases(target_only=False):
    conditions = [dict(id='lr-A5', paper='A5', improve=True)]
    if not target_only:
        conditions += [
            dict(id='lr-A4', paper='A4', retain=True),
            dict(id='lr-floor10-A5', paper='A5', minFontSizePt=10, improve=True),
            dict(id='lr-scale08-A5', paper='A5', plannedScale=.8, improve=True),
            dict(id='lr-fixed-A5', paper='A5', fit='fixed', retain=True),
            dict(id='lr-padding-A5', paper='A5', appearance={'paddingPt': 12}, retain=True),
            dict(id='lr-required-padding-A5', paper='A5',
                 theme={'schemaVersion': 1, 'id': 'comment-branch-padding', 'version': '1',
                        'sizes': {'paddingPt': 12}, 'requiredProperties': ['sizes.paddingPt']}, retain=True),
            dict(id='lr-auto-direction-A5', paper='A5', orientation='auto', retain=True),
            dict(id='lr-authored-comment-A5', paper='A5', sourceFile='fixtures/rc40-er-cases/lr-comment-authored-control.mmd', retain=True),
            dict(id='rl-control-A5', paper='A5', sourceFile='fixtures/rc40-er-cases/rl-comment-control.mmd', retain=True),
            dict(id='lr-renamed-A5', paper='A5', sourceFile='fixtures/rc40-er-cases/lr-comment-renamed.mmd', improve=True),
            dict(id='lr-markers-A5', paper='A5', sourceFile='fixtures/rc40-er-cases/lr-comment-markers.mmd', improve=True),
            dict(id='lr-three-leaves-A5', paper='A5', sourceFile=THREE_LEAF_SOURCE, improve=True),
            dict(id='lr-three-leaves-A4', paper='A4', sourceFile=THREE_LEAF_SOURCE),
            dict(id='lr-three-leaves-floor10-A5', paper='A5', sourceFile=THREE_LEAF_SOURCE, minFontSizePt=10, improve=True),
            dict(id='lr-three-leaves-floor10-A4', paper='A4', sourceFile=THREE_LEAF_SOURCE, minFontSizePt=10, improve=True),
            dict(id='lr-three-leaves-scale08-A5', paper='A5', sourceFile=THREE_LEAF_SOURCE, plannedScale=.8, improve=True),
            dict(id='lr-three-leaves-fixed-A5', paper='A5', sourceFile=THREE_LEAF_SOURCE, fit='fixed', retain=True),
            dict(id='lr-three-leaves-padding-A5', paper='A5', sourceFile=THREE_LEAF_SOURCE, appearance={'paddingPt': 12}, retain=True),
            dict(id='lr-three-leaves-required-padding-A5', paper='A5', sourceFile=THREE_LEAF_SOURCE,
                 theme={'schemaVersion': 1, 'id': 'comment-branch-padding', 'version': '1',
                        'sizes': {'paddingPt': 12}, 'requiredProperties': ['sizes.paddingPt']}, retain=True),
            dict(id='lr-three-leaves-auto-direction-A5', paper='A5', sourceFile=THREE_LEAF_SOURCE, orientation='auto', retain=True),
            dict(id='lr-three-leaves-tall-upper-A5', paper='A5',
                 sourceFile='fixtures/rc40-er-cases/lr-comment-three-leaves-tall-upper.mmd', improve=True),
            dict(id='lr-three-leaves-tall-lower-A5', paper='A5',
                 sourceFile='fixtures/rc40-er-cases/lr-comment-three-leaves-tall-lower.mmd', improve=True),
        ]
        for name, source in [('lr-mixed-rows', MIXED_ROW_SOURCE), ('lr-three-leaves-mixed-comments', MIXED_TABLE_SOURCE)]:
            conditions += [
                dict(id=name + '-A5', paper='A5', sourceFile=source, improve=True),
                dict(id=name + '-A4', paper='A4', sourceFile=source, retain=True),
                dict(id=name + '-floor10-A5', paper='A5', sourceFile=source, minFontSizePt=10, improve=True),
                dict(id=name + '-fixed-A5', paper='A5', sourceFile=source, fit='fixed', retain=True),
                dict(id=name + '-padding-A5', paper='A5', sourceFile=source, appearance={'paddingPt': 12}, retain=True),
            ]
    return [dict(sourceFile=SOURCE_FILE, fit='auto', orientation='preserve', minFontSizePt=8, plannedScale=1) | case
            for case in conditions]


def direct_controls(page, output, source, table_count=3, *, prefix=None, control_names=None):
    """Use an actual renderer input and prove byte-identical refusal/rollback."""
    capture = r'''async request=>{
      const inputs=[],seen=new Set(),native=SVGGraphicsElement.prototype.getBBox;
      SVGGraphicsElement.prototype.getBBox=function(...args){
        if(this.localName==='svg'&&this.querySelectorAll('g.node').length===3&&!this.querySelector('foreignObject,[data-zg-er-cell-padding],[data-zg-er-row-padding],[data-zg-er-reflow],[data-zg-er-comment-branch]')){
          const raw=new XMLSerializer().serializeToString(this);
          if(inputs.length<40&&!seen.has(raw)){inputs.push(raw);seen.add(raw)}
        }
        return native.apply(this,args);
      };
      try{await (''' + MEASURE + r''')(request)}finally{SVGGraphicsElement.prototype.getBBox=native}
      return inputs;
    }'''
    capture = capture.replace('length===3', f'length==={table_count}')
    snapshots = page.evaluate(capture, dict(source=source, paper='A5', fit='auto', orientation='preserve', plannedScale=1))
    if prefix is None:
        prefix = '' if table_count == 3 else 'three-leaf-'
    probe = output / (prefix + 'er-comment-branch-probe.js')
    subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_er_comment_branch.ts'), '--target=browser', '--format=iife', '--outfile=' + str(probe)], check=True, capture_output=True)
    local = Path(unquote(urlparse(page.url).path)).parent / probe.name
    local.write_bytes(probe.read_bytes())
    page.add_script_tag(url=local.as_uri())
    selection = r'''({raw,source})=>{
      document.body.innerHTML=raw;const svg=document.querySelector('svg'),view=svg.viewBox.baseVal;
      svg.setAttribute('width',view.width+'px');svg.setAttribute('height',view.height+'px');
      const before=new XMLSerializer().serializeToString(svg);
      const accepted=ZugumiErCommentBranchProbe(svg,Zugumi.paperPreset('A5'),source,true);
      return {accepted,count:svg.querySelectorAll('[data-zg-er-comment-branch]').length,before};
    }'''
    baseline = None
    for raw in snapshots:
        selected = page.evaluate(selection, dict(raw=raw, source=source))
        if selected['accepted'] and selected['count'] == table_count:
            baseline = selected['before']
            break
    assert baseline is not None, 'No actual renderer input reached the comment branch layout'
    controls_dir = output / (prefix + 'direct-controls')
    controls_dir.mkdir()
    raw_file = controls_dir / 'original.svg'
    raw_file.write_text(baseline)
    script = r'''({raw,source,control})=>{
      document.body.innerHTML=raw;const svg=document.querySelector('svg'),path=svg.querySelector('path.relationshipLine'),node=svg.querySelector('g.node');
      if(control==='mismatched-record')source=source.replace('paymentattemptidentifier','differentIdentifier');
      if(control==='mismatched-comment')source=source.replace('決済を再照会するための受付番号','別の受付番号');
      if(control==='invented-empty-comment')source=source.replace('string paymentRequestIdentifier\n','string paymentRequestIdentifier "追加された説明"\n');
      if(control==='invented-table-comment')source=source.replace('string customerIdentifier PK\n','string customerIdentifier PK "追加された説明"\n');
      if(control==='authored-comment')source=source.replace('決済を再照会するための受付番号','決済を再照会する<br/>ための受付番号');
      if(control==='mismatched-endpoint')source=source.replace('PURCHASE ||--o{ PAYMENT_ATTEMPT','CUSTOMER ||--o{ PAYMENT_ATTEMPT');
      if(control==='mismatched-cardinality')source=source.replace('PURCHASE ||--o{','PURCHASE |o--o{');
      if(control==='mismatched-dash')source=source.replace('||--o{','||..o{');
      if(control==='mismatched-caption')source=source.replace(': requests',': otherCaption');
      if(control==='third-record-mismatch')source=source.replace('trackingIdentifier','otherIdentifier');
      if(control==='third-endpoint-mismatch')source=source.replace('PURCHASE ||..o{ SHIPMENT','CUSTOMER ||..o{ SHIPMENT');
      if(control==='third-cardinality-mismatch')source=source.replace('PURCHASE ||..o{','PURCHASE |o..o{');
      if(control==='third-dash-mismatch')source=source.replace('PURCHASE ||..o{','PURCHASE ||--o{');
      if(control==='changed-direction')source=source.replace('direction LR','direction RL');
      if(control==='unknown-transform')node.setAttribute('transform',node.getAttribute('transform')+' rotate(5)');
      if(control==='unknown-route')path.setAttribute('d',path.getAttribute('d').replace(/^M/u,'m'));
      if(control==='unknown-marker'){
        const id=/url\(#([^)]*)\)/u.exec(path.getAttribute('marker-start'))[1];svg.querySelector('[id="'+id+'"]').remove();
      }
      if(control==='unknown-effect')node.style.setProperty('filter','blur(1px)');
      if(control==='middle-caption-contact-rollback'){
        const middle=[...svg.querySelectorAll('g.edgeLabel')].find(g=>g.textContent.trim()==='belongs').querySelector('text');
        middle.style.fontSize='24px';middle.style.letterSpacing='-6px';
      }
      if(control==='namespace-rollback')svg.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#retained');
      const paper=Zugumi.paperPreset('A5');if(control==='short-paper')paper.heightPt=60;
      const serialize=()=>new XMLSerializer().serializeToString(svg),attributes=()=>[...svg.attributes].map(a=>[a.name,a.value,a.namespaceURI]).sort();
      const before=serialize(),beforeAttrs=attributes(),native=SVGGraphicsElement.prototype.getBBox,write=Element.prototype.setAttribute;
      let trips=0,branchWrites=0,accepted;
      if(control==='late-measurement-rollback'||control==='namespace-rollback')SVGGraphicsElement.prototype.getBBox=function(...args){
        if(this===svg&&svg.querySelector('[data-zg-er-comment-branch]')){trips++;throw Error('Injected comment branch final measurement failure')}
        return native.apply(this,args);
      };
      if(control==='nonfinite-cell-rollback')SVGGraphicsElement.prototype.getBBox=function(...args){
        const box=native.apply(this,args);if(this.localName==='text'&&svg.querySelector('[data-zg-er-comment-branch]')){trips++;return {x:box.x,y:box.y,width:NaN,height:box.height}}return box;
      };
      if(control==='write-rollback')Element.prototype.setAttribute=function(...args){
        const result=write.apply(this,args);if(args[0]==='data-zg-er-comment-branch'){trips++;throw Error('Injected comment branch write failure')}return result;
      };
      if(control==='third-table-write-rollback')Element.prototype.setAttribute=function(...args){
        const result=write.apply(this,args);if(args[0]==='data-zg-er-comment-branch'&&svg.querySelectorAll('[data-zg-er-comment-branch]').length===3){trips++;throw Error('Injected third-table write failure')}return result;
      };
      if(control==='middle-caption-contact-rollback')Element.prototype.setAttribute=function(...args){
        const result=write.apply(this,args);if(args[0]==='data-zg-er-comment-branch')trips++;return result;
      };
      const shortenRoute=()=>{
        const start=/^M([\d.e+-]+),([\d.e+-]+)/u.exec(path.getAttribute('d'));
        if(!start)throw Error('Comment branch control did not reach a generated route');
        write.call(path,'d',`M${start[1]},${start[2]} L${Number(start[1])+1},${start[2]}`);
        trips++;
      };
      if(control==='route-write-rollback')Element.prototype.setAttribute=function(...args){
        const result=write.apply(this,args);
        if(!trips&&this===path&&args[0]==='d'&&svg.querySelector('[data-zg-er-comment-branch]'))shortenRoute();
        return result;
      };
      if(control==='record-measurement-route-rollback')SVGGraphicsElement.prototype.getBBox=function(...args){
        const result=native.apply(this,args);
        if(!trips&&this.matches('g.row-rect-even,g.row-rect-odd')&&svg.querySelector('[data-zg-er-comment-branch]'))shortenRoute();
        return result;
      };
      const corrupt=()=>{
        if(trips)return;
        const caption=svg.querySelector('g.edgeLabel');
        if(control==='late-record-rollback')svg.querySelector('g.label.attribute-name text tspan tspan').textContent='changed';
        else if(control==='late-comment-rollback')svg.querySelector('g.label.attribute-comment text tspan tspan').textContent='別';
        else if(['late-empty-comment-rollback','late-retry-empty-comment-rollback'].includes(control))[...svg.querySelectorAll('g.label.attribute-comment text')].find(text=>!text.textContent).textContent='追加された説明';
        else if(['late-caption-rollback','last-measurement-caption-rollback','last-write-caption-rollback'].includes(control))caption.querySelector('text tspan tspan').textContent='other';
        else if(control==='late-font-rollback')svg.querySelector('g.label.attribute-name text').style.fontSize='2px';
        else if(control==='late-cardinality-rollback')write.call(path,'marker-start','url(#'+svg.querySelector('marker.zeroOrOne').id+')');
        else if(control==='late-marker-definition-rollback'){
          const id=/url\(#([^)]*)\)/u.exec(path.getAttribute('marker-start'))[1];write.call(svg.querySelector('[id="'+id+'"] path'),'d','M0,0 L1,1');
        }
        else if(control==='late-route-owner-rollback')write.call(path,'data-id','wrong-route');
        else if(control==='late-caption-owner-rollback')write.call(caption.querySelector('g.label[data-id]'),'data-id','wrong-route');
        else if(control==='late-paint-rollback')write.call(svg.querySelector('g.node g.outer-path path'),'fill','red');
        else if(control==='late-root-opacity-rollback')write.call(svg,'opacity','0');
        else if(control==='last-write-route-rollback')write.call(svg.querySelector('path.relationshipLine'),'d','M0,0 L1,1');
        else if(control==='late-third-caption-rollback')svg.querySelectorAll('g.edgeLabel')[2].querySelector('text tspan tspan').textContent='other';
        else if(control==='late-third-marker-rollback'){
          const third=svg.querySelectorAll('path.relationshipLine')[2];
          const id=/url\(#([^)]*)\)/u.exec(third.getAttribute('marker-end'))[1];
          write.call(svg.querySelector('[id="'+id+'"] path'),'d','M0,0 L1,1');
        }
        else return;
        trips++;
      };
      const lateWrites=['late-record-rollback','late-comment-rollback','late-empty-comment-rollback','late-caption-rollback','late-font-rollback',
        'late-cardinality-rollback','late-marker-definition-rollback','late-route-owner-rollback',
        'late-caption-owner-rollback','late-paint-rollback','late-root-opacity-rollback',
        'late-third-caption-rollback','late-third-marker-rollback'];
      if(lateWrites.includes(control)||control.startsWith('last-write-')||['late-retry-empty-comment-rollback','retry-final-write-rollback'].includes(control))Element.prototype.setAttribute=function(...args){
        const result=write.apply(this,args);
        if(args[0]==='data-zg-er-comment-branch')branchWrites++;
        if(args[0]==='data-zg-er-comment-branch'&&lateWrites.includes(control)||args[0]==='viewBox'&&control.startsWith('last-write-'))corrupt();
        if(control==='late-retry-empty-comment-rollback'&&branchWrites===5)corrupt();
        if(control==='retry-final-write-rollback'&&args[0]==='viewBox'&&branchWrites>4){
          write.call(svg.querySelector('path.relationshipLine'),'d','M0,0 L1,1');trips++;
          throw Error('Injected final viewport write failure after a branch retry');
        }
        return result;
      };
      if(control==='last-measurement-caption-rollback')SVGGraphicsElement.prototype.getBBox=function(...args){
        const result=native.apply(this,args);if(this===svg&&svg.querySelector('[data-zg-er-comment-branch]'))corrupt();return result;
      };
      try{accepted=ZugumiErCommentBranchProbe(svg,paper,source,control!=='disabled')}
      finally{SVGGraphicsElement.prototype.getBBox=native;Element.prototype.setAttribute=write}
      const after=serialize(),result={accepted,commentBranchTableCount:svg.querySelectorAll('[data-zg-er-comment-branch]').length,unchanged:before===after,attributesRestored:JSON.stringify(beforeAttrs)===JSON.stringify(attributes()),trips,branchWrites,beforeSVG:before,afterSVG:after};
      if(control==='positive'){
        result.secondAccepted=ZugumiErCommentBranchProbe(svg,paper,source,true);result.secondUnchanged=after===serialize();
      }
      return result;
    }'''
    records = {}
    names = ['positive', 'disabled', 'mismatched-record', 'mismatched-comment', 'authored-comment',
             'mismatched-endpoint', 'mismatched-cardinality', 'mismatched-dash', 'mismatched-caption',
             'changed-direction', 'unknown-transform', 'unknown-route', 'unknown-marker', 'unknown-effect',
             'short-paper', 'late-measurement-rollback', 'namespace-rollback', 'nonfinite-cell-rollback', 'write-rollback',
             'late-record-rollback', 'late-comment-rollback', 'late-caption-rollback', 'late-font-rollback',
             'late-cardinality-rollback', 'late-marker-definition-rollback', 'late-route-owner-rollback',
             'late-caption-owner-rollback', 'late-paint-rollback', 'late-root-opacity-rollback',
             'last-measurement-caption-rollback', 'last-write-caption-rollback', 'last-write-route-rollback',
             'route-write-rollback', 'record-measurement-route-rollback']
    if table_count == 4:
        names += ['third-record-mismatch', 'third-endpoint-mismatch', 'third-cardinality-mismatch', 'third-dash-mismatch',
                  'third-table-write-rollback', 'late-third-caption-rollback', 'late-third-marker-rollback',
                  'middle-caption-contact-rollback']
    if control_names is not None:
        names = control_names
    for name in names:
        row = page.evaluate(script, dict(raw=baseline, source=source, control=name))
        for phase in ('before', 'after'):
            svg = row.pop(phase + 'SVG')
            target = controls_dir / f'{name}-{phase}.svg'
            target.write_text(svg)
            row[phase + 'SVGFile'] = target.relative_to(output).as_posix()
            row[phase + 'SVGSHA256'] = sha256(svg.encode()).hexdigest()
        if name == 'positive':
            assert row['accepted'] and row['commentBranchTableCount'] == table_count and not row['unchanged'], (name, row)
            assert not row['secondAccepted'] and row['secondUnchanged'], (name, 'idempotence')
        else:
            assert not row['accepted'] and row['unchanged'] and row['attributesRestored'], (name, row)
            if name.endswith('rollback'):
                assert row['trips'] > 0, (name, 'fault never reached branch writes')
            if name == 'middle-caption-contact-rollback':
                assert row['trips'] == 4, 'Middle caption control did not reach the final four-table geometry audit'
            if name in ('late-retry-empty-comment-rollback', 'retry-final-write-rollback'):
                assert row['branchWrites'] > table_count, 'Mixed-table fault did not reach a retry'
        records[name] = row
    return records, dict(probeFile=probe.name, probeSHA256=sha256(probe.read_bytes()).hexdigest(),
                        rawSVGFile=raw_file.relative_to(output).as_posix(), rawSVGSHA256=sha256(baseline.encode()).hexdigest(),
                        sourceSHA256=sha256(source.encode()).hexdigest(),
                        captureRenderer='baseline', captureCoreSHA256=BASELINE_CORE,
                        captureSHA256=sha256(capture.encode()).hexdigest(), controlSHA256=sha256(script.encode()).hexdigest())


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'svg').mkdir()
    baseline = sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    assert baseline == BASELINE_CORE, 'Expected the immutable RC39 renderer'
    baseline_module = sha256((args.previous_dist / 'index.js').read_bytes()).hexdigest()
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    module = sha256((args.dist / 'index.js').read_bytes()).hexdigest()
    producer = sha256(Path(__file__).read_bytes()).hexdigest()
    records, failures, errors, versions, controls, control_inputs = {}, [], [], {}, {}, {}
    fanout_controls, fanout_inputs = {}, {}
    mixed_row_controls, mixed_row_inputs, mixed_table_controls, mixed_table_inputs = {}, {}, {}, {}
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
                    source = (ROOT / case['sourceFile']).read_text()
                    request = {k: v for k, v in case.items() if k not in ('id', 'sourceFile', 'improve', 'retain')}
                    pair = records.setdefault(case['id'], dict(source=source, sourceFile=case['sourceFile'],
                        sourceSHA256=sha256(source.encode()).hexdigest(), request=request))
                    row = page.evaluate(MEASURE, dict(source=source, **request))
                    pair[phase] = row
                    assert row['ok'], (case['id'], phase, row['diagnostics'])
                    svg = row.pop('svg')
                    row.update(page.evaluate(TABLES))
                    row.update(row['dimensions'])
                    row.update(visibility=page.evaluate(PROBE, svg), identifierBounds=page.evaluate(NAME_BOUNDS),
                               textFloors=page.evaluate(TEXT_FLOORS), recordGutters=page.evaluate(RECORD_GUTTERS),
                               branchRoutes=page.evaluate(BRANCH_ROUTES),
                               commentBranchTableCount=page.locator('[data-zg-er-comment-branch]').count())
                    row.update(page.evaluate("paper => {const p=Zugumi.paperPreset(paper);return {paperWidthPt:p.widthPt,paperHeightPt:p.heightPt}}", request['paper']))
                    path = args.output / 'svg' / f"{case['id']}-{phase}.svg"
                    path.write_text(svg)
                    row.update(sourceFile=case['sourceFile'], sourceSHA256=pair['sourceSHA256'], request=request,
                               svgFile=path.relative_to(args.output).as_posix(), svgSHA256=sha256(svg.encode()).hexdigest())
                    with context.new_page() as saved:
                        saved.goto(path.resolve().as_uri())
                        saved.evaluate('document.fonts.ready')
                        for name, script, expected in [('Tables', TABLES, {k: row[k] for k in ('coordinateSpace', 'tables', 'captions')}),
                                                       ('Identifiers', NAME_BOUNDS, row['identifierBounds']),
                                                       ('TextFloors', TEXT_FLOORS, row['textFloors']),
                                                       ('RecordGutters', RECORD_GUTTERS, row['recordGutters']),
                                                       ('BranchRoutes', BRANCH_ROUTES, row['branchRoutes'])]:
                            row['reopened' + name] = saved.evaluate(script)
                            assert same_geometry(expected, row['reopened' + name]), (case['id'], phase, 'Saved measurement changed', name)
                        if case['id'] in ('lr-A4', 'lr-A5', 'lr-floor10-A5', 'lr-three-leaves-A4', 'lr-three-leaves-A5',
                                          'lr-three-leaves-floor10-A5', 'lr-three-leaves-tall-upper-A5', 'lr-three-leaves-tall-lower-A5',
                                          'lr-mixed-rows-A4', 'lr-mixed-rows-A5', 'lr-three-leaves-mixed-comments-A4', 'lr-three-leaves-mixed-comments-A5'):
                            image = args.output / f"{case['id']}-{phase}.png"
                            saved.locator('svg').screenshot(path=str(image))
                            row.update(pngFile=image.name, pngSHA256=sha256(image.read_bytes()).hexdigest())
                    if phase == 'after':
                        try:
                            old = pair['before']
                            if case.get('retain'):
                                inspect_pair(old, row, case['id'], fixed=request['fit'] == 'fixed')
                                for field in ('tables', 'captions', 'routes', 'dimensions', 'fits', 'diagnostics'):
                                    assert same_geometry(old[field], row[field]), 'Protected geometry changed: ' + field
                            else:
                                inspect_comment_branch_pair(old, row, floor=request['minFontSizePt'], require_improvement=case.get('improve', False),
                                                            table_count=4 if case['sourceFile'].startswith('fixtures/rc40-er-cases/lr-comment-three-leaves') else 3)
                        except AssertionError as error:
                            failures.append(dict(case=case['id'], reason=str(error)))
                if phase == 'before' and not args.target_only:
                    controls, control_inputs = direct_controls(page, args.output, (ROOT / SOURCE_FILE).read_text())
                    fanout_controls, fanout_inputs = direct_controls(page, args.output, (ROOT / THREE_LEAF_SOURCE).read_text(), 4)
                    mixed_row_controls, mixed_row_inputs = direct_controls(
                        page, args.output, (ROOT / MIXED_ROW_SOURCE).read_text(), prefix='mixed-row-', control_names=MIXED_CONTROLS)
                    mixed_table_controls, mixed_table_inputs = direct_controls(
                        page, args.output, (ROOT / MIXED_TABLE_SOURCE).read_text(), 4, prefix='mixed-table-',
                        control_names=MIXED_CONTROLS + ['invented-table-comment', 'late-retry-empty-comment-rollback', 'retry-final-write-rollback'])
    assert sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest() == core
    assert sha256((args.dist / 'index.js').read_bytes()).hexdigest() == module
    assert sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest() == baseline
    assert sha256((args.previous_dist / 'index.js').read_bytes()).hexdigest() == baseline_module
    assert sha256(Path(__file__).read_bytes()).hexdigest() == producer
    assert er_input_hashes(ROOT, [case['sourceFile'] for case in conditions]) == input_hashes, 'Measurement/runtime inputs changed during verification'
    if control_inputs:
        for inputs in (control_inputs, fanout_inputs, mixed_row_inputs, mixed_table_inputs):
            assert sha256((args.output / inputs['probeFile']).read_bytes()).hexdigest() == inputs['probeSHA256'], 'Compiled branch probe changed during verification'
    for pair in records.values():
        assert (ROOT / pair['sourceFile']).read_text() == pair['source']
    result = dict(kind='er-comment-branch-comparison', version=versions['after'], baselineVersion=versions['before'],
                  coreSHA256=core, moduleSHA256=module, baselineCoreSHA256=baseline, producerSHA256=producer,
                  baselineModuleSHA256=baseline_module,
                  inputSHA256=input_hashes,
                  measurementSHA256=sha256((MEASURE + TABLES + NAME_BOUNDS + PROBE + TEXT_FLOORS + RECORD_GUTTERS + BRANCH_ROUTES).encode()).hexdigest(),
                  browser=environment, strictEnvironment=True, conditions=len(conditions), targetOnly=args.target_only,
                  passed=not failures and not errors and not network, cases=records, failures=failures,
                  pageErrors=errors, externalRequests=network, directControls=controls, directControlInputs=control_inputs,
                  fanoutDirectControls=fanout_controls, fanoutDirectControlInputs=fanout_inputs,
                  mixedRowDirectControls=mixed_row_controls, mixedRowDirectControlInputs=mixed_row_inputs,
                  mixedTableDirectControls=mixed_table_controls, mixedTableDirectControlInputs=mixed_table_inputs)
    write_json(args.output / f'er-comment-branch-{args.browser}.json', result)
    print(json.dumps(dict(browser=args.browser, conditions=len(conditions),
                         controls=sum(map(len, (controls, fanout_controls, mixed_row_controls, mixed_table_controls))),
                         passed=result['passed'], failures=failures)), flush=True)
    assert result['passed'], failures or errors or network


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--target-only', action='store_true')
    parser.add_argument('--strict-environment', action='store_true', help='The environment is always strict')
    run(parser.parse_args())
