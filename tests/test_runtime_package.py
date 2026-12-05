"""Check the commercial delivery as an independent recipient would open it."""

import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import sys
import tempfile
import unittest
from urllib.parse import unquote
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from package_runtime import create_runtime


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.targets.append(dict(attrs)["href"])


class RuntimePackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / "surimono.zip"

    def test_recipient_can_open_every_notice_and_corresponding_source_without_network(
        self,
    ):
        mermaid = ROOT / "comparison/vendor/mermaid-12.2.0.min.js"
        create_runtime(self.out, host_mermaid=mermaid)
        with ZipFile(self.out) as package:
            names = set(package.namelist())
            self.assertEqual(len(names), len(package.namelist()))
            self.assertIsNone(package.testzip())
            manifest = json.loads(package.read("runtime.json"))
            self.assertEqual(manifest["mermaid"]["delivery"], "provided-by-host")
            self.assertEqual(
                manifest["mermaid"]["sha256"],
                hashlib.sha256(mermaid.read_bytes()).hexdigest(),
            )
            self.assertNotIn("dist/mermaid-12.2.0.min.js", names)
            self.assertEqual(
                {n for n in names if not n.startswith("licenses/")},
                {
                    "dist/zugumi.js",
                    "dist/beautiful-1.1.3.js",
                    "dist/surimono-bridge.js",
                    "LICENSE",
                    "README.md",
                    "THIRD-PARTY-NOTICES.html",
                    "THIRD-PARTY-NOTICES.md",
                    "runtime.json",
                    "SHA256SUMS.txt",
                },
            )
            self.assertEqual(manifest["license"]["originalCode"], "MIT")
            self.assertEqual(manifest["license"]["file"], "LICENSE")
            self.assertEqual(package.read("LICENSE"), (ROOT / "LICENSE").read_bytes())
            self.assertIn(b'lang="en"', package.read("THIRD-PARTY-NOTICES.html"))
            self.assertIn(b"Mermaid", package.read("README.md"))
            hashes = dict(
                (path, digest)
                for digest, path in (
                    row.split("  ", 1)
                    for row in package.read("SHA256SUMS.txt").decode().splitlines()
                )
            )
            self.assertEqual(set(hashes), names - {"SHA256SUMS.txt"})
            for path, digest in hashes.items():
                self.assertEqual(
                    hashlib.sha256(package.read(path)).hexdigest(), digest, path
                )
            page = Links()
            page.feed(package.read("THIRD-PARTY-NOTICES.html").decode())
            paths = {
                unquote(url.split("#", 1)[0])
                for url in page.targets
                if not url.startswith("#")
            }
            self.assertTrue(paths <= names, paths - names)
            third_party = {n for n in names if n.startswith("licenses/")}
            self.assertTrue(third_party <= paths, third_party - paths)
            source_files = {n for n in names if n.startswith("licenses/elk-sources/")}
            self.assertGreaterEqual(len(source_files), 10)
            for n in source_files:
                self.assertTrue(n.endswith((".jar", ".zip", ".tar.gz")))
            for n in names:
                self.assertFalse(
                    set(PurePosixPath(n).parts)
                    & {
                        "src",
                        "tests",
                        "node_modules",
                        ".git",
                        "review",
                        "evidence",
                        "comparison",
                    }
                )
            for n in names:
                if n.endswith(".js"):
                    self.assertNotIn(b"sourceMappingURL", package.read(n), n)

    def test_self_contained_mode_adds_the_pinned_official_engine(self):
        create_runtime(self.out)
        with ZipFile(self.out) as z:
            mermaid = z.read("dist/mermaid-12.2.0.min.js")
            self.assertEqual(
                json.loads(z.read("runtime.json"))["mermaid"]["delivery"], "bundled"
            )
            self.assertEqual(
                mermaid, (ROOT / "comparison/vendor/mermaid-12.2.0.min.js").read_bytes()
            )

    def test_failed_host_identity_does_not_replace_an_existing_zip(self):
        self.out.write_bytes(b"previous delivery")
        other = Path(self.tmp.name) / "different.js"
        other.write_text("var mermaid = {};")
        with self.assertRaisesRegex(ValueError, "Mermaid"):
            create_runtime(self.out, host_mermaid=other)
        self.assertEqual(self.out.read_bytes(), b"previous delivery")

    def test_repeated_packaging_is_byte_identical(self):
        create_runtime(self.out)
        first = self.out.read_bytes()
        create_runtime(self.out)
        self.assertEqual(first, self.out.read_bytes())


if __name__ == "__main__":
    unittest.main()
