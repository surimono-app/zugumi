"""Current expectations must not rewrite historical sources or manifests."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_development_print import ROOT, apply_release_overrides


class ReleaseOverrideTests(unittest.TestCase):
    def test_resolved_refusal_keeps_the_historical_manifest_unchanged(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "fixtures/release-overrides/rc34.json"
            path.parent.mkdir(parents=True)
            original = [{"id": "repeated", "expectedDiagnostics": {"A5": ["c4-repeated-relation"]}}]
            path.write_text(json.dumps({"schemaVersion": 1, "version": "0.1.0-rc.34",
                                       "cases": {"repeated": {"expectedDiagnostics": {}}}}))
            result = apply_release_overrides(original, root=root, version="0.1.0-rc.34")
            self.assertEqual(result[0]["expectedDiagnostics"], {})
            self.assertEqual(original[0]["expectedDiagnostics"], {"A5": ["c4-repeated-relation"]})
            for invalid in (None, [], {"A3": []}, {"A4": [False]}, {"A4": "error"}):
                path.write_text(json.dumps({"schemaVersion": 1, "version": "0.1.0-rc.34",
                                           "cases": {"repeated": {"expectedDiagnostics": invalid}}}))
                with self.assertRaises(ValueError):
                    apply_release_overrides(original, root=root, version="0.1.0-rc.34")

    def test_rc29_updates_expectations_without_mutating_original_data_or_source_files(self):
        rows, paths = [], []
        for folder in ("er-paper-fit-cases", "sequence-lane-cases"):
            manifest = ROOT / "fixtures" / folder / "manifest.json"
            paths.append(manifest)
            for row in json.loads(manifest.read_text())["cases"]:
                paths.append(manifest.parent / (row["id"] + ".mmd"))
                rows.append({**row, "caption": row["purpose"]})
        original = deepcopy(rows)
        identities = {path: sha256(path.read_bytes()).hexdigest() for path in paths}
        current = {row["id"]: row for row in apply_release_overrides(rows, version="0.1.0-rc.29")}
        self.assertEqual(current["er-fit-authored-break-lr"]["allowPaperOverflow"], [])
        self.assertEqual(current["seq-lane-right-both"]["expectedWarnings"], {})
        self.assertEqual(current["seq-lane-remote-control"]["expectedWarnings"], {})
        self.assertEqual(rows, original)
        self.assertEqual(identities, {path: sha256(path.read_bytes()).hexdigest() for path in paths})
        self.assertEqual(apply_release_overrides(rows, version="0.1.0-rc.28"), original)

    def test_wrong_version_unknown_identity_and_source_replacement_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "fixtures/release-overrides/rc29.json"
            path.parent.mkdir(parents=True)
            for version, cases in (
                ("0.1.0-rc.28", {"known": {"caption": "Current"}}),
                ("0.1.0-rc.29", {"unknown": {"caption": "Current"}}),
                ("0.1.0-rc.29", {"known": {"source": "Changed"}}),
            ):
                with self.subTest(version=version, cases=cases):
                    path.write_text(json.dumps({"schemaVersion": 1, "version": version, "cases": cases}))
                    with self.assertRaises(ValueError):
                        apply_release_overrides([{"id": "known"}], root=root, version="0.1.0-rc.29")

    def test_rc32_preserves_prior_fixes_and_only_retains_the_a4_authored_warning(self):
        rows, paths = [], []
        for folder in ("er-paper-fit-cases", "sequence-lane-cases", "sequence-recovery-cases"):
            manifest = ROOT / "fixtures" / folder / "manifest.json"
            paths.append(manifest)
            for row in json.loads(manifest.read_text())["cases"]:
                paths.append(manifest.parent / (row["id"] + ".mmd"))
                rows.append({**row, "caption": row["purpose"]})
        original = deepcopy(rows)
        identities = {path: sha256(path.read_bytes()).hexdigest() for path in paths}
        previous = {row["id"]: row for row in apply_release_overrides(rows, version="0.1.0-rc.30")}
        current = {row["id"]: row for row in apply_release_overrides(rows, version="0.1.0-rc.32")}
        for identifier in ("er-fit-authored-break-lr", "seq-lane-right-both", "seq-lane-remote-control", "seq-lane-left-both"):
            self.assertEqual(current[identifier], previous[identifier])
        self.assertEqual(current["seq-lane-self-control"]["expectedWarnings"], {})
        self.assertEqual(current["seq-height-authored-branches"]["expectedWarnings"], {"A4": ["native-label-geometry"]})
        self.assertEqual(current["er-fit-branch-lr"]["allowPaperOverflow"], [])
        for identifier in ("seq-lane-self-control", "seq-height-authored-branches", "er-fit-branch-lr"):
            self.assertNotEqual(current[identifier]["caption"], previous[identifier]["caption"])
        self.assertEqual(rows, original)
        self.assertEqual(identities, {path: sha256(path.read_bytes()).hexdigest() for path in paths})


if __name__ == "__main__":
    unittest.main()
