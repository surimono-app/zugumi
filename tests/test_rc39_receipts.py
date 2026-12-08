"""Reject altered RC39 feature evidence before it can authorize publication.

These are fictional, complete receipt fixtures. They exercise the acceptance
schema and saved-file binding; they do not establish a browser layout result.
"""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import rc39_receipts as receipts
from rc39_keyword_receipts import KEYWORD_CONTROL_NAMES
import reproduce_rc39 as release
from reproduce_rc34 import Stage


class FeatureReceiptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="rc39-receipt-unit-")
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name)
        self.root = Path(__file__).resolve().parents[1]
        self.lock = json.loads((self.root / "scripts/browser-lock.json").read_text())
        self.environment = {
            "engine": "chromium",
            **{key: self.lock[key] for key in ("chromium", "playwrightPython", "pillowPython")},
            "fonts": {name: {"family": name, "sha256": value, **self.lock["fontFaces"][name]}
                      for name, value in self.lock["fonts"].items()},
        }
        self.baseline = {"coreSHA256": "b" * 64, "version": release.BASELINE_VERSION}

    def saved_svg(self, filename, changed=False):
        attribute = ' data-fictional-change="true"' if changed else ""
        raw = '<svg xmlns="http://www.w3.org/2000/svg"' + attribute + "><text>Fictional receipt fixture</text></svg>"
        (self.path.parent / filename).write_text(raw)
        return filename, sha256(raw.encode()).hexdigest()

    def fixture(self, family):
        self.family = family
        self.stage = Stage(family + "-chromium", (), family + "/receipt.json", "previous")
        self.path = self.output / self.stage.artifact
        self.path.parent.mkdir(exist_ok=True)
        self.identities = {"dist/zugumi.js": "a" * 64, receipts.FEATURE_PRODUCERS[family]: "c" * 64}
        cases = {}
        for name, (source_file, request) in receipts.feature_conditions(family).items():
            source = (self.root / source_file).read_text()
            self.identities[source_file] = sha256(source.encode()).hexdigest()
            pair = dict(source=source, sourceFile=source_file,
                        sourceSHA256=self.identities[source_file], request=deepcopy(request))
            for phase in ("before", "after"):
                filename, checksum = self.saved_svg(name + "-" + phase + ".svg")
                row = dict(sourcePreserved=True, fits=True, widthPt=100, heightPt=120,
                           svgFile=filename, svgSHA256=checksum)
                if family.startswith("sequence-"):
                    contacts = [["curve", "label"]] if family == "sequence-scaled-clearance" and name in receipts.SEQUENCE_TARGETS and phase == "before" else []
                    row.update(messageInkContacts=contacts, allCaptionContacts=[], minPaintPt=9,
                               savedAudit={"complete": True}, actors=3, canonicalSHA256="d" * 64,
                               reopenedMessageInkContacts=deepcopy(contacts), reopenedCaptionContacts=[])
                    row.update({key: [] for key in ("semanticEvents", "semanticFrames", "frameMembers",
                                                    "messages", "activations", "actorRows", "fragmentRows", "blankRows")})
                    row["eventTimeCoordinates"] = [["path", [100, 120], "translate(0,-10)"]]
                    if family == "sequence-keyword-tab-clearance":
                        inset = -.2 if name in receipts.KEYWORD_TARGETS and phase == "before" else 2
                        row.update(keywordSizePt=9, fragmentTabInsetPt=inset,
                                   savedBoxAudit={"fragmentTabInsetPt": inset}, tabEventContacts=[],
                                   providerCalls={"parse": 1, "render": 3},
                                   native={"considered": 3, "readability": {"complete": True}},
                                   eventGeometry=[["path", "fictional same source-bound event"]])
                else:
                    horizontal = .2 if name in receipts.ER_TARGETS and phase == "before" else 2
                    gutters = dict(top=2, bottom=2, left=horizontal, right=horizontal)
                    row["reopenedPadding"] = dict(complete=True, minimumClearancePt=deepcopy(gutters),
                                                  minimumTitleClearancePt=deepcopy(gutters))
                    cells = [dict(kind=kind, rowIndex=0, text=value, fontPt=9,
                                  paint=[[value, "#000", "normal"]])
                             for kind, value in (("type", "string"), ("name", "identifier"),
                                                 ("key", "PK"), ("comment", "fictional comment"))]
                    row.update(tables=[dict(name="FICTIONAL", rows=[dict(cells=cells)], colors=["#fff", "#000"])],
                               text=["string", "identifier", "PK", "fictional comment"], edges=[], captions=[],
                               routes=dict(endpoints=[], crossingPairs=[], nodeTraversals=[]),
                               dimensions=dict(widthPt=100, heightPt=120), diagnostics=[],
                               native=dict(smallestTextPt=9))
                pair[phase] = row
            cases[name] = pair
        self.data = dict(passed=True, version=release.VERSION, environment=self.environment,
                         coreSHA256="a" * 64, beforeSHA256="b" * 64, producerSHA256="c" * 64,
                         cases=cases, failures=[])
        controls = {}
        if family == "er-horizontal-clearance":
            names = receipts.ER_CONTROL_NAMES
            control_source = cases["unbroken-auto-A5-auto"]["source"]
        elif family == "sequence-scaled-clearance":
            names = receipts.SEQUENCE_CONTROL_NAMES
            control_source = cases["self-tight-sumikei-scale-125-A5-auto"]["source"]
        else:
            names = KEYWORD_CONTROL_NAMES
            control_source = cases["self-tight-benigara-scale-100-A4-auto"]["source"]
        for name in names:
            source = control_source
            if name == "source-mismatch":
                source = source.replace("InventoryTransactionReady", "DifferentTransactionReady")
            elif name == "actor-alias":
                source = source.replace("受付窓口", "別の窓口")
            elif name == "non-loop":
                source = source.replace("loop OrderService", "opt OrderService")
            elif name == "missing-source":
                source = ""
            elif name == "mismatched-record":
                source = source.replace("paymentRequestIdentifier", "otherRequestIdentifier")
            elif name == "authored-comment":
                source = source.replace("決済を再照会するための受付番号", "決済を再照会する<br/>ための受付番号")
            elif name == "duplicate-entity":
                source += "\n PURCHASE {\n string anotherIdentifier\n }\n"
            positive = name in ("available", "positive")
            row = dict(kind=name, passed=True, source=source, sourceSHA256=sha256(source.encode()).hexdigest(),
                       applied=positive, accepted=positive, unchanged=not positive, firstApplied=True,
                       attributesRestored=True, secondAccepted=False, secondUnchanged=True,
                       trips=1, writes=1, beforeFrameMembers=[["P1", "P2"]], afterFrameMembers=[["P1", "P2"]],
                       audit={"contacts": []},
                       setup="RC38 saved row geometry, root scale removed, row-padding marker cleared before direct full-padding call")
            if family == "sequence-keyword-tab-clearance" and positive:
                row.update(before=dict(count=1, signature="fictional keyword", minimumInsetPx=-.2,
                                       ink=dict(signature="fictional event", contacts=[])),
                           after=dict(count=1, signature="fictional keyword", minimumInsetPx=3.2,
                                      ink=dict(signature="fictional event", contacts=[])), captionsClear=True)
            for phase in ("before", "after"):
                filename, checksum = self.saved_svg(f"control-{name}-{phase}.svg", positive and phase == "after")
                row[phase + "SVGFile"] = filename
                row[phase + "SVGSHA256"] = checksum
            controls[name] = row
        self.data["directControls"] = controls

    def validate(self):
        self.path.write_text(json.dumps(self.data))
        receipts.validate_stage_receipt(self.stage, self.output, self.identities,
                                        self.baseline, release.VERSION, self.lock)

    def test_complete_source_request_and_control_matrices_are_accepted(self):
        counts = {"sequence-scaled-clearance": 48, "er-horizontal-clearance": 24,
                  "sequence-keyword-tab-clearance": 24}
        for family, count in counts.items():
            with self.subTest(family=family):
                self.fixture(family)
                self.assertEqual(len(self.data["cases"]), count)
                self.validate()

    def test_missing_condition_or_control_cannot_keep_a_pass(self):
        for family in receipts.FEATURE_PRODUCERS:
            for field, message in (("cases", "conditions"), ("directControls", "controls")):
                with self.subTest(family=family, field=field):
                    self.fixture(family)
                    self.data[field].pop(next(iter(self.data[field])))
                    with self.assertRaisesRegex(ValueError, message):
                        self.validate()

    def test_changed_source_or_request_is_rejected_even_with_matching_source_hash(self):
        for family in receipts.FEATURE_PRODUCERS:
            for mutation in ("source", "request"):
                with self.subTest(family=family, mutation=mutation):
                    self.fixture(family)
                    pair = next(iter(self.data["cases"].values()))
                    if mutation == "source":
                        pair["source"] += "\nfictional altered source\n"
                        pair["sourceSHA256"] = sha256(pair["source"].encode()).hexdigest()
                    else:
                        pair["request"]["plannedScale"] = True
                    with self.assertRaisesRegex(ValueError, mutation):
                        self.validate()

    def test_saved_case_and_direct_control_svg_tampering_is_rejected(self):
        for family in receipts.FEATURE_PRODUCERS:
            for location in ("case", "control"):
                with self.subTest(family=family, location=location):
                    self.fixture(family)
                    if location == "case":
                        filename = next(iter(self.data["cases"].values()))["after"]["svgFile"]
                    else:
                        filename = next(iter(self.data["directControls"].values()))["afterSVGFile"]
                    (self.path.parent / filename).write_text("altered saved drawing")
                    with self.assertRaisesRegex(ValueError, "SVG differs"):
                        self.validate()

    def test_saved_rollback_bytes_must_match_even_when_checksum_is_updated(self):
        for family, name in (("sequence-scaled-clearance", "write-failure"),
                             ("er-horizontal-clearance", "namespace-rollback"),
                             ("sequence-keyword-tab-clearance", "late-root-attribute")):
            with self.subTest(family=family):
                self.fixture(family)
                row = self.data["directControls"][name]
                _, row["afterSVGSHA256"] = self.saved_svg(row["afterSVGFile"], changed=True)
                with self.assertRaisesRegex(ValueError, "rollback differs"):
                    self.validate()

    def test_advertised_sequence_repair_preserves_endpoint_times(self):
        self.fixture("sequence-scaled-clearance")
        pair = self.data["cases"]["self-tight-sumikei-scale-125-A5-auto"]
        pair["after"]["eventTimeCoordinates"][0][1][1] += 1
        with self.assertRaisesRegex(ValueError, "eventTimeCoordinates"):
            self.validate()

    def test_keyword_repair_cannot_move_events_or_resize_the_page(self):
        for field in ("eventGeometry", "widthPt", "heightPt"):
            with self.subTest(field=field):
                self.fixture("sequence-keyword-tab-clearance")
                pair = self.data["cases"]["self-tight-benigara-scale-100-A4-auto"]
                if field == "eventGeometry":
                    pair["after"][field][0][1] = "fictional moved event"
                else:
                    pair["after"][field] += 1
                with self.assertRaisesRegex(ValueError, "event geometry or paper dimensions"):
                    self.validate()

    def test_keyword_repair_cannot_add_a_rerender_inside_the_absolute_budget(self):
        self.fixture("sequence-keyword-tab-clearance")
        row = self.data["cases"]["self-tight-benigara-scale-100-A4-auto"]["after"]
        row["providerCalls"]["render"] = row["native"]["considered"] = 4
        with self.assertRaisesRegex(ValueError, "added a native rerender"):
            self.validate()

    def test_rollback_controls_must_reach_their_faults(self):
        for family, name in (("sequence-scaled-clearance", "late-frame-curve-clipping"),
                             ("er-horizontal-clearance", "horizontal-nonfinite-rollback"),
                             ("sequence-keyword-tab-clearance", "late-root-attribute")):
            with self.subTest(family=family):
                self.fixture(family)
                self.data["directControls"][name]["trips"] = 0
                with self.assertRaisesRegex(ValueError, "fault"):
                    self.validate()

    def test_er_clearance_cannot_hide_truncated_identifiers_or_smaller_type(self):
        for field in ("text", "fontPt"):
            with self.subTest(field=field):
                self.fixture("er-horizontal-clearance")
                row = self.data["cases"]["unbroken-auto-A5-auto"]["after"]
                cell = row["tables"][0]["rows"][0]["cells"][1]
                cell[field] = "identi" if field == "text" else 8
                with self.assertRaisesRegex(ValueError, "full text|type became smaller"):
                    self.validate()


if __name__ == "__main__":
    unittest.main()
