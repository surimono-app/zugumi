"""Measure C4 caption search on dense input and above the relation search cap."""

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json

MEASURE=r'''async source=>{
 const began=performance.now();
 const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,
  paper:Zugumi.paperPreset('A5'),availableFonts:['Noto Sans CJK JP'],paperFit:'auto'});
 const elapsedMs=performance.now()-began;
 if(!r.ok)return{ok:false,elapsedMs,diagnostics:r.diagnostics};
 document.body.innerHTML=r.svg;const svg=document.querySelector('svg');
 return{ok:true,elapsedMs,sourcePreserved:r.source===source,native:r.nativeLayout,diagnostics:r.diagnostics,
  shapes:svg.querySelectorAll('.c4-shape').length,
  relations:[...svg.querySelectorAll('line[marker-end],path[marker-end],line[marker-start],path[marker-start]')].filter(e=>!e.closest('defs')).length,
  leaders:svg.querySelectorAll('[data-zg-c4-caption-leader]').length,
  text:[...svg.querySelectorAll('text')].filter(e=>!e.closest('defs')).map(e=>e.textContent.replace(/\s+/gu,'')).sort()};
}'''


def manuscript(relations):
    source='C4Container\n'+''.join(f'Container(n{i}, "検証サービス{i}", "TypeScript", "入力を検証して保存する")\n' for i in range(24))
    pairs=[(i,(i+offset)%24) for offset in [7,11,13,17] for i in range(24)][:relations]
    source+=''.join(f'Rel(n{i}, n{j}, "作業情報を検証して次の担当へ引き渡す{index}", "HTTPS / Event API")\n' for index,(i,j) in enumerate(pairs))
    return source+'UpdateLayoutConfig($c4ShapeInRow="6", $c4BoundaryInRow="1")\n'


def run(args):
    cases={};failures=[];args.output.mkdir(parents=True,exist_ok=True)
    with browser_session(engine=args.browser,strict=True) as (ctx,env,network):
        for version,dist in [('before',args.previous_dist),('after',args.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                for count in [40,81]:
                    source=manuscript(count)
                    row=page.evaluate(MEASURE,source)
                    cases.setdefault(str(count),{'sourceSHA256':hashlib.sha256(source.encode()).hexdigest()})[version]=row
                    if version=='after':
                        before=cases[str(count)]['before']
                        if not row['ok'] or not before['ok']:failures.append(f'{count}: render failure');continue
                        for ok,message in [
                            (row['sourcePreserved'] and row['shapes']==24 and row['relations']==count,'semantic counts'),
                            (row['text']==before['text'],'all displayed text'),
                            (row['leaders'] <= (12 if count==40 else 0),'leader search cap'),
                            (row['native']['considered']==1,'dense native candidate cap'),
                            (row['elapsedMs']<max(2500,before['elapsedMs']*3),'bounded render time'),
                        ]:
                            if not ok:failures.append(f'{count}: {message}')
        assert not network
        write_json(args.output/f'caption-budget-{args.browser}.json',{
            'browser':env,'coreSHA256':hashlib.sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),
            'beforeSHA256':hashlib.sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest(),
            'cases':cases,'failures':failures})
        print(args.browser,{key:{version:round(value[version]['elapsedMs'],1) for version in ['before','after']} for key,value in cases.items()},failures)
        assert not failures,failures


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--previous-dist',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'evidence/rc14/c4')
    run(parser.parse_args())
