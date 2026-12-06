"""Build a review and physical proofs from complete, frozen RC32 acceptance.

The reader compares final RC31 and RC32 drawings, preserving both browsers and
both paper sizes. Historical regression stages remain separately identified.
A saved proof never shrinks an overflowing drawing to manufacture a fit.
"""

import argparse
from collections import Counter
from hashlib import sha256
from html import escape
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import xml.etree.ElementTree as ET

import fitz

from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from make_rc28_report import font_css, print_document
from make_rc30_report import STYLE, validate_svg
from print_layout_specimens import PAPER
from reproduce_rc32 import (
    VERSION, BASELINE_VERSION, RC31_CORE, RC31_CATALOGUE_SHA256,
    RC30_REGRESSION_CORE, RC30_REGRESSION_VERSION,
    RC29_REGRESSION_CORE, RC29_REGRESSION_VERSION, baseline_for_stage,
    artifact_paths_for_stage, source_input_paths,
)

ENGINES = ('chromium', 'webkit')
ENGINE_NAMES = {'chromium': 'Chromium', 'webkit': 'WebKit'}
PAPERS = ('A4', 'A5')
XML = '{http://www.w3.org/2000/svg}'
STAGE_KINDS = (
    'sequence-caption-space', 'er-branch-fit', 'er-cell-padding', 'box-padding',
    'timeline-title-clearance', 'sequence-caption-replies', 'class-authored-titles',
    'native-provider-errors', 'request-isolation', 'module', 'example', 'runtime',
    'catalogue', 'catalogue-comparison',
)
SEQUENCE_DIRECT_NAMES = {
    'positive', 'source-body', 'source-endpoint', 'source-activation', 'source-frame',
    'source-note', 'source-message-break', 'wrong-message-id', 'wrong-frame-id',
    'wrong-curve-owner', 'unknown-curve', 'unknown-shape', 'unknown-actor-outline', 'unknown-marker',
    'transformed-root', 'transformed-container', 'translated-shape', 'nonfinite-width',
    'oversized-source', 'measurement-failure', 'late-write-rollback', 'late-curve-rollback',
    'late-mark-rollback', 'late-existing-mark-rollback',
    *('nested-' + name for name in ('positive', 'source-body', 'source-endpoint', 'source-frame',
        'wrong-frame-id', 'unknown-shape', 'transformed-root', 'measurement-failure',
        'late-write-rollback', 'late-mark-rollback', 'late-existing-mark-rollback')),
}
ER_DIRECT_NAMES = {
    'positive', 'missing-source', 'mismatched-record', 'authored-comment', 'authored-direction',
    'duplicate-entity', 'duplicate-relation', 'unknown-route', 'unknown-node-child',
    'unknown-transform', 'unknown-marker', 'heavy-rule', 'heavy-relation', 'height-limit',
    'late-measurement-rollback', 'namespace-rollback',
}
SPECIMENS = (
    dict(id='er-branch-lr', kind='er', case='branch-lr',
         path='fixtures/er-paper-fit-cases/er-fit-branch-lr.mmd',
         title='A branching ER drawing fits the A5 text area',
         note='A supported three-table, two-branch LR drawing wraps long attributes at word boundaries and reserves separate routes for both relationships. Table cells, keys, relation labels, cardinalities and the authored direction remain intact.'),
    dict(id='sequence-self-caption', kind='sequence', case='seq-lane-self-control',
         path='fixtures/sequence-lane-cases/seq-lane-self-control.mmd',
         title='Self calls leave room for readable conditions',
         note='Verified self-call curves can move with their participant columns. Conditions use the recovered space without breaking words; the self-call shape, arrowhead, event order and activation membership remain protected.'),
    dict(id='sequence-authored-branches', kind='sequence', case='seq-height-authored-branches',
         path='fixtures/sequence-recovery-cases/seq-height-authored-branches.mmd',
         title='Authored blank rows remain visible inside nested conditions',
         note='The A5 comparison preserves author-specified blank rows while giving a nested condition room beside its frame tab. A4 retains its larger-type selection and its remaining diagnostic; the reader reports that limit explicitly.'),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def finite(value, description, positive=False):
    require(isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and (not positive or value > 0),
            description + ': finite physical measurements are required')
    return value


def within(directory, name, description):
    require(isinstance(name, str) and bool(name), description + ': missing file path')
    path = (directory / name).resolve()
    require(not Path(name).is_absolute() and path.is_relative_to(directory.resolve()),
            description + ': file path leaves the evidence directory')
    return path


def remember(path, inputs):
    inputs[os.path.relpath(path, ROOT)] = digest(path)


def catalogue_baseline(engine):
    return ROOT / f'evidence/rc31/acceptance-1/development-{engine}.json'


def required_stages():
    return [f'{name}-{engine}' for engine in ENGINES for name in STAGE_KINDS]


AMENDABLE_REPORT_INPUTS = {
    'scripts/make_rc32_report.py', 'tests/test_make_rc32_report.py',
}
AMENDMENT_TEST_COMMAND = [
    'python', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_make_rc32_report.py',
]


def acceptance_input_digest(frozen):
    return sha256(json.dumps(frozen, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def load_postprocessing_amendment(path, evidence, receipt, inputs):
    """Bind one reviewed PDF postprocessor change without changing browser facts.

    This permits only the report producer and its existing unit-test file. The
    runner, browser probes, fixtures, runtime and accepted artifacts retain their
    original strict checks. An amendment is never inferred from a changed file.
    """
    path = Path(path).resolve()
    require(path.is_relative_to(ROOT.resolve()), 'The amendment must be retained inside the repository')
    value = read(path)
    frozen = receipt['inputSHA256']
    require(value.get('schema') == 1 and value.get('kind') == 'rc32-report-postprocessing-amendment'
            and value.get('scope') == 'pdf-visible-character-accounting'
            and isinstance(value.get('reason'), str) and bool(value['reason'].strip())
            and value.get('browserAcceptanceRerun') is False,
            'Invalid report postprocessing amendment scope')
    require(value.get('acceptanceSHA256') == digest(evidence / 'acceptance.json')
            and value.get('acceptanceInputsSHA256') == acceptance_input_digest(frozen),
            'The amendment identifies another acceptance receipt or input inventory')
    require(value.get('coreSHA256') == receipt['coreSHA256'] == frozen['dist/zugumi.js']
            and value.get('moduleSHA256') == frozen['dist/index.js']
            and value.get('runtimeArchiveSHA256') == receipt['runtimeArchiveSHA256'],
            'The amendment identifies another runtime')
    changes = value.get('changes')
    require(isinstance(changes, dict) and set(changes) == AMENDABLE_REPORT_INPUTS,
            'Only the two declared report postprocessing inputs may be amended')
    for name, change in changes.items():
        require(isinstance(change, dict) and set(change) == {'beforeSHA256', 'afterSHA256', 'beforeFile'},
                'Invalid amendment change record: ' + name)
        before, after = change['beforeSHA256'], change['afterSHA256']
        require(all(isinstance(checksum, str) and re.fullmatch(r'[0-9a-f]{64}', checksum)
                    for checksum in (before, after)) and before != after,
                'The amendment requires a specific changed old/new hash pair: ' + name)
        require(before == frozen.get(name), 'Amendment old input hash differs: ' + name)
        original = within(ROOT, change['beforeFile'], 'amendment original input')
        current = within(ROOT, name, 'amendment current input')
        require(digest(original) == before, 'Archived original report input changed: ' + name)
        require(digest(current) == after, 'Amendment new input hash differs: ' + name)
        remember(original, inputs)
    validation = value.get('validation', {})
    require(isinstance(validation, dict) and validation.get('command') == AMENDMENT_TEST_COMMAND
            and validation.get('passed') is True and validation.get('exitCode') == 0
            and type(validation.get('testsRun')) is int and validation['testsRun'] > 0,
            'A successful focused report test run is required for the amendment')
    log = within(ROOT, validation.get('log'), 'amendment test log')
    require(digest(log) == validation.get('logSHA256'), 'Amendment focused test log changed')
    log_text = log.read_text()
    require(re.search(r'(?m)^Ran ' + str(validation['testsRun']) + r' tests? in .+$', log_text)
            and log_text.rstrip().endswith('\nOK'), 'Amendment focused test result differs')
    remember(log, inputs)
    remember(path, inputs)
    return dict(value, file=os.path.relpath(path, ROOT), sha256=digest(path))


def load_acceptance(evidence, core, inputs, amendment_path=None):
    path = evidence / 'acceptance.json'
    receipt = read(path)
    require(receipt.get('passed') is True and receipt.get('completeAcceptance') is True
            and receipt.get('fullAcceptanceRequested') is True and receipt.get('status') == 'passed',
            'A complete successful RC32 acceptance run is required')
    require(receipt.get('kind') == 'rc32-browser-acceptance' and receipt.get('version') == VERSION,
            'The acceptance release identity differs')
    identities = (
        ('coreSHA256', core), ('baselineCoreSHA256', RC31_CORE), ('baselineVersion', BASELINE_VERSION),
        ('rc30RegressionCoreSHA256', RC30_REGRESSION_CORE), ('rc30RegressionVersion', RC30_REGRESSION_VERSION),
        ('regressionCoreSHA256', RC29_REGRESSION_CORE), ('regressionBaselineVersion', RC29_REGRESSION_VERSION),
    )
    require(all(receipt.get(key) == value for key, value in identities),
            'Acceptance must distinguish RC31 improvements from RC30 and RC29 regressions')
    expected = required_stages()
    steps, selected = receipt.get('steps', []), receipt.get('selectedStages', [])
    require(receipt.get('requiredStages') == expected and len(selected) == len(expected)
            and set(selected) == set(expected) and [step.get('name') for step in steps] == selected,
            'All 28 distinct required stages must be present')
    baselines = {name: baseline_for_stage(name, core) for name in expected}
    require(receipt.get('stageBaselines') == baselines, 'A stage baseline has the wrong role')
    for step in steps:
        require(step.get('status') == 'passed' and step.get('exitCode') == 0
                and step.get('baseline') == baselines[step['name']], step['name'] + ': stage did not pass')
        log = within(evidence, step.get('log'), step['name'])
        require(digest(log) == step.get('logSHA256'), step['name'] + ': stage log changed')
        remember(log, inputs)
        artifacts = step.get('artifactsSHA256', {})
        require(isinstance(artifacts, dict) and set(artifacts) == set(artifact_paths_for_stage(step['name'])),
                step['name'] + ': accepted output inventory differs')
        for name, checksum in artifacts.items():
            artifact = within(evidence, name, step['name'])
            require(digest(artifact) == checksum, step['name'] + ': accepted output changed')
            remember(artifact, inputs)
    frozen = receipt.get('inputSHA256', {})
    aliases = {
        'bundleAudit': ROOT / 'evidence/bundle-contents.json',
        'hostMermaid': ROOT / 'comparison/vendor/mermaid-12.2.0.min.js',
        **{f'catalogueBaseline-{engine}': catalogue_baseline(engine) for engine in ENGINES},
    }
    external = {'previousCore': RC31_CORE, 'rc30RegressionCore': RC30_REGRESSION_CORE,
                'historicalRegressionCore': RC29_REGRESSION_CORE,
                'runtimeArchive': receipt.get('runtimeArchiveSHA256')}
    needed = {'package.json', 'dist/zugumi.js', 'dist/index.js', 'scripts/reproduce_rc32.py',
              'scripts/make_rc32_report.py', 'tests/inspect_sequence_caption_space.py',
              'tests/inspect_er_branch_fit.py', *aliases, *external}
    require(isinstance(frozen, dict) and needed <= set(frozen), 'Acceptance omits required producer inputs')
    source_folders = ('src/', 'tests/', 'scripts/', 'fixtures/', 'examples/', 'comparison/')
    require({name for name in frozen if name.startswith(source_folders)} == set(source_input_paths()),
            'The accepted source inventory changed')
    require(all(frozen[key] == value for key, value in external.items()), 'An external baseline identity differs')
    amendment = (load_postprocessing_amendment(amendment_path, evidence, receipt, inputs)
                 if amendment_path is not None else None)
    amended = amendment['changes'] if amendment else {}
    for name, checksum in frozen.items():
        require(isinstance(checksum, str) and re.fullmatch(r'[0-9a-f]{64}', checksum), 'Invalid input hash: ' + name)
        if name in external:
            continue
        original = aliases.get(name) or within(ROOT, name, 'acceptance input')
        expected_checksum = amended[name]['afterSHA256'] if name in amended else checksum
        require(digest(original) == expected_checksum, 'An accepted input changed: ' + name)
        remember(original, inputs)
    require(receipt.get('runnerSHA256') == frozen['scripts/reproduce_rc32.py'], 'Runner identity differs')
    remember(path, inputs)
    if amendment is not None:
        return dict(receipt, reportPostprocessingAmendment=amendment)
    return receipt


def load_comparisons(evidence, core, inputs):
    comparisons = {}
    for engine in ENGINES:
        path = evidence / f'catalogue-comparison-{engine}.json'
        comparison = read(path)
        baseline, current = catalogue_baseline(engine), evidence / f'development-{engine}.json'
        before, after = read(baseline), read(current)
        require(comparison.get('passed') is True and comparison.get('comparable') is True
                and comparison.get('regressions') == [] and comparison.get('validationErrors') == [],
                engine + ': catalogue comparison failed')
        for row, version, checksum in ((comparison['before'], BASELINE_VERSION, RC31_CORE),
                                       (comparison['after'], VERSION, core),
                                       (before, BASELINE_VERSION, RC31_CORE), (after, VERSION, core)):
            require(row.get('version') == version and row.get('coreSHA256') == checksum,
                    engine + ': catalogue build identity differs')
        for row in (before, after):
            require(row.get('strictEnvironment') is True and row.get('browser', {}).get('engine') == engine,
                    engine + ': catalogue browser identity differs')
        require(after.get('pageErrors') == after.get('externalRequests') == [], 'Catalogue browser errors')
        require(comparison.get('recordSHA256') == {'before': digest(baseline), 'after': digest(current)}
                and digest(baseline) == RC31_CATALOGUE_SHA256[engine], 'Catalogue records changed')
        for item in (path, baseline, current):
            remember(item, inputs)
        comparisons[engine] = comparison
    return comparisons


def focused_records(evidence, core, inputs):
    records = {}
    for engine in ENGINES:
        records[engine] = {}
        for kind, name, baseline_key, env_key in (
            ('sequence', 'sequence-caption-space', 'beforeSHA256', 'environment'),
            ('er', 'er-branch-fit', 'baselineCoreSHA256', 'browser'),
        ):
            folder = evidence / name / engine
            path = folder / f'{name}-{engine}.json'
            record = read(path)
            require(record.get('coreSHA256') == core and record.get(baseline_key) == RC31_CORE,
                    name + ': focused bundle identities differ')
            require(record.get('failures') == record.get('pageErrors') == record.get('externalRequests') == [],
                    name + ': focused inspection failed')
            require(record.get(env_key, {}).get('engine') == engine, name + ': browser identity differs')
            direct = record.get('direct') if kind == 'sequence' else record.get('directControls')
            require(isinstance(direct, dict) and set(direct) ==
                    (SEQUENCE_DIRECT_NAMES if kind == 'sequence' else ER_DIRECT_NAMES),
                    name + ': full direct and rollback controls are required')
            require(len(record.get('cases', {})) == (32 if kind == 'sequence' else 53),
                    name + ': full before/after controls are required')
            if kind == 'er':
                require(record.get('passed') is True and record.get('strictEnvironment') is True,
                        name + ': full strict ER inspection is required')
            producer_key = 'producerSHA256' if kind == 'sequence' else 'generatorSHA256'
            producer = ROOT / ('tests/inspect_sequence_caption_space.py' if kind == 'sequence' else 'tests/inspect_er_branch_fit.py')
            require(record.get(producer_key) == digest(producer), name + ': producer changed')
            for module, checksum in record.get('modulesSHA256', {}).items():
                require(digest(within(ROOT, module, name)) == checksum, name + ': measurement module changed')
            for control, result in direct.items():
                accepted = result.get('applied') if kind == 'sequence' else result.get('accepted')
                if control in ('positive', 'nested-positive'):
                    require(accepted is True and result.get('unchanged') is False,
                            name + ': direct positive control did not run')
                    require(result.get('idempotent') is True if kind == 'sequence' else
                            result.get('secondAccepted') is False and result.get('secondUnchanged') is True,
                            name + ': direct idempotence failed')
                else:
                    require(accepted is False and result.get('unchanged') is True,
                            name + ': a refusal did not restore the original SVG')
                    if kind == 'er':
                        require(result.get('attributesRestored') is True, name + ': root attributes changed')
                    if 'rollback' in control or control.endswith('measurement-failure'):
                        require(result.get('trips', 0) > 0, name + ': failure injection did not execute')
            remember(path, inputs)
            records[engine][kind] = (folder, record)
    return records


def measurements(row, kind, key):
    if kind == 'sequence':
        audit = row.get('savedAudit', {})
        require(audit.get('complete') is True, key + ': saved SVG readability is incomplete')
        return {'wordSplits': audit['wordSplits'], 'captionContacts': row['captionContactCount'],
                'messageContacts': len(row['messageInkContacts'])}
    measured, reopened = row.get('padding', {}), row.get('reopenedPadding', {})
    require(measured.get('complete') is True and reopened.get('complete') is True,
            key + ': cell clearance is incomplete')
    sides = ('left', 'right', 'top', 'bottom')
    values = [finite(measured['minimumClearancePt'][side], key) for side in sides]
    require(all(abs(value - finite(reopened['minimumClearancePt'][side], key)) < .02
                for side, value in zip(sides, values)), key + ': reopening changed cell measurements')
    return {'minimumCellInsetPt': min(values), 'routeCrossings': len(row['branchRoutes']['crossings']),
            'branchTables': row['branchTableCount']}


def selected_drawings(output, core, inputs, records):
    (output / 'figures').mkdir(parents=True, exist_ok=True)
    selected = []
    for spec in SPECIMENS:
        source_path = ROOT / spec['path']
        source = source_path.read_text()
        source_sha = sha256(source.encode()).hexdigest()
        remember(source_path, inputs)
        source_file = f'figures/{spec["id"]}.mmd'
        (output / source_file).write_text(source)
        item = dict(id=spec['id'], kind=spec['kind'], title=spec['title'], note=spec['note'],
                    source=source_file, sourcePath=spec['path'], sourceSHA256=source_sha, browsers={})
        for engine in ENGINES:
            folder, record = records[engine][spec['kind']]
            item['browsers'][engine] = {}
            for paper in PAPERS:
                key = spec['case'] + '-' + paper + ('-auto' if spec['kind'] == 'sequence' else '')
                pair = record['cases'][key]
                if spec['kind'] == 'sequence':
                    require(pair.get('source') == source and pair.get('sourceSHA256') == source_sha,
                            key + ': sequence manuscript differs')
                    require(pair.get('request') == {'mode': 'view', 'paper': paper, 'paperFit': 'auto',
                                                   'theme': 'sumikei', 'appearance': None},
                            key + ': sequence paper or request settings differ')
                item['browsers'][engine][paper] = {}
                for phase in ('before', 'after'):
                    row = pair[phase]
                    require(row.get('sourcePreserved') is True and isinstance(row.get('fits'), bool),
                            key + ': source preservation or fit result is missing')
                    if spec['kind'] == 'er':
                        require(row.get('ok') is True and row.get('sourceFile') == spec['path']
                                and row.get('sourceSHA256') == source_sha, key + ': ER manuscript differs')
                        require(row.get('request') == {'paper': paper, 'fit': 'auto', 'orientation': 'preserve'},
                                key + ': ER paper or request settings differ')
                    raw_path = within(folder, row.get('svgFile'), key)
                    raw = raw_path.read_bytes()
                    require(sha256(raw).hexdigest() == row.get('svgSHA256'), key + ': accepted SVG changed')
                    document = validate_svg(raw, row['dimensions'], key)
                    embedded = portable(raw.decode())
                    proof = validate_svg(embedded, row['dimensions'], key + ' embedded fonts')
                    require([''.join(t.itertext()) for t in document.iter(XML + 'text')]
                            == [''.join(t.itertext()) for t in proof.iter(XML + 'text')],
                            key + ': embedding changed displayed text')
                    filename = f'figures/{spec["id"]}-{engine}-{paper}-{phase}.svg'
                    (output / filename).write_text(embedded)
                    minimum = row['minTextPt'] if spec['kind'] == 'sequence' else row['actualSmallestTextPt']
                    finite(minimum, key, positive=True)
                    remember(raw_path, inputs)
                    item['browsers'][engine][paper][phase] = dict(
                        file=filename, rawSvgSHA256=row['svgSHA256'], svgSHA256=digest(output / filename),
                        widthPt=row['dimensions']['widthPt'], heightPt=row['dimensions']['heightPt'],
                        minPt=minimum, fits=row['fits'], diagnostics=row.get('diagnostics', []),
                        measurements=measurements(row, spec['kind'], key),
                    )
        selected.append(item)
    return selected


def focused_summary(records):
    return {engine: {kind: dict(comparisons=len(record['cases']),
                               directControls=len(record['direct' if kind == 'sequence' else 'directControls']),
                               passed=True)
                     for kind, (_, record) in families.items()} for engine, families in records.items()}


def metric(row):
    text = f'{row["widthPt"]:.2f} × {row["heightPt"]:.2f} pt · min text {row["minPt"]:.3f} pt'
    text += ' · Fits the text area' if row['fits'] else ' · Exceeds the text area'
    extra = row['measurements']
    if 'captionContacts' in extra:
        text += f' · {extra["wordSplits"]} word splits · {extra["captionContacts"]} caption contacts'
    else:
        text += f' · minimum cell inset {extra["minimumCellInsetPt"]:.3f} pt'
    return text


def html(output, core, selected, comparisons, focused, evidence_relative, proofs=False, amendment=None):
    cards = []
    for item in selected:
        sections = []
        for engine in ENGINES:
            for paper in ('A5', 'A4'):
                panels = []
                for phase, release in (('before', 'RC31'), ('after', 'RC32')):
                    row = item['browsers'][engine][paper][phase]
                    codes = ', '.join(d.get('code', 'unknown') for d in row['diagnostics']) or 'none'
                    panels.append(f'<div class="panel"><h4>{ENGINE_NAMES[engine]} · {paper} / {release}</h4><p class="metric">{escape(metric(row))}</p><p class="metric">Diagnostics: {escape(codes)}</p><a class="art" href="{row["file"]}"><img loading="lazy" src="{row["file"]}" alt="{escape(item["title"])} — {engine} {paper} {release}"></a></div>')
                pair = '<div class="pair">' + ''.join(panels) + '</div>'
                sections.append(pair if (engine, paper) == ('chromium', 'A5') else f'<details><summary>Compare {ENGINE_NAMES[engine]} on {paper}</summary>{pair}</details>')
        cards.append(f'<article class="case" id="{item["id"]}"><h3>{escape(item["title"])}</h3><p class="note">{escape(item["note"])}</p>{"".join(sections)}<p><a href="{item["source"]}" download>Download the exact manuscript</a></p></article>')
    table = ''.join(f'<tr><th>{ENGINE_NAMES[e]}</th><td>{c["counts"]["sharedDocuments"]}</td><td>{c["counts"]["sharedConditions"]}</td><td>{len(c["regressions"])}</td><td>{len(c["newPasses"])}</td><td>{c["counts"]["retainedDiagnosticConditions"]}</td></tr>' for e, c in comparisons.items())
    focus = ''.join(f'<tr><th>{ENGINE_NAMES[e]} / {k}</th><td>{r["comparisons"]}</td><td>{r["directControls"]}</td></tr>' for e, families in focused.items() for k, r in families.items())
    proof_links = '<a href="proof-A4.pdf">A4 physical proof</a><a href="proof-A5.pdf">A5 physical proof</a>' if proofs else ''
    proof_description = (f'Each {len(selected)*2}-page PDF contains the current drawings from both engines, printed by Chromium at 100% inside 15 mm margins.' if proofs else 'PDF proofs were not generated for this reader.')
    playground = escape(os.path.relpath(ROOT / 'examples/browser.html', output))
    release_notes = escape(os.path.relpath(ROOT / 'docs/releases/rc32.md', output))
    amended_reproduction = ''
    if amendment:
        retained_evidence = os.path.relpath((output / evidence_relative).resolve(), ROOT)
        command = ('python scripts/make_rc32_report.py --evidence ' + shlex.quote(retained_evidence)
                   + ' \\\n  --postprocessing-amendment ' + shlex.quote(amendment['file'])
                   + ' \\\n  --output /tmp/zugumi-rc32-retained-review --pdf')
        amendment_link = escape(os.path.relpath(ROOT / amendment['file'], output))
        amended_reproduction = ('<h3>Regenerate the retained acceptance report</h3>'
            '<p>This reader uses the completed browser run with an explicit PDF postprocessing correction. '
            'The <a href="' + amendment_link + '">amendment receipt</a> binds the original and corrected '
            'report producers, focused tests and unchanged browser outputs. Run this command from the '
            'repository root to reuse that retained acceptance:</p><pre>' + escape(command) + '</pre>')
    body = f'''<main><p class="eyebrow">Zugumi · {VERSION} · MIT</p><h1>Readable branches and conditions.</h1><p class="intro">RC32 makes supported branching ER diagrams fit A5 with readable type, gives sequence conditions room around self calls, and preserves authored blank rows when adjusting nested conditions. The mobile comparison workbench also keeps navigation clear of its heading and uses larger controls and explanatory text.</p><nav class="actions"><a href="https://github.com/surimono-app/zugumi">Open the GitHub repository</a><a href="{playground}">Try the offline playground</a>{proof_links}<a href="{release_notes}">Release notes</a></nav><h2>Measured before and after</h2><p>Every manuscript includes both paper sizes and both browser engines. Previews resize to the column; measurements describe the delivered SVG in physical points. {proof_description}</p>{''.join(cards)}<h2>Focused verification</h2><div class="scroll"><table><thead><tr><th>Inspection</th><th>Before/after conditions</th><th>Direct safeguards</th></tr></thead><tbody>{focus}</tbody></table></div><p>The focused checks reopen saved SVGs, compare text and relationships with the source, preserve arrow markers and authored settings, and inject failures to verify complete rollback. A positive fit result is separate from a clean diagnostic result.</p><h2>Catalogue comparison against final RC31</h2><div class="scroll"><table><thead><tr><th>Browser</th><th>Unchanged manuscripts</th><th>Paper conditions</th><th>New regressions</th><th>New clean passes</th><th>Retained diagnostic conditions</th></tr></thead><tbody>{table}</tbody></table></div><p>The complete run contains 28 stages. New layout comparisons use final RC31. Retained ER/class padding and timeline repairs use RC30 as a defect control; older sequence replies, class headings and provider-error checks use RC29. Those historical controls are not counted as new RC32 improvements.</p><h2>Remaining limits</h2><p>ER cycles, multilevel graphs, unknown table structures, unbreakable identifiers, explicit padding and fixed layouts retain their guarded paths. Large authored sequence conditions can still exceed the safe area or retain contacts. The A4 nested-condition example above exposes its remaining diagnostic rather than hiding it.</p><p>These digital proofs do not establish native macOS WKWebView or physical-printer acceptance. A passing measured corpus does not prove that every possible drawing is collision-free.</p><h2>Reproduce the results</h2><pre>bun install --frozen-lockfile
bun run check
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime.zip
python scripts/reproduce_rc32.py --previous-dist /path/to/rc31/dist \\
  --rc30-regression-dist /path/to/rc30/dist --regression-dist /path/to/rc29/dist \\
  --runtime /tmp/zugumi-runtime.zip --output /tmp/zugumi-rc32-acceptance
python scripts/make_rc32_report.py --evidence /tmp/zugumi-rc32-acceptance \\
  --output /tmp/zugumi-rc32-review --pdf</pre>{amended_reproduction}<p><a href="{escape(evidence_relative)}/acceptance.json">Complete browser run</a> · <a href="report.json">Selected drawings and frozen input hashes</a> · <a href="catalogue-comparison-chromium.json">Chromium catalogue</a> · <a href="catalogue-comparison-webkit.json">WebKit catalogue</a></p><p class="hash">Current core SHA-256<br><code>{core}</code></p><p class="footer">Original code: MIT. Bundled engines and fonts retain their own licenses. Japanese fonts are embedded in selected drawings.</p></main>'''
    page = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zugumi RC32 — readable branches and conditions</title><style>' + font_css(re.sub('<[^>]+>', '', body)) + STYLE + '</style>' + body + '</html>'
    (output / 'index.html').write_text(page)


def proof_jobs(selected, paper):
    return [(engine, item, item['browsers'][engine][paper]['after']) for engine in ENGINES for item in selected]


def printed_characters(text, blank_placeholders=0):
    """Count characters, allowing only the recognized blank-row placeholders."""
    # U+200B keeps authored empty SVG rows measurable. PDF text extraction may
    # omit that invisible placeholder; the surrounding row geometry is checked
    # separately. Every visible letter, punctuation mark and symbol still counts.
    return Counter(char for char in text if not char.isspace()) - Counter({'\u200b': blank_placeholders})


def pdfs(output, core, selected):
    books = {}
    with browser_session(engine="chromium", strict=True) as (context, environment, network):
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        body_font = font_css(''.join(chr(c) for c in range(32, 127)) + '×·' + ''.join(item['title'] for item in selected))
        for paper in PAPERS:
            width, height = PAPER[paper]
            jobs, entries = proof_jobs(selected, paper), []
            with fitz.open() as book:
                for number, (engine, item, row) in enumerate(jobs, 1):
                    require(digest(output / row["file"]) == row["svgSHA256"], "Proof SVG changed after selection")
                    require(digest(output / item["source"]) == item["sourceSHA256"], "Proof manuscript changed after selection")
                    title = f'Zugumi RC32 · {ENGINE_NAMES[engine]} · {item["title"]}'
                    header = f'<header><span>{escape(title)}</span><span>{paper}</span></header>'
                    footer = f'<footer><span>{escape(metric(row))}</span><span>{number} / {len(jobs)}</span></footer>'
                    entry = dict(id=item["id"], drawingBrowser=engine, page=number, sourceSHA256=item["sourceSHA256"],
                                 svgSHA256=row["svgSHA256"], fits=row["fits"], diagnostics=row["diagnostics"],
                                 measurements=row["measurements"], drawingPrinted=row["fits"])
                    svg = (output / row["file"]).read_text()
                    if row["fits"]:
                        content = header + '<div class="art">' + svg + '</div>' + footer
                    else:
                        content = header + '<div class="diagnosis"><h1>Recorded paper overflow</h1><p>The complete SVG is available in the reader. It is not reduced or clipped into this proof page.</p><p>' + escape(metric(row)) + '</p><p>Diagnostics: ' + escape(', '.join(d.get('code', 'unknown') for d in row['diagnostics'])) + '</p></div>' + footer
                    page.set_content(print_document(paper, content, body_font))
                    page.evaluate("document.fonts.ready")
                    if row["fits"]:
                        size = page.locator('.art > svg').evaluate('e=>{const r=e.getBoundingClientRect(),p=e.closest("article").getBoundingClientRect();return {widthPt:r.width*.75,heightPt:r.height*.75,marginsMm:[r.left-p.left,r.top-p.top,p.right-r.right,p.bottom-r.bottom].map(v=>v*25.4/96)}}')
                        require(min(size["marginsMm"]) >= 14.95 and abs(size["widthPt"] - row["widthPt"]) < .05
                                and abs(size["heightPt"] - row["heightPt"]) < .05,
                                f'{engine} {paper} {item["id"]}: proof dimensions or margins differ')
                        entry.update(size)
                    with fitz.open(stream=page.pdf(prefer_css_page_size=True, print_background=True), filetype="pdf") as one:
                        require(len(one) == 1, "A selected condition produced multiple PDF pages")
                        one[0].set_mediabox(fitz.Rect(0, 0, width*72/25.4, height*72/25.4))
                        if row["fits"]:
                            region = fitz.Rect(15*72/25.4-.1, 15*72/25.4-.1, (width-15)*72/25.4+.1, (height-15)*72/25.4+.1)
                            spans = [span for block in one[0].get_text("dict", clip=region)["blocks"] if "lines" in block
                                     for line in block["lines"] for span in line["spans"] if span["text"].strip()]
                            require(bool(spans), "Printed drawing has no searchable text")
                            minimum = min(span["size"] for span in spans)
                            require(abs(minimum-row["minPt"]) < .3, "Printed type size differs from the measured SVG")
                            drawing = ET.fromstring(svg)
                            expected = ''.join(''.join(text.itertext()) for text in drawing.iter(XML + "text"))
                            placeholders = sum(1 for element in drawing.iter()
                                if element.tag in (XML + 'text', XML + 'tspan') and not len(element)
                                and element.get('data-zg-sequence-blank') == 'normalized'
                                and element.text == '\u200b')
                            extracted = one[0].get_text(clip=region)
                            missing = printed_characters(expected, placeholders) - printed_characters(extracted, placeholders)
                            require(not missing, "Printed drawing is missing source characters: " + str(dict(missing)))
                            entry["minPrintedTextPt"] = minimum
                            entry['blankRowPlaceholders'] = dict(recognized=placeholders,
                                svgCount=expected.count('\u200b'), pdfExtractedCount=extracted.count('\u200b'))
                        else:
                            require("Recorded paper overflow" in one[0].get_text(), "The overflow proof page lost its diagnostic")
                        book.insert_pdf(one)
                    entries.append(entry)
                book.set_metadata({"title": f"Zugumi RC32 {paper} physical proof", "author": "Zugumi",
                                   "subject": "Chromium print of Chromium and WebKit drawings; no physical printer acceptance"})
                target = output / f"proof-{paper}.pdf"
                book.save(target, deflate=True, garbage=4, no_new_id=True)
            font_rows = subprocess.check_output(["pdffonts", str(target)], text=True).splitlines()[2:]
            require(bool(font_rows) and all(re.search(r"yes\s+yes\s+yes\s+\d+\s+\d+\s*$", row) for row in font_rows),
                    "Proof fonts must be embedded subsets with Unicode maps")
            with fitz.open(target) as saved:
                require(len(saved) == len(entries) == len(selected)*len(ENGINES), "Proof page count differs")
                for index, sheet in enumerate(saved):
                    require(abs(sheet.rect.width-width*72/25.4) < .001 and abs(sheet.rect.height-height*72/25.4) < .001,
                            "Saved proof paper dimensions differ")
                    sheet.get_pixmap(matrix=fitz.Matrix(1.1, 1.1), alpha=False).save(output / f"proof-{paper}-{index+1}.png")
            books[paper] = dict(file=target.name, sha256=digest(target), pageCount=len(entries), pages=entries,
                                fonts=dict(embedded=True, subset=True, unicodeMaps=True, resources=font_rows))
        require(not network and not errors, "Unexpected network access or browser errors during proof generation")
    write_json(output / "proofs.json", dict(kind="rc32-physical-proof", printBrowser="chromium",
        drawingBrowsers=list(ENGINES), coreSHA256=core, passed=True, books=books, environment=environment,
        pageErrors=errors, externalRequests=network, physicalPrinterChecked=False, macOSWKWebViewChecked=False))



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc32')
    parser.add_argument('--pdf', action='store_true')
    parser.add_argument('--postprocessing-amendment', type=Path,
                        help='Explicitly bind a reviewed PDF postprocessor correction to an unchanged acceptance run')
    args = parser.parse_args()
    evidence, output = args.evidence.resolve(), args.output.resolve()
    core, inputs = digest(ROOT / 'dist/zugumi.js'), {}
    acceptance = load_acceptance(evidence, core, inputs, args.postprocessing_amendment)
    require(read(ROOT / 'package.json')['version'] == VERSION, 'Build RC32 before generating its report')
    comparisons = load_comparisons(evidence, core, inputs)
    records = focused_records(evidence, core, inputs)
    require(not any((output / name).exists() for name in ('report.json', 'index.html', 'proofs.json')),
            'Choose a new report destination; previous evidence must not be overwritten')
    output.mkdir(parents=True, exist_ok=True)
    for engine in ENGINES:
        name = f'catalogue-comparison-{engine}.json'
        if evidence / name != output / name:
            shutil.copyfile(evidence / name, output / name)
    selected = selected_drawings(output, core, inputs, records)
    focused = focused_summary(records)
    if args.pdf:
        pdfs(output, core, selected)
        remember(output / 'proofs.json', inputs)
    require(all(digest(ROOT / path) == checksum for path, checksum in inputs.items()),
            'Frozen source or evidence changed during report generation')
    require(digest(ROOT / 'dist/zugumi.js') == core, 'Build changed during report generation')
    html(output, core, selected, comparisons, focused, os.path.relpath(evidence, output), args.pdf,
         acceptance.get('reportPostprocessingAmendment'))
    write_json(output / 'report.json', dict(kind='rc32-review', version=VERSION, coreSHA256=core,
        baselineVersion=BASELINE_VERSION, baselineCoreSHA256=RC31_CORE,
        rc30RegressionVersion=RC30_REGRESSION_VERSION, rc30RegressionCoreSHA256=RC30_REGRESSION_CORE,
        regressionBaselineVersion=RC29_REGRESSION_VERSION, regressionCoreSHA256=RC29_REGRESSION_CORE,
        acceptanceSHA256=digest(evidence / 'acceptance.json'), acceptedStageCount=len(acceptance['steps']),
        inputsSHA256={name: checksum for name, checksum in inputs.items()
                     if name not in acceptance['inputSHA256'] or name in {'package.json', 'dist/zugumi.js', 'dist/index.js', 'scripts/make_rc32_report.py'}},
        acceptanceInputCount=len(acceptance['inputSHA256']),
        acceptanceInputsSHA256=acceptance_input_digest(acceptance['inputSHA256']),
        inputVerificationNote=('All frozen browser inputs and accepted outputs were revalidated. Only the report postprocessor and its existing unit-test file use the explicit old/new hash amendment; browser acceptance was not rerun.'
            if acceptance.get('reportPostprocessingAmendment') else
            'All locally addressable frozen inputs were revalidated. Their complete hash map remains in the identified acceptance receipt.'),
        postprocessingAmendment=acceptance.get('reportPostprocessingAmendment'),
        acceptedReportProducerSHA256=acceptance['inputSHA256']['scripts/make_rc32_report.py'],
        generatorSHA256=digest(__file__), selected=selected, selectedSvgCount=len(selected)*len(ENGINES)*len(PAPERS)*2,
        focused=focused, summary={engine:dict(conditions=value['counts']['sharedConditions'],regressions=len(value['regressions']),newCleanPasses=len(value['newPasses']),retainedDiagnosticConditions=value['counts']['retainedDiagnosticConditions']) for engine,value in comparisons.items()},
        proofPrintBrowser='chromium' if args.pdf else None, proofDrawingBrowsers=list(ENGINES) if args.pdf else [],
        physicalPrinterChecked=False, macOSWKWebViewChecked=False))
    print('Prepared', output / 'index.html', flush=True)


if __name__ == '__main__':
    main()
