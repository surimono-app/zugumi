"""Verify strict sequence rule colours, nested activations and preserved geometry."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json

BASE_CORE = '1ee2ecf34a3a02fd7ddbfb2ad75f921e26316ccb25609618a16309f9ba80ad94'
THEMES = ('sumikei', 'shoseki', 'chohyo', 'aizuri', 'wakaba', 'benigara', 'senmei', 'shiokaze')
SOURCE = ROOT / 'tests/fixtures/sequence-theme-activations.mmd'
RENDER = r'''async a => {
 const theme=structuredClone(a.theme==='shiokaze'?a.external:Zugumi.builtinThemes[a.theme]);
 theme.requiredProperties=[...new Set([...(theme.requiredProperties||[]),'colors.ink','colors.rule'])];
 const resolved=Zugumi.resolveTheme(theme);if(!resolved.ok)throw Error('Invalid test theme');
 const req={source:a.source,engine:'print',theme,mermaid,mode:a.relax?'view':'proof',allowOverflow:a.relax,paper:Zugumi.paperPreset(a.paper),paperFit:a.fit,
   availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP'],allowThemeDifferences:a.relax?['colors.rule']:[]};
 const r=await Zugumi.renderDiagram(req);
 const common={ok:r.ok,sourcePreserved:r.source===a.source,version:Zugumi.version,
   theme:resolved.value,requestedTheme:theme,request:{mode:req.mode,allowThemeDifferences:req.allowThemeDifferences,paper:a.paper,paperFit:a.fit},diagnostics:r.diagnostics.map(d=>({code:d.code,path:d.path,message:d.message}))};
 if(!r.ok)return common;
 document.body.innerHTML=r.svg;await document.fonts.ready;
 const svg=document.querySelector('svg');
 const geometry=[...svg.querySelectorAll('rect,path,line,polyline,polygon,circle,ellipse')].filter(e=>!e.closest('defs'))
   .map(e=>({tag:e.localName,role:e.getAttribute('class'),values:Object.fromEntries(['x','y','x1','x2','y1','y2','cx','cy','r','rx','ry','width','height','d','points','transform','stroke-dasharray','marker-start','marker-end'].filter(k=>e.hasAttribute(k)).map(k=>[k,e.getAttribute(k).replace(/url\(#[^)]+\)/g,'url(#marker)')]))}));
 const activations=[...svg.querySelectorAll('rect[class^="activation"]')].map(e=>({class:e.getAttribute('class'),stroke:getComputedStyle(e).stroke,fill:getComputedStyle(e).fill,width:getComputedStyle(e).strokeWidth,x:e.getAttribute('x'),y:e.getAttribute('y'),height:e.getAttribute('height')}));
 const semanticFills=[...svg.querySelectorAll('rect.rect')].map(e=>getComputedStyle(e).fill);
 return {...common,fits:r.fits,placement:r.placement.after,geometry,activations,semanticFills,
   text:[...svg.querySelectorAll('text')].filter(e=>!e.closest('defs')).map(e=>e.textContent),
   ruleColors:[...new Set(r.appearance.rules.map(x=>x.color))],svg:r.svg};
}'''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def rgb(hex_color):
    value=hex_color.lstrip('#')
    if len(value)==3:
        value=''.join(c*2 for c in value)
    return 'rgb('+', '.join(str(int(value[n:n+2],16)) for n in (0,2,4))+')'


def validate_pair(pair, label):
    before, after = pair['beforeRendered'], pair['afterStrict']
    assert after['request']['mode']=='proof' and after['request']['allowThemeDifferences']==[], (label,'strict request was relaxed')
    assert pair['beforeStrict']['request']['mode']=='proof' and pair['beforeStrict']['request']['allowThemeDifferences']==[]
    assert before['request']['mode']=='view' and before['request']['allowThemeDifferences']==['colors.rule']
    assert pair['beforeStrict']['ok'] is False, (label, 'baseline strict failure must be reproduced')
    assert {(d['code'],d['path']) for d in pair['beforeStrict']['diagnostics']} == {('theme-unapplied','colors.rule')}
    assert before['ok'] and after['ok'], (label, 'strict current render failed', after.get('diagnostics'))
    assert before['sourcePreserved'] and after['sourcePreserved'] and after['fits']
    assert not after['diagnostics'], (label, after['diagnostics'])
    expected=rgb(after['theme']['colors']['rule'])
    assert len(after['activations'])==2, (label,'nested activation inventory')
    assert {row['stroke'] for row in after['activations']}=={expected}, (label,'activation stroke differs from requested rule')
    assert after['ruleColors']==[expected], (label,'other painted rules differ')
    assert before['geometry']==after['geometry'], (label,'theme correction changed geometry or endpoints')
    assert before['placement']==after['placement'] and before['text']==after['text'], (label,'physical size or text changed')
    assert before['semanticFills']==after['semanticFills']==['rgb(245, 235, 220)'], (label,'authored highlight changed')
    assert [a['fill'] for a in before['activations']]==[a['fill'] for a in after['activations']], (label,'activation fills changed')
    assert all(a['stroke']!=expected for a in before['activations']), (label,'baseline activation mismatch absent')


def run(args):
    args.output.parent.mkdir(parents=True,exist_ok=True)
    figures=args.output.parent/'theme-contract-svg';figures.mkdir(exist_ok=True)
    assert digest(args.previous_dist/'zugumi.js')==BASE_CORE
    source=SOURCE.read_text(); external=json.loads((ROOT/'fixtures/themes/shiokaze.json').read_text())
    cases={}; errors=[]
    with browser_session(engine=args.browser,strict=True) as (ctx,env,network):
        for phase,dist in [('before',args.previous_dist),('after',args.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                page.on('pageerror',lambda e:errors.append(str(e)))
                for theme in THEMES:
                    for paper in ('A4','A5'):
                        for fit in ('auto','fixed'):
                            key=f'{theme}-{paper}-{fit}'
                            if args.only and key not in args.only:continue
                            req=dict(source=source,theme=theme,external=external,paper=paper,fit=fit,relax=False)
                            strict=page.evaluate(RENDER,req)
                            row=cases.setdefault(key,{'theme':theme,'paper':paper,'fit':fit})
                            row[phase+'Strict']=strict
                            if phase=='before':
                                rendered=page.evaluate(RENDER,{**req,'relax':True})
                                row['beforeRendered']=rendered
                            else:rendered=strict
                            if rendered['ok']:
                                text=rendered.pop('svg');path=figures/f'{key}-{phase}-{args.browser}.svg';path.write_text(text)
                                rendered['svgFile']=path.relative_to(args.output.parent).as_posix();rendered['svgSHA256']=digest(path)
                            if phase=='after':
                                try:validate_pair(row,key)
                                except AssertionError as e:row['failure']=str(e)
    result={'environment':env,'strictEnvironment':True,'release':json.loads((ROOT/'package.json').read_text())['version'],
        'coreSHA256':digest(args.dist/'zugumi.js'),'beforeSHA256':BASE_CORE,'generatorSHA256':digest(Path(__file__)),
        'moduleSHA256':digest(ROOT/'src/native-theme.ts'),'measurementSHA256':sha256(RENDER.encode()).hexdigest(),
        'sourceFile':SOURCE.relative_to(ROOT).as_posix(),'sourceSHA256':sha256(source.encode()).hexdigest(),
        'externalThemeSHA256':digest(ROOT/'fixtures/themes/shiokaze.json'),'cases':cases,'pageErrors':errors,'externalRequests':network}
    write_json(args.output,result)
    assert not errors and not network
    failures={key:row['failure'] for key,row in cases.items() if 'failure' in row}
    assert not failures,failures
    print(args.browser,len(cases),'strict theme, nested activation and geometry conditions passed')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--browser',choices=('chromium','webkit'),required=True)
    p.add_argument('--dist',type=Path,default=ROOT/'dist')
    p.add_argument('--previous-dist',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--only',action='append',default=[])
    run(p.parse_args())
