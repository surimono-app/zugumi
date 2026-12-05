"""Measure RC16 flow routing with warm, equivalent calls to the public SDK.

Run this driver without concurrent browser jobs. Each source is rendered in A5
once for warmup and seven times for measurement in both frozen builds. Timing
is taken inside the browser, excluding Python transport and evidence writing.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, write_json


def sources():
    rows = {
        name: (ROOT / 'fixtures' / folder / (name + '.mmd')).read_text()
        for folder, name in (
            ('system-design', 'request-path'),
            ('quality-cases', 'japanese-review-labels'),
            ('quality-cases', 'nested-order-handoff'),
            ('quality-cases', 'saga-compensation'),
        )
    }
    lines = ['flowchart TB']
    lines += [f'  N{i}["工程 {i + 1:02d}"]' for i in range(60)]
    lines += [f'  N{i} --> N{i + 1}' for i in range(59)]
    rows['generated-chain-60'] = '\n'.join(lines)

    lines = ['flowchart LR']
    for i in range(12):
        lines += [f'  S{i}["受付 {i + 1}"]', f'  A{i}["検証 {i + 1}"]',
                  f'  B{i}["記録 {i + 1}"]', f'  M{i}["統合 {i + 1}"]',
                  f'  S{i} --> A{i} --> M{i}', f'  S{i} -.-> B{i} --> M{i}']
        if i:
            lines.append(f'  M{i - 1} --> S{i}')
    rows['generated-branches-48'] = '\n'.join(lines)

    lines = ['flowchart TB', 'subgraph outer["注文処理"]']
    for group in range(4):
        lines.append(f'  subgraph group{group}["処理区間 {group + 1}"]')
        lines += [f'    N{i}["確認 {i + 1:02d}"]' for i in range(group * 8, (group + 1) * 8)]
        lines.append('  end')
    lines += ['end'] + [f'  N{i} --> N{i + 1}' for i in range(31)]
    lines += [f'  N{i + 6} -.->|再試行| N{i + 1}' for i in (0, 8, 16, 24)]
    rows['generated-framed-returns-32'] = '\n'.join(lines)

    lines = ['flowchart RL']
    for group in range(8):
        lines.append(f'  subgraph service{group}["サービス {group + 1}"]')
        lines += [f'    N{i}["確認 {i + 1:02d}"]' for i in range(group * 8, (group + 1) * 8)]
        lines += [f'    N{i} --> N{i + 1}' for i in range(group * 8, group * 8 + 7)]
        lines.append('  end')
    rows['generated-independent-64'] = '\n'.join(lines)
    return rows


SVG_AUDIT = r'''result => {
 const doc=new DOMParser().parseFromString(result.svg??'','image/svg+xml');
 if(doc.querySelector('parsererror')||doc.documentElement.localName!=='svg')throw Error('Invalid benchmark SVG');
 const svg=doc.documentElement,check=(ok,message)=>{if(!ok)throw Error('Benchmark SVG: '+message)};
 const indexed=(attribute,expected)=>{
   const rows=[...svg.querySelectorAll('['+attribute+']')],map=new Map(rows.map(n=>[n.getAttribute(attribute),n]));
   check(rows.length===map.size&&map.size===expected.length&&expected.every(e=>map.has(e.id)),'missing or duplicate '+attribute);
   return map;
 };
 const nodes=indexed('data-node',result.layout.nodes),groups=indexed('data-group',result.layout.groups),edges=indexed('data-edge',result.layout.edges);
 const labelled=result.layout.edges.filter(e=>e.label),captions=indexed('data-edge-label',labelled);
 const text=(element,role)=>element.querySelector('text[data-zg-role="'+role+'"]')?.textContent??null;
 for(const n of result.layout.nodes){
   const actual=nodes.get(n.id);check(text(actual,'node')===n.label.lines.join(''),'node text');
   check(actual.getAttribute('data-parent')===(n.parent??null)&&actual.querySelector('[data-zg-rule="node"]'),'node parent/shape');
 }
 for(const g of result.layout.groups)check(text(groups.get(g.id),'group')===g.label.lines.join(''),'group text');
 const marker=(path,attribute)=>{
   const value=path.getAttribute(attribute)||path.style.getPropertyValue(attribute);
   if(!value||value==='none')return 'none';
   const id=value.match(/#([^)]*)/)?.[1],shape=doc.getElementById(id)?.firstElementChild;
   return !shape?'missing':shape.localName==='circle'?'arrow_circle':shape.getAttribute('d')?.trim().endsWith('Z')?'arrow_point':'arrow_cross';
 };
 for(const edge of result.layout.edges){
   const group=edges.get(edge.id),path=group.querySelector('[data-zg-rule="edge"]');
   check(group.getAttribute('data-start')===edge.start&&group.getAttribute('data-end')===edge.end,'edge endpoints');
   check(path&&path.getAttribute('d')?.trim(),'empty edge path');
   check(marker(path,'marker-start')===edge.arrowStart&&marker(path,'marker-end')===edge.arrowEnd,'arrow type');
   const dash=path.getAttribute('stroke-dasharray')||path.style.strokeDasharray;
   check(Boolean(dash&&dash!=='none')===(edge.stroke==='dotted'),'edge dash');
   if(edge.label)check(text(captions.get(edge.id),'edge')===edge.label.lines.join(''),'edge text');
 }
 return {nodes:nodes.size,edges:edges.size,groups:groups.size};
}'''


MEASURE = r'''async source => {
 const auditSvg=__SVG_AUDIT__;
 const run=()=>Zugumi.renderDiagram({source,engine:'print',mermaid,
   theme:Zugumi.builtinThemes.sumikei,mode:'view',allowOverflow:true,paperFit:'auto',
   paper:Zugumi.paperPreset('A5'),availableFonts:['Noto Sans CJK JP']});
 const meaning=r=>JSON.stringify([
   r.layout.nodes.map(n=>[n.id,n.parent??null,n.shape,n.label.lines.join('')]).sort(),
   r.layout.groups.map(g=>[g.id,g.parent??null,g.direction,g.label.lines.join('')]).sort(),
   r.layout.edges.map(e=>[e.id,e.start,e.end,e.stroke,e.arrowStart,e.arrowEnd,e.label?.lines.join('')??null]).sort()
 ]);
 const warm=await run();
 if(!warm.ok||warm.source!==source)throw Error('Warmup did not preserve a drawable source');
 auditSvg(warm);let verifiedSvgSamples=1,svgInventory;
 const semanticText=meaning(warm),elapsed=[];let last=warm;
 for(let i=0;i<7;i++){
   const begin=performance.now();last=await run();elapsed.push(performance.now()-begin);
   if(!last.ok||last.source!==source||meaning(last)!==semanticText)
     throw Error('A measured sample changed the authored graph');
   svgInventory=auditSvg(last);verifiedSvgSamples++;
 }
 const sorted=[...elapsed].sort((a,b)=>a-b);
 const rejectsMissing=selector=>{
   const doc=new DOMParser().parseFromString(last.svg,'image/svg+xml');doc.querySelector(selector).remove();
   try{auditSvg({...last,svg:new XMLSerializer().serializeToString(doc.documentElement)});return false}catch{return true}
 };
 const negativeControls={missingNode:rejectsMissing('[data-node]'),missingEdge:rejectsMissing('[data-edge]')};
 if(!Object.values(negativeControls).every(Boolean))throw Error('Benchmark SVG negative control missed');
 return {ok:last.ok,sourcePreserved:last.source===source,stableSamples:true,
   verifiedSvgSamples,svgInventory,negativeControls,
   semanticText,nodes:last.layout.nodes.length,edges:last.layout.edges.length,
   groups:last.layout.groups.length,elapsedMs:elapsed,medianMs:sorted[3],maxMs:sorted[6],
   fits:last.fits,diagnostics:last.diagnostics,smallestTextPt:last.layout.printFit.smallestTextPt};
}'''.replace('__SVG_AUDIT__', SVG_AUDIT)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def stress_sources():
    """The existing public edge-load corpus, including the unchanged 500 limit."""
    return {f'{count}-{mode}': {'sourceEdges':count, 'mode':mode,
            'source':'flowchart TB\n a[照合]\n' + '\n'.join(' a -->|閉路内で再確認する| a' for _ in range(count))}
            for count,mode in ((80,'proof'),(80,'view'),(500,'view'),(501,'view'),(600,'proof'),(600,'view'))}


def run_stress(args):
    from cycle_browser_checks import edge_load

    corpus, records, errors, versions = stress_sources(), {}, [], {}
    paths = {'before':args.previous_dist.resolve(), 'after':args.dist.resolve()}
    frozen = {phase:digest(path/'zugumi.js') for phase,path in paths.items()}
    with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
        for phase,path in paths.items():
            with clean_consumer(ctx, dist=path, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                versions[phase] = page.evaluate('Zugumi.version')
                seen = set()

                class ObservedPage:
                    def evaluate(self, expression, arguments):
                        count = arguments['source'].count(' a -->')
                        key = f"{count}-{arguments['mode']}"
                        if key not in corpus or arguments['source'] != corpus[key]['source'] or key in seen:
                            raise ValueError('The existing edge-load driver changed its declared conditions.')
                        seen.add(key)
                        record = page.evaluate(expression, arguments)
                        print(args.browser, phase, 'edge stress', key,
                              f"elapsed {record['elapsedMs']:.1f} ms / timer gap {record['maxTimerGapMs']:.1f} ms", flush=True)
                        return record

                rows = edge_load(ObservedPage())
                if seen != set(corpus):
                    raise ValueError('The edge-load driver did not measure its complete corpus.')
                for row in rows:
                    records.setdefault(f"{row['sourceEdges']}-{row['mode']}", {})[phase] = row
    if frozen != {phase:digest(path/'zugumi.js') for phase,path in paths.items()}:
        raise ValueError('A renderer changed during edge-load measurement.')
    record = {'browser':env, 'strictEnvironment':True, 'versions':versions,
              'coreSHA256':frozen['after'], 'beforeSHA256':frozen['before'],
              'paper':'A5', 'samples':1, 'timerIntervalMs':16, 'edgeLimit':500,
              'clock':'browser performance.now()', 'fallbacks':['mermaid'],
              'sourceSHA256':{key:sha256(row['source'].encode()).hexdigest() for key,row in corpus.items()},
              'cases':records, 'externalRequests':network, 'pageErrors':errors}
    write_json(args.output, record)
    if network or errors:
        raise ValueError('The edge-load test made external requests or raised browser errors.')
    return record


def run(args):
    previous, current = args.previous_dist.resolve(), args.dist.resolve()
    frozen = {'before': digest(previous / 'zugumi.js'), 'after': digest(current / 'zugumi.js')}
    manuscripts = sources()
    errors, records = [], {}
    with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
        with (clean_consumer(ctx, dist=previous, with_beautiful=False) as old,
              clean_consumer(ctx, dist=current, with_beautiful=False) as new):
            for page in (old, new):
                page.on('pageerror', lambda error: errors.append(str(error)))
            for number, (name, source) in enumerate(manuscripts.items()):
                pair = {}
                # Alternate which build is measured first to reduce ordering bias.
                order = [('before', old), ('after', new)]
                for phase, page in order if number % 2 == 0 else reversed(order):
                    row = page.evaluate(MEASURE, source)
                    row['signature'] = sha256(row.pop('semanticText').encode()).hexdigest()
                    pair[phase] = row
                records[name] = pair
                print(args.browser, name,
                      f"{pair['before']['medianMs']:.1f} -> {pair['after']['medianMs']:.1f} ms", flush=True)
    if frozen != {'before': digest(previous / 'zugumi.js'), 'after': digest(current / 'zugumi.js')}:
        raise ValueError('A renderer changed during measurement; freeze and repeat.')
    record = {'browser': env, 'strictEnvironment': True,
              'coreSHA256': frozen['after'], 'beforeSHA256': frozen['before'],
              'paper': 'A5', 'marginMm': 15, 'mode': 'view', 'paperFit':'auto', 'plannedScale': 1,
              'warmups': 1, 'samples': 7, 'clock': 'browser performance.now()',
              'sourceSHA256': {name: sha256(source.encode()).hexdigest() for name, source in manuscripts.items()},
              'cases': records, 'externalRequests': network, 'pageErrors': errors}
    write_json(args.output, record)
    if network or errors:
        raise ValueError('The benchmark made external requests or raised browser errors.')
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stress', action='store_true', help='Run the existing edge-limit/timer corpus once per condition.')
    args = parser.parse_args()
    (run_stress if args.stress else run)(args)
