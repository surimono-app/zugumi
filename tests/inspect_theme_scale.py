"""Check print-font and host-scale contracts across the seven built-in themes."""

import argparse
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_development_print import RENDER, documents

MEASURE = RENDER.replace("paper:Zugumi.paperPreset(a.paper)", "paper:{...Zugumi.paperPreset(a.paper),plannedScale:a.scale}, minFontSizePt:8")
MEASURE = MEASURE.replace("profile:r.nativeLayout??null", "fontFamilies:[...new Set(nodes.map(n=>getComputedStyle(n).fontFamily))],profile:r.nativeLayout??null")
THEMES = ('sumikei','shoseki','chohyo','aizuri','wakaba','benigara','senmei')


def selected_documents():
    ids = {'ports-adapters','class-readable-accounting','er-readable-payment','c4-readable-auth','c4-readable-regions','sequence-readable-eight-handoff'}
    rows = documents()
    selected = [row for row in rows if row['id'] in ids]
    # Use the first declared source of each new chart family; the entire data
    # fixture set is checked independently by inspect_chart_formats.
    selected_types = set()
    for row in rows:
        if row['path'].startswith('fixtures/chart-cases/') and row['type'] not in selected_types:
            selected.append(row)
            selected_types.add(row['type'])
    if len(selected) != 12:
        raise ValueError(f'Expected six regression sources and six chart families, got {[r["id"] for r in selected]}')
    return selected


def run(args):
    cases = selected_documents()
    records = {}; failures = []; errors = []
    with browser_session(engine=args.browser,strict=True) as (ctx,env,network):
        for version,dist in [('before',args.previous_dist),('after',args.dist)]:
            with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                page.on('pageerror',lambda error: errors.append(str(error)))
                for doc in cases:
                    if version=='before' and doc['path'].startswith('fixtures/chart-cases/'):
                        continue
                    source=(ROOT/doc['path']).read_text()
                    for theme in THEMES:
                        for scale in (1,1.25):
                            key=f'{doc["id"]}-{theme}-{scale}'
                            row=page.evaluate(MEASURE,dict(source=source,anchors=doc['anchors'],paper='A5',theme=theme,scale=scale,mode='view',artwork=False))
                            records.setdefault(key,{})[version]=row
                            if version!='after':continue
                            if not row['ok'] or not row['sourcePreserved']:
                                failures.append([key,'render/source',row]);continue
                            for field in ('missing','outside','broken'):
                                if row[field]:failures.append([key,field,row[field]])
                            if row['minPt'] < 8-.01:failures.append([key,'minimum font',row['minPt']])
                            if any('Noto Sans CJK JP' not in font and 'Noto Serif CJK JP' not in font for font in row['fontFamilies']):
                                failures.append([key,'unregistered Japanese face',row['fontFamilies']])
                            for axis in ('Width','Height'):
                                if abs(row[axis.lower()+'Pt']-row['reported'+axis+'Pt'])>.06:
                                    failures.append([key,'physical '+axis])
                            before=records[key].get('before')
                            if before and before.get('fits') and not row['fits']:
                                failures.append([key,'new paper limit'])
                            unexpected={d['code'] for d in row['diagnostics']}-{'paper.overflow'}
                            if unexpected:failures.append([key,'diagnostics',sorted(unexpected)])
    if errors or network:failures.append(['environment',errors,network])
    write_json(args.output/f'theme-scale-{args.browser}.json',dict(browser=env,strictEnvironment=True,
        coreSHA256=sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),beforeSHA256=sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest(),
        sourceSHA256={r['id']:sha256((ROOT/r['path']).read_bytes()).hexdigest() for r in cases},themes=list(THEMES),scales=[1,1.25],
        cases=records,pageErrors=errors,externalRequests=network,failures=failures))
    assert not failures,failures
    print(args.browser,len(records),'theme/host-scale conditions passed')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--browser',choices=('chromium','webkit'),default='chromium')
    p.add_argument('--dist',type=Path,default=ROOT/'dist')
    p.add_argument('--previous-dist',type=Path,required=True)
    p.add_argument('--output',type=Path,default=ROOT/'evidence/rc15/themes')
    run(p.parse_args())
