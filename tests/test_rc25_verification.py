"""Independent negative controls for RC25's added verification boundaries."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import verify_rc24
import verify_rc25


class HistoricalContextTests(unittest.TestCase):
    def test_release_binding_is_restored_after_an_exception(self):
        before = {name: getattr(verify_rc24, name) for name in
                  ('OUT', 'RELEASE', 'BASE_RELEASE', 'RECOVERY_POLICY')}
        with self.assertRaisesRegex(RuntimeError, 'controlled failure'):
            with verify_rc25.legacy_context():
                self.assertEqual(verify_rc24.RELEASE, '0.1.0-rc.25')
                self.assertEqual(verify_rc24.OUT, verify_rc25.OUT)
                raise RuntimeError('controlled failure')
        for name, value in before.items():
            self.assertIs(getattr(verify_rc24, name), value)

    def test_unreviewed_historical_checker_cannot_be_rebound(self):
        with self.assertRaises(ValueError):
            verify_rc25.reusable('check_sequence_lanes', 'chromium', 'not-a-core')


class AuthoredBlockTests(unittest.TestCase):
    source = 'sequenceDiagram\nloop OrderService<br/><br/>is active\nA->>B: read\nend\n'
    raw = '''<svg xmlns="http://www.w3.org/2000/svg"><g data-et="control-structure">
<text class="loopText" y="20">[OrderService</text>
<text class="loopText" y="44">&#x200b;</text>
<text class="loopText" y="68">is active]</text>
</g></svg>'''

    def observations(self):
        rows = []
        for text, y in (('[OrderService', 20), ('\u200b', 44), ('is active]', 68)):
            box = dict(x=10, y=y-10, width=80, height=10) if text != '\u200b' else dict(x=0, y=0, width=0, height=0)
            rows.append(dict(text=text, attributes={'y': str(y)}, box=box,
                             matrix=dict(a=1, b=0, c=0, d=1, e=0, f=0)))
        before = dict(shapes=rows); after = deepcopy(before)
        for row in after['shapes']:
            row['matrix']['f'] = -5
            row['box']['y'] -= 5
        return before, after

    def test_zero_ink_blank_preserves_its_actual_baseline(self):
        before, after = self.observations()
        result = verify_rc25.validate_authored_caption_blocks(self.source, self.raw, before, after, 'fixture')
        self.assertEqual(result, dict(count=1, bands=[(10, 68)], blankOffsets={1: -5}))

    def test_removed_blank_or_compressed_authored_gap_fails(self):
        for change in ('gap', 'blank baseline', 'blank text', 'missing source row'):
            before, after = self.observations()
            if change == 'gap':
                after['shapes'][2]['matrix']['f'] -= 2
            elif change == 'blank baseline':
                after['shapes'][1]['matrix']['f'] -= 2
            elif change == 'blank text':
                after['shapes'][1]['text'] = ''
            else:
                before['shapes'][1]['text'] = ''
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_rc25.validate_authored_caption_blocks(self.source, self.raw, before, after, 'fixture')

    def test_no_authored_breaks_add_no_artificial_block(self):
        before, after = self.observations()
        result = verify_rc25.validate_authored_caption_blocks('sequenceDiagram\nloop OrderService is active\nend', self.raw, before, after, 'fixture')
        self.assertEqual(result, dict(count=0, bands=[], blankOffsets={}))


class CaptionObstacleTests(unittest.TestCase):
    original = '<svg xmlns="http://www.w3.org/2000/svg"><g data-et="control-structure"><text class="loopText" data-zg-sequence-caption="identifier" x="48" y="30" text-anchor="middle" font-size="24px">[条件]</text></g></svg>'

    def fixture(self, hidden=False):
        kind = 'hidden-note' if hidden else 'note'
        svg = ET.fromstring(self.original)
        attributes = dict(x='33', y='16', width='30', height='10',
                          style='fill: black; stroke: none;' + (' display: none;' if hidden else ''))
        attributes.update({'class': 'note', 'data-zg-proof-obstacle': kind})
        svg.append(ET.Element('{http://www.w3.org/2000/svg}rect', attributes))
        control = dict(kind=kind, captionTextIndex=0,
                       captionLocalBBox=dict(x=3, y=6, width=90, height=30),
                       captionBBox=dict(x=3, y=6, width=90, height=30),
                       captionMatrix=[1, 0, 0, 1, 0, 0],
                       obstacleBBox=dict(x=0, y=0, width=0, height=0) if hidden else dict(x=33, y=16, width=30, height=10),
                       obstacleDisplay='none' if hidden else 'inline', obstacleAttributes=attributes,
                       originalClear=True, legacyInkClear=True, allInkClear=hidden, unchangedAfterRemoval=True)
        control.update(captionTextIndices=[0], captionGroup=[dict(textIndex=0, text='[条件]',
            localBBox=deepcopy(control['captionLocalBBox']), matrix=list(control['captionMatrix']),
            rootBBox=deepcopy(control['captionBBox']))])
        return svg, control

    def test_visible_collision_and_hidden_control_have_different_results(self):
        for hidden in (False, True):
            svg, control = self.fixture(hidden)
            result = verify_rc25.validate_ink_obstacle(self.original, ET.tostring(svg, encoding='unicode'), control, 'fixture')
            self.assertIs(result['independentlyConfirmedOverlap'], not hidden)

    def test_false_clear_result_or_changed_original_drawing_fails(self):
        for change in ('admitted collision', 'wrong rectangle', 'moved source', 'wrong transform'):
            svg, control = self.fixture()
            if change == 'admitted collision':
                control['allInkClear'] = True
            elif change == 'wrong rectangle':
                svg[-1].set('x', '200'); control['obstacleAttributes'] = dict(svg[-1].attrib)
            elif change == 'moved source':
                svg[0].set('x', '10')
            else:
                control['captionMatrix'][4] = 20
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_rc25.validate_ink_obstacle(self.original, ET.tostring(svg, encoding='unicode'), control, 'fixture')

    def test_translated_observations_cannot_move_an_unmoved_caption(self):
        # All reported boxes and the actual note agree with one another, but
        # the source text still has its original x/y. This once passed as an
        # independently confirmed collision even with the note off screen.
        for axis in ('x', 'y'):
            svg, control = self.fixture()
            for box in (control['captionLocalBBox'], control['captionBBox'],
                        control['captionGroup'][0]['localBBox'],
                        control['captionGroup'][0]['rootBBox'], control['obstacleBBox']):
                box[axis] += 10000
            svg[-1].set(axis, str(float(svg[-1].get(axis)) + 10000))
            control['obstacleAttributes'] = dict(svg[-1].attrib)
            with self.subTest(axis=axis), self.assertRaises(ValueError):
                verify_rc25.validate_ink_obstacle(self.original, ET.tostring(svg, encoding='unicode'), control, 'fixture')


if __name__ == '__main__':
    unittest.main()
