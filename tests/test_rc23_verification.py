"""Independent negative controls for current release evidence reconciliation."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import verify_rc23 as release


class CurrentGuideLinkTests(unittest.TestCase):
    def root(self, temporary, link):
        root = Path(temporary)
        for name in ('README.md', 'THIRD-PARTY-NOTICES.md', 'AGENTS.md'):
            (root / name).write_text('')
        (root / '.docs').mkdir()
        (root / 'evidence/rc23').mkdir(parents=True)
        (root / '.docs/acceptance.md').write_text(link)
        return root

    def test_current_result_is_the_only_permitted_pending_output(self):
        with TemporaryDirectory() as temporary:
            root = self.root(temporary, '[result](../evidence/rc23/verification.json)')
            self.assertEqual(release.check_current_guide_links(root), 1)
            self.assertFalse((root / 'evidence/rc23/verification.json').exists())
            (root / '.docs/acceptance.md').write_text('[missing](../evidence/rc23/other.json)')
            with self.assertRaises(ValueError):
                release.check_current_guide_links(root)

    def test_missing_historical_result_is_not_silently_accepted(self):
        with TemporaryDirectory() as temporary:
            root = self.root(temporary, '[old](../evidence/rc22/verification.json)')
            with self.assertRaises(ValueError):
                release.check_current_guide_links(root)

    def test_encoded_existing_links_work_and_escape_is_rejected(self):
        with TemporaryDirectory() as temporary:
            root = self.root(temporary, '[existing](../a%20b.txt#part) [web](https://example.test/)')
            (root / 'a b.txt').write_text('example')
            self.assertEqual(release.check_current_guide_links(root), 1)
            (root / '.docs/acceptance.md').write_text('[escape](../../outside.txt)')
            with self.assertRaises(ValueError):
                release.check_current_guide_links(root)


class CatalogueHistoryTests(unittest.TestCase):
    def row(self, name='seq-clearance-critical-both-six', warning=True):
        warnings = {paper: ['native-label-readability'] for paper in ('A4', 'A5')} if warning else {}
        return dict(id=name, path='fixtures/original.mmd', type='sequenceDiagram',
                    anchors=['complete'], sourceSHA256='a' * 64,
                    expectedDiagnostics={}, allowPaperOverflow=[], expectedWarnings=warnings,
                    papers={paper: dict(ok=True, fits=True,
                        diagnostics=[dict(code='native-label-readability')] if warning else [],
                        profile=dict(readability=dict(complete=True, wordSplits=1 if warning else 0, stackedLabels=0)))
                        for paper in ('A4', 'A5')})

    def test_declared_warning_can_be_removed_only_for_measured_repair(self):
        old, current = self.row(), self.row(warning=False)
        self.assertEqual(release.validate_catalogue_history([current], [old], 'fixture'),
                         ['seq-clearance-critical-both-six'])

    def test_other_metadata_and_warning_allowances_cannot_drift(self):
        old = self.row()
        for field, value in [('allowPaperOverflow', ['A5']), ('expectedDiagnostics', {'A5': ['paper.overflow']}),
                             ('anchors', []), ('path', 'fixtures/other.mmd'), ('sourceSHA256', 'b' * 64)]:
            current = self.row(warning=False); current[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                release.validate_catalogue_history([current], [old], 'fixture')

    def test_removed_warning_still_requires_actual_clean_complete_measurement(self):
        old = self.row()
        for mutation in ('warning', 'split', 'incomplete', 'overflow', 'failure'):
            current = self.row(warning=False); item = current['papers']['A5']
            if mutation == 'warning': item['diagnostics'] = [dict(code='native-label-readability')]
            elif mutation == 'split': item['profile']['readability']['wordSplits'] = 1
            elif mutation == 'incomplete': item['profile']['readability']['complete'] = False
            elif mutation == 'overflow': item['fits'] = False
            else: item['ok'] = False
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_catalogue_history([current], [old], 'fixture')

    def test_unlisted_source_cannot_rewrite_its_diagnostic_declaration(self):
        with self.assertRaises(ValueError):
            release.validate_catalogue_history([self.row('different-case', False)], [self.row('different-case')], 'fixture')

    def test_duplicate_or_removed_original_is_rejected(self):
        old = self.row(); current = self.row(warning=False)
        for rows in ([], [current, current]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                release.validate_catalogue_history(rows, [old], 'fixture')


class IdentifierContactTests(unittest.TestCase):
    def row(self):
        return dict(identifierRows=[dict(text='Condition', box=dict(x=10,y=10,width=20,height=5),
                                         background=dict(x=8,y=8,width=24,height=9))],
                    activationBoxes=[dict(x=0,y=0,width=5,height=40)],
                    messageBoxes=[dict(x=0,y=30,width=40,height=1)], identifierContacts=[])

    def test_separate_ink_is_accepted(self):
        self.assertEqual(release.identifier_contacts(self.row(), 'fixture'), [])

    def test_background_contact_cannot_be_hidden_by_clear_text(self):
        row = self.row(); row['activationBoxes'][0] = dict(x=7,y=9,width=2,height=5)
        self.assertEqual(release.identifier_contacts(row, 'fixture'), [dict(caption=0,kind='activation',index=0)])

    def test_message_contact_is_recomputed_independent_of_summary(self):
        row = self.row(); row['messageBoxes'][0]['y'] = 12
        self.assertEqual(release.identifier_contacts(row, 'fixture'), [dict(caption=0,kind='message',index=0)])

    def test_nonfinite_or_missing_observation_is_not_a_clean_result(self):
        for mutation in ('nan', 'missing', 'negative'):
            row = self.row()
            if mutation == 'nan': row['identifierRows'][0]['box']['x'] = float('nan')
            elif mutation == 'missing': del row['activationBoxes']
            else: row['messageBoxes'][0]['width'] = -1
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.identifier_contacts(row, 'fixture')


class SequenceRepaintControlTests(unittest.TestCase):
    def svg(self):
        return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
                '<line class="actor-line" x1="20" y1="0" x2="20" y2="100"/>'
                '<rect class="activation0" x="18" y="10" width="4" height="30"/>'
                '<path class="messageLine0" d="M20,60 L80,60"/>'
                '<rect data-zg-sequence-caption-background="true" x="40" y="10" width="20" height="10"/>'
                '<text class="loopText" x="50" y="20">APIReady</text></svg>')

    def variant(self, mode):
        text = self.svg()
        classes = ('actor-line', 'activation0', 'messageLine0') if mode == 'ink' else ('loopText',)
        for value in classes:
            text = text.replace('class="' + value + '"',
                                'class="' + value + '" style="visibility: hidden !important;"')
        return text

    def test_identity_and_exact_visibility_controls_preserve_the_drawing(self):
        release.validate_sequence_control_svg(self.svg(), self.svg(), 'identity', 'fixture')
        for mode in ('ink', 'caption'):
            release.validate_sequence_control_svg(self.svg(), self.variant(mode), mode, 'fixture')

    def test_ink_control_cannot_hide_caption_or_move_a_message(self):
        current = self.variant('ink')
        bad = [current.replace('>APIReady<', '>Ready<'), current.replace('M20,60', 'M20,61'),
               current.replace('class="loopText"', 'class="loopText" visibility="hidden"')]
        for changed in bad:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                release.validate_sequence_control_svg(self.svg(), changed, 'ink', 'fixture')

    def test_caption_control_cannot_change_its_background_or_paint(self):
        current = self.variant('caption')
        for changed in (current.replace('width="20"', 'width="21"'),
                        current.replace('hidden !important;', 'hidden !important; fill:red;'),
                        current.replace('hidden !important;', 'hidden;')):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                release.validate_sequence_control_svg(self.svg(), changed, 'caption', 'fixture')

    def test_identity_control_cannot_change_namespace_or_drop_ink(self):
        for changed in (self.svg().replace('http://www.w3.org/2000/svg', 'urn:other'),
                        self.svg().replace('class="activation0"', 'class="activation0" display="none"')):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                release.validate_sequence_control_svg(self.svg(), changed, 'identity', 'fixture')


if __name__ == '__main__':
    unittest.main()
