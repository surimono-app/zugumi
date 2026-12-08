"""Reject forged same-row-heading claims using small self-contained SVGs."""
from copy import deepcopy
import sys
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sequence_same_row_contract import MARKER, SVG, validate_same_row_pair


class SameRowHeadingContractTests(unittest.TestCase):
    def pair(self):
        names = {"P0": "受付窓口", "P1": "認証基盤", "P2": "注文受付", "P3": "在庫管理"}
        source = "sequenceDiagram\n" + "".join(f"participant {identity} as {name}\n" for identity, name in names.items())
        source += "P0->>P0: InventoryTransactionReady\n"
        roots = []
        observations = []
        for wrapped in (False, True):
            root = ET.Element(SVG + "svg", {"viewBox": "-12 -32 424 344" if wrapped else "-12 -12 424 324",
                "width": "238.5pt", "height": "193.5pt" if wrapped else "182.25pt"})
            if wrapped:
                root.set(MARKER, "wrapped")
            rows, boxes = [], []
            for index, (identity, name) in enumerate(names.items()):
                group = ET.SubElement(root, SVG + "g", {"data-et": "participant", "data-type": "participant", "data-id": identity})
                top, height = (-20, 58) if wrapped else (0, 38)
                ET.SubElement(group, SVG + "rect", {"class": "actor actor-top", "x": str(index * 100 + (18 if wrapped else 0)),
                    "y": str(top), "width": "44" if wrapped else "80", "height": str(height), "fill": "white"})
                text = ET.SubElement(group, SVG + "text", {"class": "actor actor-box", "x": str(index * 100 + 40), "y": "19"})
                lines = [name[:2], name[2:]] if wrapped else [name]
                for row, line in enumerate(lines):
                    ET.SubElement(text, SVG + "tspan", {"x": str(index * 100 + 40), "y": str(row * 25 - 5 if wrapped else 19), "fill": "black", "font-size": "16px"}).text = line
                ET.SubElement(root, SVG + "line", {"class": "actor-line", "name": identity, "data-id": identity,
                    "x1": str(index * 100 + 40), "x2": str(index * 100 + 40), "y1": "38", "y2": "200"})
                rows.append(dict(id=identity, y=top, height=height, text=name, lines=lines))
                boxes.append(dict(id=identity, text=name, lines=lines, padding=dict(left=4, right=4, top=4, bottom=4)))
            ET.SubElement(root, SVG + "text", {"class": "messageText", "x": "110", "y": "60"}).text = "InventoryTransactionReady"
            ET.SubElement(root, SVG + "path", {"data-et": "message", "data-id": "i4", "data-from": "P0", "data-to": "P0",
                "d": "M 40,80 C 160,70 160,110 40,100", "class": "messageLine0"})
            headings = dict(applied=wrapped, rows=rows, extensions=0)
            observations.append(dict(actorRows=[dict(id=identity, lines=[name]) for identity, name in names.items()],
                widthPt=238.5, heightPt=193.5 if wrapped else 182.25, minPaintPt=9, paperBounds=dict(heightPt=400),
                messageInkContacts=[] if wrapped else [["i4", "P0"]], participantBoxes=boxes,
                headings=headings, reopenedHeadings=deepcopy(headings)))
            roots.append(root)
        return roots, source, dict(paper="A5", paperFit="auto", appearance=None, plannedScale=.75), observations

    def validate(self, roots, source, request, observations):
        return validate_same_row_pair(*(ET.tostring(root, encoding="unicode") for root in roots), source, request, *observations)

    def test_source_bound_two_row_candidate_passes(self):
        self.assertTrue(self.validate(*self.pair()))

    def test_marker_does_not_replace_source_or_geometry_proof(self):
        for mutation in ("name", "missing-participant", "staggered", "bottom", "paint", "event-time", "extension", "row-order"):
            with self.subTest(mutation=mutation):
                roots, source, request, observations = self.pair()
                new = roots[1]
                rect = new.find(".//" + SVG + "rect")
                text = new.find(".//" + SVG + "tspan")
                if mutation == "name": text.text = "別名"
                elif mutation == "missing-participant": new.remove(new.find(SVG + "g"))
                elif mutation == "staggered": rect.set("y", "-19"); rect.set("height", "57")
                elif mutation == "bottom": rect.set("height", "59")
                elif mutation == "paint": text.set("font-size", "12px")
                elif mutation == "event-time": new.find(SVG + "path").set("d", "M 40,81 C 160,70 160,110 40,100")
                elif mutation == "extension": ET.SubElement(new, SVG + "line", {"data-zg-sequence-header-extension": "P0"})
                elif mutation == "row-order": text.set("y", "30")
                with self.assertRaises(ValueError): self.validate(roots, source, request, observations)

    def test_physical_measurements_and_explicit_requests_are_required(self):
        for mutation in ("fixed", "padding", "scale", "width", "height", "type", "gutter", "forged-heading-y", "wrong-gutter-owner", "reopen"):
            with self.subTest(mutation=mutation):
                roots, source, request, observations = self.pair()
                after = observations[1]
                if mutation == "fixed": request["paperFit"] = "fixed"
                elif mutation == "padding": request["appearance"] = {"paddingPt": 8}
                elif mutation == "scale": request["plannedScale"] = 1
                elif mutation == "width": after["widthPt"] = 301
                elif mutation == "height": after["heightPt"] = 401
                elif mutation == "type": after["minPaintPt"] = 7.99
                elif mutation == "gutter": after["participantBoxes"][0]["padding"]["top"] = float("nan")
                elif mutation == "forged-heading-y":
                    after["headings"]["rows"][0]["y"] = -30
                    after["reopenedHeadings"]["rows"][0]["y"] = -30
                elif mutation == "wrong-gutter-owner": after["participantBoxes"][0]["id"] = "P99"
                elif mutation == "reopen": after["reopenedHeadings"]["applied"] = False
                with self.assertRaises(ValueError): self.validate(roots, source, request, observations)

    def test_all_four_measured_gutters_are_required(self):
        for padding in ({}, {"top": 4}, {"left": 4, "right": 4, "top": 4},
                        dict(left=4, right=4, top=4, bottom=4, extra=4),
                        dict(left=True, right=4, top=4, bottom=4)):
            with self.subTest(padding=padding):
                roots, source, request, observations = self.pair()
                observations[1]["participantBoxes"][0]["padding"] = padding
                with self.assertRaises(ValueError): self.validate(roots, source, request, observations)

    def test_saved_dimensions_must_match_the_physical_receipt(self):
        for mutation in ("zero-width", "negative-height", "missing-height", "nonfinite-width", "wrong-unit",
                         "stale-width", "stale-height", "zero-view-width", "nonfinite-view-height", "anisotropic-view",
                         "negative-box-width", "zero-box-height", "nonfinite-box-x", "outside-box", "impossible-gutters"):
            with self.subTest(mutation=mutation):
                roots, source, request, observations = self.pair()
                new = roots[1]
                rect = new.find(".//" + SVG + "rect")
                if mutation == "zero-width": new.set("width", "0pt")
                elif mutation == "negative-height": new.set("height", "-193.5pt")
                elif mutation == "missing-height": del new.attrib["height"]
                elif mutation == "nonfinite-width": new.set("width", "nanpt")
                elif mutation == "wrong-unit": new.set("width", "238.5px")
                elif mutation == "stale-width": new.set("width", "239pt")
                elif mutation == "stale-height": new.set("height", "194pt")
                elif mutation == "zero-view-width": new.set("viewBox", "-12 -32 0 344")
                elif mutation == "nonfinite-view-height": new.set("viewBox", "-12 -32 424 inf")
                elif mutation == "anisotropic-view": new.set("viewBox", "-12 -32 848 344")
                elif mutation == "negative-box-width": rect.set("width", "-44")
                elif mutation == "zero-box-height": rect.set("height", "0")
                elif mutation == "nonfinite-box-x": rect.set("x", "nan")
                elif mutation == "outside-box": rect.set("x", "10000")
                elif mutation == "impossible-gutters":
                    observations[1]["participantBoxes"][0]["padding"] = dict(left=100, right=100, top=100, bottom=100)
                with self.assertRaises(ValueError): self.validate(roots, source, request, observations)

    def test_root_and_heading_ancestors_cannot_hide_or_transform_the_diagram(self):
        for mutation in ("root-zero-scale", "root-translation", "root-css-transform", "ancestor-zero-scale",
                         "ancestor-translation", "ancestor-css-transform", "changed-uniform-scale", "stylesheet"):
            with self.subTest(mutation=mutation):
                roots, source, request, observations = self.pair()
                new = roots[1]
                if mutation == "root-zero-scale": new.set("transform", "scale(0)")
                elif mutation == "root-translation": new.set("transform", "translate(100 0)")
                elif mutation == "root-css-transform": new.set("style", "transform:scale(0)")
                elif mutation == "stylesheet": ET.SubElement(new, SVG + "style").text = ".actor { transform:scale(0) }"
                else:
                    wrapper = ET.Element(SVG + "g")
                    for child in list(new): new.remove(child); wrapper.append(child)
                    new.append(wrapper)
                    if mutation == "ancestor-zero-scale": wrapper.set("transform", "scale(0)")
                    elif mutation == "ancestor-translation": wrapper.set("transform", "translate(100 0)")
                    elif mutation == "ancestor-css-transform": wrapper.set("style", "transform:scale(0)")
                    else: wrapper.set("transform", "scale(.5)")
                with self.assertRaises(ValueError): self.validate(roots, source, request, observations)

    def test_unchanged_positive_native_scale_wrapper_is_supported(self):
        roots, source, request, observations = self.pair()
        for root, row in zip(roots, observations):
            wrapper = ET.Element(SVG + "g", {"transform": "scale(.99)"})
            for child in list(root): root.remove(child); wrapper.append(child)
            root.append(wrapper)
            root.set("viewBox", " ".join(str(float(value) * .99) for value in root.get("viewBox").split()))
            for field, dimension in (("widthPt", "width"), ("heightPt", "height")):
                row[field] *= .99
                root.set(dimension, str(row[field]) + "pt")
            row["minPaintPt"] *= .99
        self.assertTrue(self.validate(roots, source, request, observations))


if __name__ == "__main__":
    unittest.main()
