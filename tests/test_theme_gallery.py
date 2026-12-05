"""A failed build must leave the last complete theme catalogue available."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import theme_gallery


class GalleryPublication(unittest.TestCase):
    def test_failed_capture_preserves_every_previous_file(self):
        with tempfile.TemporaryDirectory() as base:
            out = Path(base) / "gallery"
            out.mkdir()
            previous = {"sumikei.svg": b"complete", "manifest.json": b"previous"}
            for name, data in previous.items():
                (out / name).write_bytes(data)

            def timeout(staging):
                (staging / "sumikei.svg").write_bytes(b"incomplete")
                raise TimeoutError("screenshot")

            with patch.object(theme_gallery, "OUT", out), patch.object(theme_gallery, "generate", timeout):
                with self.assertRaises(TimeoutError):
                    theme_gallery.make()

            self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, previous)

    def test_success_keeps_independent_portability_proofs(self):
        with tempfile.TemporaryDirectory() as base:
            out = Path(base) / "gallery"
            out.mkdir()
            (out / "portable-check.json").write_bytes(b"external proof")

            def complete(staging):
                (staging / "sumikei.svg").write_bytes(b"complete")
                (staging / "manifest.json").write_bytes(b"new")
                return 1

            with patch.object(theme_gallery, "OUT", out), patch.object(theme_gallery, "generate", complete):
                theme_gallery.make()

            self.assertEqual((out / "sumikei.svg").read_bytes(), b"complete")
            self.assertEqual((out / "manifest.json").read_bytes(), b"new")
            self.assertEqual((out / "portable-check.json").read_bytes(), b"external proof")


if __name__ == "__main__":
    unittest.main()
