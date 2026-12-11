"""Fault injection for complete transactional four-table restoration.

Reuse the established three-table injection operations, adapting only their
fixture names and entry point. No production planner or measurement helper is
used to decide whether a modified drawing is retained.
"""
from hashlib import sha256
from pathlib import Path
import subprocess
from urllib.parse import unquote, urlparse

from er_staggered_branch_controls import SCRIPT as BRANCH_SCRIPT, NAMES as BRANCH_NAMES

NAMES = ('positive-10',) + tuple(name for name in BRANCH_NAMES if not name.startswith('positive-')) + (
    'tied-children', 'nonfinite-child', 'lower-continuation', 'source-extra-relation',
    'parent-opacity', 'late-endpoint-shift', 'late-interior-write', 'unsupported-scale', 'relationship-fill',
)
SCRIPT = BRANCH_SCRIPT
for old, new in (
    ('ZugumiErStaggeredBranchProbe', 'ZugumiErStaggeredContinuationProbe'),
    ('data-zg-er-staggered-branch', 'data-zg-er-staggered-continuation'),
    ('operatorIdentifier', 'accountIdentifier'),
    ('OPERATOR', 'ACCOUNT'), ('AUDIT_EVENT', 'LEDGER'), ('DOCUMENT', 'ARCHIVE'),
    (': executes', ': records'),
):
    assert old in SCRIPT, old
    SCRIPT = SCRIPT.replace(old, new)
EXTRA = r'''
 const named = name => [...svg.querySelectorAll('g.node')].find(n => n.querySelector('g.label.name')?.textContent === name);
 if(control==='tied-children'){
   const upper=named('LEDGER'),lower=named('ARCHIVE'),a=upper.transform.baseVal.consolidate().matrix,b=lower.transform.baseVal.consolidate().matrix;
   lower.setAttribute('transform',`translate(${b.e},${a.f})`);
 }
 if(control==='nonfinite-child')named('LEDGER').setAttribute('transform','translate(NaN,0)');
 if(control==='lower-continuation'){
   const upper=named('LEDGER'),lower=named('ARCHIVE'),a=upper.transform.baseVal.consolidate().matrix,b=lower.transform.baseVal.consolidate().matrix;
   upper.setAttribute('transform',`translate(${a.e},${b.f+100})`);
 }
 if(control==='source-extra-relation')source+='\nARCHIVE ||--o{ REVIEW : unexpected\n';
 if(control==='parent-opacity')node.parentElement.style.opacity='.5';
 if(control==='relationship-fill')path.style.fill='rgb(255, 0, 0)';
 if(control==='unsupported-scale')paper.plannedScale=.75;
'''
SCRIPT = SCRIPT.replace(" const view=svg.viewBox.baseVal;", " scale=1; const view=svg.viewBox.baseVal;")
assert ' const serialize=' in SCRIPT
SCRIPT = SCRIPT.replace(' const serialize=', EXTRA + '\n const serialize=')
SCRIPT = SCRIPT.replace('NativeError=globalThis.Error;', 'NativeError=globalThis.Error,pathPoint=SVGPathElement.prototype.getPointAtLength;')
SCRIPT = SCRIPT.replace("     if(control==='late-route-geometry'&&!done)",
    "     if(control==='late-interior-write'&&!done){done=true;trips++;value=value.replace(/ L[^ ]+/, ' L0,0');}\n     if(control==='late-route-geometry'&&!done)")
assert ' let accepted;try{' in SCRIPT
SCRIPT = SCRIPT.replace(' let accepted;try{', r'''
 SVGPathElement.prototype.getPointAtLength=function(at){
   const p=pathPoint.call(this,at);
   if(control==='late-endpoint-shift'&&routeWrites>0&&this.classList.contains('relationshipLine')){trips++;return new DOMPoint(p.x+.01,p.y);}
   return p;
 };
 let accepted;try{''')
SCRIPT = SCRIPT.replace('globalThis.Error=NativeError;}',
    'globalThis.Error=NativeError;SVGPathElement.prototype.getPointAtLength=pathPoint;}')


def direct_controls(page, output, drawing, source, root):
    folder = output / 'direct-controls'
    folder.mkdir(exist_ok=False)
    probe = folder / 'continuation-probe.js'
    subprocess.run(['bun', 'build', str(root / 'tests/browser_er_staggered_continuation.ts'),
                    '--target=browser', '--outfile=' + str(probe)], check=True, capture_output=True)
    local = Path(unquote(urlparse(page.url).path)).parent / probe.name
    local.write_bytes(probe.read_bytes())
    page.add_script_tag(url=local.as_uri())
    input_path = folder / 'input.svg'
    input_path.write_text(drawing)
    probe_hash = sha256(probe.read_bytes()).hexdigest()
    result = {}
    for name in NAMES:
        row = page.evaluate(SCRIPT, dict(drawing=drawing, source=source, control=name))
        before, after = row.pop('before'), row.pop('after')
        mutated_source = row.pop('source')
        for phase, svg in (('before', before), ('after', after)):
            path = folder / f'{name}-{phase}.svg'
            path.write_text(svg)
            row[phase + 'SVGFile'] = path.relative_to(output).as_posix()
            row[phase + 'SVGSHA256'] = sha256(svg.encode()).hexdigest()
        manuscript = folder / f'{name}.mmd'
        manuscript.write_text(mutated_source)
        row.update(sourceFile=manuscript.relative_to(output).as_posix(),
                   sourceSHA256=sha256(mutated_source.encode()).hexdigest(),
                   inputSVGFile=input_path.relative_to(output).as_posix(),
                   inputSVGSHA256=sha256(drawing.encode()).hexdigest(),
                   probeFile=probe.relative_to(output).as_posix(), probeSHA256=probe_hash)
        if 'delivered' in row:
            svg = row.pop('delivered')
            path = folder / f'{name}-delivered.svg'
            path.write_text(svg)
            row.update(deliveredSVGFile=path.relative_to(output).as_posix(),
                       deliveredSVGSHA256=sha256(svg.encode()).hexdigest())
            observe_positive(page, output, row, before, svg, root)
        result[name] = row
        print('direct-control', name, row['accepted'], row['unchanged'], row['trips'], flush=True)
    return result


def observe_positive(page, output, row, before, drawing, root):
    from inspect_er_paper_fit import TABLES, actual_floor, same_geometry, semantic_tables
    from inspect_er_four_table_fit import PADDING, BRANCH_ROUTES
    from inspect_er_visibility import PROBE
    from inspect_er_horizontal_clearance import NAME_BOUNDS
    from er_comment_branch_contract import TEXT_FLOORS
    from inspect_er_plain_branch_width import GEOMETRY
    paint = (root / 'tests/browser_er_staggered_paint.js').read_text()
    raw_paint = (root / 'tests/browser_er_continuation_paint.js').read_text()
    ports = (root / 'tests/browser_er_continuation_ports.js').read_text()
    geometry = (root / 'tests/browser_er_staggered_geometry.js').read_text()
    row['rawPaintBefore'] = page.evaluate(raw_paint, before)
    row['portAuditBefore'] = page.evaluate(ports, before)
    row['tablesBefore'] = page.evaluate(TABLES)
    row['rawPaintAfter'] = page.evaluate(raw_paint, drawing)
    row['portAuditAfter'] = page.evaluate(ports, drawing)
    row['paintAudit'] = page.evaluate(paint, drawing)
    row.update(page.evaluate(TABLES))
    row.update(padding=page.evaluate(PADDING), branchRoutes=page.evaluate(BRANCH_ROUTES),
               geometry=page.evaluate(GEOMETRY), identifierBounds=page.evaluate(NAME_BOUNDS),
               textFloors=page.evaluate(TEXT_FLOORS), staggeredGeometry=page.evaluate(geometry),
               continuationCount=page.locator('[data-zg-er-staggered-continuation]').count(),
               visibility=page.evaluate(PROBE, drawing))
    row['actualSmallestTextPt'] = actual_floor(row)
    with page.context.new_page() as saved:
        saved.goto((output / row['deliveredSVGFile']).resolve().as_uri())
        saved.evaluate('document.fonts.ready')
        for field, script in (('Tables', TABLES), ('Padding', PADDING), ('BranchRoutes', BRANCH_ROUTES),
                              ('Geometry', GEOMETRY), ('Identifiers', NAME_BOUNDS), ('TextFloors', TEXT_FLOORS),
                              ('StaggeredGeometry', geometry)):
            row['reopened' + field] = saved.evaluate(script)
            expected = ({key: row[key] for key in ('coordinateSpace', 'tables', 'captions')} if field == 'Tables' else
                        row['identifierBounds'] if field == 'Identifiers' else row[field[0].lower() + field[1:]])
            assert same_geometry(row['reopened' + field], expected), ('direct-positive reopened', field)
        row['reopenedContinuationCount'] = saved.locator('[data-zg-er-staggered-continuation]').count()
        reopened = saved.locator('svg').evaluate('(svg)=>svg.outerHTML')
    row['reopenedPaintAudit'] = page.evaluate(paint, reopened)
    row['reopenedRawPaint'] = page.evaluate(raw_paint, reopened)
    row['reopenedPortAudit'] = page.evaluate(ports, reopened)
    assert same_geometry(row['reopenedPaintAudit'], row['paintAudit'])
    assert same_geometry(row['reopenedRawPaint'], row['rawPaintAfter'])
    assert same_geometry(row['reopenedPortAudit'], row['portAuditAfter'])
    assert semantic_tables(row['tablesBefore']) == semantic_tables(row)
    assert row['continuationCount'] == row['reopenedContinuationCount'] == 4
    assert row['actualSmallestTextPt'] >= 9.99
    assert row['padding']['complete']
    for key in ('minimumClearancePt', 'minimumTitleClearancePt'):
        assert min(row['padding'][key].values()) >= 1.98
    for field in ('visibleTextContacts', 'visibleOtherRouteContacts', 'visibleOtherMarkerContacts', 'outsideViewBox'):
        assert row['paintAudit'][field] == 0, field


def validate_controls(rows):
    failures = []
    assert set(rows) == set(NAMES)
    for name, row in rows.items():
        if name.startswith('positive-'):
            passed = row['accepted'] and not row['unchanged'] and not row['secondAccepted'] and row['secondUnchanged']
        else:
            passed = not row['accepted'] and row['unchanged'] and row['attributesRestored']
            if name.startswith('late-') or name == 'namespace-rollback':
                passed = passed and row['trips'] > 0
        if not passed:
            failures.append(dict(case=name, reason='Direct transactional outcome differs', row=row))
    return failures
