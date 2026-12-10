"""Failure controls for the saved-output analysis tool; no acceptance stages."""
import importlib.util
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image


SPEC = importlib.util.spec_from_file_location("normal_output_comparison", Path(__file__).with_name("compare_normal_render_outputs.py"))
comparison = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(comparison)


class ComparisonFailureControls(unittest.TestCase):
    def test_numeric_tolerance_does_not_become_exact_equality(self):
        rows = comparison.differences({"bounds": {"x": 1.0}}, {"bounds": {"x": 1.00001}})
        summary = comparison.measurement_summary(rows, 0.0001)
        self.assertFalse(summary["exact"])
        self.assertEqual(summary["numericDifferenceCount"], 1)
        self.assertGreater(summary["maximumAbsoluteNumericDifference"], 0)
        self.assertTrue(summary["withinNumericToleranceAndOtherwiseExact"])

    def test_boolean_and_numeric_are_distinct_even_in_nested_maps(self):
        rows = comparison.differences({"ok": True}, {"ok": 1})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["type"], "value")

    def test_generated_identity_correspondence_keeps_authored_ids(self):
        raw = b'<svg xmlns="http://www.w3.org/2000/svg"><g id="zg-random-1-2"/><g id="authored"/></svg>'
        _, mapping, authored = comparison.svg_identity(raw)
        self.assertEqual(list(mapping), ["zg-random-1-2"])
        self.assertEqual(authored, ["authored"])
        normalized = comparison.replace_ids('url(#zg-random-1-2) authored xzg-random-1-2 zg-random-1-2-x', mapping)
        self.assertEqual(normalized, 'url(#__zugumi_comparison_id_1__) authored xzg-random-1-2 zg-random-1-2-x')

    def test_duplicate_svg_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            comparison.svg_identity(b'<svg><g id="zg-x-1-1"/><g id="zg-x-1-1"/></svg>')

    def test_same_straight_locus_has_explicit_separate_proof(self):
        proof = comparison.prove_same_straight_cubic_locus('M0 0 C2 0 8 0 10 0', 'M0 0 C3 0 7 0 10 0')
        self.assertIsNotNone(proof)
        self.assertEqual(proof["cubicSegmentCount"], 1)
        self.assertEqual(proof["changedControlCoordinateCount"], 2)
        self.assertFalse(proof["pixelIdentityClaimed"])
        self.assertEqual(proof["numericTolerance"], 0)

    def test_changed_endpoint_curvature_overshoot_and_implicit_commands_are_not_proved(self):
        old = 'M0 0 C2 0 8 0 10 0'
        for changed in (
            'M0 0 C3 0 7 0 11 0',
            'M0 0 C3 0.00000000001 7 0 10 0',
            'M0 0 C3 0 11 0 10 0',
            'M0 0 C8 0 2 0 10 0',
            'M0 0 3 0 7 0 10 0',
            'm0 0 c3 0 7 0 10 0',
        ):
            with self.subTest(changed=changed):
                self.assertIsNone(comparison.prove_same_straight_cubic_locus(old, changed))

    def test_changed_marker_attribute_remains_unexplained(self):
        a = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0 C2 0 8 0 10 0" marker-end="url(#authored)"/></svg>'
        b = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0 C3 0 7 0 10 0" marker-end="none"/></svg>'
        result, _, _ = comparison.compare_svg((None, a, {}), (None, b, {}))
        self.assertFalse(result["rawBytesEqual"])
        self.assertFalse(result["generatedIdNormalizedBytesEqual"])
        self.assertFalse(result["onlyProvedStraightCubicDifferences"])
        self.assertEqual(result["straightCubicLocusProofCount"], 1)
        self.assertEqual(len(result["xmlDifferences"]), 2)

    def test_artifact_hash_mismatch_and_path_escape_are_rejected(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "drawing.svg").write_bytes(b"svg")
            for phase in (
                {"svgFile": "drawing.svg", "svgSHA256": "0" * 64},
                {"svgFile": "../drawing.svg", "svgSHA256": "0" * 64},
            ):
                with self.subTest(phase=phase), self.assertRaises(ValueError):
                    comparison.saved_artifact(base / "receipt.json", phase, "svg")

    def test_png_pixel_change_is_not_hidden(self):
        with TemporaryDirectory() as tmp:
            paths = [Path(tmp) / name for name in ("old.png", "new.png")]
            for path, value in zip(paths, ((1, 2, 3, 0), (2, 2, 3, 0))):
                Image.new("RGBA", (1, 1), value).save(path)
            artifacts = [(path, path.read_bytes(), {"sha256": sha256(path.read_bytes()).hexdigest()}) for path in paths]
            result = comparison.compare_png(*artifacts)
            self.assertFalse(result["rawBytesEqual"])
            self.assertFalse(result["decodedRgbaExact"])
            self.assertEqual(result["differentPixelBounds"], (0, 0, 1, 1))

    def test_nonfinite_or_duplicate_json_keys_are_rejected(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            for value in ('{"x": NaN}', '{"x": 1, "x": 2}'):
                path.write_text(value)
                with self.subTest(value=value), self.assertRaises(ValueError):
                    comparison.read_receipt(path)


if __name__ == "__main__":
    unittest.main()
