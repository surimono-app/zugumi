"""Focused A5 required-theme behavior against the unaccepted RC40 checkpoint."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path('/workspace/scratch/014e45bff3af/zugumi')
sys.path.insert(0, str(ROOT / 'scripts'))
from browser_env import browser_session, clean_consumer, write_json
from verify_rc24 import canonical_svg_signature

OUTPUT = Path('/workspace/scratch/014e45bff3af/results/sequence-required-type-refusal')
BASELINE = Path('/workspace/scratch/3d05207f6543/cycle2/reference-4b/dist')
DISTRIBUTIONS = {'baseline': BASELINE, 'candidate': ROOT / 'dist'}
TARGET = 'fixtures/sequence-caption-cases/seq-caption-critical-six.mmd'
BASELINE_CORE = '0c5542a1f1ebb7113fc74d22f65b8bb2bcad9cda0ca58dd8fb6a300f4f0f62df'
FILES = ('zugumi.js', 'index.js', 'beautiful-1.1.3.js', 'surimono-bridge.js')


def distribution_hashes():
    return {phase: {name: sha256((directory / name).read_bytes()).hexdigest() for name in FILES}
            for phase, directory in DISTRIBUTIONS.items()}


def run():
    (OUTPUT / 'svg').mkdir(parents=True, exist_ok=True)
    initial = distribution_hashes()
    assert initial['baseline']['zugumi.js'] == BASELINE_CORE
    source = (ROOT / TARGET).read_text()
    frozen_inputs = {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in
                     (TARGET, 'scripts/browser_env.py', 'scripts/browser-lock.json',
                      'comparison/vendor/mermaid-12.2.0.min.js')}
    report = dict(kind='sequence-required-type-refusal', scope='Focused supplemental comparison; not complete acceptance.',
                  createdAt=datetime.now(timezone.utc).isoformat(),
                  sourceFile=TARGET, sourceSHA256=sha256(source.encode()).hexdigest(),
                  baselineSourceCommit='4b1ca871fca5d8a34eb637a7e1d45376a435ac37',
                  baselineRole='unaccepted-checkpoint', distributionSHA256=initial,
                  inputSHA256=frozen_inputs, scriptSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  casesPerEngine=6, engines={}, failures=[])
    for engine in ('chromium', 'webkit'):
        rows, errors, failures = {}, [], []
        with browser_session(strict=True, engine=engine) as (context, environment, network):
            for phase, dist in DISTRIBUTIONS.items():
                rows[phase] = {}
                with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    for points in (9, 10, 12):
                        row = page.evaluate('''async ({source, points}) => {
                            const result = await Zugumi.renderDiagram({
                                source, mermaid, engine:'print', mode:'view', allowOverflow:true,
                                paperFit:'auto', paper:Zugumi.paperPreset('A5',15,1),
                                availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP'],
                                theme:{schemaVersion:1,id:'critical-frame-protected',version:'1',
                                       sizes:{groupPt:points},requiredProperties:['sizes.groupPt']}
                            });
                            return {ok:result.ok, diagnostics:result.diagnostics,
                                    runtimeVersion:Zugumi.version,
                                    smallestTextPt:result.nativeLayout?.smallestTextPt ?? null,
                                    hasSVG:typeof result.svg==='string' && result.svg.length>0,
                                    svg:result.svg ?? null};
                        }''', {'source': source, 'points': points})
                        svg = row.pop('svg')
                        if svg is not None:
                            row['svgSHA256'] = sha256(svg.encode()).hexdigest()
                            path = OUTPUT / 'svg' / f'{engine}-{phase}-group-{points}.svg'
                            path.write_text(svg)
                            row['svgFile'] = path.relative_to(OUTPUT).as_posix()
                            canonical = canonical_svg_signature(svg)
                            row['canonicalSHA256'] = sha256(json.dumps(canonical, ensure_ascii=False,
                                                                      separators=(',', ':')).encode()).hexdigest()
                        rows[phase][str(points)] = row
                        if row['runtimeVersion'] != '0.1.0-rc.40':
                            failures.append([phase, points, 'runtime-version'])
                        if points == 9:
                            if not (row['ok'] is True and row['diagnostics'] == [] and row['hasSVG']
                                    and row['smallestTextPt'] == 9):
                                failures.append([phase, points, 'positive-required-theme-control'])
                        else:
                            expected = [{'code':'theme-unapplied', 'path':'sizes.groupPt',
                                         'message':f'sequenceDiagram　この図種の見出しに必須の {points} pt と異なる文字があります。',
                                         'engine':'print'}]
                            if not (row['ok'] is False and row['diagnostics'] == expected and not row['hasSVG']):
                                failures.append([phase, points, 'required-theme-refusal'])
            for points in ('9', '10', '12'):
                baseline = {key: value for key, value in rows['baseline'][points].items()
                            if key not in ('svgSHA256', 'svgFile')}
                candidate = {key: value for key, value in rows['candidate'][points].items()
                             if key not in ('svgSHA256', 'svgFile')}
                if baseline != candidate:
                    failures.append([points, 'baseline-candidate-result-difference'])
            failures.extend([['page-error', error] for error in errors])
            failures.extend([['external-request', url] for url in network])
        report['engines'][engine] = dict(strictEnvironment=True, environment=environment, cases=rows,
                                          pageErrors=errors, externalRequests=network,
                                          failures=failures, passed=not failures)
        report['failures'].extend([[engine, *failure] for failure in failures])
    if initial != distribution_hashes():
        report['failures'].append(['distribution-changed'])
    if frozen_inputs != {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in frozen_inputs}:
        report['failures'].append(['input-changed'])
    report['passed'] = not report['failures']
    report['renderCalls'] = 12
    report['requiredRefusals'] = 8
    report['positiveControls'] = 4
    write_json(OUTPUT / 'summary.json', report)
    print(json.dumps({'passed': report['passed'], 'renderCalls':12, 'failures':report['failures'],
                      'output':str(OUTPUT / 'summary.json')}, ensure_ascii=False))
    return report['passed']


if __name__ == '__main__':
    raise SystemExit(0 if run() else 1)
