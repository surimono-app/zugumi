"""Reject stale keyword success claims after the aligned-heading repair."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from rc40_sequence_receipts import (SAME_ROW_TAB_CONTROLS, control_source,
                                    validate_same_row_keyword, validate_same_row_tab_controls)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def drawing():
    return ET.fromstring('''<svg xmlns="http://www.w3.org/2000/svg"
      data-zg-sequence-same-row-headings="wrapped" width="56.25pt" height="67.5pt" viewBox="0 0 100 120"
      font-size="16px" stroke="none">
      <g data-et="control-structure" data-id="i3">
        <line class="loopLine" x1="0" x2="100" y1="10" y2="10"/>
        <line class="loopLine" x1="0" x2="100" y1="110" y2="110"/>
        <line class="loopLine" x1="0" x2="0" y1="10" y2="110"/>
        <line class="loopLine" x1="100" x2="100" y1="10" y2="110"/>
        <polygon class="labelBox" points="0 10 50 10 50 33 42 40 0 40" stroke="#000" stroke-width="1px"/>
        <text class="labelText" x="20" y="25">loop</text>
      </g><text class="actor">Complete heading</text>
    </svg>''')


def geometry(root=None):
    root = drawing() if root is None else root
    def signature(element):
        return [[node.tag.split("}")[-1], dict(node.attrib), "".join(node.itertext()), len(node)]
                for node in element.iter()]
    polygon = next(node for node in root.iter() if node.tag.endswith("}polygon"))
    word = next(node for node in root.iter() if node.get("class") == "labelText")
    parents = {child: parent for parent in root.iter() for child in parent}
    def ancestors(element):
        rows = []
        current = parents[element]
        while current is not root:
            rows.append([current.tag.split("}")[-1], dict(current.attrib)])
            current = parents[current]
        return rows
    return dict(rootAttributes=dict(root.attrib), frames=[dict(id="i3", polygon=signature(polygon), keyword=signature(word),
                keywordAncestors=ancestors(word), polygonAncestors=ancestors(polygon),
                glyphBounds=[4.5, 14.5, 33, 21], nativeToPt=.5625, fontSizePx=16, textHalfStrokePx=0, tabHalfStrokePx=.5)])


def observations():
    before = dict(fragmentTabInsetPt=-1.4, keywordSizePt=9,
                  savedBoxAudit=dict(fragmentTabInsetPt=-1.4), tabEventContacts=[])
    after = deepcopy(before)
    after.update(fragmentTabInsetPt=2.25, savedBoxAudit=dict(fragmentTabInsetPt=2.25), keywordGeometry=geometry())
    return before, after


class SameRowKeywordEvidenceTests(unittest.TestCase):
    def test_reopened_physical_keyword_clearance_is_required(self):
        before, after = observations()
        validate_same_row_keyword(before, after, drawing(), require)
        for field in ("fragmentTabInsetPt", "keywordSizePt", "savedBoxAudit"):
            for value in (None, {}, float("nan")):
                with self.subTest(field=field, value=value):
                    changed = deepcopy(after)
                    changed[field] = value
                    with self.assertRaises(ValueError):
                        validate_same_row_keyword(before, changed, drawing(), require)

    def test_old_unrepaired_output_and_forged_reopening_cannot_pass(self):
        before, after = observations()
        with self.assertRaisesRegex(ValueError, "overhang"):
            validate_same_row_keyword(before, before, drawing(), require)
        after["savedBoxAudit"]["fragmentTabInsetPt"] = -1.4
        with self.assertRaisesRegex(ValueError, "reopened"):
            validate_same_row_keyword(before, after, drawing(), require)

    def test_positive_inset_cannot_cover_a_new_event_or_move_tab_from_frame(self):
        before, after = observations()
        after["tabEventContacts"] = [["tab", "activation", 0]]
        with self.assertRaisesRegex(ValueError, "introduced a contact"):
            validate_same_row_keyword(before, after, drawing(), require)
        after["tabEventContacts"] = []
        root = drawing()
        next(element for element in root.iter() if element.tag.endswith("}polygon")).set(
            "points", "1 10 51 10 51 33 43 40 1 40")
        with self.assertRaisesRegex(ValueError, "anchored"):
            validate_same_row_keyword(before, after, root, require)

    def test_stale_positive_geometry_cannot_authorize_changed_keyword_or_viewport(self):
        before, after = observations()
        for mutation in ("coordinate", "font", "ancestor-font", "viewport", "bounds", "extra-record"):
            with self.subTest(mutation=mutation):
                root, changed = drawing(), deepcopy(after)
                word = next(node for node in root.iter() if node.get("class") == "labelText")
                if mutation == "coordinate":
                    word.set("y", "10.0001")
                elif mutation == "font":
                    word.set("font-size", "32px")
                elif mutation == "ancestor-font":
                    next(node for node in root.iter() if node.get("data-et") == "control-structure").set("font-family", "monospace")
                elif mutation == "viewport":
                    root.set("width", "112.5pt")
                    changed["keywordGeometry"]["rootAttributes"] = dict(root.attrib)
                elif mutation == "bounds":
                    changed["keywordGeometry"]["frames"][0]["glyphBounds"][1] = 9
                else:
                    changed["keywordGeometry"]["frames"].append(None)
                with self.assertRaises(ValueError):
                    validate_same_row_keyword(before, changed, root, require)

    def controls(self):
        source = "sequenceDiagram\nparticipant P as 受付窓口\nP->>P: InventoryTransactionReady\n"
        cases = {theme + "-A5-0.75-auto": {"source": source} for theme in ("sumikei", "benigara")}
        controls, roots = {}, {}
        for theme in ("sumikei", "benigara"):
            for kind in SAME_ROW_TAB_CONTROLS:
                name = theme + "-" + kind
                candidate = control_source(source, kind, headings=True)
                row = dict(kind=kind, passed=True, source=candidate, sourceSHA256=sha256(candidate.encode()).hexdigest(),
                           setupApplied=True, setupTabInsetPx=-2.5, applied=kind == "available", unchanged=kind != "available",
                           writes=3, trips=1, tabs=dict(count=1, minimumInsetPx=4), audit=dict(contacts=[]), keywordGeometry=geometry())
                if kind == "idempotent":
                    row["firstApplied"] = True
                for phase in ("before", "after"):
                    root = drawing()
                    if kind == "available" and phase == "before":
                        next(element for element in root.iter() if element.tag.endswith("}text")).set("y", "33")
                    path = name + "-" + phase + ".svg"
                    row[phase + "SVGFile"] = path
                    row[phase + "SVGSHA256"] = sha256(ET.tostring(root)).hexdigest()
                    roots[path] = root
                controls[name] = row
        return {"tabDirectControls": controls}, cases, lambda path, _checksum: roots[path]

    def test_complete_controls_bind_refusal_rollback_and_successful_setup(self):
        data, cases, read = self.controls()
        validate_same_row_tab_controls(data, cases, require, read)
        mutations = (
            lambda rows: rows.pop("sumikei-paper-width"),
            lambda rows: rows["sumikei-available"].update(setupApplied=False),
            lambda rows: rows["sumikei-idempotent"].update(firstApplied=False),
            lambda rows: rows["sumikei-write-failure"].update(trips=0),
            lambda rows: rows["sumikei-late-heading-paint"].update(afterSVGSHA256="0" * 64),
            lambda rows: rows["sumikei-ordinary-scale"].update(applied=True),
            lambda rows: rows["sumikei-available"]["audit"].update(contacts=["event-contact"]),
        )
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                changed = deepcopy(data)
                mutate(changed["tabDirectControls"])
                with self.assertRaises(ValueError):
                    validate_same_row_tab_controls(changed, cases, require, read)


if __name__ == "__main__":
    unittest.main()
