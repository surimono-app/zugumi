import base64
import json
import re
import unittest
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "fixtures/system-design"


class DevelopmentManuscripts(unittest.TestCase):
    def test_sources_cover_review_architecture_data_and_native_uml(self):
        docs = json.loads((FOLDER / "manifest.json").read_text())["cases"]
        self.assertGreaterEqual(len(docs), 55)
        self.assertEqual(len(docs), len({r["id"] for r in docs}))
        self.assertEqual(
            {p.stem for p in FOLDER.glob("*.mmd")}, {r["id"] for r in docs}
        )
        self.assertEqual(
            {r["category"] for r in docs},
            {"architecture", "interaction", "domain", "data", "review", "operations"},
        )
        self.assertTrue(
            {
                "architecture-beta",
                "C4Context",
                "flowchart",
                "sequenceDiagram",
                "classDiagram",
                "erDiagram",
                "stateDiagram-v2",
                "gitGraph",
            }
            <= {r["type"] for r in docs}
        )
        for row in docs:
            source = (FOLDER / (row["id"] + ".mmd")).read_text()
            self.assertEqual(row["type"], source.split()[0])
            self.assertGreaterEqual(len(row["anchors"]), 2)
            for anchor in row["anchors"]:
                self.assertIn(anchor, source)

    def test_before_and_after_pairs_are_ordered_and_reciprocal(self):
        docs = json.loads((FOLDER / "manifest.json").read_text())["cases"]
        by_id = {row["id"]: row for row in docs}
        ordered_pairs = {tuple(row["prPair"]) for row in docs if "prPair" in row}
        self.assertEqual(ordered_pairs, {
            ("pr-before", "pr-after"),
            ("list-query-before", "list-query-after"),
        })
        for before, after in ordered_pairs:
            for key in (before, after):
                self.assertEqual(by_id[key]["prPair"], [before, after])
                self.assertEqual(by_id[key]["category"], "review")

    def test_each_printed_condition_has_its_actual_artwork_and_measurement(self):
        folder = ROOT / "evidence/rc10/systems"
        docs = json.loads((FOLDER / "manifest.json").read_text())["cases"]
        expected_count = 2 * sum(2 if row["type"] == "flowchart" else 1 for row in docs)
        # These downloadable PDF/SVG plates were printed in RC11; the live editor can advance.
        edition = json.loads((ROOT / "evidence/rc11/verification.json").read_text())
        artifacts = {}
        for engine in ("chromium", "webkit"):
            receipt = json.loads((folder / f"measurements-{engine}.json").read_text())
            self.assertEqual(receipt["externalRequests"], [])
            self.assertEqual(receipt["zugumiVersion"], edition["release"])
            self.assertEqual(receipt["zugumiSHA256"], edition["bundleSHA256"]["dist/zugumi.js"])
            self.assertEqual(
                receipt["fontSHA256"],
                sha256((folder / "system-sans.woff").read_bytes()).hexdigest(),
            )
            self.assertEqual([r["id"] for r in receipt["cases"]], [r["id"] for r in docs])
            for row in receipt["cases"]:
                self.assertEqual(
                    row["sourceSHA256"],
                    sha256((FOLDER / (row["id"] + ".mmd")).read_bytes()).hexdigest(),
                )
                self.assertEqual(sorted(row["papers"]), ["A4", "A5"])
                for size, variants in row["papers"].items():
                    self.assertIn("standard", variants)
                    self.assertEqual("print" in variants, row["type"] == "flowchart")
                    self.assertEqual(variants["standard"]["overlappingLabels"], 0)
                    self.assertIn(variants["standard"]["profile"], ("standard", "compact"))
                    self.assertIn(variants["standard"]["considered"], (1, 2))
                    if "print" in variants:
                        self.assertEqual(variants["print"]["diagnosticCodes"], [])
                    for result in variants.values():
                        with self.subTest(
                            engine=engine,
                            case=row["id"],
                            size=size,
                            figure=result["figure"],
                        ):
                            self.assertGreaterEqual(result["minTextPt"], 7.5)
                            self.assertTrue(0 < result["scale"] <= 1.0001)
                            self.assertLessEqual(
                                result["widthMm"], (118 if size == "A5" else 180) + 0.02
                            )
                            self.assertLessEqual(
                                result["heightMm"],
                                (180 if size == "A5" else 267) + 0.02,
                            )
                            self.assertEqual(result["outsideLabels"], [])
                        if result["figure"] not in artifacts:
                            svg = (folder / result["figure"]).read_text()
                            self.assertIn("data:font/woff;base64,", svg)
                            self.assertIn("SIL OPEN FONT LICENSE", svg)
                            if engine == "chromium":
                                self.assertEqual(result["svgSHA256"], sha256(svg.encode()).hexdigest())
                            xml = ET.fromstring(svg)
                            for axis in ("width", "height"):
                                self.assertTrue(xml.get(axis).endswith("mm"))
                                physical = float(xml.get(axis)[:-2])
                                self.assertAlmostEqual(physical, result[axis + "Mm"], delta=0.001)
                            artifacts[result["figure"]] = True
        self.assertEqual(len(artifacts), expected_count)

    def test_standalone_svg_resolves_its_markers_and_japanese_glyphs(self):
        folder = ROOT / "evidence/rc10/systems/svg"
        for file in folder.glob("*.svg"):
            with self.subTest(figure=file.name):
                source = file.read_text()
                root = ET.fromstring(source)
                ids = [el.get("id") for el in root.iter() if el.get("id")]
                self.assertEqual(len(ids), len(set(ids)))
                references = set()
                for el in root.iter():
                    for name, value in el.attrib.items():
                        references.update(re.findall(r"""url\(\s*['"]?#([^\s'")]+)""", value))
                        if name.endswith("href") and not value.startswith("data:"):
                            self.assertTrue(value.startswith("#"), (name, value))
                            references.add(value[1:])
                self.assertFalse(references - set(ids))
                labels = root.iter("{http://www.w3.org/2000/svg}text")
                chars = {ord(c) for el in labels for text in el.itertext() for c in text if c.isprintable() and not c.isspace()}
                embedded = re.search(r'data:font/woff;base64,([A-Za-z0-9+/=]+)', source)
                self.assertIsNotNone(embedded)
                with TTFont(BytesIO(base64.b64decode(embedded[1]))) as font:
                    self.assertFalse(chars - set(font.getBestCmap()))

    def test_pdfs_match_measured_svg_and_input_order(self):
        folder = ROOT / "evidence/rc10/systems"
        printed = json.loads((folder / "printed.json").read_text())
        measurement = folder / "measurements-chromium.json"
        self.assertEqual(printed["measurementsSHA256"], sha256(measurement.read_bytes()).hexdigest())
        rows = json.loads(measurement.read_text())["cases"]
        for paper, result in printed["paper"].items():
            pdf = folder / f"development-{paper.lower()}.pdf"
            self.assertEqual(result["sha256"], sha256(pdf.read_bytes()).hexdigest())
            self.assertEqual(len(result["pages"]), len(rows))
            for row, page in zip(rows, result["pages"]):
                self.assertEqual(row["id"], page["id"])
                sample = row["papers"][paper][page["renderer"]]
                self.assertEqual(sample["figure"], page["source"])
                self.assertEqual(sample["svgSHA256"], page["svgSHA256"])
                self.assertAlmostEqual(sample["minTextPt"], page["pdfTextPt"], delta=0.12)

    def test_explicit_manuscript_folds_survive_both_paper_sizes(self):
        folder = ROOT / "evidence/rc10/systems"
        for engine in ("chromium", "webkit"):
            rows = {
                r["id"]: r
                for r in json.loads(
                    (folder / f"measurements-{engine}.json").read_text()
                )["cases"]
            }
            for key, count, style in (
                ("pr-before", 2, "snake"),
                ("restore-drill", 3, "return"),
            ):
                for size in ("A4", "A5"):
                    self.assertEqual(
                        rows[key]["papers"][size]["print"]["fold"],
                        {"axis": "rows", "lanes": count, "style": style},
                    )
