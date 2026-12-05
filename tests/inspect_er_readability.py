"""Compare readable ER descriptions with the previous released core on real SVGs."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_orientation_routes import MEASURE

COMMENTS = r"""() => [...document.querySelectorAll('g.label.attribute-comment')].map(label => {
 const text=label.querySelector('text');
 if(!text)return null;
 const rows=[...text.querySelectorAll(':scope > tspan.row')].map(row => ({
  text:row.textContent, width:row.getBBox().width, height:row.getBBox().height
 }));
 const node=label.closest('g.node');
 const box=node.querySelector(':scope > g.outer-path').getBBox();
 return {entity:node.querySelector('g.label.name').textContent.replace(/\s+/gu,''),
  text:text.textContent.replace(/\s+/gu,''),rows,entityWidth:box.width,entityHeight:box.height};
}).filter(Boolean)"""


def sources():
    branch=(ROOT / 'fixtures/paper-cases/er-comment-direction.mmd').read_text()
    long=(ROOT / 'fixtures/quality-cases/er-long-comments.mmd').read_text()
    single="""erDiagram
 direction TB
 PAYMENT {
  string paymentAttemptIdentifier PK "決済を再照会するための受付番号"
  datetime authorizedAt "決済事業者で承認が完了した日時"
  decimal authorizedAmount "商品金額と配送料を合算して承認した金額"
 }
"""
    chain="""erDiagram
 direction TB
 ACCOUNT ||--o{ TRANSACTION : records
 TRANSACTION ||--o{ RECONCILIATION : reconciles
 ACCOUNT {
  string accountIdentifier PK "取引を集約するために使用する口座の識別子"
  string accountHolderName "入金先を確認する際に表示する口座名義人の名前"
 }
 TRANSACTION {
  string transactionIdentifier PK "外部へ通知するための取引の識別子"
  datetime submittedAt "依頼元から取引を受け付けた日時"
 }
 RECONCILIATION {
  string reconciliationIdentifier PK "照合記録を再取得するための識別子"
 }
"""
    mixed="""erDiagram
 direction TB
 SOURCE ||--o{ RESULT : produces
 SOURCE[参照元] {
  string id PK "Batch source identifier used for matching requests"
  string note "送信元を識別するための API client name と説明"
 }
 RESULT[照合結果] {
  string id PK "Result of the confirmed matching operation"
  string reason "再確認が必要な場合の理由を日本語で保持する"
 }
"""
    explicit=single.replace('"決済を再照会するための受付番号"', '"決済を再照会する<br/>ための受付番号"')
    table='erDiagram\n direction TB\n AUDIT {\n'+'\n'.join(
       f' string attribute{i} "操作の前後で変更された内容を確認するための属性番号{i}の説明"' for i in range(8))+'\n }\n'
    return {'comment-branch':branch, 'long-comments':long, 'long-comments-rl':long.replace('erDiagram','erDiagram\n direction RL'),
      'single-long':single,'chain-long':chain,'chain-horizontal':chain.replace('direction TB','direction LR'),
      'chain-reverse':chain.replace('direction TB','direction BT'),'mixed-comments':mixed,'authored-breaks':explicit,
      'tall-table':table,'self-relation':single+' PAYMENT ||--o{ PAYMENT : retries\n',
      'cycle':chain+' RECONCILIATION ||--o{ ACCOUNT : returns\n'}


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    records={}; fixed={}; errors=[]
    with browser_session(engine=args.browser,strict=True) as (context, environment, network):
      for version, dist in [('before',args.previous_dist),('after',args.dist)]:
        with clean_consumer(context, dist=dist, with_beautiful=False) as page:
          page.on('pageerror',lambda error:errors.append(str(error)))
          for name,source in sources().items():
            for paper in ['A4','A5']:
              for policy in ['preserve','auto']:
                key=f'{name}-{paper}-{policy}'
                result=page.evaluate(MEASURE,dict(source=source,paper=paper,orientation=policy))
                svg=result.pop('svg',None)
                assert result['ok'] and result['sourcePreserved'] and not result['broken'],(key,version,result)
                result['comments']=page.evaluate(COMMENTS)
                result['extraCommentLines']=sum(max(0,len(comment['rows'])-1) for comment in result['comments'])
                result['sourceSHA256']=hashlib.sha256(source.encode()).hexdigest()
                records.setdefault(key,{})[version]=result
                if version=='after':
                  old=records[key]['before']
                  assert result['text']==old['text'],(key,'text changed')
                  assert result['edges']==old['edges'],(key,'edge changed')
                  assert result['routes']['endpoints']==old['routes']['endpoints'],(key,'endpoint changed')
                  assert len(result['routes']['crossingPairs'])<=len(old['routes']['crossingPairs']),(key,'more crossings')
                  assert len(result['routes']['nodeTraversals'])<=len(old['routes']['nodeTraversals']),(key,'more box traversals')
                  assert result['native']['extraCommentLines']==result['extraCommentLines'],(key,'production comment observation')
                  assert not result['native']['outsideLabels'] and not result['native']['overfullLabels'],(key,'outside/overfull')
                  assert result['native']['overlappingLabels'] == old['native']['overlappingLabels'] or result['native']['overlappingLabels']<old['native']['overlappingLabels'],(key,'overlap regression')
                  if old['fits']: assert result['fits'],(key,'fit regression',result)
                  assert result['native']['considered']<=5,(key,'candidate budget')
                if name in ['comment-branch','single-long','tall-table','chain-long'] and paper=='A5' and policy=='auto':
                  stem=f'{name}-{version}-{args.browser}'
                  (args.output/(stem+'.svg')).write_text(svg)
                  page.locator('svg').screenshot(path=args.output/(stem+'.png'))
          for name in ['single-long','comment-branch']:
            for paper in ['A4','A5']:
              key=f'{name}-{paper}-fixed'
              result=page.evaluate(MEASURE,dict(source=sources()[name],paper=paper,orientation='auto',fit='fixed'))
              result.pop('svg',None)
              assert result['ok'] and result['sourcePreserved'] and not result['broken'],(key,version,result)
              assert result['native']['considered']==1,(key,'fixed candidate count')
              fixed.setdefault(key,{})[version]=result
              if version=='after':
                old=fixed[key]['before']
                for field in ['text','edges','routes','fits','dimensions']:
                  assert result[field]==old[field],(key,field,'fixed output changed')
                assert abs(result['native']['smallestTextPt']-old['native']['smallestTextPt'])<.0001,(key,'fixed text changed')
      assert not errors and not network,(errors,network)
      improved_comments=[key for key,pair in records.items() if pair['after']['extraCommentLines']<pair['before']['extraCommentLines'] and pair['after']['fits']]
      improved_type=[key for key,pair in records.items() if pair['after']['native']['smallestTextPt']>pair['before']['native']['smallestTextPt']+0.15 and pair['after']['fits']]
      improved=sorted(set(improved_comments+improved_type))
      if not args.probe:
        assert 'comment-branch-A5-auto' in improved, improved
        assert any(key.startswith('tall-table-A5') for key in improved),improved
      write_json(args.output/f'er-readability-{args.browser}.json',dict(
        browser=environment[args.browser],environment=environment,coreSHA256=hashlib.sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),
        previousSHA256=hashlib.sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest(),
        cases=records,fixedControls=fixed,improved=improved,improvedComments=improved_comments,improvedTypeSize=improved_type,pageErrors=errors,externalRequests=network))
      print(json.dumps({'browser':args.browser,'cases':len(records),'improved':improved},ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--previous-dist',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'evidence/rc15/er')
    parser.add_argument('--probe',action='store_true')
    run(parser.parse_args())
