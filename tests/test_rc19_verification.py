"""RC19 quality evidence must describe the actual source intent and line breaks."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from verify_readability_record import validate_readability
import verify_rc19 as release

def signature(entries, kind='stateDiagram-v2'):
    return json.dumps([kind, [[role, json.dumps([glyphs, hard, spaces], ensure_ascii=False, separators=(',', ':'))]
                             for role, glyphs, hard, spaces in entries]], ensure_ascii=False, separators=(',', ':'))


def audit(label='AuthenticationService', lines=None, *, splits=0, stacked=False,
          glyphs=None, hard=(), spaces=(), role='node'):
    glyphs = list(label) if glyphs is None else glyphs
    return {
        'complete': True, 'measuredLabels': 1, 'unmeasuredLabels': 0,
        'wordSplitLabels': int(splits > 0), 'wordSplits': splits, 'stackedLabels': int(stacked),
        'signature': signature([(role, glyphs, list(hard), list(spaces))]), 'reasons': [],
        'details': [{'role': role, 'label': label, 'lines': lines or [label], 'wordSplits': splits, 'stacked': stacked}],
    }


def unknown():
    return {**audit(), 'complete': False, 'measuredLabels': 0, 'unmeasuredLabels': 1,
            'details': [], 'reasons': ['source-label-unmatched']}


def native_record(reading=None):
    trial = {'strategy': 'standard', 'selected': True, 'rendered': True,
             'widthPt': 100, 'heightPt': 80, 'fitSmallestTextPt': 9,
             'fitsAtPlannedScale': True, 'outsideLabels': 0,
             'overfullLabels': 0, 'overlappingLabels': 0}
    result = {'considered': 1, 'layoutScale': 1, 'smallestTextPt': 9, 'trials': [trial]}
    if reading is not None:
        result['readability'] = reading
        if reading['complete']:
            trial.update(wordSplits=reading['wordSplits'], stackedLabels=reading['stackedLabels'])
    return result


class ReadabilityReceiptTests(unittest.TestCase):
    def accept(self, value):
        before = deepcopy(value)
        validate_readability(value, 'fixture')
        self.assertEqual(value, before, 'validation must not rewrite measured evidence')

    def reject(self, value):
        with self.assertRaises(ValueError):
            validate_readability(value, 'fixture')

    def test_known_breaks_and_word_boundaries(self):
        for value in [
            audit(),
            audit(lines=['AuthenticationServ', 'ice'], splits=1),
            audit(lines=['Authentication', 'Service']),
            audit('HTTPResponse', ['HTTP', 'Response']),
            audit('OAuth2Token', ['OAuth', '2', 'Token']),
            audit('aB2', ['a', 'B', '2']),
            audit('save_order', ['save_', 'order']),
            audit('x-y-z', ['x', '-', 'y', '-', 'z']),
            audit('A B C', ['A', 'B', 'C'], glyphs=list('ABC'), spaces=(1, 2)),
            audit('一 二 三', ['一', '二', '三'], glyphs=list('一二三'), spaces=(1, 2)),
        ]:
            with self.subTest(label=value['details'][0]['label']): self.accept(value)

    def test_unicode_graphemes_and_authored_breaks(self):
        for value in [
            audit('Cafe\u0301Service', ['Cafe\u0301', 'Service'], glyphs=['C', 'a', 'f', 'e\u0301', *'Service']),
            audit('👩‍💻確認', ['👩‍💻', '確認'], glyphs=['👩‍💻', '確', '認']),
            audit('🇯🇵処理', ['🇯🇵', '処理'], glyphs=['🇯🇵', '処', '理']),
            audit('追加の確認が必要', list('追加の確認が必要'), stacked=True),
            audit('追<br/>加<br/>の', list('追加の'), glyphs=list('追加の'), hard=(1, 2)),
            audit('AuthenticationServ<br/>ice', ['AuthenticationServ', 'ice'], glyphs=list('AuthenticationService'), hard=(18,)),
            audit('追\r\n加\n\nの', ['追', '加', '', 'の'], glyphs=list('追加の'), hard=(1, 2)),
            audit('保存 &amp; 検証', ['保存 &', '検証'], glyphs=list('保存&検証'), spaces=(2, 3)),
            audit('A#66;C', list('ABC'), glyphs=list('ABC'), splits=2, stacked=True),
            audit('A&#x42;C', list('ABC'), glyphs=list('ABC'), splits=2, stacked=True),
        ]:
            with self.subTest(label=value['details'][0]['label']): self.accept(value)

    def test_known_false_zero_or_false_positive_is_rejected(self):
        for value in [
            audit(lines=['AuthenticationServ', 'ice']),
            audit(splits=1),
            audit('追加の確認が必要', list('追加の確認が必要')),
            audit('A B C', list('ABC'), glyphs=list('ABC'), spaces=(1, 2), stacked=True),
        ]: self.reject(value)

    def test_complete_signature_cannot_omit_duplicate_or_replace_labels(self):
        value = audit()
        self.reject({**value, 'details': [], 'measuredLabels': 0})
        for entries in [[], [('node', list('Other'), [], [])],
                        [('node', list('AuthenticationService'), [], [])] * 2,
                        [('edge', list('AuthenticationService'), [], [])],
                        [('node', list('AuthenticationService'), [18], [])]]:
            self.reject({**value, 'signature': signature(entries)})
        for malformed in ['', '{}', '["stateDiagram-v2",null]', 'not json']:
            self.reject({**value, 'signature': malformed})

    def test_visible_rows_must_contain_the_exact_authored_label(self):
        for label, lines in [('AuthenticationService', ['AuthenticationServer']),
                             ('AuthenticationService', ['Authentication', 'Service', 'extra']),
                             ('<b>AuthenticationService</b>', ['AuthenticationService']),
                             ('保存 &unknown;', ['保存 unknown'])]:
            self.reject(audit(label, lines))

    def test_partial_coverage_stays_unknown(self):
        self.accept(None)
        self.accept(unknown())
        empty = {'complete': False, 'measuredLabels': 0, 'unmeasuredLabels': 0,
                 'wordSplitLabels': 0, 'wordSplits': 0, 'stackedLabels': 0,
                 'signature': '', 'details': [], 'reasons': ['audit-limit']}
        self.accept(empty)
        for change in [{'complete': True}, {'reasons': []}, {'unmeasuredLabels': 0}]:
            self.reject({**unknown(), **change})

    def test_counts_rows_and_reasons_have_real_types(self):
        for field in ('measuredLabels', 'unmeasuredLabels', 'wordSplitLabels', 'wordSplits', 'stackedLabels'):
            self.reject({**audit(), field: False})
        for change in [{'wordSplits': False}, {'wordSplits': -1}, {'stacked': 0},
                       {'lines': 'AuthenticationService'}, {'lines': [None]}, {'lines': []},
                       {'label': None}, {'role': 'unsupported'}]:
            value = audit(); value['details'][0].update(change); self.reject(value)
        self.reject({**unknown(), 'reasons': [False]})
        self.reject({**unknown(), 'reasons': ['source-label-unmatched', 'source-label-unmatched']})

    def test_oversized_rows_and_labels_do_not_become_measured_zero(self):
        self.reject(audit('x' * 2049))
        self.reject(audit('x' * 65, ['x'] * 65, splits=64, stacked=True))


class TrialReadabilityTests(unittest.TestCase):
    def validate(self, native):
        release.validate_trials(native, {'after': {'widthPt': 100, 'heightPt': 80}}, 'trial', 4)

    def test_known_unknown_and_legacy_trials(self):
        for reading in (audit(), unknown(), None): self.validate(native_record(reading))

    def test_unknown_or_missing_audit_cannot_publish_a_zero(self):
        for reading in (unknown(), None):
            for field in ('wordSplits', 'stackedLabels'):
                value = native_record(reading); value['trials'][0][field] = 0
                with self.subTest(reading=reading, field=field), self.assertRaises(ValueError): self.validate(value)

    def test_trial_validation_rejects_a_consistently_forged_zero(self):
        # Both the detail and its summary lie consistently. A count-only
        # release wrapper would accept this without independent recomputation.
        value = native_record(audit(lines=['AuthenticationServ', 'ice']))
        with self.assertRaises(ValueError): self.validate(value)

    def test_readability_diagnosis_cannot_disappear_or_claim_unknown_is_known(self):
        issue = audit(lines=['AuthenticationServ', 'ice'], splits=1)
        warning = {'code': 'native-label-readability', 'path': 'nativeLayout.readability'}
        for reading, diagnostics in [(issue, []), (audit(), [warning]), (unknown(), [warning])]:
            with self.subTest(reading=reading, diagnostics=diagnostics), self.assertRaises(ValueError):
                release.validate_readability_diagnostic({'profile': {'readability': reading}, 'diagnostics': diagnostics}, 'diagnostic')
        release.validate_readability_diagnostic({'profile': {'readability': issue}, 'diagnostics': [warning]}, 'diagnostic')

    def test_selected_quality_matches_complete_audit(self):
        for field in ('wordSplits', 'stackedLabels'):
            for action in ('missing', 'changed', 'boolean'):
                value = native_record(audit())
                if action == 'missing': del value['trials'][0][field]
                else: value['trials'][0][field] = False if action == 'boolean' else 1
                with self.subTest(field=field, action=action), self.assertRaises(ValueError): self.validate(value)


if __name__ == '__main__':
    unittest.main()
