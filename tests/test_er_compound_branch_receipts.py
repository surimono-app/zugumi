"""Reject false compound-key fits and relaxed fallback ordering evidence."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tests')]
from er_compound_branch_receipts import (TARGET, TARGETS, compound_branch_conditions,
    validate_compound_branch_geometry, validate_compound_flow)
from rc40_receipt_common import file_reader
from inspect_er_compound_branch import conditions, expected_runtime_version


class CompoundBranchProducerRuntimeTests(unittest.TestCase):
    def test_pinned_before_and_candidate_after_are_separate_runtime_roles(self):
        for candidate in ("0.1.0-rc.40", "0.1.0-rc.41"):
            with self.subTest(candidate=candidate):
                self.assertEqual(expected_runtime_version("before", candidate), "0.1.0-rc.40")
                self.assertEqual(expected_runtime_version("after", candidate), candidate)
        with self.assertRaisesRegex(AssertionError, "Unexpected compound branch comparison phase"):
            expected_runtime_version("unbound", "0.1.0-rc.41")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pair(font=9):
    def table(name, x, y, key):
        return dict(name=name, layout='stacked', box=dict(x=x, y=y, width=100, height=80),
                    rows=[dict(cells=[dict(kind=kind, text=value, fontPt=font if value else None)
                          for kind, value in zip(('attribute-type', 'attribute-name', 'attribute-keys', 'attribute-comment'),
                                                 ('string', name.lower() + 'Identifier', key, ''))])])
    tables = [table('OPERATOR', 10, 60, 'PK, FK'), table('AUDIT_EVENT', 220, 10, 'PK'), table('DOCUMENT', 220, 170, 'PK')]
    padding = dict(complete=True, minimumClearancePt={key: 2.3 for key in ('left', 'right', 'top', 'bottom')},
                   minimumTitleClearancePt={key: 2.3 for key in ('left', 'right', 'top', 'bottom')})
    branch = dict(crossings=[], horizontalTangents=True)
    after = dict(fits=True, diagnostics=[], plainBranchCount=3, tables=tables,
                 dimensions=dict(widthPt=333.738, heightPt=216.003), actualSmallestTextPt=font,
                 native=dict(sourceDirection='LR', selectedDirection='LR'), padding=padding, reopenedPadding=deepcopy(padding),
                 visibility=dict(markerInkTextContacts=0, opaqueOccludedInkSamples=0, captionConflicts=[]),
                 routes=dict(crossingPairs=[], nodeTraversals=[]), branchRoutes=branch, reopenedBranchRoutes=deepcopy(branch))
    before = dict(fits=False, tables=deepcopy(tables))
    return before, after


def flow():
    source = (ROOT / TARGET).read_text()
    raw = ET.fromstring('<svg xmlns="http://www.w3.org/2000/svg" width="600pt" height="200pt" viewBox="0 0 800 267">'
        '<rect data-zg-role="paper" width="800" height="267"/><g>'
        '<g class="node" id="operator"/><g class="node" id="event"/><g class="node" id="document"/></g></svg>')
    before = deepcopy(raw)
    before.remove(before[0])
    before.set('{http://www.w3.org/1999/xlink}href', '#retained-flow-input')
    after = deepcopy(before)
    after.set('viewBox', '0 0 444 288')
    for node in after[0]:
        node.set('data-zg-er-plain-branch', 'true')
        node.set('data-zg-er-row-layout', 'stacked')
    files = {'raw.svg': ET.tostring(raw), 'probe.js': b'compiled-probe',
             'flow-source.py': b'FLOW_SCRIPT = "measured-flow-script"\n'}
    raw_hash = sha256(files['raw.svg']).hexdigest()
    source_hash = sha256(source.encode()).hexdigest()
    identities = {TARGET: source_hash,
                  'tests/er_compound_branch_controls.py': sha256(files['flow-source.py']).hexdigest()}
    shared = dict(sourceSHA256=source_hash, rawSVGFile='raw.svg', rawSVGSHA256=raw_hash,
                  probeFile='probe.js', probeSHA256=sha256(files['probe.js']).hexdigest())
    inputs = {**shared, 'scriptSourceFile': 'flow-source.py',
              'scriptSourceSHA256': identities['tests/er_compound_branch_controls.py'],
              'parameters': dict(paperName='A5', probeName='ZugumiErCompoundBranchFlowProbe',
                                 probeEntry='tests/browser_er_compound_branch.ts')}
    rows = {}
    for name in ('positive', 'stacked-disabled', 'column-exception'):
        positive = name == 'positive'
        layouts = (['stacked'] * 3 + ['columns'] * 3 + ['stacked'] * 6 if positive else
                   ['columns'] * 3 if name == 'stacked-disabled' else ['stacked'] * 3 + ['columns'])
        rows[name] = dict(accepted=positive, unchanged=not positive, attributesRestored=not positive,
            stacked=3 if positive else 0, layouts=layouts, trips=1 if name == 'column-exception' else 0,
            secondAccepted=False, secondUnchanged=True,
            beforeSVGFile=name + '-before.svg', afterSVGFile=name + '-after.svg')
        for phase, root in (('before', before), ('after', after if positive else before)):
            path = rows[name][phase + 'SVGFile']
            files[path] = ET.tostring(root)
            rows[name][phase + 'SVGSHA256'] = sha256(files[path]).hexdigest()
    data = dict(flowControls=rows, flowInputs=inputs, directControlInputs=shared,
                flowScriptSHA256=sha256(b'measured-flow-script').hexdigest(),
                cases={'compound-A5-fixed-8': dict(source=source, sourceSHA256=source_hash,
                    before=dict(svgSHA256=raw_hash))})
    return data, raw, identities, files


def check_flow(data, raw, identities, files):
    with TemporaryDirectory() as folder:
        for name, content in files.items():
            (Path(folder) / name).write_bytes(content)
        validate_compound_flow(data, require, file_reader(Path(folder), require), raw_root=raw, identities=identities)


def change_flow_svg(data, files, name, phase, change):
    row = data['flowControls'][name]
    path = row[phase + 'SVGFile']
    root = ET.fromstring(files[path])
    change(root)
    files[path] = ET.tostring(root)
    row[phase + 'SVGSHA256'] = sha256(files[path]).hexdigest()


class CompoundBranchReceiptTests(unittest.TestCase):
    def test_producer_and_reader_declare_the_same_complete_matrix(self):
        produced = {row['id']: (row['sourceFile'], {key: value for key, value in row.items()
                    if key not in ('id', 'sourceFile', 'improve')}) for row in conditions()}
        self.assertEqual(produced, compound_branch_conditions())
        self.assertEqual(len(produced), 32)
        self.assertEqual({row['id'] for row in conditions() if row['improve']}, TARGETS)

    def test_requires_reproduced_overflow_and_complete_compound_key(self):
        before, after = pair()
        validate_compound_branch_geometry(before, after, require)
        before['fits'] = True
        with self.assertRaises(ValueError):
            validate_compound_branch_geometry(before, after, require)
        before['fits'] = False
        after['tables'][0]['rows'][0]['cells'][2]['text'] = 'PK'
        with self.assertRaises(ValueError):
            validate_compound_branch_geometry(before, after, require)

    def test_requires_ordinary_and_requested_type(self):
        for font, floor in ((9, 8), (10, 10)):
            before, after = pair(font)
            validate_compound_branch_geometry(before, after, require, floor=floor)
        for font, floor in ((8.5, 8), (9, 10), (float('nan'), 8)):
            before, after = pair(font)
            with self.subTest(font=font, floor=floor), self.assertRaises(ValueError):
                validate_compound_branch_geometry(before, after, require, floor=floor)

    def test_cannot_relabel_fit_or_hide_a_physical_overflow(self):
        for change in (
            lambda row: row.update(fits=False),
            lambda row: row.update(diagnostics=[dict(code='paper.overflow')]),
            lambda row: row['dimensions'].update(widthPt=335),
            lambda row: row['dimensions'].update(heightPt=511),
            lambda row: row.update(actualSmallestTextPt=20),
            lambda row: row['native'].update(selectedDirection='TB'),
            lambda row: row.update(plainBranchCount=2),
        ):
            before, after = pair()
            change(after)
            with self.assertRaises(ValueError):
                validate_compound_branch_geometry(before, after, require)

    def test_retains_source_owned_hub_and_original_leaf_order(self):
        for change in (
            lambda row: row['tables'][1].update(name='DOCUMENT'),
            lambda row: row['tables'][1]['box'].update(y=300),
            lambda row: row['tables'][0]['box'].update(x=250),
            lambda row: row['tables'][0].update(layout='columns'),
        ):
            before, after = pair()
            change(after)
            with self.assertRaises(ValueError):
                validate_compound_branch_geometry(before, after, require)

    def test_requires_measured_gutters_and_unobstructed_routes(self):
        for change in (
            lambda row: row['padding']['minimumClearancePt'].update(left=1),
            lambda row: row['padding']['minimumTitleClearancePt'].pop('bottom'),
            lambda row: row['padding'].update(complete=False),
            lambda row: row['visibility'].update(markerInkTextContacts=1),
            lambda row: row['visibility'].update(captionConflicts=['x']),
            lambda row: row['branchRoutes'].update(horizontalTangents=False),
            lambda row: row['routes'].update(nodeTraversals=['OPERATOR']),
        ):
            before, after = pair()
            change(after)
            with self.assertRaises(ValueError):
                validate_compound_branch_geometry(before, after, require)

    def test_controls_prove_column_refusal_opt_in_and_exception_boundary(self):
        check_flow(*flow())
        for change in (
            lambda data: data['flowControls'].pop('column-exception'),
            lambda data: data['flowControls']['column-exception'].update(trips=0),
            lambda data: data['flowControls']['column-exception'].update(layouts=['stacked'] * 9),
            lambda data: data['flowControls']['stacked-disabled'].update(accepted=True),
            lambda data: data['flowControls']['positive'].update(layouts=['stacked'] * 6),
            lambda data: data['flowControls']['positive'].update(secondUnchanged=False),
            lambda data: data['flowControls']['column-exception'].update(afterSVGSHA256='b' * 64),
        ):
            data, raw, identities, files = flow()
            change(data)
            with self.assertRaises(ValueError):
                check_flow(data, raw, identities, files)

    def test_flow_binds_source_fixed_input_probe_and_frozen_script(self):
        for change in (
            lambda data: data.pop('flowInputs'),
            lambda data: data.pop('flowScriptSHA256'),
            lambda data: data['flowInputs'].update(sourceSHA256='0' * 64),
            lambda data: data['flowInputs'].update(rawSVGSHA256='0' * 64),
            lambda data: data['flowInputs'].update(probeSHA256='0' * 64),
            lambda data: data['flowInputs'].update(scriptSourceSHA256='0' * 64),
            lambda data: data['flowInputs']['parameters'].update(paperName='A4'),
        ):
            data, raw, identities, files = flow()
            change(data)
            with self.assertRaises(ValueError):
                check_flow(data, raw, identities, files)

    def test_flow_rejects_forged_stacked_claim_and_changed_table_ownership(self):
        for change in (
            lambda root: root[0][0].attrib.pop('data-zg-er-plain-branch'),
            lambda root: root[0][0].set('data-zg-er-row-layout', 'columns'),
            lambda root: root[0][0].set('id', 'unrelated-table'),
            lambda root: root.set('data-zg-er-plain-branch', 'true'),
        ):
            data, raw, identities, files = flow()
            change_flow_svg(data, files, 'positive', 'after', change)
            with self.assertRaises(ValueError):
                check_flow(data, raw, identities, files)

    def test_flow_rejects_common_but_unrelated_input_even_with_new_hashes(self):
        data, raw, identities, files = flow()
        for name in data['flowControls']:
            phases = ('before',) if name == 'positive' else ('before', 'after')
            for phase in phases:
                change_flow_svg(data, files, name, phase, lambda root: root.set('fill', 'red'))
        with self.assertRaisesRegex(ValueError, 'source-bound fixed drawing'):
            check_flow(data, raw, identities, files)

    def test_flow_rejects_different_control_input_and_false_namespace_rollback(self):
        data, raw, identities, files = flow()
        for phase in ('before', 'after'):
            change_flow_svg(data, files, 'column-exception', phase,
                            lambda root: root.set('{http://www.w3.org/1999/xlink}href', '#different-input'))
        with self.assertRaisesRegex(ValueError, 'one unmodified input'):
            check_flow(data, raw, identities, files)
        data, raw, identities, files = flow()
        change_flow_svg(data, files, 'column-exception', 'after',
                        lambda root: root.attrib.pop('{http://www.w3.org/1999/xlink}href'))
        with self.assertRaisesRegex(ValueError, 'namespace restoration'):
            check_flow(data, raw, identities, files)

    def test_flow_normalizes_only_the_known_uniform_outer_scale(self):
        data, raw, identities, files = flow()
        raw[1].set('transform', 'scale(2)')
        for name in data['flowControls']:
            phases = ('before', 'after') if name != 'positive' else ('before',)
            for phase in phases:
                def scaled_input(root):
                    root.set('viewBox', '0 0 400 133.5')
                    root.set('width', '400px')
                    root.set('height', '133.5px')
                change_flow_svg(data, files, name, phase, scaled_input)
        check_flow(data, raw, identities, files)
        raw[1].set('transform', 'scale(2) translate(1, 0)')
        with self.assertRaisesRegex(ValueError, 'unsupported outer scale'):
            check_flow(data, raw, identities, files)


if __name__ == '__main__':
    unittest.main()
