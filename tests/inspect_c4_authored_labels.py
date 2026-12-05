"""An authored C4 caption position must not freeze unrelated automatic captions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_c4_caption_groups import MEASURE, same_caption_geometry


def sources():
    folder=ROOT/'fixtures/c4-refinement-cases'
    return {row['id']:{**row,'source':(folder/(row['id']+'.mmd')).read_text()}
            for row in json.loads((folder/'manifest.json').read_text())['cases']}


def run(a):
    records={};a.output.mkdir(parents=True,exist_ok=True)
    with browser_session(engine=a.browser,strict=True) as(ctx,env,network):
        for phase,dist in [('before',a.previous_dist),('after',a.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                for name,spec in sources().items():
                    source=spec['source']
                    for paper in ('A4','A5'):
                        for fit in ('auto','fixed'):
                            key=f'{name}-{paper}-{fit}'
                            row=page.evaluate(MEASURE,dict(source=source,paper=paper,fit=fit));svg=row.pop('svg')
                            row['sourceSHA256']=sha256(source.encode()).hexdigest()
                            path=a.output/(key+'-'+phase+'-'+a.browser+'.svg');path.write_text(svg)
                            row.update(svgFile=path.name,svgSHA256=sha256(svg.encode()).hexdigest())
                            records.setdefault(key,{})[phase]=row
                            if phase=='after':
                                old=records[key]['before']
                                assert row['sourcePreserved'] and row['text']==old['text']
                                assert row['shapes']==old['shapes'] and row['markers']==old['markers']
                                assert [g['owners'] for g in row['groups']]==[g['owners'] for g in old['groups']]
                                if fit=='fixed':assert same_caption_geometry(old,row),(key,'fixed geometry')
                                else:
                                    unlocked=[g for i,g in enumerate(row['groups']) if i not in spec['lockedRelations']]
                                    assert all(c['contacts']==0 for g in unlocked for c in g['captions']),(key,'unrelated captions remain on boxes')
                                    assert row['fits'] and row['native']['smallestTextPt']>=8-.001
                                    if paper=='A4':
                                        for i in spec['lockedRelations']:
                                            assert same_caption_geometry({'groups':[old['groups'][i]]},{'groups':[row['groups'][i]]}),(key,'authored caption position')
                                    for g in unlocked:
                                        for c in g['captions']:
                                            if c['text']=='検索を実行':assert any('検索' in line for line in c['lines']),(key,'Japanese word split')
                                    if a.artwork:page.locator('svg').screenshot(path=path.with_suffix('.png'))
        assert not network
    write_json(a.output/f'authored-labels-{a.browser}.json',dict(environment=env,coreSHA256=sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(),beforeSHA256=sha256((a.previous_dist/'zugumi.js').read_bytes()).hexdigest(),cases=records,externalRequests=network))
    print(a.browser,len(records),'C4 authored/automatic caption conditions passed')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
    p.add_argument('--dist',type=Path,default=ROOT/'dist')
    p.add_argument('--previous-dist',type=Path,required=True)
    p.add_argument('--output',type=Path,default=ROOT/'evidence/rc18/c4')
    p.add_argument('--artwork',action='store_true')
    run(p.parse_args())
