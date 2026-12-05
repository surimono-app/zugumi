"""Regression controls for SVG rendered-character indices in delivery proofs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,write_json

CASES=(
    dict(id='plain',text='is ready]',whiteSpace='nowrap',expected='is ready]'),
    dict(id='leading',text=' is ready]',whiteSpace='nowrap',expected='is ready]'),
    dict(id='trailing',text='Ready is ',whiteSpace='nowrap',expected='Ready is'),
    dict(id='multiple',text='  is   ready]  ',whiteSpace='normal',expected='is ready]'),
    dict(id='nbsp',text='\u00a0is\u00a0ready]\u00a0',whiteSpace='nowrap',expected='\u00a0is\u00a0ready]\u00a0'),
    dict(id='blank',text='\u200b',whiteSpace='nowrap',expected='\u200b'),
    dict(id='pre',text=' is ready] ',whiteSpace='pre',expected=' is ready] '),
    dict(id='pre-wrap',text=' is ready] ',whiteSpace='pre-wrap',expected=' is ready] '),
    dict(id='pre-line',text='is ready]',whiteSpace='pre-line',reject=True),
    dict(id='pre-newline',text='is\nready]',whiteSpace='pre',reject=True),
    dict(id='non-bmp',text='is\U0001f600ready]',whiteSpace='nowrap',reject=True),
    dict(id='nested-span',text='is ready]',whiteSpace='nowrap',nested=True,reject=True),
)
SETUP=r'''c=>{document.body.innerHTML='<svg xmlns="http://www.w3.org/2000/svg" width="480" height="100" viewBox="0 0 480 100"><text class="loopText" x="20" y="60" font-size="24" font-family="sans-serif"></text></svg>';const t=document.querySelector('text');t.style.whiteSpace=c.whiteSpace;if(c.nested){const span=document.createElementNS(t.namespaceURI,'tspan');span.textContent=c.text;t.append(span);}else t.textContent=c.text;return{whiteSpace:getComputedStyle(t).whiteSpace,raw:t.textContent,count:t.getNumberOfChars()};}'''

def verify_mapping(page,measure):
    rows,failures={},[]
    for case in CASES:
        setup=page.evaluate(SETUP,case)
        try:
            result=page.evaluate(measure)
        except Exception as error:
            if not case.get('reject'):failures.append([case['id'],'unexpected rejection',str(error)])
            rows[case['id']]=dict(setup=setup,rejected=True,error=str(error))
            continue
        caption=result['captions'][0]
        row=dict(setup=setup,rejected=False,caption=caption,svgUnchanged=result['svgUnchanged'])
        rows[case['id']]=row
        if case.get('reject'):
            failures.append([case['id'],'unsupported input was accepted']);continue
        expected=[(i,c) for i,c in enumerate(case['expected']) if not c.isspace() and c!='\u200b']
        observed=[(g['index'],g['char']) for g in caption['chars']]
        if observed!=expected:failures.append([case['id'],'rendered index mismatch',expected,observed])
        if caption.get('renderedText')!=case['expected']:failures.append([case['id'],'rendered text mismatch'])
        if caption.get('renderedCharCount')!=len(case['expected']):failures.append([case['id'],'rendered count mismatch'])
        if not result['svgUnchanged']:failures.append([case['id'],'measurement changed SVG'])
    return dict(cases=rows,failures=failures,passed=not failures)

if __name__=='__main__':
    from inspect_sequence_layout_delivery import MEASURE
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=('chromium','webkit'),default='chromium')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with browser_session(engine=args.browser,strict=True) as(ctx,environment,network):
        page=ctx.new_page();result=verify_mapping(page,MEASURE);page.close()
    write_json(args.output,dict(kind='svg-rendered-character-regression',release='0.1.0-rc.24',environment=environment,strictEnvironment=True,generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),measurementSHA256=sha256(MEASURE.encode()).hexdigest(),measurementGeneratorSHA256=sha256((ROOT/'tests/inspect_sequence_layout_delivery.py').read_bytes()).hexdigest(),setupSHA256=sha256(SETUP.encode()).hexdigest(),externalRequests=network,**result))
    assert result['passed'],result['failures']
    print(args.browser,len(result['cases']),'rendered character controls passed')
