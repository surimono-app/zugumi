"""Independent negative controls for RC26 release and optimization claims."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import verify_rc24
import verify_rc26


class HistoricalContextTests(unittest.TestCase):
    def test_current_baseline_is_rc25_and_negative_pixel_reference_is_rc24(self):
        self.assertEqual(verify_rc26.RELEASE, '0.1.0-rc.26')
        self.assertEqual(verify_rc26.BASE_RELEASE, '0.1.0-rc.25')
        self.assertEqual(verify_rc26.PIXEL_REFERENCE_RELEASE, '0.1.0-rc.24')
        self.assertNotEqual(verify_rc26.BASE_CORE, verify_rc26.PIXEL_REFERENCE_CORE)

    def test_historical_binding_is_restored_after_exception(self):
        names = ('OUT', 'RELEASE', 'BASE_RELEASE', 'BASE_CORE', 'RECOVERY_POLICY')
        before = {name: getattr(verify_rc24, name) for name in names}
        with self.assertRaisesRegex(RuntimeError, 'controlled failure'):
            with verify_rc26.legacy_context():
                self.assertEqual(verify_rc24.RELEASE, '0.1.0-rc.26')
                self.assertEqual(verify_rc24.BASE_RELEASE, '0.1.0-rc.25')
                raise RuntimeError('controlled failure')
        for name, value in before.items():
            self.assertIs(getattr(verify_rc24, name), value)

    def test_unreviewed_historical_checker_cannot_be_rebound(self):
        with self.assertRaises(ValueError):
            verify_rc26.reusable('check_sequence_lanes', 'chromium', 'not-a-core')


class CandidateReductionTests(unittest.TestCase):
    def fixture(self):
        def sample(calls):
            return dict(ok=True, sourcePreserved=True, fits=True, diagnostics=[],
                        renderCalls=calls, considered=calls,
                        dimensions=dict(widthPt=208.5, heightPt=201.0),
                        smallestTextPt=12.0, layoutScale=1.0, profile='standard',
                        textInventorySHA256='a' * 64,
                        trials=[dict(profile='standard', selected=True)] +
                               [dict(profile='compact', selected=False)] * (calls - 1))
        return dict(before=dict(samples=[sample(3) for _ in range(4)]),
                    after=dict(samples=[sample(1) for _ in range(4)]))

    def test_candidate_reduction_preserves_final_visible_contract(self):
        result = verify_rc26.validate_candidate_reduction(self.fixture(), 'fixture', before_calls=3, after_calls=1)
        self.assertEqual(result, dict(beforeRenderCalls=3, afterRenderCalls=1,
                                     comparedSamples=4, finalOutputContractRetained=True))

    def test_changed_size_font_source_or_diagnostics_is_not_an_optimization(self):
        mutations = {
            'size': lambda row: row['dimensions'].update(heightPt=202),
            'font': lambda row: row.update(smallestTextPt=11.99),
            'content': lambda row: row.update(textInventorySHA256='b' * 64),
            'diagnostic': lambda row: row.update(diagnostics=[dict(code='paper.overflow')]),
            'profile': lambda row: row.update(profile='compact'),
            'source': lambda row: row.update(sourcePreserved=False),
            'counter': lambda row: row.update(considered=2),
            'missing trial': lambda row: row.update(trials=[]),
        }
        for label, mutate in mutations.items():
            pair = self.fixture(); mutate(pair['after']['samples'][2])
            with self.subTest(change=label), self.assertRaises(ValueError):
                verify_rc26.validate_candidate_reduction(pair, label, before_calls=3, after_calls=1)

    def test_cold_only_reduction_or_missing_warm_samples_fails(self):
        for change in ('later call', 'missing sample'):
            pair = self.fixture()
            if change == 'later call':
                pair['after']['samples'][3]['renderCalls'] = 3
            else:
                pair['after']['samples'].pop()
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_rc26.validate_candidate_reduction(pair, change, before_calls=3, after_calls=1)


class MessageShiftBoundaryTests(unittest.TestCase):
    before = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><text class="messageText" x="100" y="30" font-size="16">inspect</text><line data-et="message" data-id="m1" data-from="A" data-to="C" x1="10" y1="40" x2="190" y2="40"/><text class="loopText" x="100" y="10">[ready]</text></svg>'

    def test_only_message_x_may_change(self):
        after = self.before.replace('x="100" y="30"', 'x="70" y="30"')
        changes = verify_rc26.validate_message_dom_shift(self.before, after, 'fixture')
        self.assertEqual(changes, {1: -30})

    def test_geometry_font_content_arrow_and_caption_changes_fail(self):
        candidates = [
            self.before.replace('y="30"', 'y="29"'),
            self.before.replace('font-size="16"', 'font-size="15"'),
            self.before.replace('inspect', 'inspected'),
            self.before.replace('x2="190"', 'x2="180"'),
            self.before.replace('data-to="C"', 'data-to="B"'),
            self.before.replace('x="100" y="10"', 'x="80" y="10"'),
            self.before.replace('x="100" y="30"', 'x="NaN" y="30"'),
        ]
        for after in candidates:
            with self.subTest(after=after), self.assertRaises(ValueError):
                verify_rc26.validate_message_dom_shift(self.before, after, 'fixture')

    def test_unchanged_svg_has_no_manufactured_change(self):
        self.assertEqual(verify_rc26.validate_message_dom_shift(self.before, self.before, 'fixture'), {})

    def test_generated_id_normalization_preserves_bound_references(self):
        before=self.before.replace('<svg ', '<svg id="old-generated" ').replace('font-size="16"', 'font-size="16" aria-labelledby="old-generated"')
        after=before.replace('old-generated','new-generated').replace('x="100" y="30"','x="70" y="30"')
        self.assertEqual(verify_rc26.validate_message_dom_shift(before,after,'fixture',normalize_ids=True),{1:-30})
        with self.assertRaises(ValueError):
            verify_rc26.validate_message_dom_shift(before,after.replace('aria-labelledby="new-generated"','aria-labelledby="unbound"'),
                                                  'fixture',normalize_ids=True)

    def test_middle_baseline_and_em_offset_are_bound_to_actual_text(self):
        element = ET.fromstring('<text x="193" y="60" text-anchor="middle" dominant-baseline="middle" dy="1em">inspect</text>')
        item = dict(text='inspect', style=dict(fontSize='16px'),
                    localBox=dict(x=165.75, y=61.34, width=54.5, height=24))
        verify_rc26.validate_message_text_anchor(element, item, 'fixture')
        for axis in ('x', 'y'):
            moved = deepcopy(item); moved['localBox'][axis] += 10000
            with self.subTest(axis=axis), self.assertRaises(ValueError):
                verify_rc26.validate_message_text_anchor(element, moved, 'fixture')

    def test_unsupported_offset_cannot_bind_a_fabricated_message_box(self):
        element = ET.fromstring('<text x="193" y="60" text-anchor="middle" dominant-baseline="middle" dy="calc(1em + 1px)">inspect</text>')
        item = dict(text='inspect', style=dict(fontSize='16px'),
                    localBox=dict(x=165.75, y=61.34, width=54.5, height=24))
        with self.assertRaises(ValueError):
            verify_rc26.validate_message_text_anchor(element, item, 'fixture')


class MessageRepaintControlTests(unittest.TestCase):
    source = '<svg xmlns="http://www.w3.org/2000/svg"><rect data-zg-role="paper" x="0" y="0" width="200" height="100"/><text class="messageText" x="100" y="30">inspect</text><line x1="10" y1="40" x2="190" y2="40"/></svg>'

    def test_controls_change_only_the_requested_visibility(self):
        root = ET.fromstring(self.source)
        root[-1].set('style', 'visibility: hidden !important;')
        verify_rc26.validate_message_repaint_control(self.source, ET.tostring(root, encoding='unicode'), 'ink', 'fixture')
        root = ET.fromstring(self.source)
        root[1].set('style', 'visibility: hidden !important;')
        verify_rc26.validate_message_repaint_control(self.source, ET.tostring(root, encoding='unicode'), 'message', 'fixture')
        verify_rc26.validate_message_repaint_control(self.source, self.source, 'identity', 'fixture')

    def test_hiding_wrong_paint_or_moving_message_is_rejected(self):
        for change in ('move', 'paper', 'missing ink'):
            root = ET.fromstring(self.source)
            root[-1].set('style', 'visibility: hidden !important;')
            if change == 'move': root[1].set('x', '110')
            elif change == 'paper': root[0].set('style', 'visibility: hidden !important;')
            else: root[-1].attrib.pop('style')
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_rc26.validate_message_repaint_control(self.source, ET.tostring(root, encoding='unicode'), 'ink', 'fixture')


class ReaderViewerTests(unittest.TestCase):
    def fixture(self):
        name = 'seq-message-middle-active'
        payload = {
            name: dict(papers={paper: dict(image=f'figures/{name}-{paper}.svg') for paper in ('A4', 'A5')},
                       baselineFigures={paper: dict(image=f'figures/before-{name}-{paper}.svg') for paper in ('A4', 'A5')}),
            'uncompared': dict(papers=dict(A5=dict(image='figures/uncompared-A5.svg')), baselineFigures={}),
            'seq-height-authored-branches': dict(papers=dict(A5=dict(image='figures/seq-height-authored-branches-A5.svg',
                                                                  diagnostics=['条件名の接触が残ります。'])), baselineFigures={}),
            'seq-clearance-critical-long-six': dict(papers=dict(A5=dict(image='figures/seq-clearance-critical-long-six-A5.svg')),
                baselineFigures=dict(A4=dict(image='figures/before-seq-clearance-critical-long-six-A4.svg',
                                             diagnostics=['単語の分断が残ります。']))),
        }
        assets = {f'paper-{paper}.pdf': str(i) * 64 for i, paper in enumerate(('A4', 'A5'))}
        assets['figures/seq-height-authored-branches-A5.svg'] = 'd' * 64
        assets['figures/before-seq-clearance-critical-long-six-A4.svg'] = 'c' * 64
        variants = []
        for release, group in (('RC26', 'papers'), ('RC25', 'baselineFigures')):
            for paper in ('A5', 'A4'):
                image = payload[name][group][paper]['image']
                assets[image] = str(len(assets)) * 64
                pdf = f'paper-{paper}.pdf'
                variants.append(dict(release=release, paper=paper, image=image, sha256=assets[image],
                                     pdf=pdf, pdfSHA256=assets[pdf]))
        report = dict(viewer=[dict(width=width, fontPx=font, id=name, variants=deepcopy(variants),
                                  horizontalOverflow=0, missingGlyphs=[], enlargement=True, escapeCloses=True,
                                  focusRestored=True, searchPreserved=True, paperPreserved=True)
                             for width, font in ((1440, 16), (390, 16), (320, 32))],
                      viewerUnavailableBaseline='uncompared',
                      viewerDiagnosis=dict(id='seq-height-authored-branches', paper='A5',
                                           image='figures/seq-height-authored-branches-A5.svg', imageSHA256='d' * 64,
                                           diagnostics=['条件名の接触が残ります。'], visible=True),
                      viewerNoImageControl=dict(id='seq-height-authored-branches', paper='A5', synthetic=True,
                                                imageHidden=True, diagnosticVisible=True, svgHidden=True,
                                                zoomDisabled=True, restored=True),
                      viewerBaselineDiagnosis=dict(id='seq-clearance-critical-long-six', paper='A4',
                          image='figures/before-seq-clearance-critical-long-six-A4.svg', imageSHA256='c' * 64,
                          diagnostics=['単語の分断が残ります。'], visible=True))
        return report, payload, assets

    def test_each_viewport_binds_both_releases_and_papers_to_saved_assets(self):
        report, payload, assets = self.fixture()
        self.assertEqual(verify_rc26.validate_reader_viewer(report, payload, assets, 'fixture'),
                         dict(viewports=3, comparedVariants=12, enlargedAndRestored=True,
                              unavailableBaseline='uncompared', diagnosedManuscript='seq-height-authored-branches',
                              diagnosedImageRetained=True, baselineDiagnosedImageRetained=True, noImageControlRestored=True))

    def test_missing_behavior_wrong_asset_or_missing_branch_is_rejected(self):
        mutations = {
            'missing view': lambda row: row['viewer'].pop(),
            'duplicate view': lambda row: row['viewer'].__setitem__(1, deepcopy(row['viewer'][0])),
            'failed restore': lambda row: row['viewer'][0].update(focusRestored=False),
            'overflow': lambda row: row['viewer'][1].update(horizontalOverflow=10),
            'wrong image hash': lambda row: row['viewer'][0]['variants'][0].update(sha256='f' * 64),
            'wrong PDF hash': lambda row: row['viewer'][0]['variants'][0].update(pdfSHA256='e' * 64),
            'wrong release': lambda row: row['viewer'][2]['variants'][0].update(release='RC25'),
            'missing variant': lambda row: row['viewer'][0]['variants'].pop(),
            'unavailable baseline': lambda row: row.update(viewerUnavailableBaseline='seq-message-middle-active'),
            'wrong diagnosis': lambda row: row['viewerDiagnosis'].update(id='uncompared'),
            'hidden diagnosis': lambda row: row['viewerDiagnosis'].update(visible=False),
            'missing diagnosis text': lambda row: row['viewerDiagnosis'].update(diagnostics=[]),
            'wrong diagnosis image': lambda row: row['viewerDiagnosis'].update(imageSHA256='e' * 64),
            'synthetic presented as actual': lambda row: row['viewerNoImageControl'].update(synthetic=False),
            'synthetic not restored': lambda row: row['viewerNoImageControl'].update(restored=False),
            'missing image hidden': lambda row: row['viewerNoImageControl'].update(imageHidden=False),
            'missing baseline warning': lambda row: row['viewerBaselineDiagnosis'].update(diagnostics=[]),
            'hidden baseline warning': lambda row: row['viewerBaselineDiagnosis'].update(visible=False),
            'wrong baseline warning image': lambda row: row['viewerBaselineDiagnosis'].update(imageSHA256='e' * 64),
        }
        for change, mutate in mutations.items():
            report, payload, assets = self.fixture(); mutate(report)
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_rc26.validate_reader_viewer(report, payload, assets, change)


class MessageThemeBindingTests(unittest.TestCase):
    def fixture(self):
        return dict(requestedTheme=dict(id='sumikei', requiredProperties=['colors.ink', 'colors.rule']),
                    theme=dict(id='sumikei', colors=dict(ink='#202326', rule='#303437'),
                               sizes=dict(nodePt=9, edgePt=7.5), fonts=dict(node=['Noto Sans CJK JP'])))

    def test_requested_and_resolved_theme_match_the_immutable_reference(self):
        reference = self.fixture()
        verify_rc26.validate_message_theme_binding(deepcopy(reference), reference, 'fixture')

    def test_same_theme_id_cannot_hide_changed_paint_font_size_or_requirement(self):
        mutations = {
            'paint': lambda row: row['theme']['colors'].update(rule='#ffffff'),
            'font': lambda row: row['theme']['fonts'].update(node=['unknown']),
            'size': lambda row: row['theme']['sizes'].update(edgePt=6),
            'requirement': lambda row: row['requestedTheme'].update(requiredProperties=[]),
        }
        for change, mutate in mutations.items():
            reference = self.fixture(); row = deepcopy(reference); mutate(row)
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_rc26.validate_message_theme_binding(row, reference, change)


class MessageThemePaintTests(unittest.TestCase):
    def test_actual_tspan_paint_can_override_its_unpainted_parent_text(self):
        text = ET.fromstring('<text fill="rgb(255, 255, 255)"><tspan fill="rgb(32, 35, 38)">受付</tspan></text>')
        verify_rc26.validate_svg_text_fill(text, 'rgb(255, 255, 255)', 'rgb(32, 35, 38)', 'fixture')
        simple = ET.fromstring('<text>inspect</text>')
        verify_rc26.validate_svg_text_fill(simple, 'rgb(32, 35, 38)', 'rgb(32, 35, 38)', 'fixture')

    def test_wrong_leaf_color_or_visible_tail_cannot_borrow_a_siblings_color(self):
        candidates = [
            '<text><tspan fill="rgb(255, 255, 255)">受付</tspan></text>',
            '<text><tspan fill="rgb(32, 35, 38)">受付</tspan>窓口</text>',
            '<text><tspan fill="rgb(32, 35, 38)" style="fill: red">受付</tspan></text>',
        ]
        for candidate in candidates:
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                verify_rc26.validate_svg_text_fill(ET.fromstring(candidate), 'rgb(255, 255, 255)', 'rgb(32, 35, 38)', 'fixture')


if __name__ == '__main__':
    unittest.main()
