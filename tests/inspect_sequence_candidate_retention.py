"""Retain established sequence candidates when an optional repair is declined.

These catalogue manuscripts cover actor/Note syntax outside the additional
source-bound ink audit, existing message contacts in narrow native profiles,
and a standard-size caption repair which must not suppress larger type.
The complete development catalogue remains the release-wide acceptance gate.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_inline_activation import PROVIDER, SVG_EVENTS, compare
from inspect_sequence_page_height import BASELINE_CORE, check_role_preservation
from inspect_sequence_participant_wrap import capture


MANUSCRIPTS = {
    'native-twelve-fragments': 'fixtures/native-refinement-cases/native-twelve-fragments.mmd',
    'seq-critical-ten': 'fixtures/sequence-refinement-cases/seq-critical-ten.mmd',
    'seq-fragment-twelve': 'fixtures/sequence-refinement-cases/seq-fragment-twelve.mmd',
    'seq-human-eight': 'fixtures/sequence-refinement-cases/seq-human-eight.mmd',
    'seq-notes-ten': 'fixtures/sequence-refinement-cases/seq-notes-ten.mmd',
    'seq-par-break-five': 'fixtures/sequence-typography-cases/seq-par-break-five.mmd',
    'seq-recovery-par-short': 'fixtures/sequence-recovery-cases/seq-recovery-par-short.mmd',
    'sequence-parallel-cache': 'fixtures/quality-cases/sequence-parallel-cache.mmd',
    'sequence-timeout-loop': 'fixtures/quality-cases/sequence-timeout-loop.mmd',
}


INSTALL_COUNTS = r'''() => {
 const originalRender=mermaid.render, originalParse=mermaid.parse;
 const state={render:0,parse:0};
 mermaid.render=async function(...args){state.render++;return originalRender.apply(this,args)};
 mermaid.parse=async function(...args){state.parse++;return originalParse.apply(this,args)};
 window.candidateRetentionCalls=()=>{
  mermaid.render=originalRender;mermaid.parse=originalParse;
  return {render:state.render,parse:state.parse};
 };
}'''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(args):
    if args.output.exists():
        raise ValueError('Use a fresh output directory for candidate retention')
    if digest(args.previous_dist / 'zugumi.js') != BASELINE_CORE:
        raise ValueError('Candidate retention requires the exact final RC35 baseline')
    identities = dict(coreSHA256=digest(args.dist / 'zugumi.js'), beforeSHA256=BASELINE_CORE,
                      producerSHA256=digest(Path(__file__)))
    args.output.mkdir(parents=True)
    (args.output / 'svg').mkdir()
    records, errors, failures = {}, [], []
    with tempfile.TemporaryDirectory(prefix='zugumi-sequence-candidate-retention-') as temporary:
        temporary = Path(temporary)
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_native_readability.ts'),
                        '--target', 'browser', '--outfile', str(temporary / 'audit.js')],
                       check=True, capture_output=True)
        (temporary / 'host.html').write_text('<!doctype html><meta charset="utf-8"><script src="audit.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (context, environment, network):
            saved = context.new_page()
            saved.goto((temporary / 'host.html').as_uri())
            saved.on('pageerror', lambda error: errors.append(str(error)))
            for phase, dist in (('before', args.previous_dist), ('after', args.dist)):
                with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    for name, source_file in MANUSCRIPTS.items():
                        source = (ROOT / source_file).read_text()
                        for paper in ('A4', 'A5'):
                            key = name + '-' + paper
                            page.evaluate(INSTALL_COUNTS)
                            row, _ = capture(page, saved, source, paper, 'auto', 'sumikei', 1,
                                dict(minFontSizePt=8), args.output / 'svg' / f'{key}-{phase}.svg', args.output)
                            row['providerCalls'] = page.evaluate('candidateRetentionCalls()')
                            row['providerEvents'] = page.evaluate(PROVIDER, source)
                            row['svgEvents'] = page.evaluate(SVG_EVENTS)
                            image = args.output / f'{key}-{phase}.png'
                            page.locator('svg').screenshot(path=str(image))
                            row.update(pngFile=image.name, pngSHA256=digest(image))
                            pair = records.setdefault(key, dict(source=source, sourceFile=source_file,
                                sourceSHA256=sha256(source.encode()).hexdigest(),
                                request=dict(paper=paper, marginMm=15, paperFit='auto', theme='sumikei',
                                             plannedScale=1, minFontSizePt=8)))
                            pair[phase] = row
                            if phase == 'after':
                                try:
                                    compare(pair, key, args.output)
                                    check_role_preservation(pair, key)
                                    assert row['fits'] and not row['diagnostics'], (key, 'A previously clean candidate no longer fits')
                                    native = row['native']
                                    assert native['considered'] == len(native['trials']) == row['providerCalls']['render'], (key, 'Candidate render count is not complete')
                                    assert native['considered'] <= 5, (key, 'Established native render budget increased')
                                    assert row['providerCalls']['parse'] == pair['before']['providerCalls']['parse'], (key, 'Recovery parsed the source again')
                                except (AssertionError, ValueError) as error:
                                    failures.append([key, str(error)])
            if errors or network:
                failures.append(['browser environment', errors, network])
            if digest(args.dist / 'zugumi.js') != identities['coreSHA256'] or digest(args.previous_dist / 'zugumi.js') != BASELINE_CORE:
                failures.append(['Distribution changed during candidate-retention inspection'])
            if digest(Path(__file__)) != identities['producerSHA256']:
                failures.append(['Candidate-retention producer changed during inspection'])
            receipt = dict(kind='sequence-candidate-retention', passed=not failures, environment=environment,
                **identities, cases=records, externalRequests=network, pageErrors=errors, failures=failures)
            write_json(args.output / f'sequence-candidate-retention-{args.browser}.json', receipt)
    print(args.browser, len(records), 'candidate-retention conditions;', len(failures), 'failures', flush=True)
    if failures:
        raise AssertionError(json.dumps(failures, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args())
