"""Keep ordinary reduced-scale keyword evidence tied to the saved drawing."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from rc40_sequence_receipts import (ORDINARY_TAB_CONTROLS, control_source,
                                    validate_ordinary_keyword_pair, validate_ordinary_tab_controls)
from test_sequence_same_row_tabs import drawing, geometry, observations, require


def ordinary_pair():
    after_root = drawing()
    del after_root.attrib["data-zg-sequence-same-row-headings"]
    before_root = deepcopy(after_root)
    next(node for node in before_root.iter() if node.get("class") == "labelText").set("y", "33")
    before, after = observations()
    after["keywordGeometry"] = geometry(after_root)
    for row in (before, after):
        row.update(headings={"applied": False, "rows": ["Complete heading"]}, eventTimes=[["message", "i0", 70]],
                   widthPt=56.25, heightPt=67.5, minPaintPt=9)
    return before, after, {"before": before_root, "after": after_root}


class OrdinaryKeywordEvidenceTests(unittest.TestCase):
    def test_saved_tab_only_repair_preserves_unwrapped_heading_rows(self):
        before, after, roots = ordinary_pair()
        validate_ordinary_keyword_pair(before, after, roots, require)
        for field, value in (("widthPt", 57), ("heightPt", 68), ("minPaintPt", 8.9),
                             ("headings", {"applied": True}), ("eventTimes", [])):
            with self.subTest(field=field):
                changed = deepcopy(after)
                changed[field] = value
                with self.assertRaises(ValueError):
                    validate_ordinary_keyword_pair(before, changed, roots, require)

    def test_positive_measurements_cannot_authorize_changed_svg_surroundings(self):
        before, after, roots = ordinary_pair()
        for mutation in ("heading-marker", "heading-text", "heading-paint", "frame-time", "viewport"):
            with self.subTest(mutation=mutation):
                changed = deepcopy(roots)
                root = changed["after"]
                if mutation == "heading-marker":
                    root.set("data-zg-sequence-same-row-headings", "wrapped")
                elif mutation == "heading-text":
                    next(node for node in root.iter() if node.get("class") == "actor").text = "Changed heading"
                elif mutation == "heading-paint":
                    next(node for node in root.iter() if node.get("class") == "actor").set("fill", "red")
                elif mutation == "frame-time":
                    next(node for node in root.iter() if node.get("class") == "loopLine").set("y2", "11")
                else:
                    root.set("viewBox", "0 0 200 240")
                with self.assertRaises(ValueError):
                    validate_ordinary_keyword_pair(before, after, changed, require)

    def controls(self):
        source = "sequenceDiagram\nparticipant P as 受付窓口\nP->>P: InventoryTransactionReady\n"
        cases = {"benigara-A4-0.75-auto": {"source": source}}
        controls, saved = {}, {}
        for kind in ORDINARY_TAB_CONTROLS:
            candidate = control_source(source, kind, headings=True)
            _, after, roots = ordinary_pair()
            if kind != "available":
                roots["before"] = deepcopy(roots["after"])
            row = dict(kind=kind, passed=True, source=candidate, sourceSHA256=sha256(candidate.encode()).hexdigest(),
                       setupUnwrapped=True, setupTabInsetPx=-2.5, applied=kind == "available", unchanged=kind != "available",
                       writes=3, trips=1, tabs=dict(count=1, minimumInsetPx=4), audit=dict(contacts=[]),
                       keywordGeometry=after["keywordGeometry"])
            if kind == "idempotent":
                row["firstApplied"] = True
            for phase in ("before", "after"):
                path = kind + "-" + phase + ".svg"
                row[phase + "SVGFile"] = path
                row[phase + "SVGSHA256"] = sha256(ET.tostring(roots[phase])).hexdigest()
                saved[path] = roots[phase]
            controls[kind] = row
        return {"ordinaryTabDirectControls": controls}, cases, lambda path, _checksum: saved[path]

    def test_complete_direct_controls_bind_scope_rollback_and_idempotence(self):
        data, cases, read = self.controls()
        validate_ordinary_tab_controls(data, cases, require, read)
        mutations = (
            lambda rows: rows.pop("paper-width"),
            lambda rows: rows["available"].update(setupUnwrapped=False),
            lambda rows: rows["available"].update(setupTabInsetPx=1),
            lambda rows: rows["available"].update(writes=0),
            lambda rows: rows["source-mismatch"].update(source="unbound source"),
            lambda rows: rows["idempotent"].update(firstApplied=False),
            lambda rows: rows["paper-height"].update(applied=True),
            lambda rows: rows["namespace-rollback"].update(trips=0),
            lambda rows: rows["available"].update(keywordGeometry={}),
        )
        for mutation in mutations:
            changed = deepcopy(data)
            mutation(changed["ordinaryTabDirectControls"])
            with self.assertRaises(ValueError):
                validate_ordinary_tab_controls(changed, cases, require, read)
