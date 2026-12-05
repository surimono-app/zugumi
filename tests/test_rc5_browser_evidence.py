"""A rebuild during a browser check must preserve the last complete acceptance record."""

from contextlib import ExitStack
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_rc5_browsers as checks


class BrowserEvidenceTest(unittest.TestCase):
    def test_changed_inputs_do_not_replace_existing_images_or_reports(self):
        with TemporaryDirectory() as temp, ExitStack() as patches:
            root = Path(temp)
            (root / "dist").mkdir()
            (root / "package.json").write_text(json.dumps({"version": "0.1.0-rc.5"}))
            (root / "dist/zugumi.js").write_text("/* Zugumi 0.1.0-rc.5. Browser */\n")
            (root / "dist/surimono-bridge.js").write_text("test")
            archive = root / "previous.zip"
            archive.write_bytes(b"baseline")
            output = root / "evidence"
            output.mkdir()
            names = ["cycles-chromium.png", "cycles-chromium.json"]
            for name in names:
                (output / name).write_bytes(b"verified")

            def draw(archive, browser, check, stage):
                for name in names:
                    (stage / name).write_bytes(b"candidate")

            patches.enter_context(patch.object(checks, "ROOT", root))
            patches.enter_context(patch.object(checks, "RC4_ZIP_SHA256", checks.digest(archive)))
            patches.enter_context(patch.object(checks, "bundle_hashes", return_value={}))
            patches.enter_context(patch.object(checks, "execute", side_effect=draw))
            patches.enter_context(patch.object(
                checks, "comparison_hashes",
                side_effect=[{"comparison/app.js": "old"}, {"comparison/app.js": "new"}],
            ))
            with self.assertRaisesRegex(RuntimeError, "検証中"):
                checks.run(archive, "chromium", ["cycles"], output)
            self.assertEqual(
                {f.name: f.read_bytes() for f in output.iterdir()},
                {name: b"verified" for name in names},
            )
