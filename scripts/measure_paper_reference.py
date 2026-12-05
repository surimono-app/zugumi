"""Measure RC13's equivalent Mermaid bodies without the newly introduced orientation option.

Both authored and transformed source hashes are recorded. The only permitted
change is removal of a complete `%% zugumi: orientation=auto` comment line;
Mermaid declarations, labels, relationships and explicit directions stay intact.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_development_print import RENDER, documents


def without_orientation(source):
    return re.sub(r"(?m)^[ \t]*%% zugumi: orientation=auto[ \t]*\n", "", source)


def run(browser, dist, output):
    selected = [doc for doc in documents() if doc['path'].startswith('fixtures/paper-cases/')]
    input_dir = output.parent / 'reference-inputs'
    input_dir.mkdir(parents=True, exist_ok=True)
    rows, network, errors = [], [], []
    for offset in range(0, len(selected), 8):
        with browser_session(engine=browser, strict=True) as (ctx, env, requests), clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
            page.on('pageerror', lambda error: errors.append(str(error)))
            for doc in selected[offset:offset+8]:
                source = (ROOT / doc['path']).read_text()
                reference = without_orientation(source)
                path = input_dir / (doc['id'] + '.mmd')
                path.write_text(reference)
                row = {**doc, 'sourceSHA256': sha256(source.encode()).hexdigest(),
                       'referenceSourceSHA256': sha256(reference.encode()).hexdigest(),
                       'referenceSourcePath': path.relative_to(ROOT).as_posix(),
                       'transformation': 'remove-new-orientation-comment' if reference != source else 'unchanged',
                       'papers': {}}
                for paper in ('A4', 'A5'):
                    row['papers'][paper] = page.evaluate(RENDER, dict(source=reference, paper=paper, anchors=doc['anchors'], artwork=False, mode='proof', theme='sumikei'))
                rows.append(row)
            network.extend(requests)
        print(browser, 'reference', len(rows), '/', len(selected), flush=True)
    record = {'version': json.loads((dist.parent / 'package.json').read_text())['version'],
              'coreSHA256': sha256((dist/'zugumi.js').read_bytes()).hexdigest(),
              'browser': env, 'strictEnvironment': True, 'mode': 'proof',
              'transformationRule': 'remove whole comment lines matching ^[ \\t]*%% zugumi: orientation=auto[ \\t]*$',
              'externalRequests': network, 'pageErrors': errors, 'cases': rows}
    write_json(output, record)
    failures = [{'id': row['id'], 'paper': paper, 'codes': [d['code'] for d in item['diagnostics']]}
                for row in rows for paper, item in row['papers'].items() if not item['ok']]
    print(json.dumps({'outputs': len(rows)*2, 'failures': failures}, ensure_ascii=False), flush=True)
    return record


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    p.add_argument('--dist', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    a=p.parse_args()
    run(a.browser, a.dist.resolve(), a.output.resolve())
