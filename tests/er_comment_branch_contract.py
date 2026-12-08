"""Independent source, paint, route and physical-size checks for ER comment branches."""

from inspect_er_paper_fit import actual_floor, inspect_pair, same_geometry
from inspect_er_branch_fit import BRANCH_ROUTES

IDENTIFIER = 'paymentattemptidentifier'

TEXT_FLOORS = r'''() => [...document.querySelectorAll('svg text')].filter(t=>t.textContent.trim()).map(t=>({text:t.textContent,role:t.closest('g.edgeLabel')?'relationship':t.closest('g.label.name')?'heading':'body',fontPt:parseFloat(getComputedStyle(t).fontSize)*Math.hypot(t.getScreenCTM().a,t.getScreenCTM().b)*.75}))'''


RECORD_GUTTERS = r'''() => {
 const svg=document.querySelector('svg'),origin=svg.getBoundingClientRect();
 const box=e=>{const b=e.getBBox(),m=e.getScreenCTM(),points=[[b.x,b.y],[b.x+b.width,b.y],[b.x,b.y+b.height],[b.x+b.width,b.y+b.height]].map(([x,y])=>new DOMPoint(x,y).matrixTransform(m));return {left:Math.min(...points.map(p=>p.x)),top:Math.min(...points.map(p=>p.y)),right:Math.max(...points.map(p=>p.x)),bottom:Math.max(...points.map(p=>p.y))}};
 const nodes=[...svg.querySelectorAll('g.node')];
 const records=nodes.flatMap(n=>{
  const fills=[...n.querySelectorAll(':scope > g.row-rect-even,:scope > g.row-rect-odd')],kinds=['attribute-type','attribute-name','attribute-keys','attribute-comment'],columns=kinds.map(k=>[...n.querySelectorAll(':scope > g.label.'+k)]);
  const stroke=Math.max(...[...n.querySelectorAll('path')].map(p=>{const s=getComputedStyle(p),m=p.getScreenCTM();return s.stroke==='none'?0:parseFloat(s.strokeWidth)*Math.hypot(m.a,m.b)}));
  return fills.map((fill,i)=>{const b=box(fill),texts=columns.map(c=>c[i].querySelector('text')).filter(t=>t.textContent.trim()),cells=texts.map(t=>({text:t.textContent,box:box(t)}));return {table:n.querySelector('g.label.name').textContent,index:i,minimumClearancePt:Math.min(...cells.flatMap(c=>[c.box.left-b.left,b.right-c.box.right,c.box.top-b.top,b.bottom-c.box.bottom]).map(v=>(v-stroke/2)*.75))}});
 });
 return {records,minimumClearancePt:records.length?Math.min(...records.map(r=>r.minimumClearancePt)):null};
}'''


def inspect_comment_branch_pair(before, after, *, floor=8, require_improvement=False, table_count=3):
    from inspect_er_horizontal_clearance import inspect_names, inspect_visibility
    inspect_pair(before, after, 'comment-branch')
    inspect_visibility(before, after)
    inspect_names(after, [IDENTIFIER])
    assert before['native']['sourceDirection'] == after['native']['sourceDirection'] == 'LR'
    assert after['native']['selectedDirection'] == 'LR', 'Authored LR ranks changed'
    assert actual_floor(after) >= max(floor, actual_floor(before)) - .01, 'Body type became smaller'
    for text in after['textFloors']:
        minimum = 7.5 if text['role'] == 'relationship' else floor
        assert text['fontPt'] >= minimum - .01, (text['role'], 'physical floor', text['fontPt'], minimum)
    if require_improvement:
        assert not before['fits'], 'Baseline does not reproduce the width defect'
        assert before['widthPt'] > after['paperWidthPt'] + .02, 'Baseline width does not exceed the paper'
        assert after['fits'], 'Comment branch still overflows its paper'
        assert after['commentBranchTableCount'] == table_count, 'Stacked comment branch was not selected'
    if after['commentBranchTableCount']:
        assert table_count in (3, 4) and after['commentBranchTableCount'] == table_count, 'Partial branch transformation'
        assert after['widthPt'] <= after['paperWidthPt'] + .02, 'Final drawing exceeds available width'
        assert after['heightPt'] <= after['paperHeightPt'] + .02, 'Final drawing exceeds available height'
        assert after['recordGutters']['minimumClearancePt'] >= 1.48, 'Record text touches its boundary'
        assert not after['branchRoutes']['crossings'], 'Branch routes cross outside table bodies'
        assert after['branchRoutes']['horizontalTangents'], 'Cardinality tangent changed'
        assert all(t['layout'] == 'stacked' for t in after['tables']), 'Record layout differs within branch'
        assert not any(diagnostic['code'] == 'paper.overflow' for diagnostic in after['diagnostics']), 'Fitting branch retained an overflow diagnostic'
    old = [diagnostic for diagnostic in before['diagnostics'] if diagnostic['code'] != 'paper.overflow']
    new = [diagnostic for diagnostic in after['diagnostics'] if diagnostic['code'] != 'paper.overflow']
    assert old == new, 'Unrelated diagnostics changed'


def measure_comment_branch(page, row, paper):
    row.update(recordGutters=page.evaluate(RECORD_GUTTERS), textFloors=page.evaluate(TEXT_FLOORS),
               branchRoutes=page.evaluate(BRANCH_ROUTES),
               commentBranchTableCount=page.locator('[data-zg-er-comment-branch]').count())
    row.update(page.evaluate("paper => {const p=Zugumi.paperPreset(paper);return {paperWidthPt:p.widthPt,paperHeightPt:p.heightPt}}", paper))


def reopen_comment_branch(page, row):
    for name, script, value in [('RecordGutters', RECORD_GUTTERS, row['recordGutters']),
                                ('TextFloors', TEXT_FLOORS, row['textFloors']),
                                ('BranchRoutes', BRANCH_ROUTES, row['branchRoutes'])]:
        row['reopened' + name] = page.evaluate(script)
        assert same_geometry(value, row['reopened' + name]), 'Saved branch measurement changed: ' + name


def legacy_comment_branch_condition(condition, spec):
    return condition['name'] == 'unbroken-lr' and condition['paper'] == 'A5' and condition['fit'] == 'auto' and not condition['extra'] and spec['orientation'] == 'preserve'


def inspect_legacy_comment_branch(before, after, condition, spec):
    assert legacy_comment_branch_condition(condition, spec), 'Unexpected comment branch in a protected condition'
    assert spec['sourceFile'] == 'fixtures/rc36-er-cases/unbroken-lr.mmd', 'Unexpected legacy branch source'
    inspect_comment_branch_pair(before, after, require_improvement=True)
    assert before['sourceSHA256'] == after['sourceSHA256'], 'Source identity changed'
