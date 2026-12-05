"""Reject RC21 evidence that rewrites its actual RC20 comparison history."""

from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import verify_rc21 as release


def hashed(value):
    return sha256(value).hexdigest()


class ReleaseHistoryTests(unittest.TestCase):
    def fixture(self, temporary):
        root = Path(temporary) / 'project'
        (root / 'evidence/rc20').mkdir(parents=True)
        (root / 'scripts').mkdir()
        core = b'actual-previous-core'
        files = {'dist/zugumi.js': core, 'scripts/verify_rc20.py': b'previous-verifier'}
        evidence = {'proof.svg': b'<svg><text>previous drawing</text></svg>'}
        for engine in ('chromium', 'webkit'):
            evidence['development-' + engine + '.json'] = json.dumps(
                {'coreSHA256': hashed(core), 'cases': []}).encode()
        record = {'release': '0.1.0-rc.20', 'bundleSHA256': {'dist/zugumi.js': hashed(core)},
                  'evidenceSHA256': {name: hashed(data) for name, data in evidence.items()}}
        receipt = json.dumps(record).encode()
        for name, data in evidence.items():
            files['evidence/rc20/' + name] = data
        files['evidence/rc20/verification.json'] = receipt
        for name, data in files.items():
            destination = root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        archive = Path(temporary) / 'previous.zip'
        with ZipFile(archive, 'w') as zipped:
            for name, data in files.items():
                zipped.writestr('zugumi/' + name, data)
        settings = dict(ROOT=root, BASE_CORE=hashed(core), BASE_ARCHIVE=hashed(archive.read_bytes()),
                        BASE_VERIFICATION=hashed(receipt))
        return root, archive, settings

    def test_history_binds_the_archive_core_receipt_and_every_retained_evidence_file(self):
        with TemporaryDirectory() as temporary, ExitStack() as stack:
            root, archive, settings = self.fixture(temporary)
            for name, value in settings.items():
                stack.enter_context(patch.object(release, name, value))
            previous, catalogues, summary = release.baseline(archive)
            self.assertEqual(previous['release'], '0.1.0-rc.20')
            self.assertEqual(set(catalogues), {'chromium', 'webkit'})
            self.assertEqual(summary['preservedEvidenceFiles'], 3)
            self.assertEqual(summary['previousArchiveSHA256'], hashed(archive.read_bytes()))
            proof = root / 'evidence/rc20/proof.svg'
            proof.write_text('<svg><text>replaced drawing</text></svg>')
            with self.assertRaisesRegex(ValueError, 'historical'):
                release.baseline(archive)

    def test_history_rejects_rewritten_verifier_and_wrong_archive(self):
        with TemporaryDirectory() as temporary, ExitStack() as stack:
            root, archive, settings = self.fixture(temporary)
            for name, value in settings.items():
                stack.enter_context(patch.object(release, name, value))
            (root / 'scripts/verify_rc20.py').write_text('changed history')
            with self.assertRaisesRegex(ValueError, 'verifier'):
                release.baseline(archive)
            wrong = Path(temporary) / 'wrong.zip'
            wrong.write_bytes(b'not the previous archive')
            with self.assertRaisesRegex(ValueError, 'RC20 source ZIP'):
                release.baseline(wrong)


class ErRecordEvidenceTests(unittest.TestCase):
    def fixture(self):
        def cell(kind, text, row, x, y, width):
            return {'kind': kind, 'elementClass': 'label ' + kind, 'rowIndex': row,
                    'text': text, 'lines': [text], 'fontPt': 9 if text else None,
                    'box': {'x': x, 'y': y, 'width': width, 'height': 8 if text else 0},
                    'paint': [[text, 'rgb(0, 0, 0)', 'sans-serif', '400', 'normal', 'none']] if text else []}
        rows = []
        for index, y in enumerate((12, 32)):
            rows.append({'index': index, 'box': {'x': 0, 'y': y, 'width': 100, 'height': 20},
                         'cells': [cell('attribute-type', 'string', index, 2, y + 2, 20),
                                   cell('attribute-name', 'id' if index == 0 else 'name', index, 30, y + 2, 25),
                                   cell('attribute-keys', 'PK' if index == 0 else '', index, 68, y + 2, 10 if index == 0 else 0),
                                   cell('attribute-comment', '', index, 88, y + 2, 0)]})
        table = {'nodeId': 'entity-account', 'name': 'ACCOUNT',
                 'title': cell('name', 'ACCOUNT', -1, 20, 2, 60),
                 'box': {'x': 0, 'y': 0, 'width': 100, 'height': 52},
                 'layout': 'columns', 'reflow': False, 'rows': rows,
                 'dividers': [{'x': 25, 'y': 12, 'width': 0, 'height': 40}],
                 'colors': ['["white","black","none"]']}
        return {'ok': True, 'sourcePreserved': True, 'sourceSHA256': 'a' * 64,
                'fits': True, 'broken': [], 'coordinateSpace': 'svg-root', 'tables': [table],
                'captions': [], 'text': ['ACCOUNT', 'string', 'id', 'PK', 'string', 'name'],
                'edges': [], 'routes': {'endpoints': [], 'crossingPairs': [], 'nodeTraversals': []},
                'dimensions': {'widthPt': 100, 'heightPt': 52},
                'native': {'selectedDirection': 'LR', 'sourceDirection': 'LR', 'considered': 1,
                           'smallestTextPt': 9, 'outsideLabels': 0, 'overfullLabels': 0, 'overlappingLabels': 0}}

    def test_er_layout_preserves_each_attribute_and_rejects_hidden_geometric_changes(self):
        before = self.fixture()
        release.validate_er_record_pair(before, deepcopy(before), 'fixture', fixed=True)
        for mutation in ('key-row', 'role', 'paint', 'column', 'overlap', 'font', 'header-overpaint', 'fixed-layout'):
            after = deepcopy(before)
            row = after['tables'][0]['rows'][0]
            if mutation == 'key-row':
                row['cells'][2]['box']['y'] = 35
            elif mutation == 'role':
                row['cells'][2]['kind'] = 'attribute-name'
            elif mutation == 'paint':
                row['cells'][2]['paint'][0][1] = 'rgb(255, 255, 255)'
            elif mutation == 'column':
                row['cells'][1]['box']['x'] = 22
            elif mutation == 'overlap':
                row['cells'][2]['box']['x'] = 40
            elif mutation == 'font':
                row['cells'][2]['fontPt'] = 7.9
            elif mutation == 'header-overpaint':
                after['tables'][0]['dividers'].append({'x': 0, 'y': 12, 'width': 100, 'height': 0})
            else:
                after['tables'][0]['layout'] = 'stacked'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_er_record_pair(before, after, 'fixture', fixed=mutation == 'fixed-layout')


class MarkerEvidenceTests(unittest.TestCase):
    def test_native_stroke_boundary_evidence_rejects_false_empty_samples_and_different_patch(self):
        path = ROOT / 'evidence/rc21/state/label-background-chromium.json'
        controls = json.loads(path.read_text())['controls']
        safe = controls['three-lines-arrow-stroke-under-text']
        hit = controls['three-lines-arrow-stroke-intersection']
        release.validate_state_stroke_receipt(safe['browserInkAudit'], 'safe', crossing=False, patches=safe['after']['patches'])
        release.validate_state_stroke_receipt(hit['browserInkAudit'], 'hit', crossing=True, patches=[])
        for mutation in ('missing-hit', 'calibration', 'samples', 'candidate', 'witness', 'hit-transform', 'painted-patch'):
            ink, patches = deepcopy(hit['browserInkAudit']), []
            if mutation == 'missing-hit': ink['strokeHits'] = 0
            elif mutation == 'calibration': ink['calibration']['strokeInside'] = False
            elif mutation == 'samples': ink['samples'] -= 1
            elif mutation == 'candidate': ink['candidate']['right'] += .1
            elif mutation == 'witness': ink['witness']['text']['x'] += 1
            elif mutation == 'hit-transform': ink['firstStroke']['marker']['x'] += 1
            else: patches = deepcopy(safe['after']['patches'])
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_state_stroke_receipt(ink, 'fixture', crossing=True, patches=patches)
        patches = deepcopy(safe['after']['patches'])
        patches[0]['width'] += .1
        with self.assertRaisesRegex(ValueError, 'actual paper patch'):
            release.validate_state_stroke_receipt(safe['browserInkAudit'], 'safe', crossing=False, patches=patches)

    def test_marker_control_rejects_wrong_mutation_and_unrelated_input_changes(self):
        svg = ET.fromstring('<svg><defs><marker><path d="M0,0 L1,1" style="fill:black"/></marker></defs>'
                            '<path data-edge="true" d="M0,0 L40,20"/></svg>')
        mutated = deepcopy(svg)
        next(node for node in mutated.iter() if node.get('style')).set('style', 'fill:black;stroke-linejoin:bevel')
        release.validate_marker_control_input(svg, mutated, 'bevel', 'fixture')
        for mutation in ('wrong-style', 'wrong-edge', 'unrelated-text'):
            bad = deepcopy(mutated)
            if mutation == 'wrong-style':
                next(node for node in bad.iter() if node.get('style')).set('style', 'fill:black;stroke-linejoin:round')
            elif mutation == 'wrong-edge':
                next(node for node in bad.iter() if node.get('data-edge')).set('d', 'M1,1 L40,20')
            else:
                ET.SubElement(bad, 'text').text = 'unrelated'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_marker_control_input(svg, bad, 'bevel', 'fixture')

    def test_native_hit_agreement_rejects_missed_ink_duplicate_variants_and_changed_sampling(self):
        rows = [{'strokeWidth': width, 'join': join, 'miterLimit': limit, 'tested': 7777, 'painted': 50, 'missed': 0}
                for width in (0, 1, 4, 8) for join in ('miter', 'bevel') for limit in (1, 4)]
        release.validate_native_stroke_agreement(rows, 'fixture')
        for mutation in ('miss', 'duplicate', 'count', 'no-ink', 'round', 'boolean'):
            bad = deepcopy(rows)
            if mutation == 'miss': bad[0]['missed'] = 1
            elif mutation == 'duplicate': bad[-1] = deepcopy(bad[0])
            elif mutation == 'count': bad[0]['tested'] -= 1
            elif mutation == 'no-ink': bad[0]['painted'] = 0
            elif mutation == 'round': bad[0]['join'] = 'round'
            else: bad[0]['missed'] = False
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_native_stroke_agreement(bad, 'fixture')

    def test_marker_only_change_cannot_move_text_even_with_unchanged_path_geometry(self):
        receipt = json.loads((ROOT / 'evidence/rc20/state/state-identifier-fit-chromium.json').read_text())
        before = deepcopy(receipt['fixed']['state-fit-edge-lr-A5']['after'])
        before['textGeometry'] = [{'text': 'Result', 'attributes': ['10', '20', None, None, 'middle', None, '12'],
                                   'matrix': [1, 0, 0, 1, 0, 0]}]
        release.validate_state_marker_pair(before, deepcopy(before), 'fixture', fixed=True)
        for mutation in ('position', 'transform', 'font', 'text'):
            after = deepcopy(before)
            if mutation == 'position': after['textGeometry'][0]['attributes'][0] = '11'
            elif mutation == 'transform': after['textGeometry'][0]['matrix'][4] = 1
            elif mutation == 'font': after['minPaintPt'] -= .1
            else: after['textGeometry'][0]['text'] = 'Other'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_state_marker_pair(before, after, 'fixture', fixed=True)


class SequenceClearanceEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = ROOT / 'evidence/rc21/sequence/clearance-controls-chromium.json'
        cls.record = json.loads(cls.path.read_text())

    def test_activation_clearance_rejects_member_time_ink_and_stroke_cover_changes(self):
        pair = self.record['controls']['activation-A5-available']
        before, after = pair['before'], pair['after']
        release.validate_sequence_clearance_pair(before, after, 'fixture', kind='activation', control='available')
        for mutation in ('members', 'time', 'style', 'static', 'activation', 'cover-stroke', 'transparent', 'unsafe-move'):
            bad = deepcopy(after)
            control = 'available'
            if mutation == 'members': bad['frames'][0]['participants'].append('P3')
            elif mutation == 'time': bad['frames'][0]['y'][0][0] = '110'
            elif mutation == 'style': bad['frames'][0]['style'][0][2] = 'none'
            elif mutation == 'static': bad['staticInkSHA256'] = 'f' * 64
            elif mutation == 'activation': bad['activations'][0]['box']['width'] += 1
            elif mutation == 'cover-stroke':
                bar = bad['activations'][0]
                # Touch only the painted half-stroke outside the fill box.
                bad['backgrounds'][0].update(x=bar['box']['x']+bar['box']['width']+.1,
                    y=bar['box']['y']+1, width=.2, height=2)
            elif mutation == 'transparent': control = 'transparent-paper'
            else: control = 'activation-in-lane'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_sequence_clearance_pair(before, bad, 'fixture', kind='activation', control=control)

    def test_generated_blank_requires_authored_location_and_unknown_remains_partial(self):
        pair = self.record['controls']['blank-A5-valid']
        release.validate_sequence_clearance_pair(pair['before'], pair['after'], 'fixture', kind='blank', control='valid')
        after = deepcopy(pair['after'])
        after['audit']['details'][0]['lines'].remove('')
        with self.assertRaisesRegex(ValueError, 'blank boundary'):
            release.validate_sequence_clearance_pair(pair['before'], after, 'fixture', kind='blank', control='valid')
        for control in ('remove-marker', 'move-row', 'wrong-marker', 'author-zero-width'):
            pair = self.record['controls']['blank-A5-' + control]
            release.validate_sequence_clearance_pair(pair['before'], pair['after'], 'fixture', kind='blank', control=control)
            after = deepcopy(pair['after'])
            after['audit'] = deepcopy(self.record['controls']['blank-A5-valid']['after']['audit'])
            with self.subTest(control=control), self.assertRaisesRegex(ValueError, 'measured zero'):
                release.validate_sequence_clearance_pair(pair['before'], after, 'fixture', kind='blank', control=control)

    def test_saved_rectangles_and_frame_membership_cannot_disagree_with_metadata(self):
        row = self.record['controls']['activation-A5-scaled-activation']['after']
        svg = ET.fromstring((self.path.parent / row['svgFile']).read_text())
        release.validate_sequence_snapshot(svg, row, 'fixture')
        for mutation in ('stroke', 'box', 'paper-colour', 'members', 'font-text'):
            bad = deepcopy(row)
            if mutation == 'stroke': bad['activations'][0]['stroke'] = 0
            elif mutation == 'box': bad['activations'][0]['box']['x'] += 1
            elif mutation == 'paper-colour': bad['backgrounds'][0]['fill'] = 'rgb(0, 0, 0)'
            elif mutation == 'members': bad['frames'][0]['participants'].append('P3')
            else: bad['text'] += 'X'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_sequence_snapshot(svg, bad, 'fixture')


if __name__ == '__main__':
    unittest.main()
