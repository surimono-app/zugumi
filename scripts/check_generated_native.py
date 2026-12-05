"""Exercise a bounded native corpus and verify every authored unique visible label."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_development_print import RENDER


def cases():
    result=[]
    for count in (3,5):
        for wide in (False,True):
            direction='LR' if wide else 'TB'
            suffix=f'{count}-'+direction.lower()
            node_ids=[f'C{i:02}' for i in range(1,count+1)]
            lines=['classDiagram',f'  direction {direction}']
            labels=[]
            for node in node_ids:
                member='attributeF'+node[1:]
                lines.extend([f'  class {node} {{',f'    +String {member}','  }'])
                labels.extend([node,member])
            for i in range(count-1):
                label=f'links{i:02}'
                lines.append(f'  {node_ids[i]} --> {node_ids[i+1]} : {label}')
                labels.append(label)
            result.append(make('class-'+suffix,'classDiagram',lines,labels))

            lines=['stateDiagram-v2',f'  direction {direction}']
            labels=[]
            for i in range(count):
                label=f'確認S{i:02}'
                lines.append(f'  state "{label}" as S{i:02}')
                labels.append(label)
            lines.append('  [*] --> S00')
            for i in range(count-1):
                label=f'遷移T{i:02}'
                lines.append(f'  S{i:02} --> S{i+1:02}: {label}')
                labels.append(label)
            lines.append(f'  S{count-1:02} --> [*]')
            result.append(make('state-'+suffix,'stateDiagram-v2',lines,labels))

            lines=['erDiagram',f'  direction {direction}']
            labels=[]
            for i in range(count):
                node=f'ENTITY{i:02}'
                field=f'field{i:02}'
                lines.extend([f'  {node} {{',f'    int {field} PK','  }'])
                labels.extend([node,field])
            for i in range(count-1):
                label=f'owns{i:02}'
                lines.append(f'  ENTITY{i:02} ||--o{{ ENTITY{i+1:02} : {label}')
                labels.append(label)
            result.append(make('er-'+suffix,'erDiagram',lines,labels))

            lines=['sequenceDiagram']
            labels=[]
            for i in range(count):
                label=(f'担当P{i:02}' if not wide else f'処理結果を確認する担当P{i:02}')
                lines.append(f'  participant P{i:02} as {label}')
                labels.append(label)
            for i in range(count-1):
                label=(f'照会M{i:02}' if not wide else f'受付済みの処理状態を照会M{i:02}')
                lines.append(f'  P{i:02}->>P{i+1:02}: {label}')
                labels.append(label)
                label=f'応答R{i:02}'
                lines.append(f'  P{i+1:02}-->>P{i:02}: {label}')
                labels.append(label)
            result.append(make('sequence-'+suffix,'sequenceDiagram',lines,labels))

            lines=['C4Container','  System_Boundary(area,"業務境界B00") {']
            labels=['業務境界B00']
            for i in range(count):
                title=f'処理C{i:02}'
                description=f'入力を検証D{i:02}'
                lines.append(f'    Container(c{i},"{title}","Service","{description}")')
                labels.extend([title,description])
            lines.append('  }')
            for i in range(count-1):
                label=f'依頼R{i:02}'
                lines.append(f'  Rel(c{i},c{i+1},"{label}")')
                labels.append(label)
            lines.append(f'  UpdateLayoutConfig($c4ShapeInRow="{2 if wide else 1}", $c4BoundaryInRow="1")')
            result.append(make('c4-'+suffix,'C4Container',lines,labels))

            lines=['architecture-beta','  group domain(server)[DomainG00]']
            labels=['DomainG00']
            for i in range(count):
                label=f'ServiceA{i:02}'
                lines.append(f'  service s{i}(server)[{label}] in domain')
                labels.append(label)
            for i in range(count-1):
                if wide:
                    lines.append(f'  s{i}:R --> L:s{i+1}')
                else:
                    lines.append(f'  s{i}:B --> T:s{i+1}')
            result.append(make('architecture-'+suffix,'architecture-beta',lines,labels))
    return result


def make(case_id,diagram_type,lines,labels):
    assert len(labels)==len(set(labels)),case_id
    assert not any(a in b for a in labels for b in labels if a != b),case_id
    source='\n'.join(lines)+'\n'
    assert all(label in source for label in labels),case_id
    return dict(id=case_id,type=diagram_type,source=source,labels=labels)


def failures(result):
    issues=[]
    if not result['sourcePreserved']:
        issues.append('source-changed')
    if not result['ok']:
        issues.extend(d['code'] for d in result['diagnostics'])
        return issues or ['render-failed']
    for key in ('missing','outside','broken'):
        if result[key]:
            issues.append(key)
    if not result['fits']:
        issues.append('paper-does-not-fit')
    if result['minPt'] < 7.5 - 0.001:
        issues.append('text-below-7.5pt')
    issues.extend(d['code'] for d in result['diagnostics'])
    return issues


def run(browser,output,dist,strict):
    corpus=cases()
    rows=[]
    network=[]
    errors=[]
    source_dir=output.parent/'generated-inputs'
    source_dir.mkdir(parents=True,exist_ok=True)
    for offset in range(0,len(corpus),6):
        with browser_session(engine=browser,strict=strict) as (ctx,env,requests),clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
            page.on('pageerror',lambda e:errors.append(str(e)))
            for case in corpus[offset:offset+6]:
                source=case['source']
                (source_dir/(case['id']+'.mmd')).write_text(source)
                row={k:v for k,v in case.items() if k!='source'}
                row['sourceSHA256']=sha256(source.encode()).hexdigest()
                row['papers']={}
                for paper in ('A4','A5'):
                    result=page.evaluate(RENDER,dict(source=source,anchors=case['labels'],paper=paper,artwork=False,mode='proof',theme='sumikei'))
                    result['issues']=failures(result)
                    if not result['ok']:
                        inspection=page.evaluate(RENDER,dict(source=source,anchors=case['labels'],paper=paper,artwork=False,mode='view',theme='sumikei'))
                        result['overflowInspection']=inspection
                        if inspection['ok']:
                            result['issues'].extend(key for key in ('missing','outside','broken') if inspection[key])
                        else:
                            result['issues'].append('label-inspection-unavailable')
                    row['papers'][paper]=result
                rows.append(row)
            network.extend(requests)
        print(browser,len(rows),'/',len(corpus),flush=True)
    failed=[{'id':row['id'],'paper':paper,'issues':r['issues']} for row in rows for paper,r in row['papers'].items() if r['issues']]
    record = {
        'browser': env,
        'strictEnvironment': strict,
        'coreSHA256': sha256((dist / 'zugumi.js').read_bytes()).hexdigest(),
        'labelAssertionsPlanned': sum(len(row['labels']) * 2 for row in rows),
        'labelAssertionsRun': sum(
            len(row['labels'])
            for row in rows
            for result in row['papers'].values()
            if result['ok'] or result.get('overflowInspection', {}).get('ok')
        ),
        'cases': rows,
        'externalRequests': network,
        'pageErrors': errors,
        'failures': failed,
        'passed': not (failed or network or errors),
    }
    write_json(output,record)
    print(json.dumps({
        'documents': len(rows),
        'outputs': len(rows) * 2,
        'labelAssertions': record['labelAssertionsRun'],
        'failedOutputs': len(failed),
        'issues': dict(Counter(issue for item in failed for issue in item['issues'])),
    }, ensure_ascii=False))
    return record['passed']


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',default='chromium',choices=['chromium','webkit'])
    parser.add_argument('--dist',default=ROOT/'dist',type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--strict-environment',action='store_true')
    args=parser.parse_args()
    raise SystemExit(0 if run(args.browser,args.output,args.dist,args.strict_environment) else 1)
