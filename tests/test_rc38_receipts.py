"""Reject incomplete or relabelled feature receipts before release publication.

The SVGs here are fictional schema fixtures. These tests do not execute a
browser and establish no product layout result.
"""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import rc38_receipts as receipts
import reproduce_rc38 as release
from reproduce_rc34 import Stage


class FeatureReceiptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="rc38-receipt-unit-")
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name)
        self.root = Path(__file__).resolve().parents[1]
        self.lock = json.loads((self.root / "scripts/browser-lock.json").read_text())
        self.environment = {"engine": "chromium", **{k: self.lock[k] for k in ("chromium", "playwrightPython", "pillowPython")},
                            "fonts": {name: {"family": name, "sha256": value, **self.lock["fontFaces"][name]}
                                      for name, value in self.lock["fonts"].items()}}
        self.baseline = {"coreSHA256": "b" * 64, "version": release.BASELINE_VERSION}

    def fixture(self, family):
        self.family = family
        self.stage = Stage(family + "-chromium", (), "feature/receipt.json", "previous")
        self.path = self.output / self.stage.artifact
        self.path.parent.mkdir(exist_ok=True)
        self.identities = {"dist/zugumi.js": "a" * 64, receipts.FEATURE_PRODUCERS[family]: "c" * 64}
        cases = {}
        for name, (source_file, request) in receipts.feature_conditions(family).items():
            source = (self.root / source_file).read_text()
            self.identities[source_file] = sha256(source.encode()).hexdigest()
            pair = dict(source=source, sourceFile=source_file, sourceSHA256=self.identities[source_file], request=request)
            for phase in ("before", "after"):
                filename = name + "-" + phase + ".svg"
                raw = '<svg xmlns="http://www.w3.org/2000/svg"><text>Fictional receipt fixture</text></svg>'
                (self.path.parent / filename).write_text(raw)
                row = dict(sourcePreserved=True, fits=True, widthPt=100, heightPt=120,
                           svgFile=filename, svgSHA256=sha256(raw.encode()).hexdigest())
                if family == "sequence-self-label-variants":
                    row.update(messageInkContacts=[{"fixture": True}] if phase == "before" and name.endswith("A5-auto") else [],
                               allCaptionContacts=[], minPaintPt=9, savedAudit={"complete": True}, actors=3,
                               canonicalSHA256="d" * 64)
                    row.update({key: [] for key in ("semanticEvents", "semanticFrames", "frameMembers", "messages",
                                                    "activations", "actorRows", "fragmentRows")})
                    row.update(reopenedMessageInkContacts=deepcopy(row["messageInkContacts"]), reopenedCaptionContacts=[])
                else:
                    vertical = .2 if name in receipts.ER_TARGETS and phase == "before" else 1.6
                    gutters = dict(top=vertical, bottom=2, left=.2, right=.3)
                    row["reopenedPadding"] = dict(complete=True, minimumClearancePt=deepcopy(gutters),
                                                   minimumTitleClearancePt=deepcopy(gutters))
                pair[phase] = row
            cases[name] = pair
        self.data = dict(passed=True, version=release.VERSION, environment=self.environment,
                         coreSHA256="a" * 64, beforeSHA256="b" * 64, producerSHA256="c" * 64,
                         cases=cases, failures=[])
        if family == "sequence-self-label-variants":
            controls = {}
            for name in receipts.SEQUENCE_CONTROL_NAMES:
                source = cases["self-tight-benigara-scale-100-A5-auto"]["source"]
                if name == "source-mismatch":
                    source = source.replace("InventoryTransactionReady", "DifferentTransactionReady")
                elif name == "actor-alias":
                    source = source.replace("受付窓口", "別の窓口")
                row = dict(passed=True, kind=name, source=source, sourceSHA256=sha256(source.encode()).hexdigest(),
                           applied=name == "available", unchanged=name != "available", firstApplied=True,
                           trips=1, writes=1, beforeFrameMembers=[["P1", "P2"]], afterFrameMembers=[["P1", "P2"]],
                           audit={"contacts": []})
                for phase in ("before", "after"):
                    filename = f"control-{name}-{phase}.svg"
                    changed = ' data-changed="true"' if name == "available" and phase == "after" else ""
                    raw = '<svg xmlns="http://www.w3.org/2000/svg"' + changed + '/>'
                    (self.path.parent / filename).write_text(raw)
                    row[phase + "SVGFile"] = filename
                    row[phase + "SVGSHA256"] = sha256(raw.encode()).hexdigest()
                controls[name] = row
            self.data["directControls"] = controls
        if family == "er-identifier-clearance":
            self.data["directControls"] = {
                name: dict(accepted=name == "positive", unchanged=name != "positive", attributesRestored=True,
                           secondAccepted=False, secondUnchanged=True, trips=1)
                for name in receipts.ER_CONTROL_NAMES}

    def validate(self):
        self.path.write_text(json.dumps(self.data))
        receipts.validate_stage_receipt(self.stage, self.output, self.identities, self.baseline, release.VERSION, self.lock)

    def test_complete_exact_source_and_request_matrices_are_accepted(self):
        for family in receipts.FEATURE_PRODUCERS:
            with self.subTest(family=family):
                self.fixture(family)
                self.validate()

    def test_missing_case_or_changed_request_cannot_keep_a_pass(self):
        self.fixture("sequence-self-label-variants")
        original = deepcopy(self.data)
        self.data["cases"].pop(next(iter(self.data["cases"])))
        with self.assertRaisesRegex(ValueError, "conditions"):
            self.validate()
        self.data = deepcopy(original)
        self.data["cases"]["self-tight-sumikei-scale-100-A4-auto"]["request"]["plannedScale"] = True
        with self.assertRaisesRegex(ValueError, "request"):
            self.validate()

    def test_wrong_producer_source_or_saved_svg_is_rejected(self):
        for mutation, message in (("producer", "producer"), ("source", "source"), ("svg", "SVG differs")):
            with self.subTest(mutation=mutation):
                self.fixture("sequence-self-label-variants")
                pair = next(iter(self.data["cases"].values()))
                if mutation == "producer":
                    self.data["producerSHA256"] = "f" * 64
                elif mutation == "source":
                    pair["source"] += "\nparticipant Changed\n"
                else:
                    (self.path.parent / pair["after"]["svgFile"]).write_text("different saved drawing")
                with self.assertRaisesRegex(ValueError, message):
                    self.validate()

    def test_all_unchanged_sequence_conditions_do_not_count_as_a_repair(self):
        self.fixture("sequence-self-label-variants")
        for pair in self.data["cases"].values():
            pair["after"]["messageInkContacts"] = deepcopy(pair["before"]["messageInkContacts"])
            pair["after"]["reopenedMessageInkContacts"] = deepcopy(pair["before"]["messageInkContacts"])
        with self.assertRaisesRegex(ValueError, "actual improvement"):
            self.validate()

    def test_vertical_er_repair_does_not_cover_worse_horizontal_clearance(self):
        self.fixture("er-identifier-clearance")
        pair = self.data["cases"]["unbroken-auto-A5-auto"]
        pair["after"]["reopenedPadding"]["minimumClearancePt"]["left"] = -.2
        with self.assertRaisesRegex(ValueError, "horizontal clearance"):
            self.validate()

    def test_er_rollback_must_reach_its_fault_and_restore_the_drawing(self):
        self.fixture("er-identifier-clearance")
        self.data["directControls"]["namespace-rollback"]["trips"] = 0
        with self.assertRaisesRegex(ValueError, "reach its fault"):
            self.validate()


if __name__ == "__main__":
    unittest.main()
