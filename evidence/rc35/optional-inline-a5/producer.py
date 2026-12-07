"""Study explicit host margins without changing RC35 defaults or acceptance."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root, output = args.source.resolve(), args.output.resolve()
    if output.exists():
        raise ValueError('Choose a new output directory')
    output.mkdir(parents=True)
    (output / 'svg').mkdir()
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root / 'scripts'))
    sys.path.insert(0, str(root / 'tests'))
    from browser_env import browser_session, clean_consumer, render, write_json
    from inspect_sequence_participant_wrap import capture
    from inspect_sequence_inline_activation import PROVIDER, SVG_EVENTS, verify_events
    from inspect_native_label_readability import inspect as audit_saved
    from verify_rc24 import compare_sequence_semantics, canonical_svg_signature
    fixture = root / 'fixtures/rc35-sequence-cases/inline-branches.mmd'
    source = fixture.read_text()
    inputs = {name: digest(root / name) for name in ('dist/zugumi.js', 'dist/index.js',
        'comparison/vendor/mermaid-12.2.0.min.js', 'fixtures/rc35-sequence-cases/inline-branches.mmd',
        'scripts/browser-lock.json', 'tests/browser_native_readability.ts',
        'tests/inspect_sequence_participant_wrap.py', 'tests/inspect_sequence_inline_activation.py',
        'scripts/verify_rc24.py')}
    records, failures = {}, []
    with tempfile.TemporaryDirectory(prefix='zugumi-host-margin-study-') as temporary:
        directory = Path(temporary)
        subprocess.run(['bun', 'build', str(root / 'tests/browser_native_readability.ts'), '--target', 'browser',
                        '--outfile', str(directory / 'audit.js')], check=True, capture_output=True)
        (directory / 'host.html').write_text('<!doctype html><meta charset="utf-8"><script src="audit.js"></script><body></body>')
        for engine in ('chromium', 'webkit'):
            errors, cases = [], {}
            with browser_session(engine=engine, strict=True) as (context, environment, network):
                saved = context.new_page()
                saved.on('pageerror', lambda error: errors.append(str(error)))
                saved.goto((directory / 'host.html').as_uri())
                with clean_consumer(context, dist=root / 'dist', with_beautiful=False) as page:
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    for paper, margin in (('A5', 15), ('A5', 12), ('A5', 10), ('A4', 15)):
                        key = f'{paper}-margin-{margin}'
                        request_paper = page.evaluate('({paper,margin})=>Zugumi.paperPreset(paper,margin,1)',
                                                      dict(paper=paper, margin=margin))
                        target = output / 'svg' / f'{engine}-{key}-view.svg'
                        row, svg = capture(page, saved, source, paper, 'auto', 'sumikei', 1,
                            {'paper': request_paper, 'minFontSizePt': 8}, target, output)
                        # The shared capture defaults its descriptive paperBounds to 15 mm.
                        # Bind this record to the explicit host request actually supplied above.
                        row['paperBounds'] = request_paper
                        row['resolvedPaper'] = page.evaluate('(paper)=>Zugumi.resolvePaper(paper)', request_paper)
                        row['svgEvents'] = page.evaluate(SVG_EVENTS)
                        row['providerEvents'] = page.evaluate(PROVIDER, source)
                        verify_events(row['providerEvents'], row['svgEvents'], engine + ':' + key)
                        assert row['sourcePreserved'] and row['minPaintPt'] >= 7.99
                        assert row['savedAudit']['complete'] and row['savedAudit'] == row['native']['readability']
                        row['savedAuditMatchesRenderedAudit'] = True
                        if 'A5-margin-15' in cases:
                            base = cases['A5-margin-15']['view']
                            assert row['providerEvents'] == base['providerEvents']
                            assert row['svgEvents'] == base['svgEvents']
                            assert row['savedAudit']['signature'] == base['savedAudit']['signature']
                            if paper == 'A5':
                                assert row['savedAudit']['wordSplits'] <= base['savedAudit']['wordSplits']
                                assert row['savedAudit']['stackedLabels'] <= base['savedAudit']['stackedLabels']
                            compare_sequence_semantics((output / base['svgFile']).read_text(), target.read_text(), engine + ':' + key)
                        row['sourceEventsFramesMarkersPreserved'] = True
                        result = render(page, source, paper=request_paper, paperFit='auto', mode='proof',
                                        minFontSizePt=8, availableFonts=['Noto Sans CJK JP','Noto Serif CJK JP'])
                        proof = {name: result.get(name) for name in ('ok', 'fits', 'diagnostics', 'placement', 'dimensions')}
                        proof['sourcePreserved'] = result['source'] == source
                        assert proof['sourcePreserved'] and bool(proof['ok']) == bool(row['fits'])
                        if result['ok']:
                            proof_path = output / 'svg' / f'{engine}-{key}-proof.svg'
                            proof_path.write_text(result['svg'])
                            proof.update(svgFile=proof_path.relative_to(output).as_posix(), svgSHA256=digest(proof_path))
                            proof['savedAudit'] = audit_saved(saved, source, proof_path.read_text(), 'sequenceDiagram')
                            assert proof['savedAudit'] == row['savedAudit']
                            compare_sequence_semantics(target.read_text(), proof_path.read_text(), engine + ':' + key + ':proof')
                            assert canonical_svg_signature(target.read_text()) == canonical_svg_signature(proof_path.read_text())
                            proof['matchesSavedView'] = True
                            if paper == 'A5':
                                png = output / f'{engine}-{key}.png'
                                saved.locator('svg').screenshot(path=str(png))
                                proof.update(image=png.name, imageSHA256=digest(png))
                        cases[key] = dict(request=dict(paper=paper, marginMm=margin, minFontSizePt=8,
                            paperFit='auto', theme='sumikei', plannedScale=1), view=row, strictProof=proof)
                        write_json(output / f'inline-host-margins-{engine}.json', dict(kind='optional-inline-a5-host-margins',
                            excludedFromDefaultAcceptance=True, defaultsChanged=False, source=source,
                            coreSHA256=inputs['dist/zugumi.js'], sourceSHA256=digest(fixture), environment=environment,
                            cases=cases, pageErrors=errors, externalRequests=network))
                        print(json.dumps(dict(browser=engine, condition=key, widthPt=row['widthPt'], heightPt=row['heightPt'],
                            minPt=row['minPaintPt'], fits=row['fits'], strictProofOK=proof['ok'],
                            diagnostics=[item['code'] for item in row['diagnostics']])), flush=True)
                assert not errors and not network, (errors, network)
                records[engine] = dict(environment=environment, cases=cases, pageErrors=errors, externalRequests=network)
    assert all(digest(root / name) == value for name, value in inputs.items())
    result = dict(kind='optional-inline-a5-host-margins', passed=True, excludedFromDefaultAcceptance=True,
        defaultsChanged=False, defaultMarginMm=15, physicalPrinterChecked=False, macOSWKWebViewChecked=False,
        sourceFile=fixture.relative_to(root).as_posix(), sourceSHA256=digest(fixture), coreSHA256=inputs['dist/zugumi.js'],
        producerSHA256=digest(Path(__file__)), inputSHA256=inputs, results=records, failures=failures)
    write_json(output / 'host-margin-study.json', result)


if __name__ == '__main__':
    main()
