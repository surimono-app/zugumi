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


if __name__ == "__main__":
    unittest.main()
