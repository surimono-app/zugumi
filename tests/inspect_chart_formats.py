"""Check six native chart families against their Mermaid data and painted SVG."""
import argparse
import csv
import io
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json

MEASURE = r'''async ({source,type,paper,fixed,scale,reference}) => {
 const plain = x => JSON.parse(JSON.stringify(x));
 function semantic(db) {
  if(type==='xychart-beta') {let d=db.getXYChartData();return {xAxis:d.xAxis,yAxis:d.yAxis,plots:d.plots.map(p=>({type:p.type,title:p.title,data:p.data}))};}
  if(type==='sankey-beta') return plain(db.getGraph());
  if(type==='packet-beta') return plain(db.getPacket());
  if(type==='kanban') return db.getData().nodes.map(n=>({id:n.id,label:n.label,parentId:n.parentId??null,isGroup:n.isGroup}));
  if(type==='radar-beta') return {axes:plain(db.getAxes()),curves:plain(db.getCurves()),options:plain(db.getOptions())};
  return plain(db.getRoot());
 }
 mermaid.initialize(Zugumi.standardDiagramConfig('Noto Sans CJK JP'));
 const expected=reference??semantic((await mermaid.mermaidAPI.getDiagramFromText(source)).db), candidates=[];
 const proxy={initialize:c=>mermaid.initialize(c),parse:s=>mermaid.parse(s),mermaidAPI:{getSiteConfig:()=>mermaid.mermaidAPI.getSiteConfig()},render:async(id,s,e)=>{
  const r=await mermaid.render(id,s,e);let data=semantic((await mermaid.mermaidAPI.getDiagramFromText(s)).db);
  if(type==='sankey-beta') {
   const names=new Map(),originalNames=new Map();
   data.links.forEach((link,i)=>{const wanted=expected.links[i];if(!wanted||link.value!==wanted.value)throw Error('flow value changed');
    for(const key of ['source','target']){if(names.has(link[key])&&names.get(link[key])!==wanted[key] || originalNames.has(wanted[key])&&originalNames.get(wanted[key])!==link[key])throw Error('nodes merged or split');names.set(link[key],wanted[key]);originalNames.set(wanted[key],link[key]);}});
   data={nodes:data.nodes.map(n=>({id:names.get(n.id)})),links:data.links.map(l=>({source:names.get(l.source),target:names.get(l.target),value:l.value}))};
  }
  candidates.push(data);return r;
 }};
 const r=await Zugumi.renderDiagram({source,mermaid:proxy,engine:'print',paper:Zugumi.paperPreset(paper,15,scale),paperFit:fixed?'fixed':'auto',minFontSizePt:8,
  mode:'view',allowOverflow:true,availableFonts:['Noto Sans CJK JP']});
 if(!r.ok) throw Error(JSON.stringify(r.diagnostics));
 document.body.innerHTML=r.svg;const svg=document.querySelector('svg');
 const many=s=>[...svg.querySelectorAll(s)];
 const txt=e=>(e?.textContent??'').replace(/\s/gu,'');
 const nums=s=>(s.match(/[-+]?(?:\d*\.)?\d+(?:e[-+]?\d+)?/igu)??[]).map(Number);
 let painted;
 if(type==='xychart-beta') {
  const horizontal=/^\s*xychart(?:-beta)?[ \t]+horizontal\b/mu.test(source);
  const ticks=many(horizontal?'.top-axis .label text':'.left-axis .label text').map(e=>({v:+e.textContent,y:e.transform.baseVal.consolidate().matrix[horizontal?'e':'f']}));
  const low=ticks.reduce((a,b)=>a.v<b.v?a:b),high=ticks.reduce((a,b)=>a.v>b.v?a:b);
  const val=y=>low.v+(low.y-y)/(low.y-high.y)*(high.v-low.v);
  painted={horizontal,categories:many(horizontal?'.left-axis .label text':'.bottom-axis .label text').map(txt),plots:expected.plots.map((p,i)=>{
   const node=svg.querySelector(`.${p.type}-plot-${i}`);
   return p.type==='bar' ? [...node.querySelectorAll('rect')].map((e,j)=>{let origin=+e.getAttribute(horizontal?'x':'y'),extent=+e.getAttribute(horizontal?'width':'height'),a=val(origin),b=val(origin+extent);return {value:horizontal?(p.data[j][1]<0?a:b):(p.data[j][1]<0?b:a),ends:[a,b],corrected:e.hasAttribute('data-zg-xy-baseline')};}) : nums(node.querySelector('path').getAttribute('d')).filter((_,j)=>j%2===(horizontal?0:1)).map(val);
  })};
 } else if(type==='sankey-beta') {
  const nodes=many('.nodes .node').map(g=>{const e=g.querySelector('rect'),m=g.transform.baseVal.consolidate()?.matrix;return {x:m?.e??+e.getAttribute('x'),y:m?.f??+e.getAttribute('y'),w:+e.getAttribute('width'),h:+e.getAttribute('height')};});
  painted={nodes:nodes.length,nodeLabels:many('.node-labels text').map(txt),flows:many('.links .link path').map(p=>{
   const n=nums(p.getAttribute('d')),x=n[0],y=n[1],tx=n.at(-2),ty=n.at(-1);
   return {source:nodes.findIndex(a=>Math.abs(a.x+a.w-x)<.1&&y>=a.y-.1&&y<=a.y+a.h+.1),target:nodes.findIndex(a=>Math.abs(a.x-tx)<.1&&ty>=a.y-.1&&ty<=a.y+a.h+.1),width:parseFloat(p.getAttribute('stroke-width'))};
  })};
 } else if(type==='packet-beta') {
  painted={labels:many('.packetLabel').map(txt),bits:many('.packetByte').map(txt)};
 } else if(type==='kanban') {
  const sections=many('.sections .cluster').map(e=>({label:txt(e.querySelector('.cluster-label')),box:e.getBoundingClientRect()}));
  const cards=many('.items .node').map(e=>{let b=e.getBoundingClientRect(),x=(b.left+b.right)/2;return {label:txt(e.querySelector('.label')),section:sections.findIndex(s=>x>=s.box.left&&x<=s.box.right),y:b.top};});
  painted={sections:sections.map(s=>s.label),cards};
 } else if(type==='radar-beta') {
  const radius=Math.max(...many('.radarAxisLine').map(l=>Math.hypot(+l.getAttribute('x2'),+l.getAttribute('y2'))));
  painted={axes:many('.radarAxisLabel').map(txt),curves:many('path[class^="radarCurve-"]').map(p=>{
   const d=p.getAttribute('d'),first=nums(d.split('C')[0]),ends=d.split('C').slice(1).map(s=>nums(s).slice(-2));
   return [first,...ends.slice(0,-1)].map(a=>Math.hypot(...a)/radius*expected.options.max);
  })};
 } else {
  const visible=e=>!!e&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden'&&e.getBBox().width>0&&e.getBBox().height>0;
  painted={leaves:many('.treemapLabel').map(e=>{const v=e.parentElement.querySelector('.treemapValue');return {label:txt(e),value:+txt(v).replaceAll(',',''),labelPainted:visible(e),valuePainted:visible(v)};})};
 }
 return {sourcePreserved:r.source===source,expected,candidates,painted,fits:r.fits,native:r.nativeLayout,placement:r.placement,diagnostics:r.diagnostics,
  text:many('text').filter(e=>getComputedStyle(e).display!=='none').map(txt).join(''),foreignObjects:many('foreignObject').length,svg:r.svg};
}'''


def check_semantics(row, kind):
    expected, painted = row['expected'], row['painted']
    assert row['sourcePreserved'] and row['candidates']
    assert all(candidate == expected for candidate in row['candidates']), (kind, 'candidate data changed')
    if kind == 'xychart-beta':
        assert painted['categories'] == expected['xAxis']['categories']
        assert len(painted['plots']) == len(expected['plots'])
        for actual, plot in zip(painted['plots'], expected['plots']):
            values = [point[1] for point in plot['data']]
            assert len(actual) == len(values)
            if plot['type'] == 'bar':
                if expected['yAxis']['min'] <= 0 <= expected['yAxis']['max']:
                    assert all(min(abs(a['ends'][0]),abs(a['ends'][1])) < .1 and a['corrected'] for a in actual), ('zero baseline',actual)
                else:
                    assert all(not a['corrected'] for a in actual), ('truncated axis was changed',actual)
                actual = [a['value'] for a in actual]
            assert all(abs(a - b) < .1 for a, b in zip(actual, values)), (actual, values)
    elif kind == 'sankey-beta':
        assert painted['nodes'] == len(expected['nodes'])
        assert len(painted['flows']) == len(expected['links'])
        assert all(label.startswith(re.sub(r'\s', '', node['id'])) for label,node in zip(painted['nodeLabels'],expected['nodes'])), painted
        widths = []
        names = [node['id'] for node in expected['nodes']]
        for flow, link in zip(painted['flows'], expected['links']):
            assert flow['source'] >= 0 and flow['target'] >= 0
            assert names[flow['source']] == link['source'] and names[flow['target']] == link['target']
            widths.append(flow['width'] / link['value'])
        assert max(widths) - min(widths) < .001, widths
    elif kind == 'packet-beta':
        blocks = [item for line in expected for item in line]
        assert painted['labels'] == [re.sub(r'\s', '', b['label']) for b in blocks]
        assert painted['bits'] == [str(v) for b in blocks for v in ([b['start']] if b['start'] == b['end'] else [b['start'], b['end']])]
    elif kind == 'kanban':
        sections = [n for n in expected if n['isGroup']]
        assert len(painted['cards']) == sum(not n['isGroup'] for n in expected)
        assert all(card['section'] >= 0 for card in painted['cards'])
        assert painted['sections'] == [re.sub(r'\s', '', n['label']) for n in sections]
        for index, section in enumerate(sections):
            expected_cards = [re.sub(r'\s', '', n['label']) for n in expected if n['parentId'] == section['id']]
            actual_cards = sorted([c for c in painted['cards'] if c['section'] == index], key=lambda c: c['y'])
            assert [c['label'] for c in actual_cards] == expected_cards, (actual_cards, expected_cards)
    elif kind == 'radar-beta':
        assert painted['axes'] == [a['label'] for a in expected['axes']]
        assert len(painted['curves']) == len(expected['curves'])
        for actual, curve in zip(painted['curves'], expected['curves']):
            assert len(actual) == len(curve['entries'])
            assert all(abs(a-b) < .001 for a,b in zip(actual, curve['entries'])), (actual, curve)
    else:
        def leaves(node):
            return [(node['name'], node['value'])] if 'value' in node else [leaf for child in node['children'] for leaf in leaves(child)]
        assert sorted((p['label'], p['value']) for p in painted['leaves']) == sorted(leaves(expected))


def reference_graph(source):
    nodes, links = [], []
    body = '\n'.join(line for line in source.split('\n', 1)[1].splitlines() if line.strip() and not line.lstrip().startswith('%%'))
    for left, right, value in csv.reader(io.StringIO(body)):
        left, right = left.strip(), right.strip()
        for name in [left, right]:
            if name not in nodes: nodes.append(name)
        links.append(dict(source=left, target=right, value=float(value)))
    return dict(nodes=[dict(id=name) for name in nodes], links=links)


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    core = hashlib.sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    cases = json.loads((ROOT / 'fixtures/chart-cases/manifest.json').read_text())['cases']
    records, errors = {}, []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        with clean_consumer(context, dist=args.dist, with_beautiful=False) as page:
            page.on('pageerror', lambda error: errors.append(str(error)))
            for doc in cases:
                source = (ROOT / doc['path']).read_text()
                for paper, fixed, scale in [('A4', False, 1), ('A5', False, 1), ('A5', True, 1), ('A5', False, .8)]:
                    key = f"{doc['id']}-{paper}-{'fixed' if fixed else 'auto'}-{scale}"
                    row = page.evaluate(MEASURE, dict(source=source, type=doc['type'], paper=paper, fixed=fixed, scale=scale, reference=reference_graph(source) if doc['type']=='sankey-beta' else None))
                    svg = row.pop('svg')
                    check_semantics(row, doc['type'])
                    assert row['fits'], (key, row['diagnostics'])
                    assert row['native']['smallestTextPt'] >= 8 - .002, (key, row['native'])
                    assert row['native']['overlappingLabels'] == 0 and row['native']['outsideLabels'] == 0, (key, row['native'])
                    assert row['native']['layoutScale'] == 1, (key, 'unexpected geometric scaling')
                    assert row['native']['considered'] <= (1 if fixed else 2), key
                    assert not row['foreignObjects']
                    for anchor in doc['anchors']:
                        assert re.sub(r'\s', '', anchor) in row['text'], (key, anchor)
                    row['sourceSHA256'] = hashlib.sha256(source.encode()).hexdigest()
                    records[key] = row
                    if paper == 'A5' and not fixed and scale == 1:
                        (args.output / f"{doc['id']}-{args.browser}.svg").write_text(svg)
                        page.locator('svg').screenshot(path=args.output / f"{doc['id']}-{args.browser}.png")
            boundaries = {}
            for name, kind in [('packet-small-field-boundary', 'packet-beta'), ('treemap-small-area-boundary', 'treemap-beta'), ('treemap-truncated-heading-boundary', 'treemap-beta')]:
                source = (ROOT / 'fixtures/chart-cases' / (name + '.mmd')).read_text()
                row = page.evaluate(MEASURE, dict(source=source, type=kind, paper='A5', fixed=False, scale=1, reference=reference_graph(source) if kind == 'sankey-beta' else None))
                svg = row.pop('svg')
                check_semantics(row, kind)
                assert row['native']['overfullLabels'] > 0, (name, 'unreadable label was not diagnosed')
                assert any(d['code'] == 'native-label-overflow' for d in row['diagnostics']), (name, row['diagnostics'])
                proof = page.evaluate("""async source => {
                    const r = await Zugumi.renderDiagram({source,mermaid,engine:'print',paper:Zugumi.paperPreset('A5'),mode:'proof',minFontSizePt:8,availableFonts:['Noto Sans CJK JP']});
                    return {ok:r.ok,diagnostics:r.diagnostics,sourcePreserved:r.source===source};
                }""", source)
                assert not proof['ok'] and any(d['code'] == 'native-label-overflow' for d in proof['diagnostics']), (name, proof)
                row['proof'] = proof
                row['sourceSHA256'] = hashlib.sha256(source.encode()).hexdigest()
                boundaries[name] = row
                (args.output / f"{name}-{args.browser}.svg").write_text(svg)
                page.locator('svg').screenshot(path=args.output / f"{name}-{args.browser}.png")
            aliases = {}
            for alias in ['xychart', 'sankey', 'packet', 'treemap']:
                kind = alias + '-beta'
                doc = next(c for c in cases if c['type'] == kind)
                source = (ROOT / doc['path']).read_text().replace(kind, alias, 1)
                row = page.evaluate(MEASURE, dict(source=source, type=kind, paper='A5', fixed=False, scale=1, reference=reference_graph(source) if kind == 'sankey-beta' else None))
                row.pop('svg')
                check_semantics(row, kind)
                assert row['fits'] and not row['diagnostics'], (alias, row['diagnostics'])
                row['canonical'] = kind
                row['sourceSHA256'] = hashlib.sha256(source.encode()).hexdigest()
                aliases[alias] = row
            controls = {}
            negative = (ROOT / 'fixtures/chart-cases/xy-japanese-pr-delta.mmd').read_text()
            positive = (ROOT / 'fixtures/chart-cases/xy-api-latency.mmd').read_text()
            control_sources = [
                ('xy-negative-horizontal', 'xychart-beta', negative.replace('xychart-beta', 'xychart-beta horizontal', 1)),
                ('xy-truncated-axis', 'xychart-beta', positive.replace('0 --> 100', '10 --> 100')),
                ('packet-intentional-empty', 'packet-beta', (ROOT / 'fixtures/chart-cases/packet-intentional-empty.mmd').read_text()),
                ('treemap-intentional-ellipsis', 'treemap-beta', (ROOT / 'fixtures/chart-cases/treemap-intentional-ellipsis.mmd').read_text()),
                ('sankey-japanese-comments', 'sankey-beta', (ROOT / 'fixtures/chart-cases/sankey-japanese-comments.mmd').read_text()),
                ('treemap-host-scale-1.25', 'treemap-beta', (ROOT / 'fixtures/chart-cases/treemap-bundle-size.mmd').read_text()),
            ]
            for name, kind, source in control_sources:
                scale = 1.25 if name == 'treemap-host-scale-1.25' else 1
                row = page.evaluate(MEASURE, dict(source=source, type=kind, paper='A5', fixed=False, scale=scale, reference=reference_graph(source) if kind == 'sankey-beta' else None))
                svg = row.pop('svg')
                check_semantics(row, kind)
                assert row['fits'] and not row['diagnostics'], (name, row['diagnostics'])
                if name == 'treemap-host-scale-1.25':
                    assert row['native']['considered'] <= 2 and row['native']['profile'] == 'compact', row['native']
                    assert abs(row['native']['smallestTextPt'] - 9) < .002, row['native']
                    assert row['native']['layoutScale'] == 1 and row['placement']['additionalScale'] == 1, row['placement']
                    assert row['native']['overfullLabels'] == 0 and row['native']['overlappingLabels'] == 0 and row['native']['outsideLabels'] == 0, row['native']
                    assert len(row['painted']['leaves']) == 4 and all(leaf['labelPainted'] and leaf['valuePainted'] for leaf in row['painted']['leaves']), row['painted']
                row['requestedScale'] = scale
                row['sourceSHA256'] = hashlib.sha256(source.encode()).hexdigest()
                proof = page.evaluate("""async ({source,scale}) => {
                    const r = await Zugumi.renderDiagram({source,mermaid,engine:'print',paper:Zugumi.paperPreset('A5',15,scale),mode:'proof',minFontSizePt:8,availableFonts:['Noto Sans CJK JP']});
                    return {ok:r.ok,diagnostics:r.diagnostics,sourcePreserved:r.source===source};
                }""", dict(source=source,scale=scale))
                assert proof['ok'] and proof['sourcePreserved'], (name, proof)
                row['proof'] = proof
                controls[name] = row
                (args.output / f"{name}-{args.browser}.svg").write_text(svg)
                page.locator('svg').screenshot(path=args.output / f"{name}-{args.browser}.png")
        assert not network and not errors, (network, errors)
        assert core == hashlib.sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
        write_json(args.output / f'chart-formats-{args.browser}.json', {
            'browser': environment[args.browser], 'environment': environment, 'coreSHA256': core, 'cases': records,
            'externalRequests': network, 'pageErrors': errors, 'boundaries': boundaries, 'aliases': aliases, 'controls': controls,
            'measurementScope': 'Mermaid parsed data unchanged in every candidate; SVG series values, Sankey endpoints and relative widths, packet bit ranges, Kanban column and card order, radar radial values, treemap leaf/value pairs. Includes signed vertical/horizontal XY bars and a guarded truncated axis; Sankey fixtures use positive acyclic flows and treemap leaves have nonzero area. The Treemap 1.25 host-scale control requires every leaf label and value to be painted at 9pt within two candidates. Japanese Sankey candidate names are decoded for comparison and checked again against the actual SVG labels; raw author source is retained.'})
    print(args.browser, len(records), 'chart format conditions passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc15/charts')
    run(parser.parse_args())
