"""Paper-bounded sequence spacing preserves actors, chronological messages and fragments."""
import argparse, hashlib, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_columns import MEASURE

MEASURE = MEASURE.replace("fit='auto'", "fit='auto',changes={}").replace("availableFonts:['Noto Sans CJK JP']", "availableFonts:['Noto Sans CJK JP'],...changes")

def manuscripts():
    cases = {name: (ROOT / f'fixtures/paper-cases/{name}.mmd').read_text() for name in ('sequence-five-stage','sequence-eight-handoff','sequence-parallel-five')}
    def actors(count, names=None):
        return 'sequenceDiagram\n' + '\n'.join(f'participant P{i} as {names[i] if names else "担当"+str(i+1)}' for i in range(count)) + '\n'
    cases['eight-short-handoff'] = actors(8) + '\n'.join(f'P{i}->>P{i+1}: 内容を確認\nP{i+1}-->>P{i}: 完了' for i in range(3)) + '\nP7-->>P0: 配布予定を全体へ通知\n'
    cases['ten-short-notification'] = actors(10, ['受付','認証','注文','在庫','決済','配送','通知','監査','運用','利用']) + 'P0->>P1: 照合\nP1->>P2: 受付\nP2->>P3: 引当\nP3-->>P2: 結果\nP2->>P9: 注文番号を通知\n'
    cases['eight-fragments'] = actors(8) + 'P0->>P1: 検証を依頼\nactivate P1\nalt 更新が可能\nP1->>P2: 台帳へ保存\nP2-->>P1: 保存結果\nelse 差し戻し\nP1-->>P0: 理由を返す\nend\npar 記録\nP1->>P6: 監査記録\nand 通知\nP1->>P7: 結果を通知\nend\ndeactivate P1\n'
    cases['six-authored-breaks'] = actors(6, ['開発<br>受付','試験<br />確認','保安<BR/>監査','運用<br/>調整','広報<br>配信','配布<br/>承認']) + 'P0->>P1: 内容を検証\nP1->>P2: 結果を通知\nP2->>P5: 調整の完了を報告\n'
    cases['four-human-actors'] = 'sequenceDiagram\nactor A as 利用者\nparticipant B as 受付\nparticipant C as 保存\nactor D as 担当者\nA->>B: 依頼する\nB->>C: 登録\nC-->>B: 完了\nB->>D: 調査を依頼\nD-->>A: 結果を報告\n'
    cases['twelve-limit'] = actors(12, ['受付窓口','認証基盤','注文受付','在庫管理','決済処理','配送手配','通知配信','監査記録','運用管理','請求管理','分析基盤','顧客窓口']) + 'P0->>P1: 内容を確認する\nP1->>P11: 調査結果と判断内容を全体へ通知\n'
    return cases

def run(args):
    args.output.mkdir(parents=True,exist_ok=True)
    records={}; failures=[]; errors=[]
    with browser_session(engine=args.browser,strict=True) as (ctx,env,network):
        for version,dist in [('before',args.previous_dist),('after',args.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                page.on('pageerror',lambda error: errors.append(str(error)))
                for name,source in manuscripts().items():
                    for paper in ('A4','A5'):
                        key=f'{name}-{paper}'
                        result=page.evaluate(MEASURE,dict(source=source,paper=paper))
                        svg=result.pop('svg'); records.setdefault(key,{})[version]=result
                        if paper=='A5':
                            (args.output/f'{name}-{version}-{args.browser}.svg').write_text(svg)
                            page.locator('svg').screenshot(path=args.output/f'{name}-{version}-{args.browser}.png')
                        if version=='after':
                            before=records[key]['before']
                            for field in ('text','messages','actors'):
                                if result[field]!=before[field]: failures.append([key,field])
                            if not result['sourcePreserved']: failures.append([key,'source'])
                            if before['fits'] and not result['fits']: failures.append([key,'fit-regression'])
                            if key=='sequence-eight-handoff-A5' and not result['fits']: failures.append([key,'eight-actors-must-fit'])
                            for field in ('outsideLabels','overfullLabels','overlappingLabels'):
                                if result['native'][field] != 0: failures.append([key,field,result['native'][field]])
                            if result['native']['smallestTextPt'] < 8-0.001: failures.append([key,'font-floor'])
                            if result['native']['considered'] > 4: failures.append([key,'candidate-budget'])
                if version=='after':
                    fixed=page.evaluate(MEASURE,dict(source=manuscripts()['sequence-eight-handoff'],paper='A5',fit='fixed')); fixed.pop('svg')
                    if fixed['native']['considered'] != 1: failures.append(['fixed','candidate-budget'])
                    bounded=page.evaluate(MEASURE,dict(source=manuscripts()['sequence-eight-handoff'],paper='A5',changes={'minFontSizePt':10})); bounded.pop('svg')
                    if bounded['native']['smallestTextPt'] < 10-0.001: failures.append(['custom-floor','font-floor'])
        if errors or network: failures.append(['environment',errors,network])
        write_json(args.output/f'sequence-density-{args.browser}.json',dict(browser=env,coreSHA256=hashlib.sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),beforeSHA256=hashlib.sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest(),sourceSHA256={name:hashlib.sha256(source.encode()).hexdigest() for name,source in manuscripts().items()},cases=records,fixed=fixed,customFloor=bounded,pageErrors=errors,externalRequests=network,failures=failures))
    assert not failures,failures
    print(args.browser,len(records),'sequence density conditions passed')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--browser',choices=('chromium','webkit'),default='chromium')
    p.add_argument('--dist',type=Path,default=ROOT/'dist')
    p.add_argument('--previous-dist',type=Path,required=True)
    p.add_argument('--output',type=Path,default=ROOT/'evidence/rc15/sequence')
    run(p.parse_args())
