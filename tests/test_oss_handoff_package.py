"""Exercise the handoff on a small independent Git history, without browsers."""

import hashlib
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import package_oss_handoff as handoff


class OssHandoffPackageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="zugumi-handoff-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repo = self.root / "repository"
        self.repo.mkdir()
        self.output = self.root / "deliveries"
        self.git("init", "--quiet", "-b", "main")
        self.core = b"export const version = '0.1.0-rc.28';\n"
        self.module = b"export const render = () => 'fixture';\n"
        self.files = {
            ".gitignore": "dist/\nnode_modules/\n",
            "LICENSE": "Fixture MIT license\n",
            "THIRD-PARTY-NOTICES.md": "Fixture third-party notice\n",
            "README.md": "The maintained project README\n",
            "package.json": json.dumps({"name": "zugumi", "version": "0.1.0-rc.28"}),
            "src/index.ts": "export const fixture = 'initial';\n",
            "tests/fixture.test.ts": "// Maintained tests\n",
            "scripts/example.sh": "#!/bin/sh\nexit 0\n",
            "docs/guide.md": "Maintained guide\n",
            ".docs/history.md": "Historical documentation remains available\n",
            "fixtures/example.mmd": "sequenceDiagram\n",
            "comparison/vendor/engine.js": "// Vendored engine\n",
            "comparison/fonts/NotoSansJP.woff2": b"fictional font bytes",
            "comparison/fonts/OFL.txt": "Fixture font license\n",
            "licenses/source/archive.zip": b"fictional corresponding source archive",
            "docs/Japanese name 日本語.md": "Unicode names and spaces are retained\n",
            "evidence/bundle-contents.json": json.dumps({"files": {
                "zugumi.js": {"sha256": hashlib.sha256(self.core).hexdigest(), "bytes": len(self.core)},
                "index.js": {"sha256": hashlib.sha256(self.module).hexdigest(), "bytes": len(self.module)},
            }}),
            "evidence/rc27/development-chromium.json": '{"baseline":"chromium"}',
            "evidence/rc27/development-webkit.json": '{"baseline":"webkit"}',
            "evidence/rc28/development-chromium.json": '{"baseline":"chromium"}',
            "evidence/rc28/development-webkit.json": '{"baseline":"webkit"}',
            "evidence/rc28/license-mit/payload-comparison.json": '{"passed":true}',
            "evidence/elk-gwt-build.json": '{"workerRebuild":"not-complete"}',
            "evidence/elk-wrapper-rebuild.json": '{"wrapperRebuild":"matched"}',
            "evidence/rc8/fonts/surimono-font-demo.woff2": b"source test font",
            "evidence/rc8/fonts/surimono-font-demo-OFL.txt": "Fixture demo font license\n",
            "evidence/rc10/systems/editor-font.js": "globalThis.ZugumiEngineeringFont = {};\n",
            "evidence/rc10/systems/fonts-OFL.txt": "Fixture editor font license\n",
            "engineering/index.html": '<script src="../evidence/rc10/systems/editor-font.js"></script>',
            "evidence/rc27/old-figure.svg": "<svg/>\n",
            "evidence/rc26/history.json": '{"old":true}',
            "evidence/old-root.json": '{"old":true}',
            "evidence/rc28/current.json": '{"current":true}',
            "evidence/rc28/nested/current.svg": "<svg/>\n",
        }
        for name, data in self.files.items():
            self.write(name, data)
        (self.repo / "scripts/example.sh").chmod(0o755)
        self.commit("Original baseline")
        self.baseline = self.git("rev-parse", "HEAD").strip()
        self.git("branch", "historical", self.baseline)
        self.git("tag", "-a", "baseline", "-m", "Fixture baseline")
        self.git("update-ref", "refs/remotes/archive/main", self.baseline)
        self.git("symbolic-ref", "refs/remotes/archive/HEAD", "refs/remotes/archive/main")
        self.write("src/index.ts", "export const fixture = 'current';\n")
        self.commit("Current implementation")
        self.head = self.git("rev-parse", "HEAD").strip()
        self.tree = self.git("rev-parse", "HEAD^{tree}").strip()
        self.write("dist/zugumi.js", self.core)
        self.write("dist/index.js", self.module)
        self.write("dist/types/index.d.ts", "export declare const render: () => string;\n")
        self.write("untracked.scratch", "Fictional untracked content must not ship\n")

    def git(self, *args, cwd=None):
        command = [
            "git", "-C", str(cwd or self.repo),
            # Authored fixture paths must not inherit the workstation ignore file.
            "-c", f"core.excludesFile={os.devnull}",
            "-c", "maintenance.auto=false", "-c", "gc.auto=0",
            "-c", "user.name=Zugumi Package Fixture",
            "-c", "user.email=fixture@example.invalid",
            "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args,
        ]
        result = subprocess.run(command, check=True, capture_output=True)
        return result.stdout.decode()

    def write(self, name, data):
        path = self.repo / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())

    def commit(self, message):
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", message)

    def package(self, **kwargs):
        return handoff.create_handoff(
            self.output, repository=self.repo, baseline_commit=self.baseline, **kwargs
        )

    def artifacts(self, version="0.1.0-rc.28"):
        return [self.output / f"zugumi-{version}-{kind}.zip" for kind in ("full-history", "compact-source")]

    def assert_checksums(self, archive):
        names = archive.namelist()
        self.assertEqual(names, sorted(set(names)))
        self.assertIsNone(archive.testzip())
        checksums = dict(
            (name, digest)
            for digest, name in (line.split("  ", 1) for line in archive.read("SHA256SUMS.txt").decode().splitlines())
        )
        self.assertEqual(set(checksums), set(names) - {"SHA256SUMS.txt"})
        for name, digest in checksums.items():
            self.assertEqual(hashlib.sha256(archive.read(name)).hexdigest(), digest, name)
        for info in archive.infolist():
            self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
            self.assertEqual(info.create_system, 3)

    def test_compact_membership_preserves_sources_licenses_modes_and_current_evidence(self):
        index_before = (self.repo / ".git/index").read_bytes()
        config_before = (self.repo / ".git/config").read_bytes()
        result = self.package()
        self.assertEqual((self.repo / ".git/index").read_bytes(), index_before)
        self.assertEqual((self.repo / ".git/config").read_bytes(), config_before)
        self.assertEqual(result["git"]["head"], self.head)
        self.assertEqual(result["git"]["tree"], self.tree)
        self.assertEqual(result["baseline"]["commit"], self.baseline)
        with ZipFile(self.artifacts()[1]) as archive:
            self.assert_checksums(archive)
            names = set(archive.namelist())
            omitted = {
                "evidence/rc27/old-figure.svg", "evidence/rc26/history.json", "evidence/old-root.json"
            }
            for name in set(self.files) - omitted:
                self.assertIn(name, names)
            self.assertTrue(omitted.isdisjoint(names))
            self.assertNotIn("untracked.scratch", names)
            self.assertFalse(any(name.startswith(".git/") for name in names))
            self.assertEqual(archive.read("src/index.ts"), b"export const fixture = 'current';\n")
            self.assertEqual(archive.read("dist/zugumi.js"), self.core)
            self.assertIn("dist/types/index.d.ts", names)
            self.assertEqual(archive.read("README.md"), self.files["README.md"].encode())
            self.assertEqual(archive.getinfo("scripts/example.sh").external_attr >> 16, 0o100755)
            self.assertIn("evidence/rc10/systems/editor-font.js", names)
            manifest = json.loads(archive.read("HANDOFF.json"))
            self.assertEqual(manifest["historicalEvidence"]["omitted"]["files"], 3)
            self.assertFalse(manifest["previousDistributionIncluded"])
            self.assertIn(b"Historical evidence", archive.read("HANDOFF.md"))
            self.assertEqual(manifest["files"]["src/index.ts"]["gitBlob"], self.git("rev-parse", "HEAD:src/index.ts").strip())
            for name, row in manifest["files"].items():
                self.assertEqual(row["sha256"], hashlib.sha256(archive.read(name)).hexdigest())
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.head)
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), "")

    def test_full_bundle_restores_all_refs_head_tree_and_omitted_history(self):
        self.package()
        extracted = self.root / "full"
        extracted.mkdir()
        with ZipFile(self.artifacts()[0]) as archive:
            self.assert_checksums(archive)
            self.assertEqual(set(archive.namelist()), {"zugumi.git.bundle", "RESTORE.md", "MANIFEST.json", "SHA256SUMS.txt"})
            manifest = json.loads(archive.read("MANIFEST.json"))
            self.assertIn(b"git clone --mirror zugumi.git.bundle", archive.read("RESTORE.md"))
            self.assertNotIn(b"push --mirror", archive.read("RESTORE.md"))
            self.assertEqual(manifest["bundleSHA256"], hashlib.sha256(archive.read("zugumi.git.bundle")).hexdigest())
            archive.extractall(extracted)
        restored = self.root / "restored.git"
        self.git("clone", "--mirror", str(extracted / "zugumi.git.bundle"), str(restored))
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=restored).strip(), self.head)
        self.assertEqual(self.git("rev-parse", "HEAD^{tree}", cwd=restored).strip(), self.tree)
        self.assertEqual(self.git("show-ref", cwd=restored), self.git("show-ref"))
        self.assertEqual(self.git("show", "HEAD:evidence/rc26/history.json", cwd=restored), '{"old":true}')
        self.git("fsck", "--full", cwd=restored)

    def test_repeated_packaging_is_byte_identical(self):
        first = self.package()
        hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in self.artifacts()]
        second = self.package()
        self.assertEqual(first, second)
        self.assertEqual(hashes, [hashlib.sha256(path.read_bytes()).hexdigest() for path in self.artifacts()])

    def test_restore_guide_separates_archival_and_public_repository_histories(self):
        self.package()
        with ZipFile(self.artifacts()[0]) as archive:
            guide = archive.read("RESTORE.md").decode()
        self.assertIn(f"git clone {handoff.GITHUB_URL} zugumi-public", guide)
        self.assertIn("separate histories", guide)
        self.assertIn("Do not force-push", guide)
        self.assertNotIn("push origin --all", guide)
        self.assertNotIn("push origin --tags", guide)

    def test_current_evidence_follows_the_committed_version_for_rc_and_stable_releases(self):
        for version, prefix in [
            ("0.1.0-rc.29", "evidence/rc29/"),
            ("0.1.0-rc.30", "evidence/rc30/"),
            ("0.1.0", "evidence/0.1.0/"),
        ]:
            with self.subTest(version=version):
                self.write("package.json", json.dumps({"name": "zugumi", "version": version}))
                self.write(prefix + "current.json", '{"current":true}')
                self.write(prefix[:-1] + "0/unrelated.json", '{"unrelated":true}')
                catalogues = self.rc29_catalogues() if version == "0.1.0-rc.30" else {}
                self.commit("Advance release evidence")
                with patch.object(handoff, "RC29_CATALOGUE_SHA256", catalogues):
                    self.package()
                with ZipFile(self.artifacts(version)[1]) as archive:
                    names = set(archive.namelist())
                    self.assertIn(prefix + "current.json", names)
                    self.assertNotIn(prefix[:-1] + "0/unrelated.json", names)
                    self.assertNotIn("evidence/rc28/current.json", names)
                    self.assertNotIn("evidence/rc28/nested/current.svg", names)
                    for retained in (
                        "evidence/bundle-contents.json",
                        "evidence/rc27/development-chromium.json",
                        "evidence/rc27/development-webkit.json",
                        "evidence/rc28/development-chromium.json",
                        "evidence/rc28/development-webkit.json",
                        "evidence/rc28/license-mit/payload-comparison.json",
                        "evidence/elk-gwt-build.json",
                        "evidence/elk-wrapper-rebuild.json",
                        "evidence/rc8/fonts/surimono-font-demo.woff2",
                        "evidence/rc8/fonts/surimono-font-demo-OFL.txt",
                        "evidence/rc10/systems/editor-font.js",
                        "evidence/rc10/systems/fonts-OFL.txt",
                    ):
                        self.assertIn(retained, names)
                    manifest = json.loads(archive.read("HANDOFF.json"))
                    self.assertEqual(manifest["version"], version)
                    self.assertEqual(manifest["historicalEvidence"]["includedPrefix"], prefix)
                    self.assertIn(prefix, archive.read("HANDOFF.md").decode())
                    self.assertNotIn(b"current RC28 evidence", archive.read("HANDOFF.md"))

    def test_dirty_tracked_files_refuse_without_replacing_existing_archives(self):
        self.output.mkdir()
        for path in self.artifacts():
            path.write_bytes(b"previous delivery")
        for staged in (False, True):
            with self.subTest(staged=staged):
                self.write("src/index.ts", "uncommitted modification\n")
                if staged:
                    self.git("add", "src/index.ts")
                with self.assertRaisesRegex(ValueError, "Tracked files are dirty"):
                    self.package()
                self.assertEqual([path.read_bytes() for path in self.artifacts()], [b"previous delivery"] * 2)
                self.git("reset", "--hard", "HEAD")

    def test_unaudited_dist_and_output_inside_repo_are_rejected(self):
        self.write("dist/zugumi.js", b"different build")
        with self.assertRaisesRegex(ValueError, "bundle audit"):
            self.package()
        with self.assertRaisesRegex(ValueError, "outside the source repository"):
            handoff.create_handoff(self.repo / "output", repository=self.repo, baseline_commit=self.baseline)
        self.assertFalse(self.output.exists())

    def test_previous_core_identity_is_checked_before_copy(self):
        previous = self.root / "previous-dist"
        previous.mkdir()
        (previous / "zugumi.js").write_bytes(b"fixture RC27 core")
        (previous / "types").mkdir()
        (previous / "types/index.d.ts").write_text("// Previous declarations\n")
        with self.assertRaisesRegex(ValueError, "pinned RC27 core"):
            self.package(previous_dist=previous)
        self.assertFalse(self.output.exists())
        pinned = hashlib.sha256(b"fixture RC27 core").hexdigest()
        with patch.object(handoff, "RC27_CORE_SHA256", pinned):
            self.package(previous_dist=previous)
        with ZipFile(self.artifacts()[1]) as archive:
            manifest = json.loads(archive.read("HANDOFF.json"))
            self.assertTrue(manifest["previousDistributionIncluded"])
            self.assertEqual(manifest["baseline"]["coreSHA256"], pinned)
            self.assertEqual(archive.read("baselines/rc27/dist/zugumi.js"), b"fixture RC27 core")
            self.assertIn("baselines/rc27/dist/types/index.d.ts", archive.namelist())

    def baseline_distribution(self, name, data):
        directory = self.root / name
        directory.mkdir()
        (directory / "zugumi.js").write_bytes(data)
        (directory / "types").mkdir()
        (directory / "types/index.d.ts").write_text("// Verified comparison declarations\n")
        return directory

    def rc29_catalogues(self, core=None):
        hashes = {}
        for engine in ("chromium", "webkit"):
            name = f"evidence/rc29/acceptance-retry-1/development-{engine}.json"
            self.write(name, json.dumps({
                "version": "0.1.0-rc.29", "coreSHA256": core or handoff.RC29_CORE_SHA256,
                "strictEnvironment": True, "browser": {"engine": engine},
                "cases": [{"id": "fictional", "minPt": 9}],
            }))
            hashes[name] = handoff.sha_file(self.repo / name)
        return hashes

    def rc30_catalogues(self, core=None):
        hashes = {}
        for engine in ("chromium", "webkit"):
            name = f"evidence/rc30/acceptance-1/development-{engine}.json"
            self.write(name, json.dumps({
                "version": "0.1.0-rc.30", "coreSHA256": core or handoff.RC30_CORE_SHA256,
                "strictEnvironment": True, "browser": {"engine": engine},
                "cases": [{"id": "fictional", "minPt": 9}],
            }))
            hashes[name] = handoff.sha_file(self.repo / name)
        return hashes

    def rc31_catalogues(self, core=None):
        hashes = {}
        for engine in ("chromium", "webkit"):
            name = f"evidence/rc31/acceptance-1/development-{engine}.json"
            self.write(name, json.dumps({
                "version": "0.1.0-rc.31", "coreSHA256": core or handoff.RC31_CORE_SHA256,
                "strictEnvironment": True, "browser": {"engine": engine},
                "cases": [{"id": "fictional", "minPt": 9}],
            }))
            hashes[name] = handoff.sha_file(self.repo / name)
        return hashes

    def rc32_catalogues(self, core=None):
        hashes = {}
        for engine in ("chromium", "webkit"):
            name = f"evidence/rc32/acceptance-2/development-{engine}.json"
            self.write(name, json.dumps({
                "version": "0.1.0-rc.32", "coreSHA256": core or handoff.RC32_CORE_SHA256,
                "strictEnvironment": True, "browser": {"engine": engine},
                "cases": [{"id": "fictional", "minPt": 9}],
            }))
            hashes[name] = handoff.sha_file(self.repo / name)
        return hashes

    def rc33_catalogues(self, core=None):
        hashes = {}
        for engine in ("chromium", "webkit"):
            name = f"evidence/rc33/acceptance-2/development-{engine}.json"
            self.write(name, json.dumps({
                "version": "0.1.0-rc.33", "coreSHA256": core or handoff.RC33_CORE_SHA256,
                "strictEnvironment": True, "browser": {"engine": engine},
                "cases": [{"id": "fictional", "minPt": 9}],
            }))
            hashes[name] = handoff.sha_file(self.repo / name)
        return hashes

    def test_comparison_distribution_rejects_wrong_license_baseline_without_replacing_deliveries(self):
        comparison = self.baseline_distribution("comparison-dist", b"RC28 before the MIT amendment")
        self.output.mkdir()
        for path in self.artifacts():
            path.write_bytes(b"previous delivery")
        with self.assertRaisesRegex(ValueError, "pinned MIT RC28 core"):
            self.package(comparison_dist=comparison)
        self.assertEqual([path.read_bytes() for path in self.artifacts()], [b"previous delivery"] * 2)
        self.assertEqual(set(self.output.iterdir()), set(self.artifacts()))

    def test_both_optional_baselines_have_distinct_paths_checksums_and_instructions(self):
        previous_bytes, comparison_bytes = b"fixture RC27 core", b"fixture MIT RC28 core"
        previous = self.baseline_distribution("previous-dist", previous_bytes)
        comparison = self.baseline_distribution("comparison-dist", comparison_bytes)
        rc27_hash = hashlib.sha256(previous_bytes).hexdigest()
        rc28_hash = hashlib.sha256(comparison_bytes).hexdigest()
        with patch.object(handoff, "RC27_CORE_SHA256", rc27_hash), patch.object(handoff, "RC28_MIT_CORE_SHA256", rc28_hash):
            self.package(previous_dist=previous, comparison_dist=comparison)
        with ZipFile(self.artifacts()[1]) as archive:
            self.assert_checksums(archive)
            manifest = json.loads(archive.read("HANDOFF.json"))
            self.assertTrue(manifest["previousDistributionIncluded"])
            self.assertTrue(manifest["comparisonDistributionIncluded"])
            self.assertEqual(manifest["baseline"]["coreSHA256"], rc27_hash)
            self.assertEqual(manifest["comparisonBaseline"]["coreSHA256"], rc28_hash)
            self.assertEqual(manifest["comparisonBaseline"]["license"], "MIT")
            for release, data, digest in [("rc27", previous_bytes, rc27_hash), ("rc28", comparison_bytes, rc28_hash)]:
                name = f"baselines/{release}/dist/zugumi.js"
                self.assertEqual(archive.read(name), data)
                self.assertEqual(manifest["files"][name]["sha256"], digest)
                self.assertIn(f"baselines/{release}/dist/types/index.d.ts", archive.namelist())
                self.assertIn(f"baselines/{release}/dist", archive.read("HANDOFF.md").decode())
            self.assertIn(b"--comparison-dist", archive.read("HANDOFF.md"))

    def test_comparison_only_does_not_imply_an_included_rc27_distribution(self):
        data = b"fixture MIT RC28 core"
        comparison = self.baseline_distribution("comparison-dist", data)
        with patch.object(handoff, "RC28_MIT_CORE_SHA256", hashlib.sha256(data).hexdigest()):
            self.package(comparison_dist=comparison)
        with ZipFile(self.artifacts()[1]) as archive:
            manifest = json.loads(archive.read("HANDOFF.json"))
            self.assertFalse(manifest["previousDistributionIncluded"])
            self.assertTrue(manifest["comparisonDistributionIncluded"])
            self.assertFalse(any(name.startswith("baselines/rc27/dist/") for name in archive.namelist()))

    def test_rc30_delivers_the_exact_rc29_comparison_without_changing_the_rc27_history_baseline(self):
        previous_bytes, comparison_bytes = b"fixture RC27 core", b"fixture final RC29 core"
        previous = self.baseline_distribution("rc27-dist", previous_bytes)
        comparison = self.baseline_distribution("rc29-dist", comparison_bytes)
        rc27_hash = hashlib.sha256(previous_bytes).hexdigest()
        rc29_hash = hashlib.sha256(comparison_bytes).hexdigest()
        catalogues = self.rc29_catalogues(rc29_hash)
        self.write("package.json", json.dumps({"version": "0.1.0-rc.30"}))
        self.write("evidence/rc30/current.json", '{"current":true}')
        self.commit("Prepare RC30 with final RC29 comparison inputs")
        with patch.object(handoff, "RC27_CORE_SHA256", rc27_hash), \
             patch.object(handoff, "RC29_CORE_SHA256", rc29_hash), \
             patch.object(handoff, "RC29_CATALOGUE_SHA256", catalogues):
            result = self.package(previous_dist=previous, comparison_dist=comparison)
        self.assertEqual(result["baseline"]["commit"], self.baseline)
        self.assertEqual(result["baseline"]["version"], "0.1.0-rc.27")
        for path in self.artifacts("0.1.0-rc.30"):
            with ZipFile(path) as archive:
                self.assert_checksums(archive)
                manifest_name = "HANDOFF.json" if path.name.endswith("compact-source.zip") else "MANIFEST.json"
                manifest = json.loads(archive.read(manifest_name))
                self.assertEqual(manifest["comparisonBaseline"]["version"], "0.1.0-rc.29")
                self.assertEqual(manifest["comparisonBaseline"]["coreSHA256"], rc29_hash)
                self.assertEqual(manifest["comparisonBaseline"]["catalogueSHA256"], catalogues)
                self.assertEqual(manifest["comparisonBaseline"]["distributionPath"], "baselines/rc29/dist")
                if manifest_name == "HANDOFF.json":
                    self.assertEqual(archive.read("baselines/rc27/dist/zugumi.js"), previous_bytes)
                    self.assertEqual(archive.read("baselines/rc29/dist/zugumi.js"), comparison_bytes)
                    self.assertIn("baselines/rc29/dist/types/index.d.ts", archive.namelist())
                    self.assertNotIn("baselines/rc28/dist/zugumi.js", archive.namelist())
                    for name, expected in catalogues.items():
                        self.assertEqual(hashlib.sha256(archive.read(name)).hexdigest(), expected)
                    self.assertEqual(archive.read("evidence/rc28/license-mit/payload-comparison.json"), b'{"passed":true}')
                    guide = archive.read("HANDOFF.md").decode()
                    self.assertIn("--previous-dist baselines/rc29/dist", guide)
                    self.assertIn("scripts/reproduce_rc30.py", guide)
                    self.assertIn("--comparison-dist baselines/rc29/dist", guide)
                    self.assertIn("separate histories", guide)

    def test_rc30_rejects_an_older_comparison_core_before_replacing_existing_deliveries(self):
        comparison = self.baseline_distribution("old-rc28-dist", b"fixture MIT RC28 core")
        catalogues = self.rc29_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.30"}))
        self.commit("Prepare RC30")
        self.output.mkdir()
        for path in self.artifacts("0.1.0-rc.30"):
            path.write_bytes(b"previous delivery")
        with patch.object(handoff, "RC29_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "pinned RC29 core"):
                self.package(comparison_dist=comparison)
        self.assertEqual([path.read_bytes() for path in self.artifacts("0.1.0-rc.30")], [b"previous delivery"] * 2)

    def test_rc30_requires_exact_committed_catalogue_bytes_even_without_a_comparison_dist(self):
        catalogues = self.rc29_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.30"}))
        name = next(iter(catalogues))
        record = json.loads((self.repo / name).read_text())
        record["cases"][0]["minPt"] = 12
        self.write(name, json.dumps(record))
        self.commit("Changed historical measurement")
        with patch.object(handoff, "RC29_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "comparison catalogue differs"):
                self.package()
        self.assertFalse(self.output.exists())
        (self.repo / name).unlink()
        self.commit("Missing historical comparison input")
        with patch.object(handoff, "RC29_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "missing required handoff files"):
                self.package()

    def test_future_release_cannot_silently_package_an_outdated_comparison_distribution(self):
        comparison = self.baseline_distribution("outdated-dist", b"fixture old baseline")
        self.write("package.json", json.dumps({"version": "0.1.0-rc.35"}))
        self.commit("Unknown next comparison contract")
        with self.assertRaisesRegex(ValueError, "No comparison distribution is pinned"):
            self.package(comparison_dist=comparison)
        self.assertFalse(self.output.exists())

    def test_rc31_separates_the_previous_release_from_inherited_defect_controls_and_history(self):
        rc27_bytes = b"fixture original RC27 core"
        rc29_bytes = b"fixture final RC29 defect control"
        rc30_bytes = b"fixture final RC30 release comparison"
        previous = self.baseline_distribution("rc27-history", rc27_bytes)
        regression = self.baseline_distribution("rc29-regression", rc29_bytes)
        comparison = self.baseline_distribution("rc30-comparison", rc30_bytes)
        rc27_sha, rc29_sha, rc30_sha = (hashlib.sha256(data).hexdigest() for data in (rc27_bytes, rc29_bytes, rc30_bytes))
        catalogues = self.rc30_catalogues(rc30_sha)
        self.write("package.json", json.dumps({"version": "0.1.0-rc.31"}))
        self.write("evidence/rc31/acceptance.json", '{"completeAcceptance":true}')
        self.commit("Prepare RC31 with separate release and regression controls")
        with patch.object(handoff, "RC27_CORE_SHA256", rc27_sha), \
             patch.object(handoff, "RC29_CORE_SHA256", rc29_sha), \
             patch.object(handoff, "RC30_CORE_SHA256", rc30_sha), \
             patch.object(handoff, "RC30_CATALOGUE_SHA256", catalogues):
            result = self.package(previous_dist=previous, comparison_dist=comparison, regression_dist=regression)
        self.assertEqual(result["baseline"]["commit"], self.baseline)
        for path in self.artifacts("0.1.0-rc.31"):
            with ZipFile(path) as archive:
                self.assert_checksums(archive)
                name = "HANDOFF.json" if path.name.endswith("compact-source.zip") else "MANIFEST.json"
                manifest = json.loads(archive.read(name))
                self.assertEqual(manifest["baseline"]["version"], "0.1.0-rc.27")
                self.assertEqual(manifest["comparisonBaseline"]["version"], "0.1.0-rc.30")
                self.assertEqual(manifest["comparisonBaseline"]["coreSHA256"], rc30_sha)
                self.assertEqual(manifest["comparisonBaseline"]["catalogueSHA256"], catalogues)
                self.assertEqual(manifest["regressionBaseline"]["version"], "0.1.0-rc.29")
                self.assertEqual(manifest["regressionBaseline"]["coreSHA256"], rc29_sha)
                self.assertEqual(manifest["regressionBaseline"]["role"], "historical-regression")
                self.assertEqual(manifest["regressionBaseline"]["stages"], [
                    "sequence-caption-replies", "class-authored-titles", "native-provider-errors",
                ])
                if name == "HANDOFF.json":
                    self.assertTrue(manifest["comparisonDistributionIncluded"])
                    self.assertTrue(manifest["regressionDistributionIncluded"])
                    for release, data in (("rc27", rc27_bytes), ("rc29", rc29_bytes), ("rc30", rc30_bytes)):
                        self.assertEqual(archive.read(f"baselines/{release}/dist/zugumi.js"), data)
                    for catalogue, digest in catalogues.items():
                        self.assertEqual(hashlib.sha256(archive.read(catalogue)).hexdigest(), digest)
                    self.assertEqual(archive.read("evidence/rc28/license-mit/payload-comparison.json"), b'{"passed":true}')
                    guide = archive.read("HANDOFF.md").decode()
                    self.assertIn("--previous-dist baselines/rc30/dist", guide)
                    self.assertIn("--comparison-dist baselines/rc30/dist", guide)
                    self.assertIn("--regression-dist baselines/rc29/dist", guide)
                    self.assertIn("scripts/reproduce_rc31.py", guide)
                    self.assertIn("not new improvements", guide)
                    self.assertIn("final RC30 catalogue", guide)

    def test_rc31_omitted_regression_distribution_is_reported_without_claiming_it_is_included(self):
        catalogues = self.rc30_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.31"}))
        self.commit("Prepare RC31 without a bundled regression distribution")
        with patch.object(handoff, "RC30_CATALOGUE_SHA256", catalogues):
            self.package()
        with ZipFile(self.artifacts("0.1.0-rc.31")[1]) as archive:
            manifest = json.loads(archive.read("HANDOFF.json"))
            self.assertFalse(manifest["regressionDistributionIncluded"])
            self.assertEqual(manifest["regressionBaseline"]["coreSHA256"], handoff.RC29_CORE_SHA256)
            self.assertFalse(any(name.startswith("baselines/rc29/") for name in archive.namelist()))
            self.assertIn(b"regression distribution is not included", archive.read("HANDOFF.md"))

    def test_rc31_rejects_a_release_build_used_as_the_historical_regression_before_replacing_deliveries(self):
        regression = self.baseline_distribution("wrong-regression", b"fixture RC30 release")
        catalogues = self.rc30_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.31"}))
        self.commit("Prepare RC31")
        self.output.mkdir()
        for path in self.artifacts("0.1.0-rc.31"):
            path.write_bytes(b"previous delivery")
        with patch.object(handoff, "RC30_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "historical regression.*pinned RC29 core"):
                self.package(regression_dist=regression)
        self.assertEqual([path.read_bytes() for path in self.artifacts("0.1.0-rc.31")], [b"previous delivery"] * 2)
        self.assertEqual(set(self.output.iterdir()), set(self.artifacts("0.1.0-rc.31")))

    def test_rc31_requires_unchanged_rc30_catalogues_even_when_baseline_bundles_are_omitted(self):
        catalogues = self.rc30_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.31"}))
        name = next(iter(catalogues))
        record = json.loads((self.repo / name).read_text())
        record["cases"][0]["minPt"] = 12
        self.write(name, json.dumps(record))
        self.commit("Changed RC30 historical measurement")
        with patch.object(handoff, "RC30_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "comparison catalogue differs"):
                self.package()
        self.assertFalse(self.output.exists())
        (self.repo / name).unlink()
        self.commit("Missing RC30 comparison input")
        with patch.object(handoff, "RC30_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "missing required handoff files"):
                self.package()

    def test_rc31_regression_mutation_during_packaging_preserves_previous_deliveries(self):
        data = b"fixture stable RC29 regression core"
        directory = self.baseline_distribution("rc29-changing", data)
        catalogues = self.rc30_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.31"}))
        self.commit("Prepare RC31")
        self.output.mkdir()
        for path in self.artifacts("0.1.0-rc.31"):
            path.write_bytes(b"previous delivery")
        create = handoff.create_bundle

        def changed(*args, **kwargs):
            (directory / "zugumi.js").write_bytes(b"mutated after validation")
            return create(*args, **kwargs)

        with patch.object(handoff, "RC29_CORE_SHA256", hashlib.sha256(data).hexdigest()), \
             patch.object(handoff, "RC30_CATALOGUE_SHA256", catalogues), \
             patch.object(handoff, "create_bundle", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "Input changed while packaging: baselines/rc29"):
                self.package(regression_dist=directory)
        self.assertEqual([path.read_bytes() for path in self.artifacts("0.1.0-rc.31")], [b"previous delivery"] * 2)
        self.assertEqual(set(self.output.iterdir()), set(self.artifacts("0.1.0-rc.31")))

    def test_other_releases_cannot_silently_accept_an_unpinned_regression_distribution(self):
        regression = self.baseline_distribution("unrequested-regression", b"fixture older core")
        with self.assertRaisesRegex(ValueError, "No historical regression distribution is pinned"):
            self.package(regression_dist=regression)
        self.assertFalse(self.output.exists())

    def test_rc32_retains_four_independent_baseline_roles_and_original_catalogue_bytes(self):
        data = {release: f"fixture {release} core".encode() for release in ("rc27", "rc29", "rc30", "rc31")}
        directories = {release: self.baseline_distribution(release, value) for release, value in data.items()}
        hashes = {release: hashlib.sha256(value).hexdigest() for release, value in data.items()}
        catalogues = self.rc31_catalogues(hashes["rc31"])
        self.write("package.json", json.dumps({"version": "0.1.0-rc.32"}))
        self.write("evidence/rc32/acceptance.json", '{"completeAcceptance":true}')
        self.commit("Prepare RC32 with distinct inherited defect controls")
        with patch.object(handoff, "RC27_CORE_SHA256", hashes["rc27"]), \
             patch.object(handoff, "RC29_CORE_SHA256", hashes["rc29"]), \
             patch.object(handoff, "RC30_CORE_SHA256", hashes["rc30"]), \
             patch.object(handoff, "RC31_CORE_SHA256", hashes["rc31"]), \
             patch.object(handoff, "RC31_CATALOGUE_SHA256", catalogues):
            result = self.package(previous_dist=directories["rc27"], comparison_dist=directories["rc31"],
                                  regression_dist=directories["rc29"], rc30_regression_dist=directories["rc30"])
        self.assertEqual(result["baseline"]["commit"], self.baseline)
        for path in self.artifacts("0.1.0-rc.32"):
            with ZipFile(path) as archive:
                self.assert_checksums(archive)
                name = "HANDOFF.json" if path.name.endswith("compact-source.zip") else "MANIFEST.json"
                record = json.loads(archive.read(name))
                self.assertNotIn("rc31RegressionBaseline", record)
                for key, release in (("baseline", "rc27"), ("comparisonBaseline", "rc31"),
                                     ("regressionBaseline", "rc29"), ("rc30RegressionBaseline", "rc30")):
                    self.assertEqual(record[key]["version"], "0.1.0-" + release.replace("rc", "rc."))
                    self.assertEqual(record[key]["coreSHA256"], hashes[release])
                self.assertEqual(record["comparisonBaseline"]["catalogueSHA256"], catalogues)
                self.assertEqual(record["rc30RegressionBaseline"]["stages"],
                                 ["er-cell-padding", "box-padding", "timeline-title-clearance"])
                self.assertEqual(record["rc30RegressionBaseline"]["role"], "historical-regression")
                if name == "HANDOFF.json":
                    self.assertTrue(record["previousDistributionIncluded"])
                    self.assertTrue(record["comparisonDistributionIncluded"])
                    self.assertTrue(record["regressionDistributionIncluded"])
                    self.assertTrue(record["rc30RegressionDistributionIncluded"])
                    for release, value in data.items():
                        self.assertEqual(archive.read(f"baselines/{release}/dist/zugumi.js"), value)
                    for catalogue, checksum in catalogues.items():
                        self.assertEqual(hashlib.sha256(archive.read(catalogue)).hexdigest(), checksum)
                    guide = archive.read("HANDOFF.md").decode()
                    self.assertIn("--previous-dist baselines/rc31/dist", guide)
                    self.assertIn("--comparison-dist baselines/rc31/dist", guide)
                    self.assertIn("--rc30-regression-dist baselines/rc30/dist", guide)
                    self.assertIn("--regression-dist baselines/rc29/dist", guide)
                    self.assertIn("scripts/reproduce_rc32.py", guide)
                    self.assertIn("not new RC32 improvements over RC31", guide)

    def test_rc32_omitted_rc30_control_is_explicit_and_does_not_invent_archive_entries(self):
        catalogues = self.rc31_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.32"}))
        self.commit("Prepare RC32 without bundled regression builds")
        with patch.object(handoff, "RC31_CATALOGUE_SHA256", catalogues):
            self.package()
        with ZipFile(self.artifacts("0.1.0-rc.32")[1]) as archive:
            record = json.loads(archive.read("HANDOFF.json"))
            self.assertFalse(record["rc30RegressionDistributionIncluded"])
            self.assertEqual(record["rc30RegressionBaseline"]["coreSHA256"], handoff.RC30_CORE_SHA256)
            self.assertFalse(any(name.startswith("baselines/rc30/") for name in archive.namelist()))
            self.assertIn(b"RC30 regression distribution is not included", archive.read("HANDOFF.md"))

    def test_rc32_rejects_swapped_rc30_and_rc31_roles_before_replacing_a_delivery(self):
        wrong = self.baseline_distribution("wrong-rc30-control", b"fixture RC31 release")
        catalogues = self.rc31_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.32"}))
        self.commit("Prepare RC32")
        self.output.mkdir()
        for path in self.artifacts("0.1.0-rc.32"):
            path.write_bytes(b"previous delivery")
        with patch.object(handoff, "RC31_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "RC30 regression.*pinned RC30 core"):
                self.package(rc30_regression_dist=wrong)
        self.assertEqual([path.read_bytes() for path in self.artifacts("0.1.0-rc.32")], [b"previous delivery"] * 2)

    def test_rc32_requires_unchanged_rc31_catalogue_measurements(self):
        catalogues = self.rc31_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.32"}))
        name = next(iter(catalogues))
        record = json.loads((self.repo / name).read_text())
        record["cases"][0]["minPt"] = 12
        self.write(name, json.dumps(record))
        self.commit("Changed RC31 historical measurement")
        with patch.object(handoff, "RC31_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "comparison catalogue differs"):
                self.package()
        self.assertFalse(self.output.exists())

    def test_rc32_rc30_control_mutation_preserves_previous_deliveries(self):
        data = b"fixture stable RC30 core"
        directory = self.baseline_distribution("rc30-changing", data)
        catalogues = self.rc31_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.32"}))
        self.commit("Prepare RC32")
        self.output.mkdir()
        for path in self.artifacts("0.1.0-rc.32"):
            path.write_bytes(b"previous delivery")
        create = handoff.create_bundle

        def changed(*args, **kwargs):
            (directory / "zugumi.js").write_bytes(b"mutated after validation")
            return create(*args, **kwargs)

        with patch.object(handoff, "RC30_CORE_SHA256", hashlib.sha256(data).hexdigest()), \
             patch.object(handoff, "RC31_CATALOGUE_SHA256", catalogues), \
             patch.object(handoff, "create_bundle", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "Input changed while packaging: baselines/rc30"):
                self.package(rc30_regression_dist=directory)
        self.assertEqual([path.read_bytes() for path in self.artifacts("0.1.0-rc.32")], [b"previous delivery"] * 2)

    def test_other_releases_cannot_accept_an_unpinned_rc30_regression_distribution(self):
        directory = self.baseline_distribution("unrequested-rc30", b"fixture RC30")
        with self.assertRaisesRegex(ValueError, "No RC30 regression distribution is pinned"):
            self.package(rc30_regression_dist=directory)
        self.assertFalse(self.output.exists())

    def test_rc33_retains_five_baseline_roles_and_exact_final_rc32_catalogues(self):
        releases = ("rc27", "rc29", "rc30", "rc31", "rc32")
        data = {release: f"fixture exact {release} core".encode() for release in releases}
        directories = {release: self.baseline_distribution(release, value) for release, value in data.items()}
        hashes = {release: hashlib.sha256(value).hexdigest() for release, value in data.items()}
        catalogues = self.rc32_catalogues(hashes["rc32"])
        self.write("package.json", json.dumps({"version": "0.1.0-rc.33"}))
        self.write("evidence/rc33/acceptance.json", '{"completeAcceptance":true}')
        self.write("evidence/rc32/report.json", '{"historical":true}')
        self.write("evidence/rc32/acceptance-1/development-chromium.json", '{"failedAttempt":true}')
        self.commit("Prepare RC33 with distinct historical regression builds")
        with patch.object(handoff, "RC27_CORE_SHA256", hashes["rc27"]), \
             patch.object(handoff, "RC29_CORE_SHA256", hashes["rc29"]), \
             patch.object(handoff, "RC30_CORE_SHA256", hashes["rc30"]), \
             patch.object(handoff, "RC31_CORE_SHA256", hashes["rc31"]), \
             patch.object(handoff, "RC32_CORE_SHA256", hashes["rc32"]), \
             patch.object(handoff, "RC32_CATALOGUE_SHA256", catalogues):
            result = self.package(previous_dist=directories["rc27"], comparison_dist=directories["rc32"],
                regression_dist=directories["rc29"], rc30_regression_dist=directories["rc30"],
                rc31_regression_dist=directories["rc31"])
        self.assertEqual(result["baseline"]["commit"], self.baseline)
        for path in self.artifacts("0.1.0-rc.33"):
            with ZipFile(path) as archive:
                self.assert_checksums(archive)
                name = "HANDOFF.json" if path.name.endswith("compact-source.zip") else "MANIFEST.json"
                record = json.loads(archive.read(name))
                for key, release in (("baseline", "rc27"), ("comparisonBaseline", "rc32"),
                                     ("regressionBaseline", "rc29"), ("rc30RegressionBaseline", "rc30"),
                                     ("rc31RegressionBaseline", "rc31")):
                    self.assertEqual(record[key]["version"], "0.1.0-" + release.replace("rc", "rc."))
                    self.assertEqual(record[key]["coreSHA256"], hashes[release])
                    if key != "baseline":
                        self.assertEqual(record[key]["runner"], "scripts/reproduce_rc33.py")
                self.assertEqual(record["comparisonBaseline"]["catalogueSHA256"], catalogues)
                self.assertEqual(record["rc31RegressionBaseline"]["role"], "historical-regression")
                self.assertEqual(record["rc31RegressionBaseline"]["stages"], ["sequence-caption-space", "er-branch-fit"])
                if name == "HANDOFF.json":
                    for flag in ("previous", "comparison", "regression", "rc30Regression", "rc31Regression"):
                        self.assertTrue(record[flag + "DistributionIncluded"])
                    for release, value in data.items():
                        self.assertEqual(archive.read(f"baselines/{release}/dist/zugumi.js"), value)
                    for catalogue, checksum in catalogues.items():
                        self.assertEqual(hashlib.sha256(archive.read(catalogue)).hexdigest(), checksum)
                    self.assertNotIn("evidence/rc32/report.json", archive.namelist())
                    self.assertNotIn("evidence/rc32/acceptance-1/development-chromium.json", archive.namelist())
                    guide = archive.read("HANDOFF.md").decode()
                    for option, release in (("previous", "rc32"), ("comparison", "rc32"),
                                            ("regression", "rc29"), ("rc30-regression", "rc30"),
                                            ("rc31-regression", "rc31")):
                        self.assertIn(f"--{option}-dist baselines/{release}/dist", guide)
                    self.assertIn("scripts/reproduce_rc33.py", guide)
                    self.assertIn("not new RC33 improvements over RC32", guide)

    def test_rc33_omitted_rc31_control_is_explicit_without_inventing_archive_entries(self):
        catalogues = self.rc32_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.33"}))
        self.commit("Prepare RC33 without bundled regression builds")
        with patch.object(handoff, "RC32_CATALOGUE_SHA256", catalogues):
            self.package()
        with ZipFile(self.artifacts("0.1.0-rc.33")[1]) as archive:
            record = json.loads(archive.read("HANDOFF.json"))
            self.assertFalse(record["rc31RegressionDistributionIncluded"])
            self.assertEqual(record["rc31RegressionBaseline"]["coreSHA256"], handoff.RC31_CORE_SHA256)
            self.assertFalse(any(name.startswith("baselines/rc31/") for name in archive.namelist()))
            self.assertIn(b"RC31 regression distribution is not included", archive.read("HANDOFF.md"))

    def test_rc33_rejects_swapped_previous_and_regression_builds_before_replacing_deliveries(self):
        wrong = self.baseline_distribution("wrong-previous-or-control", b"fixture another release core")
        catalogues = self.rc32_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.33"}))
        self.commit("Prepare RC33")
        self.output.mkdir()
        for path in self.artifacts("0.1.0-rc.33"):
            path.write_bytes(b"previous delivery")
        for parameter, expected in (("rc31_regression_dist", "RC31 regression.*pinned RC31 core"),
                                    ("comparison_dist", "comparison.*pinned RC32 core")):
            with self.subTest(parameter=parameter), patch.object(handoff, "RC32_CATALOGUE_SHA256", catalogues):
                with self.assertRaisesRegex(ValueError, expected):
                    self.package(**{parameter: wrong})
        self.assertEqual([path.read_bytes() for path in self.artifacts("0.1.0-rc.33")], [b"previous delivery"] * 2)

    def test_rc33_requires_original_committed_rc32_catalogues_without_a_comparison_dist(self):
        catalogues = self.rc32_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.33"}))
        name = next(iter(catalogues))
        record = json.loads((self.repo / name).read_text())
        record["cases"][0]["minPt"] = 12
        self.write(name, json.dumps(record))
        self.commit("Changed RC32 historical measurement")
        with patch.object(handoff, "RC32_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "comparison catalogue differs"):
                self.package()
        self.assertFalse(self.output.exists())
        (self.repo / name).unlink()
        self.commit("Missing RC32 comparison input")
        with patch.object(handoff, "RC32_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "missing required handoff files"):
                self.package()

    def test_rc33_rc31_control_mutation_preserves_previous_deliveries(self):
        data = b"fixture stable RC31 regression core"
        directory = self.baseline_distribution("rc31-changing", data)
        catalogues = self.rc32_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.33"}))
        self.commit("Prepare RC33")
        self.output.mkdir()
        for path in self.artifacts("0.1.0-rc.33"):
            path.write_bytes(b"previous delivery")
        create = handoff.create_bundle

        def changed(*args, **kwargs):
            (directory / "zugumi.js").write_bytes(b"mutated after validation")
            return create(*args, **kwargs)

        with patch.object(handoff, "RC31_CORE_SHA256", hashlib.sha256(data).hexdigest()), \
             patch.object(handoff, "RC32_CATALOGUE_SHA256", catalogues), \
             patch.object(handoff, "create_bundle", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "Input changed while packaging: baselines/rc31"):
                self.package(rc31_regression_dist=directory)
        self.assertEqual([path.read_bytes() for path in self.artifacts("0.1.0-rc.33")], [b"previous delivery"] * 2)
        self.assertEqual(set(self.output.iterdir()), set(self.artifacts("0.1.0-rc.33")))

    def test_other_releases_cannot_accept_an_unpinned_rc31_regression_distribution(self):
        directory = self.baseline_distribution("unrequested-rc31", b"fixture RC31")
        with self.assertRaisesRegex(ValueError, "No RC31 regression distribution is pinned"):
            self.package(rc31_regression_dist=directory)
        self.assertFalse(self.output.exists())

    def test_rc34_pins_and_stage_roles_match_the_acceptance_runner(self):
        import reproduce_rc34 as runner

        comparison = handoff.comparison_baseline_for(runner.VERSION)
        self.assertEqual(comparison["version"], runner.BASELINE_VERSION)
        self.assertEqual(comparison["coreSHA256"], runner.BASELINE_CORE)
        self.assertEqual(comparison["catalogueSHA256"], {
            f"evidence/rc33/acceptance-2/development-{engine}.json": checksum
            for engine, checksum in runner.CATALOGUE_SHA256.items()
        })
        for baseline in (handoff.regression_baseline_for(runner.VERSION),
                         handoff.rc30_regression_baseline_for(runner.VERSION),
                         handoff.rc31_regression_baseline_for(runner.VERSION),
                         handoff.rc32_regression_baseline_for(runner.VERSION)):
            release = baseline["release"]
            self.assertEqual(baseline["coreSHA256"], runner.HISTORICAL_CORES[release])
            self.assertEqual(baseline["stages"], [
                name for name, _, role in runner.FOCUSED_STAGES if role == release
            ])
            self.assertEqual(baseline["runner"], "scripts/reproduce_rc34.py")

    def test_rc34_retains_six_baseline_roles_and_exact_final_rc33_catalogues(self):
        releases = ("rc27", "rc29", "rc30", "rc31", "rc32", "rc33")
        data = {release: f"fixture exact {release} core".encode() for release in releases}
        directories = {release: self.baseline_distribution(release, value) for release, value in data.items()}
        hashes = {release: hashlib.sha256(value).hexdigest() for release, value in data.items()}
        catalogues = self.rc33_catalogues(hashes["rc33"])
        self.write("package.json", json.dumps({"version": "0.1.0-rc.34"}))
        self.write("evidence/rc34/acceptance.json", '{"completeAcceptance":true}')
        omitted = ("evidence/rc33/report.json", "evidence/rc33/acceptance-1/development-chromium.json")
        for name in omitted:
            self.write(name, '{"historical":true}')
        self.commit("Prepare RC34 with distinct historical regression builds")
        with ExitStack() as patches:
            for release, checksum in hashes.items():
                patches.enter_context(patch.object(handoff, release.upper() + "_CORE_SHA256", checksum))
            patches.enter_context(patch.object(handoff, "RC33_CATALOGUE_SHA256", catalogues))
            result = self.package(previous_dist=directories["rc27"], comparison_dist=directories["rc33"],
                regression_dist=directories["rc29"], rc30_regression_dist=directories["rc30"],
                rc31_regression_dist=directories["rc31"], rc32_regression_dist=directories["rc32"])
        self.assertEqual(result["baseline"]["commit"], self.baseline)
        for path in self.artifacts("0.1.0-rc.34"):
            with ZipFile(path) as archive:
                self.assert_checksums(archive)
                name = "HANDOFF.json" if path.name.endswith("compact-source.zip") else "MANIFEST.json"
                record = json.loads(archive.read(name))
                for key, release in (("baseline", "rc27"), ("comparisonBaseline", "rc33"),
                                     ("regressionBaseline", "rc29"), ("rc30RegressionBaseline", "rc30"),
                                     ("rc31RegressionBaseline", "rc31"), ("rc32RegressionBaseline", "rc32")):
                    self.assertEqual(record[key]["version"], "0.1.0-" + release.replace("rc", "rc."))
                    self.assertEqual(record[key]["coreSHA256"], hashes[release])
                    if key != "baseline":
                        self.assertEqual(record[key]["runner"], "scripts/reproduce_rc34.py")
                self.assertEqual(record["comparisonBaseline"]["catalogueSHA256"], catalogues)
                self.assertEqual(record["regressionBaseline"]["stages"], ["class-authored-titles", "native-provider-errors"])
                self.assertEqual(record["rc31RegressionBaseline"]["stages"], ["er-branch-fit"])
                self.assertEqual(record["rc32RegressionBaseline"]["stages"], ["er-four-table-fit", "er-cycle-fit"])
                if name == "HANDOFF.json":
                    for flag in ("previous", "comparison", "regression", "rc30Regression", "rc31Regression", "rc32Regression"):
                        self.assertTrue(record[flag + "DistributionIncluded"])
                    for release, value in data.items():
                        self.assertEqual(archive.read(f"baselines/{release}/dist/zugumi.js"), value)
                    for catalogue, checksum in catalogues.items():
                        self.assertEqual(hashlib.sha256(archive.read(catalogue)).hexdigest(), checksum)
                    self.assertTrue(set(omitted).isdisjoint(archive.namelist()))
                    guide = archive.read("HANDOFF.md").decode()
                    for option, release in (("previous", "rc33"), ("comparison", "rc33"),
                                            ("rc30-regression", "rc30"), ("rc31-regression", "rc31"),
                                            ("rc32-regression", "rc32")):
                        self.assertIn(f"--{option}-dist baselines/{release}/dist", guide)
                    self.assertIn("Pass `--rc29-regression-dist baselines/rc29/dist` to `scripts/reproduce_rc34.py`", guide)
                    self.assertIn("packager retains the older option name `--regression-dist baselines/rc29/dist`", guide)
                    self.assertNotIn("Pass `--regression-dist baselines/rc29/dist` to `scripts/reproduce_rc34.py`", guide)
                    self.assertIn("not new RC34 improvements over RC33", guide)

    def test_rc34_omitted_controls_are_explicit_without_inventing_archive_entries(self):
        catalogues = self.rc33_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.34"}))
        self.commit("Prepare RC34 without bundled regression builds")
        with patch.object(handoff, "RC33_CATALOGUE_SHA256", catalogues):
            self.package()
        with ZipFile(self.artifacts("0.1.0-rc.34")[1]) as archive:
            record = json.loads(archive.read("HANDOFF.json"))
            for flag in ("previous", "comparison", "regression", "rc30Regression", "rc31Regression", "rc32Regression"):
                self.assertFalse(record[flag + "DistributionIncluded"])
            self.assertFalse(any(name.startswith("baselines/") for name in archive.namelist()))
            guide = archive.read("HANDOFF.md").decode()
            for release in ("RC29", "RC30", "RC31", "RC32"):
                self.assertIn(release + " regression distribution is not included", guide)
            self.assertIn("final RC33 comparison distribution is not included", guide)

    def test_rc34_rejects_swapped_baselines_before_replacing_deliveries(self):
        wrong = self.baseline_distribution("wrong-baseline", b"fixture another release core")
        catalogues = self.rc33_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.34"}))
        self.commit("Prepare RC34")
        self.output.mkdir()
        for path in self.artifacts("0.1.0-rc.34"):
            path.write_bytes(b"previous delivery")
        for parameter, release in (("comparison_dist", "RC33"), ("regression_dist", "RC29"),
                                   ("rc30_regression_dist", "RC30"), ("rc31_regression_dist", "RC31"),
                                   ("rc32_regression_dist", "RC32")):
            with self.subTest(parameter=parameter), patch.object(handoff, "RC33_CATALOGUE_SHA256", catalogues):
                with self.assertRaisesRegex(ValueError, "pinned " + release + " core"):
                    self.package(**{parameter: wrong})
        self.assertEqual([path.read_bytes() for path in self.artifacts("0.1.0-rc.34")], [b"previous delivery"] * 2)

    def test_rc34_requires_original_rc33_catalogues_even_without_a_comparison_dist(self):
        catalogues = self.rc33_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.34"}))
        name = next(iter(catalogues))
        record = json.loads((self.repo / name).read_text())
        record["cases"][0]["minPt"] = 12
        self.write(name, json.dumps(record))
        self.commit("Changed RC33 historical measurement")
        with patch.object(handoff, "RC33_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "comparison catalogue differs"):
                self.package()
        self.assertFalse(self.output.exists())
        (self.repo / name).unlink()
        self.commit("Missing RC33 comparison input")
        with patch.object(handoff, "RC33_CATALOGUE_SHA256", catalogues):
            with self.assertRaisesRegex(ValueError, "missing required handoff files"):
                self.package()

    def test_rc34_rc32_control_mutation_preserves_previous_deliveries(self):
        data = b"fixture stable RC32 regression core"
        directory = self.baseline_distribution("rc32-changing", data)
        catalogues = self.rc33_catalogues()
        self.write("package.json", json.dumps({"version": "0.1.0-rc.34"}))
        self.commit("Prepare RC34")
        self.output.mkdir()
        for path in self.artifacts("0.1.0-rc.34"):
            path.write_bytes(b"previous delivery")
        create = handoff.create_bundle

        def changed(*args, **kwargs):
            (directory / "zugumi.js").write_bytes(b"mutated after validation")
            return create(*args, **kwargs)

        with patch.object(handoff, "RC32_CORE_SHA256", hashlib.sha256(data).hexdigest()), \
             patch.object(handoff, "RC33_CATALOGUE_SHA256", catalogues), \
             patch.object(handoff, "create_bundle", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "Input changed while packaging: baselines/rc32"):
                self.package(rc32_regression_dist=directory)
        self.assertEqual([path.read_bytes() for path in self.artifacts("0.1.0-rc.34")], [b"previous delivery"] * 2)
        self.assertEqual(set(self.output.iterdir()), set(self.artifacts("0.1.0-rc.34")))

    def test_other_releases_cannot_accept_an_unpinned_rc32_regression_distribution(self):
        directory = self.baseline_distribution("unrequested-rc32", b"fixture RC32")
        with self.assertRaisesRegex(ValueError, "No RC32 regression distribution is pinned"):
            self.package(rc32_regression_dist=directory)
        self.assertFalse(self.output.exists())

    def test_baseline_mutation_after_validation_keeps_previous_deliveries_and_removes_staging(self):
        for parameter, release, constant in [
            ("previous_dist", "rc27", "RC27_CORE_SHA256"),
            ("comparison_dist", "rc28", "RC28_MIT_CORE_SHA256"),
        ]:
            with self.subTest(parameter=parameter):
                data = f"fixture {release} core".encode()
                directory = self.baseline_distribution(release + "-changing", data)
                self.output.mkdir(exist_ok=True)
                for path in self.artifacts():
                    path.write_bytes(b"previous delivery")
                create = handoff.create_bundle

                def changed(*args, **kwargs):
                    (directory / "zugumi.js").write_bytes(b"mutated after validation")
                    return create(*args, **kwargs)

                with patch.object(handoff, constant, hashlib.sha256(data).hexdigest()), patch.object(handoff, "create_bundle", side_effect=changed):
                    with self.assertRaisesRegex(ValueError, f"Input changed while packaging: baselines/{release}"):
                        self.package(**{parameter: directory})
                self.assertEqual([path.read_bytes() for path in self.artifacts()], [b"previous delivery"] * 2)
                self.assertEqual(set(self.output.iterdir()), set(self.artifacts()))

    def test_linked_worktree_cannot_write_archives_into_shared_git_metadata(self):
        worktree = self.root / "linked-worktree"
        self.git("worktree", "add", "--detach", str(worktree))
        with self.assertRaisesRegex(ValueError, "outside the source repository"):
            handoff.create_handoff(
                self.repo / ".git/deliveries", repository=worktree, baseline_commit=self.baseline
            )
        self.assertFalse((self.repo / ".git/deliveries").exists())

    def test_failed_second_install_restores_both_previous_deliveries(self):
        self.output.mkdir()
        for path in self.artifacts():
            path.write_bytes(b"previous delivery")
        replace = os.replace
        failed = False

        def controlled(source, destination):
            nonlocal failed
            if str(destination).endswith("compact-source.zip") and not failed:
                failed = True
                raise OSError("controlled second archive installation failure")
            return replace(source, destination)

        with patch.object(handoff.os, "replace", side_effect=controlled):
            with self.assertRaisesRegex(OSError, "controlled second archive"):
                self.package()
        self.assertTrue(failed)
        self.assertEqual([path.read_bytes() for path in self.artifacts()], [b"previous delivery"] * 2)
        self.assertEqual(set(self.output.iterdir()), set(self.artifacts()))

    def test_recovery_failure_retains_the_previous_bytes_and_reports_their_location(self):
        self.output.mkdir()
        for path in self.artifacts():
            path.write_bytes(b"previous delivery")
        replace = os.replace
        calls = 0

        def controlled(source, destination):
            nonlocal calls
            calls += 1
            if calls > 1:
                raise OSError("persistent replacement failure")
            return replace(source, destination)

        with patch.object(handoff.os, "replace", side_effect=controlled):
            with self.assertRaises(handoff.ArchiveRecoveryError) as raised:
                self.package()
        recovery = list(self.output.glob(".zugumi-handoff-*"))
        self.assertEqual(len(recovery), 1)
        self.assertIn(str(recovery[0]), str(raised.exception))
        for path in self.artifacts():
            self.assertEqual((recovery[0] / (path.name + ".previous")).read_bytes(), b"previous delivery")

    def test_compact_symlinks_are_refused_before_a_misleading_checksum_guide_is_created(self):
        (self.repo / "docs/license.link").symlink_to("../LICENSE")
        self.commit("Add unsupported symbolic link")
        with self.assertRaisesRegex(ValueError, "symlinks"):
            self.package()
        self.assertFalse(self.output.exists())

    def test_concurrent_commit_prevents_publication(self):
        create = handoff.write_archive
        changed = False

        def controlled(*args, **kwargs):
            nonlocal changed
            result = create(*args, **kwargs)
            if not changed:
                changed = True
                self.write("src/index.ts", "externally committed during packaging\n")
                self.commit("Concurrent external work")
            return result

        with patch.object(handoff, "write_archive", side_effect=controlled):
            with self.assertRaisesRegex(ValueError, "changed during packaging"):
                self.package()
        self.assertFalse(any(path.exists() for path in self.artifacts()))


if __name__ == "__main__":
    unittest.main()
