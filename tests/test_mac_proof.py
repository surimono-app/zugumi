"""Run with python3 -m unittest discover -s tests -p test_mac_proof.py."""

import base64
import contextlib
import hashlib
import io
import json
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mac_proof as proof


# Synthetic fixtures exercise the verifier only.
BAD_SOURCE = "flowchart TD\nA[原稿] --> B[校正]\nstyle A,B fill:yellow\n"
SANKEY_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 20">
<g class="nodes"><g class="node" transform="translate(0,0)"><rect width="2" height="12"/></g>
<g class="node" transform="translate(20,0)"><rect width="2" height="12"/></g>
<g class="node" transform="translate(40,0)"><rect width="2" height="10"/></g>
<g class="node" transform="translate(40,14)"><rect width="2" height="2"/></g></g>
<g class="node-labels"><text>受付12</text><text>処理中12</text><text>完了10</text><text>保留2</text></g>
<defs><linearGradient id="flow"><stop offset="0"/><stop offset="1"/></linearGradient></defs>
<g class="links"><g class="link"><path d="M2,6C11,6,11,6,20,6" stroke="url(#flow)" stroke-width="12px"/></g>
<g class="link"><path d="M22,5C31,5,31,5,40,5" stroke="url(#flow)" stroke-width="10px"/></g>
<g class="link"><path d="M22,11C31,11,31,15,40,15" stroke="url(#flow)" stroke-width="2px"/></g></g></svg>"""


def field_notes_svg():
    labels = "".join(f"<text>{label}</text>" for label in proof.LABELS)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80" width="80pt" height="80pt">'
        + '<defs><marker id="tip"/></defs>'
        + '<g class="node"/>' * 14
        + '<path class="edgePath" marker-end="url(#tip)"/>' * 14
        + '<g class="cluster"/>' * 2 + labels + '</svg>'
    )


class MacProofTest(unittest.TestCase):
    """Use test doubles for Apple PDF measurements; do not produce a Mac result."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / "実機 試験"
        self.directory.mkdir()
        (self.directory / "index").mkdir()
        self.source = (ROOT / "fixtures/field-notes.mmd").read_bytes()
        known = {
            "fixtureSHA256": hashlib.sha256(proof.calibration.build_pdf()).hexdigest(),
            "pages": [
                dict(zip(proof.calibration.FIELDS, row))
                for row in proof.calibration.EXPECTED
            ],
        }
        (self.directory / "scanner-check.json").write_text(json.dumps(known))
        self.raw = {
            "schema": 2,
            "route": "WKWebView.printOperation",
            "platform": "macOS",
            "systemVersion": "synthetic",
            "webKitVersion": "synthetic",
            "inputSHA256": proof.input_hashes(ROOT),
            "cases": [],
        }
        for name, (paper, scale) in proof.CASES.items():
            pdf = self.directory / (name + ".pdf")
            pdf.write_bytes(proof.calibration.build_pdf())
            svg = self.directory / (name + ".svg")
            svg.write_text(field_notes_svg(), encoding="utf-8")
            png = self.directory / (name + ".png")
            png.write_bytes(base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4//8/AAX+Av4N70a4AAAAAElFTkSuQmCC"
            ))
            index = self.directory / "index" / (name + ".pdf")
            shutil.copyfile(pdf, index)
            w, h = proof.inspect_original(svg)
            row = {
                "hostIndex": {
                    "labelOffsetsPt": [
                        {"label": label, "dx": 0, "dy": 0}
                        for label in (
                            "観察記録を募る",
                            "誌面を組む",
                            "冊子を綴じる",
                            "観察会で配る",
                        )
                    ],
                    "centerHit": True,
                    "outsideMiss": True,
                    "cleanFinalPdf": True,
                    "number": 1,
                    "pageIndex": 0,
                    "pointSize": [w, h],
                    "rectPt": [43, 43, w, h],
                    "pdfSHA256": proof.digest(index),
                },
                "id": name,
                "paper": paper,
                "scale": scale,
                "ok": True,
                "fits": True,
                "sourcePreserved": True,
                "timingsMs": dict.fromkeys(
                    ("load", "render", "savePdf", "inspectAndRasterize", "exportIndex"),
                    1,
                ),
                "sourceSHA256": hashlib.sha256(self.source).hexdigest(),
                "svgSHA256": proof.digest(svg),
                "pdfSHA256": proof.digest(pdf),
                "pngSHA256": proof.digest(png),
                "glyphsMeasured": 120,
                "glyphsOutsidePaper": 0,
                "glyphsOutsideMargins": 0,
                "fonts": {"node": "Test JP", "edge": "Test JP", "group": "Test JP"},
                "nativePageCount": 1,
                "pageSizePt": list(proof.PAPERS[paper]),
                "extractedText": " ".join(proof.LABELS),
                "minimumTextPt": 7.545,
                "minimumStrokePt": 0.509,
                "shownTextOperations": 20,
                "paintedStrokes": 18,
                "unmeasuredOperations": 0,
                "jsPageIsolated": True,
            }
            self.raw["cases"].append(row)
        self.raw["sankey"] = {
            "ok": True, "fits": True, "sourcePreserved": True,
            "sourceSHA256": proof.digest(ROOT / "fixtures/unsupported/sankey.mmd"),
        }
        for variant in ("whole", "paper"):
            svg = self.directory / f"sankey-{variant}.svg"
            svg.write_text(SANKEY_SVG, encoding="utf-8")
            self.raw["sankey"][variant + "SHA256"] = proof.digest(svg)
        self.raw["rejection"] = {
            "ok": False, "sourcePreserved": True, "svgCount": 0,
            "sourceSHA256": hashlib.sha256(BAD_SOURCE.encode()).hexdigest(),
            "diagnostics": [{"code": "source-unsupported", "path": "source.line[3]"}],
        }

    def verify(self):
        (self.directory / "native.json").write_text(
            json.dumps(self.raw), encoding="utf-8"
        )
        return proof.verify(self.directory, ROOT)

    def test_controls_are_required(self):
        for control in ("sankey", "rejection"):
            with self.subTest(control=control):
                old = self.raw.pop(control)
                with self.assertRaises(proof.ProofError):
                    self.verify()
                self.raw[control] = old
        self.raw["schema"] = 1
        with self.assertRaises(proof.ProofError):
            self.verify()

    def test_each_sankey_artifact_is_inspected(self):
        for variant in ("whole", "paper"):
            path = self.directory / f"sankey-{variant}.svg"
            key = variant + "SHA256"
            for before, after in [("受付12", ""), ("完了10", "完了11"),
                                  ("40,15", "40,5"), ('"2px"', '"3px"')]:
                with self.subTest(variant=variant, before=before):
                    path.write_text(SANKEY_SVG.replace(before, after), encoding="utf-8")
                    self.raw["sankey"][key] = proof.digest(path)
                    with self.assertRaises(proof.ProofError):
                        self.verify()
            path.write_text(SANKEY_SVG, encoding="utf-8")
            with self.assertRaisesRegex(proof.ProofError, "SHA"):
                self.verify()
            self.raw["sankey"][key] = proof.digest(path)
        self.raw["sankey"]["fits"] = False
        with self.assertRaises(proof.ProofError):
            self.verify()

    def test_each_sankey_gradient_resolves_to_one_local_paint_server(self):
        for variant in ("whole", "paper"):
            key = variant + "SHA256"
            path = self.directory / f"sankey-{variant}.svg"
            for old, new in (
                ('id="flow"', 'id="absent"'),
                ('</defs>', '<linearGradient id="flow"><stop/></linearGradient></defs>'),
                ('</defs>', '<g id="flow"/></defs>'),
                ('linearGradient', 'g'),
                ('url(#flow)', 'url(other.svg#flow)'),
            ):
                with self.subTest(variant=variant, old=old, new=new):
                    path.write_text(SANKEY_SVG.replace(old, new), encoding="utf-8")
                    self.raw["sankey"][key] = proof.digest(path)
                    with self.assertRaisesRegex(proof.ProofError, "グラデーション"):
                        self.verify()
            path.write_text(SANKEY_SVG, encoding="utf-8")
            self.raw["sankey"][key] = proof.digest(path)

    def test_rejection_requires_matching_diagnostic_and_no_outputs(self):
        original = self.raw["rejection"]
        for changes in ({"failure": "exception"}, {"ok": True},
                        {"sourceSHA256": "0" * 64}, {"svgCount": 1},
                        {"diagnostics": [{"code": "source-unsupported", "path": "source.line[2]"},
                                         {"code": "other", "path": "source.line[3]"}]}):
            with self.subTest(changes=changes):
                self.raw["rejection"] = {**original, **changes}
                with self.assertRaises(proof.ProofError):
                    self.verify()
        self.raw["rejection"] = {"failure": "exception"}
        with self.assertRaises(proof.ProofError):
            self.verify()
        self.raw["rejection"] = original
        for name in ("other.pdf", "index/extra.svg"):
            path = self.directory / name
            path.write_bytes(b"extra")
            with self.assertRaises(proof.ProofError):
                self.verify()
            path.unlink()

    def test_finder_metadata_in_the_output_root_and_index_is_allowed(self):
        for folder in (self.directory, self.directory / "index"):
            (folder / ".DS_Store").write_bytes(b"Finder metadata")
        self.assertEqual(self.verify()["nativePdf"], "passed")

    def test_finder_metadata_must_be_a_regular_file_in_expected_directories(self):
        for rel in (".DS_Store", "index/.DS_Store"):
            path = self.directory / rel
            for make in (lambda: path.symlink_to(self.directory / "a4-100.pdf"), path.mkdir):
                with self.subTest(rel=rel, kind=make):
                    make()
                    with self.assertRaisesRegex(proof.ProofError, re.escape(rel)):
                        self.verify()
                    if path.is_symlink():
                        path.unlink()
                    else:
                        path.rmdir()
        extra = self.directory / "index" / "extra"
        extra.mkdir()
        (extra / ".DS_Store").write_bytes(b"other directory")
        with self.assertRaisesRegex(proof.ProofError, "index/extra"):
            self.verify()

    @mock.patch("mac_proof.platform.mac_ver", return_value=("15.0", (), ""))
    @mock.patch("mac_proof.shutil.which", return_value="/mock/xcrun")
    @mock.patch("mac_proof.platform.system", return_value="Darwin")
    def test_warned_driver_never_starts(self, *_):
        output = self.directory / "absent"
        for diagnostic in ("constant 'answer' inferred to have type '()', which may be unexpected",
                           "cast from '()' to unrelated type 'String' always fails",
                           "no 'async' operations occur within 'await' expression"):
            warning = f"/example/Proof.swift:157:13: warning: {diagnostic}\n"
            responses = [subprocess.CompletedProcess([], 0, stderr="")] * 2 + [
                subprocess.CompletedProcess([], 0, stderr=warning)]
            with mock.patch("mac_proof.subprocess.run", side_effect=responses) as run:
                with contextlib.redirect_stderr(io.StringIO()) as stream:
                    with self.assertRaises(proof.ProofError):
                        proof.run_native(output)
                self.assertIn(warning, stream.getvalue())
                self.assertEqual(run.call_count, 3)
                self.assertFalse(output.exists())

    def test_unrelated_compiler_warnings_are_allowed(self):
        for diagnostic in ("", "Proof.swift:42:7: warning: unused variable",
                           "Other.swift:12:5: warning: cast from '()'"):
            proof.check_driver_diagnostics(diagnostic)

    def test_all_cases(self):
        summary = self.verify()
        self.assertEqual(summary["nativePdf"], "passed")
        self.assertEqual(summary["physicalPaper"], "pending")
        self.assertEqual(len(summary["cases"]), 4)

    def test_requires_correct_measurement_of_nested_forms_and_hairlines(self):
        path = self.directory / "scanner-check.json"
        known = json.loads(path.read_text())
        known["pages"][1]["minimumTextPt"] = 12
        path.write_text(json.dumps(known))
        with self.assertRaisesRegex(ValueError, "校正"):
            self.verify()

    def test_resume_only_same_bundles(self):
        self.raw["inputSHA256"]["dist/zugumi.js"] = "0" * 64
        with self.assertRaisesRegex(proof.ProofError, "入力"):
            self.verify()

    def test_pdf_sha_binds_native_reading(self):
        (self.directory / "a4-100.pdf").write_bytes(b"%PDF-changed")
        with self.assertRaisesRegex(proof.ProofError, "SHA"):
            self.verify()

    def test_does_not_mark_missing_glyphs_as_pass(self):
        self.raw["cases"][0]["extractedText"] = " ".join(proof.LABELS[:-1])
        with self.assertRaisesRegex(proof.ProofError, "日本語"):
            self.verify()

    def test_physical_dimensions_and_paper(self):
        for key, value in [
            ("minimumTextPt", 7.49999),
            ("minimumStrokePt", 0.49999),
            ("minimumStrokePt", float("nan")),
            ("shownTextOperations", 0),
            ("pageSizePt", list(proof.PAPERS["A5"])),
            ("nativePageCount", 2),
            ("unmeasuredOperations", 1),
            ("glyphsOutsideMargins", 1),
            ("glyphsMeasured", 0),
            ("jsPageIsolated", False),
        ]:
            with self.subTest(key=key):
                first = self.raw["cases"][0]
                old, first[key] = first[key], value
                with self.assertRaises(proof.ProofError):
                    self.verify()
                first[key] = old

    def test_rejection_keeps_source_and_does_not_save_a_page(self):
        self.raw["rejection"]["diagnostics"] = ["font.unavailable"]
        with self.assertRaisesRegex(proof.ProofError, "source-unsupported"):
            self.verify()
        self.raw["rejection"]["diagnostics"] = [{"code": "source-unsupported", "path": "source.line[3]"}]
        (self.directory / "rejected.pdf").write_bytes(b"%PDF-")
        with self.assertRaisesRegex(proof.ProofError, "拒否"):
            self.verify()

    def test_zero_viewbox_and_unresolved_arrow_do_not_pass_as_an_original(self):
        svg = self.directory / "a4-100.svg"
        xml = svg.read_text()
        for replacement in (
            re.sub('viewBox="[^"]+"', 'viewBox="0 0 0 500"', xml, count=1),
            xml.replace('marker-end="url(#', 'marker-end="url(#absent-', 1),
        ):
            with self.subTest():
                svg.write_text(replacement)
                self.raw["cases"][0]["svgSHA256"] = proof.digest(svg)
                with self.assertRaises(proof.ProofError):
                    self.verify()

    def test_without_pdf_hit_test_the_original_cannot_pass(self):
        self.raw["cases"][0]["hostIndex"] = {"centerHit": False}
        with self.assertRaisesRegex(proof.ProofError, "索引"):
            self.verify()

    def test_equal_size_displaced_anchor_fails_actual_text_location(self):
        self.raw["cases"][0]["hostIndex"]["labelOffsetsPt"][0]["dx"] = 10.5
        with self.assertRaisesRegex(proof.ProofError, "座標"):
            self.verify()

    def test_duplicate_or_missing_case_is_incomplete(self):
        self.raw["cases"][1] = self.raw["cases"][0].copy()
        with self.assertRaises(proof.ProofError):
            self.verify()

    def test_truncated_original_svg_fails_even_if_hash_matches(self):
        svg = self.directory / "a4-100.svg"
        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><text>配布部数を記録する</text></svg>'
        )
        self.raw["cases"][0]["svgSHA256"] = proof.digest(svg)
        with self.assertRaisesRegex(proof.ProofError, "原図"):
            self.verify()

    def test_non_darwin_refuses_and_preserves_named_output(self):
        marker = self.directory / "keep.txt"
        marker.write_text("preserve")
        command = [sys.executable, "-B"]
        if platform.system() == "Darwin":
            # Exercise the same CLI exit and stderr contract on a Mac.
            command += ["-c", (
                "import platform,runpy,sys;"
                "platform.system=lambda:'Linux';"
                "sys.argv=sys.argv[1:];"
                "sys.path.insert(0,'scripts');"
                "runpy.run_path(sys.argv[0],run_name='__main__')"
            )]
        run = subprocess.run(
            [*command, ROOT / "scripts/mac_proof.py", "--output", self.directory],
            cwd=ROOT, capture_output=True, check=False, text=True, timeout=10,
        )
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("macOS", run.stderr)
        self.assertEqual(marker.read_text(), "preserve")
        self.assertFalse((self.directory / "report.json").exists())


if __name__ == "__main__":
    unittest.main()
