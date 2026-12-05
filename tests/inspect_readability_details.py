"""Check source/visible-line details, partial audits and literal text in the comparison UI."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json

SHOW = r'''audit => {
  document.body.replaceChildren();
  const host = document.createElement('div');document.body.append(host);
  ZugumiPaperDiagnostics.showTrials(host, {nativeLayout:{diagramType:'stateDiagram-v2',
    trials:[{strategy:'standard',rendered:true,selected:true}],readability:audit}});
  const panel=host.querySelector('.label-readability');
  const snapshot=()=>({present:!!panel,text:panel?.textContent??'',
    rows:[...(panel?.querySelectorAll('.readability-item')??[])].map(row=>({
      source:row.querySelector('.readability-source').textContent,
      lines:[...row.querySelectorAll('.readability-line')].map(n=>n.dataset.empty==='true'?'':n.textContent),
      issue:row.querySelector('.readability-issue')?.textContent??''})),
    unsafeElements:panel?.querySelectorAll('img,script,iframe').length??0});
  const initial=snapshot(); panel?.querySelector('button')?.click();
  return {initial,expanded:snapshot(),hadButton:initial.rows.length!==snapshot().rows.length};
}'''


def audit(details=(), complete=True, reasons=(), unmeasured=0):
    return dict(complete=complete, measuredLabels=len(details), unmeasuredLabels=unmeasured,
                wordSplitLabels=sum(d['wordSplits'] > 0 for d in details),
                wordSplits=sum(d['wordSplits'] for d in details),
                stackedLabels=sum(d['stacked'] for d in details), signature='fixture',
                details=list(details), reasons=list(reasons))


def detail(label, lines, splits=0, stacked=False):
    return dict(role='node', label=label, lines=lines, wordSplits=splits, stacked=stacked)


def run(args):
    controls={}; actual={}; errors=[]
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        with clean_consumer(context, dist=args.dist, with_beautiful=False) as page:
            page.on('pageerror', lambda error: errors.append(str(error)))
            ui=Path(unquote(urlsplit(page.url).path)).parent/'paper-diagnostics.js'
            shutil.copyfile(ROOT/'comparison/paper-diagnostics.js', ui)
            page.add_script_tag(url=ui.as_uri())
            malicious='<img src="x" onerror="globalThis.failed=true">'
            entries=[detail('AuthenticationService', ['Authenticati','onService'], 1),
                     detail(malicious, [malicious]), detail('上<br/><br/>下', ['上','','下'])]
            controls['literal']=page.evaluate(SHOW,audit(entries))
            shown=controls['literal']['initial']
            assert shown['present'], 'A readable source/line detail panel is missing'
            assert len(shown['rows'])==3 and shown['unsafeElements']==0
            assert shown['rows'][0]['source']=='AuthenticationService' and '単語' in shown['rows'][0]['issue']
            assert any(row['source']==malicious for row in shown['rows'])
            assert next(row for row in shown['rows'] if row['source']=='上<br/><br/>下')['lines']==['上','','下']
            controls['partial']=page.evaluate(SHOW,audit([detail('受付', ['受付'])],False,['unsupported-source'],2))
            partial=controls['partial']['initial']['text']
            assert '一部未計測' in partial and '2件' in partial and '問題なし' not in partial
            controls['empty']=page.evaluate(SHOW,audit())
            assert '計測対象の文字がありません' in controls['empty']['initial']['text']
            controls['absent']=page.evaluate(SHOW,None)
            assert not controls['absent']['initial']['present']
            many=[detail(f'状態{i}',[f'状態{i}']) for i in range(25)]
            controls['bounded']=page.evaluate(SHOW,audit(many))
            assert len(controls['bounded']['initial']['rows'])==20
            assert len(controls['bounded']['expanded']['rows'])==25 and controls['bounded']['hadButton']
            controls['unknownReason']=page.evaluate(SHOW,audit(complete=False,reasons=['future-reason']))
            unknown=controls['unknownReason']['initial']['text']
            assert '未計測' in unknown and '計測範囲を確定できません' in unknown and '未計測 0件' not in unknown
            for folder,id_ in [('sequence-typography-cases','seq-english-six-caption'),
                               ('state-typography-cases','state-identifier-note-style'),
                               ('state-typography-cases','state-identifier-auto')]:
                source=(ROOT/'fixtures'/folder/(id_+'.mmd')).read_text()
                rendered=page.evaluate('''async source=>{
                  const r=await Zugumi.renderDiagram({source,mermaid,engine:'print',mode:'view',allowOverflow:true,
                    theme:Zugumi.builtinThemes.sumikei,paper:Zugumi.paperPreset('A5'),paperFit:'auto',availableFonts:['Noto Sans CJK JP']});
                  if(!r.ok)throw Error(JSON.stringify(r.diagnostics));
                  return {sourcePreserved:r.source===source,audit:r.nativeLayout.readability};
                }''',source)
                shown=page.evaluate(SHOW,rendered['audit'])['expanded']
                assert rendered['sourcePreserved'] and shown['present']
                expected=sorted((d['label'],d['lines']) for d in rendered['audit']['details'])
                assert sorted((d['source'],d['lines']) for d in shown['rows'])==expected
                actual[id_]=dict(sourceSHA256=sha256(source.encode()).hexdigest(),**rendered,shown=shown)
            assert not network and not errors
    write_json(args.output,dict(environment=environment,coreSHA256=sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),
        uiSHA256=sha256((ROOT/'comparison/paper-diagnostics.js').read_bytes()).hexdigest(),controls=controls,cases=actual,externalRequests=network,pageErrors=errors))
    print(args.browser, len(controls), 'UI controls and', len(actual), 'actual audits passed')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium','webkit'], default='chromium')
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--output',type=Path,default=ROOT/'evidence/rc20/readability-details-chromium.json')
    run(parser.parse_args())
