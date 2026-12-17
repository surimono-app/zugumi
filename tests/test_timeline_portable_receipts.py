"""Show that the RC41 timeline proof cannot excuse authored positioning."""

from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
import json
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from timeline_portable_receipts import (CASES, GLYPHS, PORTABLE_FLAG, PROTOCOL, TARGETS, digest, pixel_mask,
                                        project_for_legacy, valid_glyph_trace, validate_portable_stage)
from verify_rc24 import canonical_svg_signature


def drawing(*, parent=' dy="1em"', leaf=' dy="1em"', y=10, end=100, text="stock",
            body="", lang="", owner="timeline-node", surface="#123456"):
    return ('<svg xmlns="http://www.w3.org/2000/svg" ' + lang + '>'
            f'<g class="lineWrapper"><line x1="40" x2="40" y1="{y}" y2="{end}" stroke="{surface}"/></g>'
            f'<g class="{owner}"><g><text data-zg-role="node" alignment-baseline="middle" '
            f'dominant-baseline="middle" text-anchor="middle" font-size="14px"{parent}>'
            f'<tspan x="0"{leaf}>{text}</tspan></text></g></g>{body}</svg>').encode()


class ProjectionTests(unittest.TestCase):
    def test_exact_legacy_projection_only_restores_redundant_parent(self):
        old = drawing()
        shipped = drawing(parent="", lang='lang="ja"')
        projected, ordinals = project_for_legacy(old, shipped, target=False)
        self.assertEqual(ordinals, [5])
        self.assertEqual(canonical_svg_signature(projected), canonical_svg_signature(old))
        changed_axis, _ = project_for_legacy(old, drawing(parent="", y=24), target=True)
        self.assertIn(b'y1="24"', changed_axis)
        self.assertIn(b'dy="1em"', changed_axis)

    def test_negative_svg_controls(self):
        for old, new, target in (
            (drawing(), drawing(parent="", leaf=""), False),
            (drawing(leaf=""), drawing(parent="", leaf=""), False),
            (drawing(parent=""), drawing(), False),
            (drawing(parent=' dy="3px"'), drawing(parent=""), False),
            (drawing(parent=' dy="1em" baseline-shift="3px"'),
             drawing(parent=' baseline-shift="3px"'), False),
            (drawing(leaf=' dy="1em" baseline-shift="3px"'),
             drawing(parent="", leaf=' dy="1em" baseline-shift="3px"'), False),
            (drawing(leaf=' dy="1em" y="2"'), drawing(parent="", leaf=' dy="1em" y="2"'), False),
            (drawing(parent=' dy="1em" transform="translate(0 2)"'), drawing(parent=' transform="translate(0 2)"'), False),
            (drawing(parent=' dy="1em" style="fill:blue"'), drawing(parent=' style="fill:blue"'), False),
            (drawing(text="two\nlines"), drawing(parent="", text="two\nlines"), False),
            (drawing(text="nested<tspan>leaf</tspan>"), drawing(parent="", text="nested<tspan>leaf</tspan>"), False),
            (drawing(), drawing(parent="", text="renamed"), False),
            (drawing(owner="not-a-card"), drawing(parent="", owner="not-a-card"), False),
            (drawing(), drawing(parent="", lang='lang="en"'), False),
            (drawing(), drawing(parent="", end=101, y=24), True),
            (drawing(), drawing(parent="", y=9), True),
            (drawing(), drawing(parent="", surface="#654321", y=24), True),
            (drawing(), drawing(parent="", y=24), False),
            (drawing(), drawing(parent="", body="<rect/>"), False),
        ):
            with self.subTest(new=new, target=target), self.assertRaises(ValueError):
                project_for_legacy(old, new, target=target)

    def test_control_raster_does_not_ignore_nonzero_alpha_or_channels(self):
        a = Image.new("RGBA", (1, 1), (1, 2, 3, 4))
        self.assertEqual(pixel_mask(a, a).histogram()[255], 0)
        for sample in ((1, 2, 3, 5), (2, 2, 3, 4), (1, 2, 4, 4)):
            self.assertEqual(pixel_mask(a, Image.new("RGBA", (1, 1), sample)).histogram()[255], 1)

    def test_glyph_evidence_must_bind_text_and_finite_geometry(self):
        good = [["stock", [0, 1, 2, 3], [1, 0, 0, 1, 0, 0], [[0, 0, 2, 0, 0]]]]
        self.assertTrue(valid_glyph_trace(good, drawing(parent="")))
        for trial in ([], [["different", *good[0][1:]]], [["stock", *good[0][1:3], []]],
                     [["stock", good[0][1], good[0][2], [[0, 0, 2, 0, float("inf")]]]]):
            self.assertFalse(valid_glyph_trace(trial, drawing(parent="")))


class ReceiptTests(unittest.TestCase):
    def test_reader_rejects_rebound_svg_and_nonzero_pixel_deltas(self):
        stage = SimpleNamespace(command=("python", PORTABLE_FLAG), baseline="rc30", artifact="stage.json")
        identity = {"tests/inspect_timeline_title_clearance.py": "inspection-code"}
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            pairs, proofs = {}, {}
            for key in sorted(CASES):
                target = key in TARGETS
                before, after = drawing(), drawing(parent="", y=24 if target else 10)
                derived, ordinals = project_for_legacy(before, after, target=target)
                pairs[key] = {"source": "timeline demo", "sourceSHA256": digest(b"timeline demo")}
                for side, raw in (("before", before), ("after", after)):
                    name = f"{key}-{side}.svg"
                    (folder / name).write_bytes(raw)
                    hit = side == "before" and key.startswith("multiple-events-")
                    pairs[key][side] = {"svg": name, "svgSHA256": digest(raw), "ok": True, "sourcePreserved": True,
                                        "text": ["stock"], "dimensions": {"widthPt": 2, "heightPt": 2},
                                        "fits": True, "diagnostics": [], "native": {},
                                        "hasTitle": True, "hasAxis": True, "clearancePt": 3,
                                        "axisStart": {"y": 8}, "titleBox": {"y": 2, "height": 3},
                                        "rasterContact": {"darkPixelIntersectionCount": 1 if hit else 0,
                                                          "intersectionBoxPx": [0, 0, 1, 1] if hit else None}}
                (folder / f"{key}-legacy-projection.svg").write_bytes(derived)
                names = ["before.png", "after.png", "legacy-projection.png"]
                if target:
                    names += [f"{side}-{mask}.png" for side in ("before", "after") for mask in ("axis", "title")]
                checks = {}
                for name in names:
                    png = folder / f"{key}-{name}"
                    image = Image.new("RGB", (2, 2), "white")
                    if key.startswith("multiple-events-") and name in ("before-axis.png", "before-title.png"):
                        image.putpixel((0, 0), (0, 0, 0))
                    image.save(png)
                    checks[name] = digest(png.read_bytes())
                glyphs = [["stock", [0, 1, 2, 3], [1, 0, 0, 1, 0, 0], [[0, 0, 2, 0, 0]]]]
                proofs[key] = {"restoredParentDyOrdinals": ordinals, "projectionSHA256": digest(derived),
                               "shippedGlyphTrace": glyphs, "projectionGlyphTrace": glyphs,
                               "pngSHA256": checks}
            receipt = {"generatorSHA256": "inspection-code", "cases": pairs,
                       "direct": {"passed": True, "failures": [],
                                  "cases": [{"name": f"input-{i}", "passed": True} for i in range(12)]},
                       "portableOffsetProof": {"kind": PROTOCOL, "cases": proofs,
                                               "liveGlyphMeasureSHA256": digest(GLYPHS.encode())}}
            path = folder / stage.artifact
            def write():
                path.write_text(json.dumps(receipt))
            write()
            validate_portable_stage(stage, folder, identity)
            key = "no-title-A4"
            png = folder / f"{key}-legacy-projection.png"
            saved = png.read_bytes()
            Image.new("RGB", (2, 2), "yellow").save(png)
            proofs[key]["pngSHA256"]["legacy-projection.png"] = digest(png.read_bytes())
            write()
            with self.assertRaisesRegex(ValueError, "changed final browser pixels"):
                validate_portable_stage(stage, folder, identity)
            png.write_bytes(saved)
            proofs[key]["pngSHA256"]["legacy-projection.png"] = digest(saved)
            bad = drawing(parent="", leaf="")
            (folder / f"{key}-after.svg").write_bytes(bad)
            pairs[key]["after"]["svgSHA256"] = digest(bad)
            write()
            with self.assertRaisesRegex(ValueError, "non-portable or authored"):
                validate_portable_stage(stage, folder, identity)


if __name__ == "__main__":
    unittest.main()
