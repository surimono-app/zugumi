"""Measure final ER attribute/rule clearance independently of the layout adapter."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_orientation_routes import MEASURE
from inspect_er_paper_fit import TABLES
from inspect_er_visibility import PROBE, PROBE_PATH, record_pixels, parallel_association, unchanged_own_route

BASE_CORE = '1ee2ecf34a3a02fd7ddbfb2ad75f921e26316ccb25609618a16309f9ba80ad94'
MIN_CLEARANCE_PT = 1.2

# All geometry is read from painted paths and text, without consulting the
# adapter's reflow flags, its padding constants or its proposed column widths.
SPACING = r'''() => {
 const svg=document.querySelector('svg');
 const box=e=>{const b=e.getBBox(),m=e.getScreenCTM(),p=[[b.x,b.y],[b.x+b.width,b.y],[b.x,b.y+b.height],[b.x+b.width,b.y+b.height]].map(([x,y])=>new DOMPoint(x,y).matrixTransform(m));const x=Math.min(...p.map(v=>v.x)),y=Math.min(...p.map(v=>v.y));return {x,y,width:Math.max(...p.map(v=>v.x))-x,height:Math.max(...p.map(v=>v.y))-y}};
 const stroke=e=>{const s=getComputedStyle(e);return s.stroke==='none'?0:parseFloat(s.strokeWidth)*Math.abs(e.getScreenCTM().a)};
 const kinds=['attribute-type','attribute-name','attribute-keys','attribute-comment'];
 const nodes=[...svg.querySelectorAll('g.node')];
 const tables=nodes.map(n=>{
  const outer=n.querySelector(':scope > g.outer-path'),b=box(outer),outerStroke=Math.max(...[...outer.querySelectorAll('path')].map(stroke));
  const rules=[...n.querySelectorAll(':scope > g.divider path')].map(p=>({box:box(p),stroke:stroke(p)})).filter(r=>r.stroke>0);
  const fills=[...n.querySelectorAll(':scope > g.row-rect-even,:scope > g.row-rect-odd')];
  const columns=kinds.map(k=>[...n.querySelectorAll(':scope > g.label.'+k)]);
  return {name:n.querySelector(':scope > g.label.name').textContent,box:b,outerStroke,rules,rows:fills.map((fill,i)=>({index:i,box:box(fill),cells:kinds.map((kind,j)=>{const t=columns[j][i].querySelector(':scope > text');return {kind,text:t.textContent,box:box(t)}})}))};
 });
 const distance=(p,b)=>Math.hypot(Math.max(b.x-p.x,0,p.x-b.x-b.width),Math.max(b.y-p.y,0,p.y-b.y-b.height));
 const endpoint=p=>tables.map(t=>({table:t.name,distance:distance(p,t.box)})).sort((a,b)=>a.distance-b.distance)[0];
 const relations=[...svg.querySelectorAll('path.relationshipLine')].map(p=>{const m=p.getScreenCTM(),length=p.getTotalLength(),start=p.getPointAtLength(0).matrixTransform(m),end=p.getPointAtLength(length).matrixTransform(m);return {id:p.getAttribute('data-id'),start:endpoint(start),end:endpoint(end),startPoint:{x:start.x,y:start.y},endPoint:{x:end.x,y:end.y}}});
 return {units:'css-px-at-intrinsic-svg-size',pointPerPixel:.75,tables,relations};
}'''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def manuscripts():
    original = ROOT / 'fixtures/er-visibility-cases/er-visible-parallel-lr.mmd'
    reverse = ROOT / 'tests/fixtures/er-visibility-parallel-rl.mmd'
    rows = [dict(id=original.stem, path=original, expectReflow=True, expectA5Fit=True),
            dict(id=reverse.stem, path=reverse, expectReflow=True, expectA5Fit=True)]
    folder = ROOT / 'fixtures/er-spacing-cases'
    for item in json.loads((folder / 'manifest.json').read_text())['cases']:
        rows.append({**item, 'path': folder / (item['id'] + '.mmd')})
    return [{**row, 'source': row['path'].read_text(),
             'sourceFile': row['path'].relative_to(ROOT).as_posix()} for row in rows]


def run(args):
    output = args.output.resolve()
    (output / 'svg').mkdir(parents=True, exist_ok=True)
    (output / 'png').mkdir(exist_ok=True)
    specs = manuscripts()
    if args.case:
        specs = [row for row in specs if row['id'] in args.case]
    assert specs
    before_core, core = digest(args.previous_dist / 'zugumi.js'), digest(args.dist / 'zugumi.js')
    assert before_core == BASE_CORE, 'Expected actual RC22 baseline bundle'
    records, negatives, errors, versions = {}, {}, [], {}

    def save(row, spec, key, page, ctx, image=False, previous=None):
        source = row.pop('svg')
        path = output / 'svg' / (key + '.svg')
        path.write_text(source)
        row.update(sourceFile=spec['sourceFile'], sourceSHA256=sha256(spec['source'].encode()).hexdigest(),
                   svgFile='svg/' + path.name, svgSHA256=digest(path))
        row.update(page.evaluate(TABLES))
        row['spacing'] = page.evaluate(SPACING)
        # Reopen the serialized deliverable in its own SVG document. It cannot
        # inherit layout-stage DOM state or a stale in-memory measurement.
        saved = ctx.new_page()
        saved.goto(path.as_uri())
        saved.evaluate('document.fonts.ready')
        row['reopened'] = {**saved.evaluate(TABLES), 'spacing': saved.evaluate(SPACING)}
        if image:
            png = output / 'png' / (key + '.png')
            saved.locator('svg').screenshot(path=png)
            row['pngFile'], row['pngSHA256'] = 'png/' + png.name, digest(png)
        saved.close()
        if 'mutation' not in row:
            row['ownRouteMustClear'] = False
            row['visibility'] = page.evaluate(PROBE, source)
            observation = row['visibility']
            observation['retainedOwnRouteConflicts'] = [c for c in observation['captionConflicts']
                if unchanged_own_route(c, observation, previous['visibility'] if previous else None)]
            try:
                observation['parallelAssociation'] = parallel_association(observation)
            except AssertionError:
                # Some baseline source paths have a vertical step; they are
                # measured, not falsely called horizontal parallel paths.
                pass
            if image:
                record_pixels(page, row, output / 'er-spacing.json', key)

    with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
        for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda e: errors.append(str(e)))
                versions[phase] = page.evaluate('Zugumi.version')
                if phase == 'before':
                    assert versions[phase] == '0.1.0-rc.22'
                for spec in specs:
                    for paper, fit in [('A4', 'auto'), ('A5', 'auto'), ('A5', 'fixed')]:
                        key = spec['id'] + '-' + paper + '-' + fit
                        request = dict(source=spec['source'], paper=paper, fit=fit, orientation='preserve')
                        row = page.evaluate(MEASURE, request)
                        assert row['ok'], (phase, key, row)
                        row['request'] = {k: v for k, v in request.items() if k != 'source'}
                        save(row, spec, key + '-' + phase + '-' + args.browser, page, ctx, paper == 'A5' and fit == 'auto',
                             records.get(key, {}).get('before') if phase == 'after' else None)
                        records.setdefault(key, {})[phase] = row
                if phase == 'after':
                    spec = specs[0]
                    for name in ('collapsed-padding', 'key-in-next-row', 'disconnected-route'):
                        row = page.evaluate(MEASURE, dict(source=spec['source'], paper='A5', fit='auto', orientation='preserve'))
                        page.evaluate(r'''kind=>{
                          const n=document.querySelector('g.node');
                          if(kind==='collapsed-padding'){
                            const g=n.querySelector(':scope > g.label.attribute-type'),t=g.querySelector('text'),outer=n.querySelector(':scope > g.outer-path');
                            const left=outer.getBoundingClientRect().left+.1, dx=(left-t.getBoundingClientRect().left)/g.getScreenCTM().a;
                            g.setAttribute('transform','translate('+dx+',0) '+g.getAttribute('transform'));
                          }else if(kind==='key-in-next-row'){
                            const g=n.querySelector(':scope > g.label.attribute-keys'),rows=[...n.querySelectorAll(':scope > g.row-rect-even,:scope > g.row-rect-odd')];
                            const dy=rows[1].getBBox().y-rows[0].getBBox().y;
                            g.setAttribute('transform','translate(0,'+dy+') '+g.getAttribute('transform'));
                          }else document.querySelector('path.relationshipLine').setAttribute('transform','translate(2000,0)');
                        }''', name)
                        row['svg'] = page.locator('svg').evaluate('(svg)=>new XMLSerializer().serializeToString(svg)')
                        row['mutation'] = name
                        save(row, spec, 'negative-' + name + '-' + args.browser, page, ctx)
                        negatives[name] = row
        assert not errors and not network, (errors, network)
    assert digest(args.dist / 'zugumi.js') == core, 'Current bundle changed while observing'
    record = dict(kind='er-attribute-rule-clearance', release=versions['after'], beforeRelease=versions['before'],
                  coreSHA256=core, beforeSHA256=before_core, environment=env, strictEnvironment=True,
                  generatorSHA256=digest(Path(__file__)),
                  visibilityProbeSHA256=digest(PROBE_PATH), visibilityHelperSHA256=digest(ROOT / 'tests/inspect_er_visibility.py'),
                  measurementSHA256=sha256((MEASURE + '\n' + TABLES + '\n' + SPACING).encode()).hexdigest(),
                  measurementModulesSHA256={n:digest(ROOT/n) for n in (
                      'tests/inspect_native_orientation.py', 'tests/inspect_orientation_routes.py', 'tests/inspect_er_paper_fit.py')},
                  minimumHorizontalClearancePt=MIN_CLEARANCE_PT,
                  sourceInventory=[dict(id=x['id'],sourceFile=x['sourceFile'],sourceSHA256=sha256(x['source'].encode()).hexdigest(),
                                        expectReflow=x['expectReflow'],expectA5Fit=x['expectA5Fit']) for x in specs],
                  cases=records, negativeControls=negatives, pageErrors=errors, externalRequests=network)
    path = output / ('er-spacing-' + args.browser + '.json')
    write_json(path, record)
    print(json.dumps(dict(browser=args.browser, cases=len(records), negativeControls=len(negatives), output=str(path))), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), required=True)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', action='append')
    run(parser.parse_args())
