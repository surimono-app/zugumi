"""Keep sequence search pruning within a provable font-size ceiling.

Compare current output with the actual RC25 bundle. Inline Mermaid directives
are accepted by the established parser, so their font overrides retain the old
search. Ordinary themes and planned scales must keep final SVG geometry/text.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from benchmark_typography import MEASURE as BASE_MEASURE
from browser_env import ROOT, browser_session, clean_consumer, write_json
from verify_rc24 import canonical_svg_signature

MEASURE = BASE_MEASURE.replace(
    'async source => {', 'async ({source,sizes,plannedScale,seed}) => {',
).replace(
    'let calls=0;', 'if(seed)underlying.initialize(seed);let calls=0;',
).replace(
    "theme:api.builtinThemes.sumikei,paper:api.paperPreset('A5'),",
    "theme:sizes?{...api.builtinThemes.sumikei,sizes:{...api.builtinThemes.sumikei.sizes,...sizes}}:api.builtinThemes.sumikei,"
    "paper:{...api.paperPreset('A5'),plannedScale},",
).replace('trials:native?.trials};', 'trials:native?.trials,svg:result.svg,hostConfig:seed?underlying.mermaidAPI.getSiteConfig():null};')
SOURCE_PATH = 'fixtures/sequence-typography-cases/seq-opt-two-short.mmd'


def cases():
    source = (ROOT / SOURCE_PATH).read_text()
    small = '%%{init: {"fontSize":16}}%%'
    large = '%%{init: {"fontSize":32,"sequence":{"actorFontSize":32,"messageFontSize":32,"noteFontSize":32},"themeVariables":{"fontSize":"32px"}}}%%'
    rows = [dict(id='ordinary', source=source, plannedScale=1, kind='ordinary')]
    for label, directive in (('default', small), ('large', large)):
        for position, changed in (
            ('header', source.replace('sequenceDiagram', 'sequenceDiagram ' + directive, 1)),
            ('comment', '%% author note ' + directive + '\n' + source),
            ('end', source.rstrip() + ' ' + directive + '\n'),
        ):
            rows.append(dict(id='inline-' + label + '-' + position,
                             source=changed, plannedScale=1, kind='inline'))
    rows.extend([
        dict(id='directive-prefix-refused', source=large + '\n' + source,
             plannedScale=1, kind='refused'),
        dict(id='frontmatter-refused', source='---\nconfig:\n  fontSize: 32\n---\n' + source,
             plannedScale=1, kind='refused'),
    ])
    for scale in (0.5, 1.25, 2):
        rows.append(dict(id='planned-scale-' + str(scale), source=source,
                         plannedScale=scale, kind='scale'))
    for scale in (0.5, 1, 2):
        rows.append(dict(id='large-theme-scale-' + str(scale), source=source,
                         plannedScale=scale, kind='diagnosed' if scale == 0.5 else 'theme',
                         sizes=dict(nodePt=18, edgePt=16, groupPt=22)))
    seed = dict(fontSize=48, sequence=dict(actorFontSize=48, messageFontSize=48),
                themeCSS='text{font-size:48px!important}')
    rows.extend([
        dict(id='host-config-restored', source=source, plannedScale=1, kind='host', seed=seed),
        dict(id='host-config-large-theme', source=source, plannedScale=1.25,
             kind='host', seed=seed, sizes=dict(nodePt=18, edgePt=16, groupPt=22)),
    ])
    return rows


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    svg_dir = args.output / 'search-controls' / args.browser
    svg_dir.mkdir(parents=True, exist_ok=True)
    corpus = cases()
    inputs = {'before': args.previous_dist / 'zugumi.js', 'after': args.dist / 'zugumi.js'}
    hashes = {phase: sha256(path.read_bytes()).hexdigest() for phase, path in inputs.items()}
    records, errors, failures = {}, [], []
    with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
        for phase, dist in (('before', args.previous_dist), ('after', args.dist)):
            with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                for case in corpus:
                    request = {key: case.get(key) for key in ('source', 'sizes', 'plannedScale', 'seed')}
                    row = page.evaluate(MEASURE, request)
                    svg = row.pop('svg', None)
                    if svg is not None:
                        path = svg_dir / (case['id'] + '-' + phase + '.svg')
                        path.write_text(svg)
                        row.update(svgFile=path.relative_to(args.output).as_posix(),
                                   svgSHA256=sha256(path.read_bytes()).hexdigest(),
                                   canonicalSHA256=sha256(json.dumps(canonical_svg_signature(svg),
                                       ensure_ascii=False, separators=(',', ':')).encode()).hexdigest())
                    records.setdefault(case['id'], dict(request=request, kind=case['kind'],
                        sourceSHA256=sha256(case['source'].encode()).hexdigest()))[phase] = row
        for name, pair in records.items():
            before, after = pair['before'], pair['after']
            for field in ('ok', 'diagnostics', 'sourcePreserved'):
                if before[field] != after[field]: failures.append([name, field])
            if not after['sourcePreserved']: failures.append([name, 'source'])
            if pair['kind'] == 'refused':
                if before['ok'] or after['ok'] or before['renderCalls'] or after['renderCalls']:
                    failures.append([name, 'existing-refusal'])
                continue
            if pair['kind'] == 'diagnosed':
                if before['ok'] or after['ok'] or before['renderCalls'] != 4 or after['renderCalls'] != 4 or not any(d['code'] == 'paper.below-minimum' for d in after['diagnostics']):
                    failures.append([name, 'existing-paper-diagnosis'])
                continue
            if not before['ok'] or not after['ok']:
                failures.append([name, 'render']); continue
            for field in ('canonicalSHA256', 'dimensions', 'smallestTextPt', 'profile', 'textInventory', 'fits'):
                if before[field] != after[field]: failures.append([name, field])
            if after['renderCalls'] != after['considered'] or not 1 <= after['renderCalls'] <= 4:
                failures.append([name, 'candidate-bound'])
            if pair['kind'] == 'host':
                for phase in ('before', 'after'):
                    restored = pair[phase].get('hostConfig', {})
                    seed = pair['request']['seed']
                    if restored.get('fontSize') != seed['fontSize'] or restored.get('themeCSS') != seed['themeCSS'] or any(restored.get('sequence', {}).get(k) != v for k, v in seed['sequence'].items()):
                        failures.append([name, phase, 'host-configuration'])
            if pair['kind'] == 'inline':
                if before['renderCalls'] != after['renderCalls'] or before['trials'] != after['trials']:
                    failures.append([name, 'override-search-preserved'])
            elif after['renderCalls'] > before['renderCalls']:
                failures.append([name, 'increased-search'])
            if pair['kind'] == 'ordinary' and (before['renderCalls'] != 3 or after['renderCalls'] != 1):
                failures.append([name, 'ordinary-pruning'])
    for phase in ('before', 'after'):
        if records['host-config-restored'][phase].get('canonicalSHA256') != records['ordinary'][phase].get('canonicalSHA256'):
            failures.append(['host-config-restored', phase, 'host-font-leaked'])
    if network or errors: failures.append(['environment', network, errors])
    if hashes != {phase: sha256(path.read_bytes()).hexdigest() for phase, path in inputs.items()}:
        failures.append(['bundle-changed'])
    receipt = dict(version=json.loads((ROOT / 'package.json').read_text())['version'],
        environment=environment, beforeSHA256=hashes['before'], coreSHA256=hashes['after'],
        producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
        measurementSHA256=sha256(MEASURE.encode()).hexdigest(),
        modulesSHA256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in
            ('scripts/benchmark_typography.py', 'scripts/browser_env.py', 'scripts/verify_rc24.py')},
        sourcePath=SOURCE_PATH, sourceSHA256=sha256((ROOT / SOURCE_PATH).read_bytes()).hexdigest(),
        cases=records, externalRequests=network, pageErrors=errors, failures=failures)
    write_json(args.output / ('sequence-search-controls-' + args.browser + '.json'), receipt)
    assert not failures, failures
    print(args.browser, len(records), 'sequence search controls passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=('chromium', 'webkit'), default='chromium')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--previous-dist', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc26')
    run(parser.parse_args())
