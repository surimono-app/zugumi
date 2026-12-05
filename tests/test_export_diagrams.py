"""A failed batch must preserve the previous delivery, including mid-run errors."""

from pathlib import Path
import json
import sys
import tempfile
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from export_diagrams import add_png, png_size_error, write_batch, ExportFailure


class ExportTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="zugumi-batch-")
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.inputs = []
        for folder in ("編集部", "制作部"):
            path = self.root / folder / "原稿.mmd"
            path.parent.mkdir()
            path.write_text("flowchart TD\nA --> B\n", encoding="utf-8")
            self.inputs.append(path)
        self.out = self.root / "result.zip"

    @staticmethod
    def success(source, size):
        return {"ok": True, "svg": "<svg/>", "paper": size, "fits": True}

    def test_keeps_same_basenames_distinct_and_records_content_hash(self):
        write_batch(
            self.inputs, ("A4", "A5"), self.out, {"version": "test"}, self.success
        )
        with ZipFile(self.out) as z:
            m = json.loads(z.read("manifest.json"))
            self.assertEqual([d["name"] for d in m["documents"]], ["原稿.mmd"] * 2)
            for index, doc in enumerate(m["documents"], 1):
                self.assertEqual(len(doc["sourceSHA256"]), 64)
                self.assertEqual([p["paper"] for p in doc["pages"]], ["A4", "A5"])
                for p in doc["pages"]:
                    self.assertEqual(p["file"], f"diagrams/{index:03}/{p['paper']}.svg")
                    self.assertEqual(z.read(p["file"]), b"<svg/>")

    def test_human_index_lists_the_original_names_and_every_local_svg(self):
        from html.parser import HTMLParser

        special = self.inputs[0].with_name("資料 & 推敲.mmd")
        special.write_text(self.inputs[0].read_text(), encoding="utf-8")

        class Links(HTMLParser):
            def __init__(self):
                super().__init__()
                self.links = []

            def handle_starttag(self, name, attrs):
                if name == "a":
                    self.links.append(dict(attrs)["href"])

        write_batch([special], ["A4", "A5"], self.out, {"mode": "proof"}, self.success)
        with ZipFile(self.out) as z:
            html = z.read("index.html").decode()
            parsed = Links()
            parsed.feed(html)
            self.assertIn("資料 &amp; 推敲.mmd", html)
            self.assertEqual(
                set(parsed.links),
                {"manifest.json", "diagrams/001/A4.svg", "diagrams/001/A5.svg"},
            )
            for p in parsed.links:
                self.assertIn(p, z.namelist())

    def test_markdown_links_are_stable_with_markdown_in_filename(self):
        source = self.root / "配布 [見本] *校正版*\n次.mmd"
        source.write_text("flowchart LR\nA --> B", encoding="utf-8")
        write_batch([source], ["A5"], self.out, {"markdown": True}, self.success)
        with ZipFile(self.out) as package:
            manuscript = package.read("paper-A5.md").decode()
            self.assertIn(r"## 配布 \[見本\] \*校正版\* 次", manuscript)
            self.assertIn("![工程図 1](diagrams/001/A5.svg)", manuscript)
            self.assertNotIn("paper-A4.md", package.namelist())
            self.assertIn('href="paper-A5.md"', package.read("index.html").decode())

    def test_failure_after_success_does_not_replace_existing_delivery(self):
        self.out.write_bytes(b"previous")

        def render(source, size):
            if size == "A5":
                return {
                    "ok": False,
                    "diagnostics": [
                        {
                            "code": "paper.overflow",
                            "path": "paper",
                            "message": "本文領域を超えています。",
                        }
                    ],
                }
            return self.success(source, size)

        with self.assertRaisesRegex(ExportFailure, "A5.*paper.overflow"):
            write_batch(self.inputs, ("A4", "A5"), self.out, {}, render)
        self.assertEqual(self.out.read_bytes(), b"previous")
        self.assertEqual(list(self.root.glob("*.tmp")), [])

    def test_preserves_file_on_missing_input_and_invalid_utf8(self):
        for path in (self.root / "missing.mmd", self.root / "invalid.mmd"):
            if path.name.startswith("invalid"):
                path.write_bytes(b"\xff")
            with self.assertRaises((OSError, UnicodeError)):
                write_batch([self.inputs[0], path], ["A5"], self.out, {}, self.success)
            self.assertFalse(self.out.exists())

    def test_optional_png_keeps_the_vector_and_is_linked_from_the_index(self):
        def rendered(source, size):
            return {
                **self.success(source, size),
                "pngBytes": b"image-binary",
                "pngPixels": [300, 500],
            }

        write_batch(self.inputs[:1], ["A5"], self.out, {"mode": "view"}, rendered)
        with ZipFile(self.out) as z:
            row = json.loads(z.read("manifest.json"))["documents"][0]["pages"][0]
            self.assertEqual(z.read(row["file"]), b"<svg/>")
            self.assertEqual(z.read(row["pngFile"]), b"image-binary")
            self.assertEqual(row["pngPixels"], [300, 500])
            self.assertIn(row["pngFile"], z.read("index.html").decode())
            self.assertNotIn("pngBytes", row)

    def test_output_must_not_overwrite_input(self):
        self.out.write_text("flowchart TD\nA --> B", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "入力"):
            write_batch([self.out], ["A4"], self.out, {}, self.success)
        self.assertTrue(self.out.read_text().startswith("flowchart"))

    def test_png_bounds_use_css_ceiling_and_device_scale_before_allocating(self):
        to_pt = lambda device_px: device_px * 72 / (96 * 2)
        # Integer CSS-pixel edge values exactly at either limit remain allowed.
        for width, height in ((8000, 4000), (16384, 100), (1362, 2020)):
            self.assertIsNone(png_size_error(to_pt(width), to_pt(height)))
        for width, height in ((8000, 4000.1), (16384.1, 100), (50, 18000)):
            error = png_size_error(to_pt(width), to_pt(height))
            self.assertEqual(error["code"], "png-size-limit")
            self.assertIn("16,384", error["message"])
            self.assertIn("32,000,000", error["message"])
            self.assertIn("--png", error["message"])

    def test_large_png_is_refused_without_using_browser_or_replacing_previous_zip(self):
        self.out.write_bytes(b"previous-delivery")
        def render(source, paper):
            normal = self.success(source, paper)
            if paper == "A4":
                return normal
            # The 500-loop source was measured by the real SVG engine. No browser
            # or image backing store is required to check this size.
            return add_png(None, {**normal, "widthPt": 40398.149, "heightPt": 7865.54})
        with self.assertRaisesRegex(ExportFailure, r"原稿.mmd \(A5\).*png-size-limit"):
            write_batch(self.inputs, ["A4", "A5"], self.out, {}, render)
        self.assertEqual(self.out.read_bytes(), b"previous-delivery")
        self.assertEqual(list(self.root.glob("*.tmp")), [])
