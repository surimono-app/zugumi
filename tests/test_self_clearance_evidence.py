"""Reject forged self-clearance success using immutable measured RC26 inputs."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT
from verify_sequence_self import saved_svg, source_contract, validate_self_geometry
from verify_rc24 import validate_height_observation


class SelfClearanceEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = ROOT / 'evidence/rc26/height-controls'
        record = json.loads((base / 'height-preservation-chromium.json').read_text())
        row = record['cases']['self-message']
        cls.raw = (base / row['before']['svgFile']).read_text()
        cls.source = row['originalSource']
        cls.observation = row['beforeGeometry']

    def setUp(self):
        source_contract(self.raw, self.source, 'unmodified measured input')
        validate_height_observation(self.observation, self.raw, 'unmodified measured input')

    def test_forged_sender_or_event_identity_is_rejected(self):
        for attribute, value in [('data-from', 'P2'), ('data-to', 'P2'), ('data-id', 'i99')]:
            root = ET.fromstring(self.raw)
            event = next(e for e in root.iter() if e.get('data-et') == 'message' and e.get('data-from') == e.get('data-to'))
            event.set(attribute, value)
            with self.subTest(attribute=attribute), self.assertRaises(ValueError):
                source_contract(ET.tostring(root, encoding='unicode'), self.source, 'forged success')

    def test_unchanged_text_does_not_hide_replaced_self_arrowhead(self):
        root = ET.fromstring(self.raw)
        event = next(e for e in root.iter() if e.get('data-et') == 'message' and e.get('data-from') == e.get('data-to'))
        marker = next(e for e in root.iter() if e.tag.endswith('marker') and event.get('marker-end') == 'url(#' + e.get('id') + ')')
        marker[0].set('d', 'M 1,2 L 6,7 M 6,2 L 1,7')
        with self.assertRaises(ValueError):
            source_contract(ET.tostring(root, encoding='unicode'), self.source, 'forged success')

    def test_frame_or_branch_heading_cannot_be_reassigned(self):
        for mode in ('id', 'heading'):
            root = ET.fromstring(self.raw)
            group = next(e for e in root.iter() if e.get('data-et') == 'control-structure')
            if mode == 'id': group.set('data-id', 'i99')
            else:
                title = next(e for e in group.iter() if 'sectionTitle' in e.get('class', '').split())
                for child in list(title): title.remove(child)
                title.text = '[Other branch]'
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                source_contract(ET.tostring(root, encoding='unicode'), self.source, 'forged success')

    def test_forged_success_and_matching_observation_do_not_allow_nonself_x(self):
        root, shapes = validate_height_observation(self.observation, self.raw, 'original')
        first = next(e for e in root.iter() if 'messageText' in e.get('class', '').split())
        index = shapes.index(first); delta = 7
        first.set('x', str(float(first.get('x')) + delta))
        forged = deepcopy(self.observation)
        changed = forged['shapes'][index]
        changed['attributes']['x'] = first.get('x')
        changed['localBox']['x'] += delta
        changed['box']['x'] += delta * changed['matrix']['a']
        with self.assertRaisesRegex(ValueError, 'non-self row moved'):
            validate_self_geometry(self.raw, ET.tostring(root, encoding='unicode'), self.observation,
                                   forged, self.source, 'forged applied=true', applied=True)

    def test_success_flag_does_not_override_changed_svg_file_bytes(self):
        with TemporaryDirectory(prefix='zugumi-self-tamper-') as directory:
            path = Path(directory) / 'drawing.svg'; path.write_text(self.raw)
            reference = dict(svgFile='drawing.svg', svgSHA256=sha256(path.read_bytes()).hexdigest(), applied=True)
            self.assertEqual(saved_svg(directory, reference, 'original'), self.raw)
            path.write_text(self.raw.replace('inspect', 'changed', 1))
            with self.assertRaisesRegex(ValueError, 'actual saved SVG hash'):
                saved_svg(directory, reference, 'forged applied=true')


if __name__ == '__main__':
    unittest.main()
