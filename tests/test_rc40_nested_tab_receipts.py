"""Reject stale nested-tab clearances even when saved SVG hashes are refreshed.

These small fictional observations exercise the independent receipt reader;
they are not browser measurements or product acceptance results.
"""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from rc40_feature_conditions import TAB_CONTROLS
from rc40_receipt_common import canonical_checksum
from rc40_sequence_receipts import (COMPACT_CRITICAL_CASE, control_source, joint_header_after_svg,
                                   validate_compact_critical_tab, validate_tabs)
from sequence_keyword_geometry import signature
from verify_rc24 import sequence_semantics

SVG = "{http://www.w3.org/2000/svg}"
CASE = "nested-repeated-sumikei-A4-auto"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def drawing():
    root = ET.Element(SVG + "svg", {"width": "225pt", "height": "300pt",
        "viewBox": "0 0 300 400", "font-size": "16px", "stroke": "none"})
    ET.SubElement(root, SVG + "line", {"class": "actor-line", "name": "P",
        "x1": "150", "x2": "150", "y1": "0", "y2": "400"})
    parent = root
    for identity, left, top, right, bottom in (("i3", 0, 10, 300, 390), ("i5", 100, 110, 250, 290)):
        group = ET.SubElement(parent, SVG + "g", {"data-et": "control-structure", "data-id": identity})
        for x1, y1, x2, y2 in ((left, top, right, top), (left, bottom, right, bottom),
                              (left, top, left, bottom), (right, top, right, bottom)):
            ET.SubElement(group, SVG + "line", {"class": "loopLine", "x1": str(x1), "y1": str(y1),
                "x2": str(x2), "y2": str(y2)})
        ET.SubElement(group, SVG + "polygon", {"class": "labelBox", "stroke": "#000", "stroke-width": "1px",
            "points": f"{left} {top} {left+50} {top} {left+50} {top+23} {left+42} {top+30} {left} {top+30}"})
        ET.SubElement(group, SVG + "text", {"class": "labelText", "x": str(left+20), "y": str(top+15),
            "text-anchor": "middle"}).text = "loop"
        parent = group
    return root


def geometry(root):
    parents = {child: parent for parent in root.iter() for child in parent}

    def ancestors(element):
        rows, current = [], parents[element]
        while current is not root:
            rows.append([current.tag.removeprefix(SVG), dict(current.attrib)])
            current = parents[current]
        return rows

    records = []
    for group in (element for element in root.iter() if element.get("data-et") == "control-structure"):
        polygon = next(element for element in group if element.get("class") == "labelBox")
        word = next(element for element in group if element.get("class") == "labelText")
        left, top = [float(value) for value in polygon.get("points").split()[:2]]
        records.append(dict(id=group.get("data-id"), polygon=signature(polygon), keyword=signature(word),
            keywordAncestors=ancestors(word), polygonAncestors=ancestors(polygon),
            glyphBounds=[left+4.5, top+4.5, 33, 21], nativeToPt=.75, fontSizePx=16,
            textHalfStrokePx=0, tabHalfStrokePx=.5))
    return dict(rootAttributes=dict(root.attrib), frames=records)


def fixture():
    after_root = drawing()
    before_root = deepcopy(after_root)
    next(element for element in before_root.iter() if element.get("class") == "labelText").set("x", "1")
    meaning = sequence_semantics(ET.tostring(after_root, encoding="unicode"), "fictional nested tabs")
    audit = dict(complete=True, wordSplits=0)
    row = {field: [] for field in ("frameMembers", "messages", "activations", "actorRows", "fragmentRows",
        "messageInkContacts", "allCaptionContacts", "blankRows", "tabEventContacts", "tabFrameContacts", "eventGeometry")}
    row.update(actors=1, minPaintPt=12, semanticEvents=meaning["semanticEvents"], semanticFrames=meaning["semanticFrames"],
        native=dict(considered=1, readability=audit, outsideLabels=0, overlappingLabels=0, overfullLabels=0),
        savedAudit=audit, providerCalls=dict(parse=1, render=1), keywordSizePt=12, widthPt=225, heightPt=300)
    before, after = deepcopy(row), deepcopy(row)
    before.update(fragmentTabInsetPt=-1.5, savedBoxAudit=dict(fragmentTabInsetPt=-1.5))
    after.update(fragmentTabInsetPt=3, savedBoxAudit=dict(fragmentTabInsetPt=3), keywordGeometry=geometry(after_root))
    source = "sequenceDiagram\nparticipant P as 受付窓口\nloop ready\nloop ready\nend\nend\n"
    cases = {CASE: dict(source=source, request=dict(paper="A4", paperFit="auto", appearance=None, theme="sumikei"),
                       before=before, after=after)}
    roots = {CASE: dict(before=before_root, after=after_root)}
    controls, files = {}, {}
    for kind in TAB_CONTROLS:
        candidate = control_source(source, kind, headings=False)
        control = dict(kind=kind, passed=True, source=candidate, sourceSHA256=sha256(candidate.encode()).hexdigest(),
            applied=kind == "available", unchanged=kind != "available", writes=3, trips=1,
            tabs=dict(count=2, minimumInsetPx=4), captionsClear=True, keywordGeometry=geometry(after_root))
        if kind == "idempotent":
            control["firstApplied"] = True
        for phase in ("before", "after"):
            root = before_root if kind == "available" and phase == "before" else after_root
            name = f"direct-{kind}-{phase}.svg"
            control[phase + "SVGFile"] = name
            control[phase + "SVGSHA256"] = sha256(ET.tostring(root)).hexdigest()
            files[name] = root
        controls[kind] = control
    return dict(improved=[CASE], directControls=controls), cases, roots, files


def compact_observation():
    root = drawing()
    snapshot = dict(rootAttributes=dict(root.attrib), members=[], markers=[])
    row = dict(criticalFrameGeometry=snapshot, reopenedCriticalFrameGeometry=deepcopy(snapshot),
        paperBounds=dict(widthPt=118 * 72 / 25.4, heightPt=180 * 72 / 25.4, plannedScale=1),
        fits=True, widthPt=225, heightPt=300, minPaintPt=9, fragmentTabInsetPt=3, keywordSizePt=9,
        native=dict(profile="compact", trials=[dict(strategy="sequence-tab-padding", selected=True)]),
        keywordGeometry={}, allCaptionContacts=[], eventGeometry=[], frameMembers=[], actorRows=[],
        fragmentRows=[], blankRows=[], providerCalls=dict(parse=1, render=4))
    before, after = deepcopy(row), deepcopy(row)
    before["tabEventContacts"] = [["i8", 5, "activation", 0], ["i8", 6, "activation", 0]]
    after["tabEventContacts"] = []
    summary = dict(frame="i8", shiftPx=-55, bevelTrimPx=4.75, remainingBevelPx=4.25,
                   clearedActivationContacts=2, activationClearancePx=2.25, retainedMarkerContacts=0,
                   headerShiftPx=7.25)
    pair = dict(request=dict(paper="A5", paperFit="auto", theme="sumikei", plannedScale=1, appearance=None),
                before=before, after=after, criticalFrameExtension=summary)
    return pair, dict(before=root, after=root), summary


class NestedKeywordReceiptTests(unittest.TestCase):
    def test_compact_repair_is_limited_to_the_exact_automatic_a5_request(self):
        pair, roots, _ = compact_observation()
        for change in (dict(paper="A4"), dict(paperFit="fixed"), dict(theme="benigara"),
                       dict(plannedScale=.75), dict(appearance={"paddingPt": 8})):
            changed = deepcopy(pair)
            changed["request"].update(change)
            with self.subTest(change=change), patch("rc40_sequence_receipts.validate_critical_frame_bevel_pair") as validate:
                with self.assertRaisesRegex(ValueError, "outside the admitted"):
                    validate_compact_critical_tab(COMPACT_CRITICAL_CASE, changed, roots, require)
                validate.assert_not_called()
        with self.assertRaisesRegex(ValueError, "outside the admitted"):
            validate_compact_critical_tab("nested-triple-control-sumikei-A5-auto", pair, roots, require)

    def test_compact_repair_keeps_its_own_summary_without_normalizing_condition_time(self):
        pair, roots, summary = compact_observation()
        measured = dict(minimumFontPt=9, minimumInsetPx=4, minimumInsetPt=3)
        # The geometric reader is exercised by its separate saved-shape tests.
        # This boundary must retain that reader's result and cannot borrow the
        # A4 header-y exception to accept a different compact request.
        with patch("rc40_sequence_receipts.validate_critical_frame_bevel_pair", return_value=summary), \
                patch("rc40_sequence_receipts.validate_keyword_geometry", return_value=measured), \
                patch("rc40_sequence_receipts.normalize_critical_frame_extension") as normalize:
            self.assertEqual(validate_compact_critical_tab(COMPACT_CRITICAL_CASE, pair, roots, require), summary)
            normalize.assert_not_called()
            changed = deepcopy(pair)
            changed["criticalFrameExtension"]["bevelTrimPx"] = 5
            with self.assertRaisesRegex(ValueError, "stale extension"):
                validate_compact_critical_tab(COMPACT_CRITICAL_CASE, changed, roots, require)
            changed = deepcopy(pair)
            changed["shiftedHeaders"] = {"i8": 1}
            with self.assertRaisesRegex(ValueError, "cannot move a source condition"):
                validate_compact_critical_tab(COMPACT_CRITICAL_CASE, changed, roots, require)

    def test_compact_repair_rejects_missing_readback_or_changed_public_candidate(self):
        for mutation in ("criticalFrameGeometry", "reopenedCriticalFrameGeometry", "candidate", "provider", "contact", "physical"):
            pair, roots, summary = compact_observation()
            if mutation.endswith("Geometry"):
                pair["after"].pop(mutation)
            elif mutation == "candidate":
                pair["after"]["native"]["trials"][0]["strategy"] = "wrapped"
            elif mutation == "provider":
                pair["after"]["providerCalls"]["render"] += 1
            elif mutation == "contact":
                pair["after"]["tabEventContacts"] = deepcopy(pair["before"]["tabEventContacts"])
            else:
                pair["after"]["widthPt"] += 1
            with self.subTest(mutation=mutation), \
                    patch("rc40_sequence_receipts.validate_critical_frame_bevel_pair", return_value=summary), \
                    patch("rc40_sequence_receipts.validate_keyword_geometry",
                          return_value=dict(minimumFontPt=9, minimumInsetPx=4, minimumInsetPt=3)):
                with self.assertRaises(ValueError):
                    validate_compact_critical_tab(COMPACT_CRITICAL_CASE, pair, roots, require)

    def test_compact_bevel_cannot_trade_keyword_inset_for_activation_clearance(self):
        pair, roots, summary = compact_observation()
        with patch("rc40_sequence_receipts.validate_critical_frame_bevel_pair", return_value=summary), \
                patch("rc40_sequence_receipts.validate_keyword_geometry", side_effect=[
                    dict(minimumFontPt=9, minimumInsetPx=4, minimumInsetPt=3),
                    dict(minimumFontPt=9, minimumInsetPx=3.9, minimumInsetPt=3)]):
            with self.assertRaisesRegex(ValueError, "rectangle inset"):
                validate_compact_critical_tab(COMPACT_CRITICAL_CASE, pair, roots, require)

    def test_frame_normalization_is_limited_to_the_exact_automatic_a4_request(self):
        name = "critical-narrow-control-sumikei-A4-auto"
        request = dict(paper="A4", paperFit="auto", theme="sumikei", plannedScale=1, appearance=None)
        for change in (dict(paper="A5"), dict(paperFit="fixed"), dict(theme="benigara"),
                       dict(plannedScale=.75), dict(appearance={"paddingPt": 8})):
            with self.subTest(change=change), patch("rc40_sequence_receipts.normalize_critical_frame_extension") as normalize:
                with self.assertRaisesRegex(ValueError, "outside the admitted"):
                    joint_header_after_svg(name, dict(request=request | change), {}, require)
                normalize.assert_not_called()
        with patch("rc40_sequence_receipts.normalize_critical_frame_extension") as normalize:
            with self.assertRaisesRegex(ValueError, "different joint header"):
                joint_header_after_svg("nested-triple-control-sumikei-A4-auto",
                                      dict(criticalFrameExtension={}), {}, require)
            normalize.assert_not_called()

    def test_joint_frame_requires_reopened_geometry_and_the_actual_extension_summary(self):
        name = "critical-narrow-control-sumikei-A4-auto"
        root = drawing()
        snapshot = dict(rootAttributes=dict(root.attrib), members=[], markers=[])
        summary = dict(frame="i2", shiftPx=-60, clearedActivationContacts=2, activationClearancePx=2.25)
        pair = dict(request=dict(paper="A4", paperFit="auto", theme="sumikei", plannedScale=1, appearance=None),
                    after=dict(criticalFrameGeometry=snapshot, reopenedCriticalFrameGeometry=deepcopy(snapshot)),
                    criticalFrameExtension=summary)
        # Geometry validation itself is covered by the saved-frame reader;
        # this test checks that its audited result cannot be dropped or replaced.
        with patch("rc40_sequence_receipts.normalize_critical_frame_extension", return_value=(root, summary)):
            self.assertIs(joint_header_after_svg(name, pair, dict(before=root, after=root), require), root)
            stale = deepcopy(pair)
            stale["criticalFrameExtension"]["shiftPx"] = -1
            with self.assertRaisesRegex(ValueError, "stale extension"):
                joint_header_after_svg(name, stale, dict(before=root, after=root), require)
        for key in ("criticalFrameGeometry", "reopenedCriticalFrameGeometry"):
            broken = deepcopy(pair)
            broken["after"].pop(key)
            with patch("rc40_sequence_receipts.normalize_critical_frame_extension") as normalize:
                with self.assertRaisesRegex(ValueError, "live and reopened"):
                    joint_header_after_svg(name, broken, dict(before=root, after=root), require)
                normalize.assert_not_called()

    def verify(self, data, cases, roots, files):
        validate_tabs(data, cases, roots, require, lambda name, _checksum: files[name])

    def test_complete_nested_measurements_are_accepted(self):
        self.verify(*fixture())

    def test_refreshed_svg_hash_cannot_reuse_clearance_after_keyword_moves(self):
        data, cases, roots, files = fixture()
        root, row = roots[CASE]["after"], cases[CASE]["after"]
        word = next(element for element in root.iter() if element.get("class") == "labelText")
        word.set("x", "0.1")
        row["svgSHA256"] = sha256(ET.tostring(root)).hexdigest()
        row["canonicalSHA256"] = canonical_checksum(root)
        with self.assertRaisesRegex(ValueError, "snapshot|coordinates|geometry"):
            self.verify(data, cases, roots, files)

    def test_missing_frame_measurement_or_changed_physical_scale_is_rejected(self):
        for mutation in ("missing", "frame", "scale", "bounds", "font", "summary"):
            with self.subTest(mutation=mutation):
                data, cases, roots, files = fixture()
                row = cases[CASE]["after"]
                if mutation == "missing":
                    row.pop("keywordGeometry")
                elif mutation == "frame":
                    row["keywordGeometry"]["frames"].pop()
                elif mutation == "scale":
                    row["keywordGeometry"]["frames"][0]["nativeToPt"] = 1
                elif mutation == "bounds":
                    row["keywordGeometry"]["frames"][0]["glyphBounds"][0] = -1
                elif mutation == "font":
                    row["keywordGeometry"]["frames"][0]["fontSizePx"] = 8
                else:
                    row["fragmentTabInsetPt"] = row["savedBoxAudit"]["fragmentTabInsetPt"] = 4
                with self.assertRaises(ValueError):
                    self.verify(data, cases, roots, files)

    def test_successful_direct_control_binds_glyph_geometry(self):
        for kind in ("available", "idempotent"):
            with self.subTest(kind=kind):
                data, cases, roots, files = fixture()
                control = data["directControls"][kind]
                control["keywordGeometry"]["frames"][0]["glyphBounds"][0] = -1
                with self.assertRaises(ValueError):
                    self.verify(data, cases, roots, files)


if __name__ == "__main__":
    unittest.main()
