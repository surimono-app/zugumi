"""Timeline comparisons preserve geometry while freezing known host language."""

import unittest

from inspect_timeline_title_clearance import same_drawing_signature


def drawing(attributes="", *, start=10, end=100, stroke="#123456", text="Timeline", child=""):
    def svg(include_start):
        y1 = f' y1="{start}"' if include_start else ""
        return (f'<svg xmlns="http://www.w3.org/2000/svg" {attributes}>'
                f'<g class="lineWrapper"><line x1="40" x2="40"{y1} y2="{end}" stroke="{stroke}"/></g>'
                f'<text {child}>{text}</text></svg>')
    return dict(signature=svg(True), signatureExceptAxisStart=svg(False))


class TimelineComparisonTests(unittest.TestCase):
    def test_saved_host_language_does_not_change_a_protected_drawing(self):
        self.assertTrue(same_drawing_signature(drawing(), drawing('lang="ja"')))
        self.assertTrue(same_drawing_signature(drawing(), drawing('lang="ja"', start=24), omit_axis_start=True))
        self.assertFalse(same_drawing_signature(drawing(), drawing('lang="ja"', start=24)))

    def test_authored_language_and_descendant_overrides_stay_strict(self):
        for changed in (drawing('lang="en"'), drawing('lang=""'), drawing('xml:lang="ja"'),
                        drawing('lang="ja"', child='lang="en"')):
            with self.subTest(changed=changed):
                self.assertFalse(same_drawing_signature(drawing(), changed))
                self.assertFalse(same_drawing_signature(drawing(), changed, omit_axis_start=True))

    def test_axis_end_paint_and_title_changes_are_never_ignored(self):
        for changed in (drawing(end=101), drawing(stroke="#654321"), drawing(text="Different title")):
            with self.subTest(changed=changed):
                self.assertFalse(same_drawing_signature(drawing(), changed))
                self.assertFalse(same_drawing_signature(drawing(), changed, omit_axis_start=True))


if __name__ == "__main__":
    unittest.main()
