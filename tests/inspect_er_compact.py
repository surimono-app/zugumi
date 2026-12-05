"""Keep ER identifiers, keys, comments and crow's feet while fitting narrow tables."""
import argparse,hashlib,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json
from inspect_native_orientation import MEASURE

def run(a):
    a.output.mkdir(parents=True,exist_ok=True)
    source=(ROOT/'fixtures/paper-cases/er-comment-direction.mmd').read_text()
    # RC13 did not understand orientation comments. The reference keeps every
    # Mermaid statement byte-identical, removing only this new host option.
    reference=source.replace(' %% zugumi: orientation=auto\n','')
    long=(ROOT/'fixtures/quality-cases/er-long-comments.mmd').read_text()
    cases={'comment-branch':(source,reference),'long-comments':(long,long),
     'long-comments-rl':(long.replace('erDiagram','erDiagram\n direction RL'),)*2}
    records={};errors=[]
    with browser_session(engine=a.browser,strict=True) as(ctx,env,network):
        for version,dist in [('before',a.previous_dist),('after',a.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as p:
                p.on('pageerror',lambda e:errors.append(str(e)))
                for name,(current,old) in cases.items():
                    for paper in ['A4','A5']:
                        key=name+'-'+paper
                        text=old if version=='before' else current
                        for policy in (['preserve'] if version=='before' else ['preserve','auto']):
                            r=p.evaluate(MEASURE,dict(source=text,paper=paper,orientation=policy));svg=r.pop('svg',None)
                            records.setdefault(key,{})[version+'-'+policy]=r
                            assert r['ok'] and r['sourcePreserved'] and not r['broken'],(key,version,policy,r)
                            if version=='after':
                                baseline=records[key]['before-preserve']
                                assert r['text']==baseline['text'],(key,'text')
                                assert r['edges']==baseline['edges'],(key,'edges')
                                assert r['native']['overlappingLabels']==0 and r['native']['overfullLabels']==0
                                assert r['native']['smallestTextPt']>=8-.001
                                assert r['native']['considered']<=(5 if policy=='auto' else 4)
                                if name=='comment-branch' and policy=='auto':assert r['fits'],(key,r)
                                if baseline['fits']:assert r['fits'],(key,'previously fitting')
                                if policy=='preserve':assert r['native']['sourceDirection']==r['native']['selectedDirection']
                            if name=='comment-branch' and paper=='A5' and (version=='before' or policy=='auto'):
                                stem=f'er-comment-{version}-{a.browser}'
                                (a.output/(stem+'.svg')).write_text(svg)
                                p.locator('svg').screenshot(path=a.output/(stem+'.png'))
        assert not errors and not network,(errors,network)
        write_json(a.output/f'er-compact-{a.browser}.json',dict(browser=env[a.browser],environment=env,
          coreSHA256=hashlib.sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(),
          beforeSHA256=hashlib.sha256((a.previous_dist/'zugumi.js').read_bytes()).hexdigest(),
          sourceSHA256=hashlib.sha256(source.encode()).hexdigest(),referenceSHA256=hashlib.sha256(reference.encode()).hexdigest(),
          referenceTransformation='Remove the single new orientation host comment; preserve all Mermaid statements.',
          cases=records,pageErrors=errors,externalRequests=network))
        print(a.browser,len(records),'ER table cases passed')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=('chromium','webkit'),default='chromium')
    p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True)
    p.add_argument('--output',type=Path,default=ROOT/'evidence/rc14/er');run(p.parse_args())
