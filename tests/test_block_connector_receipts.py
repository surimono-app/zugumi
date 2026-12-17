"""Small saved-evidence mutation controls, independent of a browser."""
import base64
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET
from PIL import Image, ImageChops, ImageDraw, PngImagePlugin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from block_connector_receipts import (
    compare_nodes, edge_paths, expected_rows, inspect_svg, normalized, raster_reasons, read_png,
    require_pins, verify_baseline, verify_crop, verify_slots,
)


class BlockReceiptTests(unittest.TestCase):
    def test_complete_edge_order_and_path_required(self):
        points = base64.b64encode(json.dumps([{"x": n, "y": 0} for n in (0, 6, 12)]).encode()).decode()
        base = f'<svg><path data-edge="true" data-id="zg-a-1-1-a-b" d="M0,0L8,0" data-points="{points}"/></svg>'
        edges = [("a", "b")]
        self.assertEqual(len(edge_paths(ET.fromstring(base), edges)), 1)
        for altered in ("<svg/>", base.replace("-a-b", "-b-a"), base.replace("M0,0L8,0",""),
                        base.replace("</svg>", base[5:])):
            with self.subTest(altered=altered), self.assertRaises(ValueError):
                edge_paths(ET.fromstring(altered), edges)

    def test_normalize_only_generated_identifiers(self):
        a = '<svg id="zg-abc-14-0"><g fill="url(#zg-abc-14-0)">zg-abc-14-0</g></svg>'
        b = a.replace("abc-14", "xyz-72", 2)
        self.assertEqual(normalized(a), normalized(b))
        self.assertNotEqual(normalized(a), normalized(b.replace("zg-abc-14-0</g>", "text</g>")))
        self.assertNotEqual(normalized(a), normalized(b.replace("fill=", "stroke=")))

    def test_box_dimensions(self):
        with self.assertRaises(ValueError):
            compare_nodes({"a": ("12", 9)}, {"a": ("13", 9)})

    def test_saved_svg_shape_font_and_viewport(self):
        xml = ('<svg xmlns="http://www.w3.org/2000/svg" width="30pt" height="22.5pt" '
               'viewBox="0 0 40 30" font-size="12px"><g class="node" transform="translate(5, 5)">'
               '<rect class="basic" x="0" y="0" width="30" height="20"/>'
               '<text x="2" y="15" font-size="12px">Alpha</text></g></svg>')
        labels = {"a":"Alpha"}
        raw = {"a":{"shape":[5,5,30,20],"text":[7,9,24,12]}}
        self.assertEqual(inspect_svg(xml,labels,raw)[-1],9)
        for bad in (xml.replace('width="30"','width="29"'), xml.replace('Alpha','Beta'),
                    xml.replace('height="22.5pt"','height="17pt"')):
            with self.assertRaises(ValueError):
                inspect_svg(bad,labels,raw)
        before = inspect_svg(xml,labels,raw)[3]
        after = inspect_svg(xml.replace('font-size="12px">Alpha','font-size="11px">Alpha'),labels,raw)[3]
        with self.assertRaises(ValueError):
            compare_nodes(before, after)

    def test_native_scale_tolerance_and_unrounded_extents(self):
        template = ('<svg xmlns="http://www.w3.org/2000/svg" width="30pt" height="22.5pt" '
                    'viewBox="0 0 40 30" font-size="12px"><g class="node" transform="translate(5, 5)">'
                    '<rect class="basic" x="0" y="0" width="30" height="20" data-zg-native-scale="SCALE"/>'
                    '<text font-size="12px">Alpha</text></g></svg>')
        def signature(scale, x):
            return inspect_svg(template.replace("SCALE",scale), {"a":"Alpha"},
                               {"a":{"shape":[5,5,30,20],"text":[x,8,20,12]}})[3]
        before = signature("0.9999999999999999",7.0499)
        compare_nodes(before, signature("1",7.0501))
        with self.assertRaises(ValueError):
            signature("0.99",7.05)
        with self.assertRaises(ValueError):
            compare_nodes(before,signature("1",8.05))

    def test_rehashed_wrong_png(self):
        full = Image.new("RGB", (24, 16), "white")
        full.putpixel((4, 4), (5, 5, 5))
        crop = full.crop((3, 3, 10, 12))
        verify_crop(full, [3, 3, 10, 12], crop)
        crop.putpixel((1, 1), (6, 6, 6))
        with self.assertRaises(ValueError):
            verify_crop(full, [3, 3, 10, 12], crop)

    def test_identity_substitution(self):
        row = dict(id="queue-blocks", paper="A4", side="before", engine="chromium")
        for key, value in dict(paper="A5", side="after", engine="webkit").items():
            with self.assertRaises(ValueError):
                verify_slots(dict(row, **{key: value}), **row)

    def test_missing_control_or_missing_baseline_failure(self):
        with self.assertRaises(ValueError):
            expected_rows([("fixed",{})],["fixed","space"])
        with self.assertRaises(ValueError):
            verify_baseline({}, {"api-q":["shaftAtLeast6CssPx"]})
        with self.assertRaises(ValueError):
            verify_baseline({"q-run":["shaftAtLeast6CssPx"]}, {"api-q":["shaftAtLeast6CssPx"]})

    def test_swapped_png_slot_even_when_hash_is_updated(self):
        import io
        image = Image.new("RGB",(4,4),"white")
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("blockWitness", json.dumps({"paper":"A4"}))
        data = io.BytesIO()
        image.save(data,format="PNG",pnginfo=metadata)
        data.seek(0)
        with self.assertRaises(ValueError):
            read_png(data, {"paper":"A5"})

    def test_measured_clearance_and_pixel_mutations(self):
        blank = Image.new("RGB",(192,100),"white")
        def paint(kind,coords):
            img = blank.copy()
            draw = ImageDraw.Draw(img)
            getattr(draw,kind)(coords,fill="black")
            return img
        shaft = paint("rectangle",(40,48,123,51))
        marker = paint("polygon",[(108,34),(140,50),(108,66)])
        start = paint("rectangle",(4,12,39,86))
        end = paint("rectangle",(140,12,184,86))
        no_edge = ImageChops.darker(start,end)
        arrow = ImageChops.darker(shaft,marker)
        layers = dict(background=blank,shaft=shaft,marker=marker,start=start,end=end,third=blank,
                      original=ImageChops.darker(no_edge,arrow),without=no_edge)
        points = [[10+i/8,12.5] for i in range(169)]
        def reasons(assets):
            return raster_reasons(assets,points,21,(1,0),[5,5],.8)[0]
        self.assertEqual(reasons(layers),set())
        with self.assertRaises(ValueError):
            reasons(dict(layers,shaft=blank))
        self.assertIn("shaftAtLeast6CssPx",reasons(dict(layers,without=layers["original"])))
        self.assertIn("noThirdNodeContact",reasons(dict(layers,third=shaft)))
        back = paint("polygon",[(140,34),(108,50),(140,66)])
        self.assertIn("forwardMarkerInk",reasons(dict(layers, marker=back,
            original=ImageChops.darker(no_edge,ImageChops.darker(shaft,back)))))
        buried = paint("rectangle",(120,12,184,86))
        without = ImageChops.darker(start,buried)
        self.assertIn("noDeepInk",reasons(dict(layers,end=buried,without=without,
                                               original=ImageChops.darker(without,arrow))))

    def test_unset_reference_rejects(self):
        with self.assertRaises(ValueError):
            require_pins("chromium", None, {})


if __name__ == "__main__":
    unittest.main()
