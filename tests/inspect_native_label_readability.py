"""Read actual native SVG rows and audit source-matched line breaks offline."""

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, write_json


AUDIT = r"""({svg, kind, source}) => {
 document.body.innerHTML=svg;
 const root=document.querySelector('svg');
 const before=root.outerHTML;
 const result=ZugumiNativeReadabilityProbe(root,kind,source);
 if(root.outerHTML!==before) throw Error('Audit changed the SVG');
 return result;
}"""


def inspect(page, source, svg, kind="stateDiagram-v2"):
    return page.evaluate(AUDIT, dict(source=source, svg=svg, kind=kind))


def controls(page):
    svg_start = '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="400">'
    node_start = '<g class="node"><text>'
    row = lambda text: f'<tspan class="row">{text}</tspan>'
    node = lambda lines: node_start + ''.join(row(text) for text in lines) + '</text></g>'
    source = 'stateDiagram-v2\nstate "AuthenticationService" as A'
    rows = {}
    rows['fracture'] = inspect(page, source, svg_start + node(['AuthenticationServ', 'ice']) + '</svg>')
    assert rows['fracture']['complete'] and rows['fracture']['wordSplits'] == 1
    rows['camelCase'] = inspect(page, source, svg_start + node(['Authentication', 'Service']) + '</svg>')
    assert rows['camelCase']['complete'] and rows['camelCase']['wordSplits'] == 0
    assert rows['camelCase']['signature'] == rows['fracture']['signature']
    rows['authored'] = inspect(page, source.replace('Service', 'Serv<br/>ice'), svg_start + node(['AuthenticationServ', 'ice']) + '</svg>')
    assert rows['authored']['complete'] and rows['authored']['wordSplits'] == 0
    assert rows['authored']['signature'] != rows['fracture']['signature']
    rows['descriptionAfterDeclaration'] = inspect(page, 'stateDiagram-v2\nstate A\nA: AuthenticationService', svg_start + node(['AuthenticationServ', 'ice']) + '</svg>')
    assert rows['descriptionAfterDeclaration']['complete'] and rows['descriptionAfterDeclaration']['wordSplits'] == 1, rows['descriptionAfterDeclaration']

    inline = '<g class="node"><text><tspan x="0" y="20">token</tspan><tspan x="40" y="20"> received</tspan><tspan x="0" y="40">correctly</tspan></text></g>'
    rows['sameBaseline'] = inspect(page, 'stateDiagram-v2\nstate "token received correctly" as A', svg_start + inline + '</svg>')
    assert rows['sameBaseline']['complete'] and rows['sameBaseline']['details'][0]['lines'] == ['token received', 'correctly']
    outer = '<g class="node"><text><tspan class="row"><tspan>token</tspan><tspan> received</tspan></tspan></text></g>'
    rows['innerWords'] = inspect(page, 'stateDiagram-v2\nstate "token received" as A', svg_start + outer + '</svg>')
    assert rows['innerWords']['complete'] and rows['innerWords']['details'][0]['lines'] == ['token received']

    html = '<g class="node"><foreignObject width="100" height="100"><div xmlns="http://www.w3.org/1999/xhtml" style="font:16px sans-serif;white-space:nowrap">AuthenticationServ<br/>ice</div></foreignObject></g>'
    rows['foreignObject'] = inspect(page, source, svg_start + html + '</svg>')
    assert rows['foreignObject']['complete'] and rows['foreignObject']['wordSplits'] == 1
    html_wrapped = '<g class="node"><foreignObject width="50" height="300"><div xmlns="http://www.w3.org/1999/xhtml" style="font:16px monospace;overflow-wrap:anywhere">AuthenticationService</div></foreignObject></g>'
    rows['htmlSoftWrap'] = inspect(page, source, svg_start + html_wrapped + '</svg>')
    assert rows['htmlSoftWrap']['complete'] and rows['htmlSoftWrap']['wordSplits'] > 0

    conditions = ''.join(f'<text class="loopText" x="20" y="{20 + 18 * i}"><tspan>{text}</tspan></text>' for i, text in enumerate('[追加の確認が必要]'))
    seq_source = 'sequenceDiagram\nparticipant A\nparticipant B\nopt 追加の確認が必要\nA->>B: 確認\nend'
    rows['stack'] = inspect(page, seq_source, svg_start + conditions + '</svg>', 'sequenceDiagram')
    assert rows['stack']['complete'] and rows['stack']['stackedLabels'] == 1
    rows['explicitStack'] = inspect(page, seq_source.replace('追加の確認が必要', '<br/>'.join('追加の確認が必要')), svg_start + conditions + '</svg>', 'sequenceDiagram')
    assert rows['explicitStack']['complete'] and rows['explicitStack']['stackedLabels'] == 0

    group = lambda label, contents, classes='statediagram-state statediagram-cluster': f'<g class="{classes}"><g class="cluster-label"><text>{row(label)}</text></g>{contents}</g>'
    nested_source = 'stateDiagram-v2\nstate "AuthenticationServ<br/>ice" as Process {\n direction TB\n state "AuthenticationService" as Child\n [*] --> Child\n}\n[*] --> Process'
    nested_svg = group('AuthenticationServ', node(['AuthenticationServ', 'ice'])).replace('<g class="cluster-label"><text>' + row('AuthenticationServ'), '<g class="cluster-label"><text>' + row('AuthenticationServ') + row('ice'))
    rows['nestedOwners'] = inspect(page, nested_source, svg_start + nested_svg + '</svg>')
    assert rows['nestedOwners']['complete'] and rows['nestedOwners']['measuredLabels'] == 2 and rows['nestedOwners']['wordSplits'] == 1, rows['nestedOwners']
    assert next(label for label in rows['nestedOwners']['details'] if label['role'] == 'group')['wordSplits'] == 0
    assert next(label for label in rows['nestedOwners']['details'] if label['role'] == 'node')['wordSplits'] == 1

    deep_source = 'stateDiagram-v2\nstate Outer {\n direction LR\n state "InnerScope" as Inner {\n direction TB\n state Child\n }\n}\n[*] --> Outer'
    deep_svg = group('Outer', group('InnerScope', node(['Child']), 'cluster'), 'cluster')
    rows['nestedTwoLevels'] = inspect(page, deep_source, svg_start + deep_svg + '</svg>')
    assert rows['nestedTwoLevels']['complete'] and rows['nestedTwoLevels']['measuredLabels'] == 3, rows['nestedTwoLevels']

    duplicate_svg = group('Left', node(['Same'])) + group('Right', node(['Same']))
    for label, statement in [('duplicateNestedId', 'state Same'), ('duplicateImplicitId', '[*] --> Same')]:
        duplicate_source = f'stateDiagram-v2\nstate Left {{\n {statement}\n}}\nstate Right {{\n {statement}\n}}'
        rows[label] = inspect(page, duplicate_source, svg_start + duplicate_svg + '</svg>')
        assert not rows[label]['complete'] and rows[label]['reasons'], rows[label]
    rows['unclosedGroup'] = inspect(page, deep_source.replace('}\n[*] --> Outer', '[*] --> Outer'), svg_start + deep_svg + '</svg>')
    assert not rows['unclosedGroup']['complete'], rows['unclosedGroup']

    rows['unmatched'] = inspect(page, source, svg_start + node(['different']) + '</svg>')
    rows['missing'] = inspect(page, source, svg_start + '</svg>')
    rows['ambiguous'] = inspect(page, source + '\nstate "AuthenticationServ<br/>ice" as B', svg_start + node(['AuthenticationServ', 'ice']) + node(['AuthenticationServ', 'ice']) + '</svg>')
    rows['nested'] = inspect(page, source + '\nstate Container {\nstate Inner\n}', svg_start + node(['AuthenticationService']) + '</svg>')
    rows['unsupported'] = inspect(page, 'classDiagram\nclass A', svg_start + '</svg>', 'classDiagram')
    rows['overLimit'] = inspect(page, source + '\n%%' + 'x' * 16384, svg_start + node(['AuthenticationService']) + '</svg>')
    for name in ['unmatched', 'missing', 'ambiguous', 'nested', 'unsupported', 'overLimit']:
        assert not rows[name]['complete'] and rows[name]['reasons'], name
    assert rows['unmatched']['unmeasuredLabels'] == rows['missing']['unmeasuredLabels'] == 1
    return rows


def run(args):
    with tempfile.TemporaryDirectory(prefix="zugumi-label-readability-") as tmp:
        folder = Path(tmp)
        probe = folder / 'probe.js'
        subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_native_readability.ts'), '--target', 'browser', '--outfile', str(probe)], check=True, capture_output=True, text=True)
        (folder / 'host.html').write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><script src="probe.js"></script><body></body></html>')
        with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
            page = ctx.new_page()
            page.goto((folder / 'host.html').as_uri())
            cases = controls(page)
            baseline = {}
            if args.evidence_dir:
                for fixture_dir, kind in [('state-refinement-cases', 'stateDiagram-v2'), ('sequence-refinement-cases', 'sequenceDiagram')]:
                    for fixture in sorted((ROOT / 'fixtures' / fixture_dir).glob('*.mmd')):
                        for paper in ('A4', 'A5'):
                            name = fixture.stem + '-' + paper
                            svg = args.evidence_dir / (name + '.svg')
                            if not svg.exists():
                                continue
                            result = inspect(page, fixture.read_text(), svg.read_text(), kind)
                            baseline[name] = dict(svgSHA256=sha256(svg.read_bytes()).hexdigest(), **result)
                            if 'note-control' in name:
                                assert not result['complete'], name
                            else:
                                assert result['complete'], (name, result)
                            if name.startswith('state-compact-explicit'):
                                assert result['wordSplits'] == result['stackedLabels'] == 0, name
                            if name.startswith('seq-explicit-twelve'):
                                explicit = next(label for label in result['details'] if '<br/>' in label['label'])
                                assert explicit['wordSplits'] == 0 and not explicit['stacked'], name
                            if name == 'seq-self-six-A5':
                                assert result['stackedLabels'] == 1, result
            if args.identifiers_svg:
                source = (ROOT / 'fixtures/state-refinement-cases/state-compact-identifiers.mmd').read_text()
                result = inspect(page, source, args.identifiers_svg.read_text())
                assert result['complete'] and result['wordSplits'] == 1, result
                baseline['identifier-fracture'] = dict(svgSHA256=sha256(args.identifiers_svg.read_bytes()).hexdigest(), **result)
            if args.state_svg_dir:
                if not args.state_source:
                    raise ValueError('--state-svg-dir requires --state-source')
                files = sorted(args.state_svg_dir.glob(args.state_source.stem + '-*.svg'))
                assert files, 'No actual composite-state SVG files found'
                for svg in files:
                    result = inspect(page, args.state_source.read_text(), svg.read_text())
                    assert result['complete'], (svg.name, result)
                    assert any(label['role'] == 'group' for label in result['details']), svg.name
                    baseline[svg.stem] = dict(svgSHA256=sha256(svg.read_bytes()).hexdigest(), **result)
            assert not network
            write_json(args.output, dict(environment=env, moduleSHA256=sha256((ROOT / 'src/native-label-readability.ts').read_bytes()).hexdigest(), controls=cases, baseline=baseline, externalRequests=network))
            print(args.browser, len(cases), 'controls,', len(baseline), 'actual SVG audits passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', choices=['chromium', 'webkit'], default='chromium')
    parser.add_argument('--evidence-dir', type=Path)
    parser.add_argument('--identifiers-svg', type=Path)
    parser.add_argument('--state-svg-dir', type=Path)
    parser.add_argument('--state-source', type=Path)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/rc19/native-readability.json')
    run(parser.parse_args())
