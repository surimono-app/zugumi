"""Small rejection controls for packaging. No toolchain or SDK required."""
import hashlib
import io
import json
from pathlib import Path
from unittest.mock import patch
import tarfile
import unittest

from sdk_inputs import FROZEN, SHIPPING, archive_files, bind_evidence, digest, exact_rc41_types, inspect_files, require_pin


def tgz(entries):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as archive:
        for name, kind in entries:
            item = tarfile.TarInfo(name)
            item.type = kind
            archive.addfile(item, io.BytesIO())
    return raw.getvalue()


class Rejections(unittest.TestCase):
    def test_dual_checker_has_a_separate_entry_point(self):
        self.assertIn("tests/inspect_dual_sdk.py", FROZEN)
        self.assertNotIn("tests/inspect_package.py", FROZEN)
        self.assertTrue(Path(__file__).with_name("inspect_dual_sdk.py").is_file())

    def test_before_parsing(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            archive_files(b"invalid", "1" * 64)

    def test_path_and_member_types(self):
        for name, kind in [("../x", tarfile.REGTYPE), ("package/../a", tarfile.REGTYPE),
                           ("package//x", tarfile.REGTYPE), ("package/a", tarfile.SYMTYPE),
                           ("package/a", tarfile.LNKTYPE), ("package/a", tarfile.FIFOTYPE),
                           ("package/a", tarfile.REGTYPE)]:
            with self.subTest(name=name, kind=kind):
                raw = tgz([("package/a", tarfile.REGTYPE), (name, kind)])
                with self.assertRaises(ValueError):
                    archive_files(raw, hashlib.sha256(raw).hexdigest())

    def test_unregistered(self):
        for value in [None, "", "0" * 64, "a" * 63]:
            with self.assertRaises(ValueError):
                require_pin(value, 64)

    def test_public_evidence_chain(self):
        prepared = json.dumps({"tgz": "1" * 64, "dist": dict.fromkeys(SHIPPING, "2" * 64),
                               "installedPackage": "3" * 64}).encode()
        folder = Path("public")
        inv = {"kind": "zugumi-rc41-supplement-inventory", "schemaVersion": 1,
               "sourceCommit": "a" * 40,
               "files": {"sdk/prepared.json": {"bytes": len(prepared), "sha256": digest(prepared)}}}
        public = json.dumps(inv).encode()
        pins = {"acceptedSourceCommit": inv["sourceCommit"], "acceptedPackageSHA256": "1" * 64,
                "acceptedPreparedSHA256": digest(prepared), "acceptedInventorySHA256": digest(public)}
        content = {folder / "inventory.json": public, folder / "sdk/prepared.json": prepared}
        with patch("sdk_inputs.read", side_effect=content.__getitem__):
            dist, manifest = bind_evidence(pins, folder)
            self.assertEqual(dist, dict.fromkeys(SHIPPING, "2" * 64))
            self.assertEqual(manifest, "3" * 64)
            for key in pins:
                with self.subTest(key=key), self.assertRaises(ValueError):
                    bind_evidence(pins | {key: "4" * len(pins[key])}, folder)
            inv["files"]["sdk/prepared.json"]["bytes"] += 1
            content[folder / "inventory.json"] = changed = json.dumps(inv).encode()
            with self.assertRaises(ValueError):
                bind_evidence(pins | {"acceptedInventorySHA256": digest(changed)}, folder)

    def test_all_four_runtime_hashes(self):
        manifest = {"name": "zugumi", "version": "synthetic", "license": "MIT", "exports": {
            ".": {"types": "./a.d.ts", "import": "./dist/index.js"},
            "./browser": {"types": "./a.d.ts", "default": "./dist/zugumi.js"},
            "./surimono-bridge": {"types": "./a.d.ts", "default": "./dist/surimono-bridge.js"},
            "./beautiful": "./dist/beautiful-1.1.3.js", "./package.json": "./package.json"}}
        files = {"package.json": json.dumps(manifest).encode(), "a.d.ts": b"", "LICENSE": b"license",
                 "THIRD-PARTY-NOTICES.md": b"notice", "licenses/elk-sources/source": b"source"}
        files.update({"dist/" + name: name.encode() for name in SHIPPING})
        hashes = {name: digest(name.encode()) for name in SHIPPING}
        self.assertEqual(inspect_files(files, "synthetic", hashes), "")
        for name in SHIPPING:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Shipping bundle"):
                inspect_files(files, "synthetic", hashes | {name: "4" * 64})

    def test_closed_declaration_grammar(self):
        root = ("import type { A } from './a.js'; export type { A } from './a.js';"
                "export { local as alias }; export declare const version = 'synthetic';"
                "export declare function get(value: A): A;")
        self.assertEqual(exact_rc41_types(root, ["A"], ["alias", "version", "get"]), ["A"])
        with self.assertRaises(ValueError):
            exact_rc41_types(root, ["A"], ["version", "get"])

    def test_extra_and_opaque_exports(self):
        for extra in ["export type { Extra } from './a.js';", "export * from './a.js';"]:
            with self.assertRaises(ValueError):
                exact_rc41_types("export type { A } from './a.js';" + extra, ["A"])


if __name__ == "__main__":
    unittest.main()
