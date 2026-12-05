"""Interleave complete renders of the same A5 manuscripts in one browser."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
from zipfile import ZipFile
from browser_env import ROOT,browser_session,clean_consumer,write_json
from inspect_page_fit import ARCHIVE,CATALOG,MEASURE,theme_input
from math import ceil

CASES=["fold-short-TB","examples-field","fold-fork-LR","long-framed-sections-RL-28","long-shortcuts-TB-28","long-parallel-review-LR-28","long-review-loops-TB-20","fold-nested-RL"]
def percentiles(seq):
    values=sorted(seq)
    return {"medianMs":round(median(values),2),"p95Ms":values[ceil(.95*len(values))-1],"maxMs":values[-1]}

def benchmark(engine,previous,current,out,rounds):
    docs={r['id']:r for r in json.loads(CATALOG.read_text())}
    samples=[]
    with ZipFile(ARCHIVE) as z,browser_session(engine=engine) as (ctx,env,network),clean_consumer(ctx,dist=previous,with_beautiful=False) as old,clean_consumer(ctx,dist=current,with_beautiful=False) as fresh:
        for i in range(rounds+1):
            for j,name in enumerate(CASES):
                doc=docs[name];src=z.read(doc["file"].removeprefix("manuscripts/")).decode()
                pages=[("rc9",old,"fixed"),("fixed",fresh,"fixed"),("auto",fresh,"auto")]
                start=(i+j)%3;pages=pages[start:]+pages[:start]
                for version,page,fit in pages:
                    data=page.evaluate(MEASURE,dict(source=src,theme=theme_input(doc['theme']),paper="A5",mode="auto",fit=fit))
                    assert data["ok"],data
                    if i: samples.append(dict(id=name,mode=version,ms=data["elapsedMs"],fits=data["fits"],candidates=(data["quality"] or {}).get("candidates")))
        assert not network
    agg={name:{mode:percentiles([x["ms"] for x in samples if (name=="all" or x["id"]==name) and x["mode"]==mode]) for mode in ("rc9","fixed","auto")} for name in [*CASES,"all"]}
    write_json(out,dict(browser=engine,rounds=rounds,warmup=1,coreSHA256=hashlib.sha256((current/"zugumi.js").read_bytes()).hexdigest(),previousSHA256=hashlib.sha256((previous/"zugumi.js").read_bytes()).hexdigest(),environment=env,samples=samples,summary=agg))
    print(agg["all"])
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--browser",required=True);p.add_argument("--previous-dist",type=Path,required=True);p.add_argument("--dist",type=Path,default=ROOT/"dist");p.add_argument("--output",type=Path,required=True);p.add_argument("--rounds",type=int,default=5);a=p.parse_args();benchmark(a.browser,a.previous_dist,a.dist,a.output,a.rounds)
