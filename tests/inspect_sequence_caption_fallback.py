"""Reject a display-heading candidate when its temporary rows cannot be removed."""

import argparse
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_density import MEASURE
from inspect_native_refinements import EXTRA
from inspect_sequence_fragments import STRUCTURE
from inspect_sequence_typography import CONTROLS


def run(args):
    source = (ROOT / 'fixtures/sequence-caption-cases/seq-caption-par-eight.mmd').read_text().replace(
        'AuthenticationService', 'AuthenticationAuthorizationService')
    records, errors = {}, []
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
        for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                row = page.evaluate(MEASURE, dict(source=source, paper='A5'))
                row.update(page.evaluate(EXTRA))
                row.update(page.evaluate(STRUCTURE))
                row.update(page.evaluate(CONTROLS))
                svg = row.pop('svg')
                path = args.output.with_name(f'caption-fallback-{phase}-{args.browser}.svg')
                path.write_text(svg)
                row.update(sourceSHA256=sha256(source.encode()).hexdigest(), svgFile=path.name, svgSHA256=sha256(svg.encode()).hexdigest())
                records[phase] = row
        assert not errors and not network, (errors, network)
    before, after = records['before'], records['after']
    assert after['sourcePreserved'] and not after['blankRows']
    for field in ('text', 'messages', 'actors', 'fragments', 'activations', 'actorNames'):
        assert before[field] == after[field], field
    assert not before['fits'] or after['fits'], 'fit regression'
    assert after['minPaintPt'] >= before['minPaintPt'] - .1 and after['minPaintPt'] >= 8 - .001
    trial = next(row for row in after['native']['trials'] if row['strategy'] == 'sequence-fragments')
    assert trial['rendered'] and not trial['selected'], 'unsafe candidate selected'
    assert 'wordSplits' not in trial, 'incomplete temporary rows reported as fully matched'
    write_json(args.output, dict(environment=environment, coreSHA256=sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest(), beforeSHA256=sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest(), source=source, sourceSHA256=sha256(source.encode()).hexdigest(), records=records, pageErrors=errors, externalRequests=network))
    print(args.browser, 'crowded condition candidate rejected; source, semantics, font floor and visible rows preserved')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc20/sequence/caption-fallback-chromium.json')
    run(parser.parse_args())
