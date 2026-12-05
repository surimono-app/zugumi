"""Record rc.19 ER widths and an explicit hypothetical horizontal width budget.

The estimate holds individual word widths, key columns, and specified spacing
constant. It is not a rendered layout or a proof that every layout must overflow.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_native_orientation import MEASURE


BASE_CORE = 'a979baa2a5bd476827c3add746b0989ace288c30cf4152a6f75d33649e5eff80'
CASES = {'er-audit-lr-preserve': 3, 'er-fulfillment-lr-preserve': 4}
WIDTHS = r'''() => {
 const root = document.querySelector('svg'), inverse = root.getScreenCTM().inverse();
 const canvas = document.createElement('canvas'), ctx = canvas.getContext('2d');
 const measure = t => {
  const c = getComputedStyle(t);
  ctx.font = `${c.fontStyle} ${c.fontWeight} ${c.fontSize} ${c.fontFamily}`;
  return s => ctx.measureText(s).width;
 };
 const split = s => s.split(/(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[_-])/u);
 const box = n => {
  const b = n.getBoundingClientRect();
  const a = new DOMPoint(b.left,b.top).matrixTransform(inverse);
  const z = new DOMPoint(b.right,b.bottom).matrixTransform(inverse);
  return {x:a.x,y:a.y,width:z.x-a.x,height:z.y-a.y};
 };
 const nodes = [...root.querySelectorAll('g.node')].map(g => {
  const title = g.querySelector('g.label.name text');
  const columns = ['attribute-type','attribute-name','attribute-keys','attribute-comment'].map(kind => {
   const cells = [...g.querySelectorAll('g.label.' + kind + ' text')].filter(t => t.textContent.trim());
   const words = cells.flatMap(t => split(t.textContent.trim()).map(word => ({word,width:measure(t)(word)})));
   return {kind,actual:Math.max(0,...cells.map(t => t.getBBox().width)),
           minimum:Math.max(0,...words.map(w => w.width)),words};
  });
  const present = columns.filter(c => c.actual > 0).length;
  const minTableWidth = columns.reduce((sum,c) => sum + c.minimum, 0) + present * 6;
  return {id:title.textContent,box:box(g.querySelector('g.outer-path')),columns,
          titleWidth:title.getBBox().width,
          minTitleWord:Math.max(...split(title.textContent).map(measure(title))),minTableWidth};
 }).sort((a,b) => a.box.x - b.box.x);
 return {viewBox:root.getAttribute('viewBox'),nodes,
         gaps:nodes.slice(1).map((n,i) => n.box.x - nodes[i].box.x - nodes[i].box.width),
         captions:[...root.querySelectorAll('g.edgeLabel')].filter(g => g.textContent.trim())
           .map(g => ({text:g.textContent,box:box(g)}))};
}'''


def run(args):
    core_hash = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    assert core_hash == BASE_CORE, 'Use the preserved rc.19 distribution, not the current build.'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    artwork = args.output.parent / (args.output.stem + '-svg')
    artwork.mkdir(exist_ok=True)
    records, errors = {}, []
    with browser_session(engine='chromium', strict=True) as (ctx, env, network):
        with clean_consumer(ctx, dist=args.dist, with_beautiful=False) as page:
            page.on('pageerror', lambda error: errors.append(str(error)))
            for name, count in CASES.items():
                manuscript = ROOT / 'fixtures/paper-cases' / (name + '.mmd')
                source = manuscript.read_text()
                result = page.evaluate(MEASURE, dict(source=source, paper='A5', orientation='preserve'))
                assert result['ok'] and result['sourcePreserved'], (name, result)
                record = page.evaluate(WIDTHS)
                assert len(record['nodes']) == count and len(record['captions']) == count - 1, name
                svg_file = artwork / (name + '-A5.svg')
                svg_file.write_text(result['svg'])
                scale = result['native']['layoutScale']
                table_width = sum(max(n['minTableWidth'], n['minTitleWord'] + 12) for n in record['nodes'])
                # SVG node/caption boxes include native layoutScale. Canvas word
                # measurements use the original 12px (9pt) text coordinate size.
                gap_widths = [max(36, c['box']['width'] / scale + 8) for c in record['captions']]
                hypothetical_width = (table_width + sum(gap_widths) + 16) * .75 * (8 / 9) * 25.4 / 72
                record.update(
                    sourceFile=manuscript.relative_to(ROOT).as_posix(),
                    sourceSHA256=sha256(source.encode()).hexdigest(),
                    svgFile=svg_file.relative_to(args.output.parent).as_posix(),
                    svgSHA256=sha256(result['svg'].encode()).hexdigest(),
                    layoutScale=scale, dimensions=result['dimensions'],
                    hypotheticalTableSumPx=table_width,
                    hypotheticalGapWidthsPx=gap_widths,
                    hypotheticalWidthAt8ptMm=hypothetical_width,
                )
                records[name] = record
        assert not errors and not network, (errors, network)
    assert sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest() == core_hash
    output = dict(
        release='0.1.0-rc.19', coreSHA256=core_hash, environment=env,
        measurement='Natural identifier parts, type and key columns measured on the saved SVG; hypothetical budgets are not rendered layouts.',
        hypotheticalBoundsDescription='各単語・型・キーを保持し、列内余白6px、表題の左右余白各6px、関係名の左右余白各4px、関係経路の最低幅36px、外周16pxと仮定した8ptの幅の概算。実際に描画・採用した候補でも、全ての組版が不可能である証明でもない。',
        assumptions=dict(columnPaddingPx=6, titleSidePaddingPx=6, captionSidePaddingPx=4,
                         minimumEdgeGapPx=36, exteriorPx=16, baseTextPt=9, targetTextPt=8,
                         formula='(hypotheticalTableSumPx + sum(hypotheticalGapWidthsPx) + exteriorPx) * 0.75 * targetTextPt / baseTextPt * 25.4 / 72'),
        generator='tests/inspect_er_width_budget.py',
        generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
        cases=records, externalRequests=network, pageErrors=errors,
    )
    write_json(args.output, output)
    print(json.dumps({name: round(row['hypotheticalWidthAt8ptMm'], 3) for name, row in records.items()}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc20/er-width-budget.json')
    run(parser.parse_args())
