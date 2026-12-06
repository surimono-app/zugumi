"""Keep RC33's two improved A4 controls stricter than a geometry exemption."""

from copy import deepcopy
import unittest

from inspect_sequence_caption_replies import verify_retained_type_repair
import test_rc24_verification as sequence_fixture


class RetainedCaptionReplyTests(unittest.TestCase):
    def setUp(self):
        self.svg = sequence_fixture.SequenceMeaningTests().svg()
        self.before = {
            "text": "unchanged source labels", "actors": 2, "messages": 2,
            "fragments": 1, "activations": 1, "actorNames": ["Client", "Service"],
            "frameMembers": [["P0", "P1"]], "semanticEvents": [["first", "P0", "P1"]],
            "semanticFrames": [["frame", "critical"]], "blankRows": [],
            "minTextPt": 11.577, "heightPt": 756.85, "captionContactCount": 12,
            "savedAudit": {"complete": True, "wordSplits": 4, "stackedLabels": 0, "signature": "source"},
        }
        self.after = deepcopy(self.before)
        audit = dict(complete=True, wordSplits=0, stackedLabels=0, signature="source")
        self.after.update(sourcePreserved=True, minTextPt=12, widthPt=451.93, heightPt=421.5,
                          fits=True, captionContactCount=0, allCaptionContacts=[], messageInkContacts=[],
                          savedAudit=audit, native=dict(readability=audit, overlappingLabels=0,
                                                       outsideLabels=0, overfullLabels=0))

    def verify(self, key="opaque-token-control-A4-auto", after=None, svg=None):
        verify_retained_type_repair(key, self.before, after or self.after, self.svg, svg or self.svg)

    def test_only_the_two_automatic_a4_conditions_can_use_the_new_contract(self):
        for name in ("whole-word-reply", "opaque-token-control"):
            self.verify(name + "-A4-auto")
            for suffix in ("A5-auto", "A4-fixed", "A5-fixed", "A4-padding", "A5-padding"):
                with self.subTest(name=name, suffix=suffix), self.assertRaises(ValueError):
                    self.verify(name + "-" + suffix)
        with self.assertRaises(ValueError):
            self.verify("seq-lane-self-control-A4-auto")

    def test_clear_looking_metrics_cannot_hide_smaller_type_or_bad_paper_fit(self):
        for changes in ({"minTextPt": 11.5}, {"minTextPt": float("nan")}, {"widthPt": 511},
                        {"widthPt": True}, {"heightPt": 760}, {"fits": False},
                        {"captionContactCount": 1}, {"allCaptionContacts": ["contact"]},
                        {"messageInkContacts": ["contact"]}):
            after = deepcopy(self.after)
            after.update(changes)
            with self.subTest(changes=changes), self.assertRaises(AssertionError):
                self.verify(after=after)

    def test_source_and_complete_saved_label_audit_remain_mandatory(self):
        for field, value in (("sourcePreserved", False), ("blankRows", ["lost row"]),
                             ("semanticEvents", [["first", "P1", "P0"]]), ("text", "changed")):
            after = deepcopy(self.after)
            after[field] = value
            with self.subTest(field=field), self.assertRaises(AssertionError):
                self.verify(after=after)
        after = deepcopy(self.after)
        after["savedAudit"] = {**after["savedAudit"], "wordSplits": 1}
        with self.assertRaises(AssertionError):
            self.verify(after=after)

    def test_good_metrics_cannot_hide_changed_saved_svg_markers_or_frame_words(self):
        for svg in (self.svg.replace('marker-end="url(#arrow)"', ''),
                    self.svg.replace('M0 0 L10 5 L0 10 Z', 'M0 0 L4 5 L0 10 Z'),
                    self.svg.replace('>critical</text>', '>alt</text>')):
            with self.subTest(svg=svg), self.assertRaises(ValueError):
                self.verify(svg=svg)


if __name__ == "__main__":
    unittest.main()
