"""The archive entry must prove the release it links, using only extracted files."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from inspect_kit_entry import paper_catalogue, validate_paper_catalogue, validate_start_here_links


class KitPaperCatalogueTest(unittest.TestCase):
    def project(self, root, revision=15):
        project = Path(root) / "zugumi"
        project.mkdir()
        (project / "package.json").write_text(json.dumps({"version": f"0.1.0-rc.{revision}"}))
        for folder, id_ in (("paper-cases", "old-flow"),
                            ("readability-cases", "class-readable"),
                            ("chart-cases", "xy-data"),
                            ("system-design", "request-path"),
                            ("quality-cases", "japanese-review-labels"),
                            ("routing-readability-cases", "return-TB")):
            directory = project / "fixtures" / folder
            directory.mkdir(parents=True)
            (directory / "manifest.json").write_text(json.dumps({"cases": [{"id": id_, "anchors": [id_]}]}))
            (directory / (id_ + ".mmd")).write_text(id_)
        return project

    def test_rc15_uses_both_current_manifests_in_print_order(self):
        with TemporaryDirectory() as root:
            project = self.project(root)
            rows = paper_catalogue(project, project / "evidence/rc15/index.html")
            self.assertEqual([row["id"] for row in rows], ["class-readable", "xy-data"])
            validate_paper_catalogue({"class-readable": {}, "xy-data": {}}, rows,
                                     ["class-readable", "xy-data"])

    def test_rc14_still_uses_its_paper_manuscripts(self):
        with TemporaryDirectory() as root:
            project = self.project(root, 14)
            rows = paper_catalogue(project, project / "evidence/rc14/index.html")
            self.assertEqual([row["id"] for row in rows], ["old-flow"])

    def test_rc16_starts_with_reported_sources_then_new_routing_cases(self):
        with TemporaryDirectory() as root:
            project = self.project(root, 16)
            rows = paper_catalogue(project, project / "evidence/rc16/index.html")
            self.assertEqual([row["id"] for row in rows],
                             ["request-path", "japanese-review-labels", "return-TB"])
            folder = project / "fixtures/system-design"
            (folder / "manifest.json").write_text(json.dumps({"cases":[{"id":"another","anchors":["x"]}]}))
            with self.assertRaisesRegex(AssertionError, "required source"):
                paper_catalogue(project, project / "evidence/rc16/index.html")

    def test_rc17_uses_seven_comparisons_then_three_new_manifests(self):
        with TemporaryDirectory() as root:
            project = self.project(root, 17)
            groups = [("routing-readability-cases", ["route-self-loops", "route-fold-lr"]),
                      ("readability-cases", ["sequence-readable-twelve-limit"]),
                      ("paper-cases", ["state-review-lr-preserve", "state-inventory-rl-preserve"]),
                      ("japanese-wrap-cases", ["word-case"]),
                      ("self-loop-cases", ["loop-case"]),
                      ("native-refinement-cases", ["native-case"])]
            for folder, ids in groups:
                directory = project / "fixtures" / folder
                directory.mkdir(parents=True, exist_ok=True)
                (directory / "manifest.json").write_text(json.dumps({"cases": [{"id": id_, "anchors": [id_]} for id_ in ids]}))
                for id_ in ids: (directory / (id_ + ".mmd")).write_text(id_)
            rows = paper_catalogue(project, project / "evidence/rc17/index.html")
            self.assertEqual([r["id"] for r in rows],
                             ["route-self-loops", "route-fold-lr", "sequence-readable-twelve-limit",
                              "state-review-lr-preserve", "state-inventory-rl-preserve", "request-path",
                              "japanese-review-labels", "word-case", "loop-case", "native-case"])

    def test_rc18_uses_current_native_cases_and_deduplicates_featured_c4(self):
        with TemporaryDirectory() as root:
            project = self.project(root, 18)
            groups = [("paper-cases", ["state-review-lr-preserve", "er-audit-lr-preserve", "er-fulfillment-lr-preserve"]),
                      ("native-refinement-cases", ["native-twelve-fragments"]),
                      ("state-refinement-cases", ["state-case"]),
                      ("er-refinement-cases", ["er-case"]),
                      ("sequence-refinement-cases", ["sequence-case"]),
                      ("c4-refinement-cases", ["c4-one-authored-caption", "c4-colour-with-auto-caption", "c4-safe-authored-caption", "c4-positional-colour"])]
            for folder, ids in groups:
                directory = project / "fixtures" / folder
                directory.mkdir(parents=True, exist_ok=True)
                (directory / "manifest.json").write_text(json.dumps({"cases": [{"id": id_, "anchors": [id_]} for id_ in ids]}))
                for id_ in ids: (directory / (id_ + ".mmd")).write_text(id_)
            rows = paper_catalogue(project, project / "evidence/rc18/index.html")
            self.assertEqual([r["id"] for r in rows],
                             ["state-review-lr-preserve", "er-audit-lr-preserve", "er-fulfillment-lr-preserve",
                              "native-twelve-fragments", "c4-colour-with-auto-caption", "request-path",
                              "japanese-review-labels", "state-case", "er-case", "sequence-case",
                              "c4-one-authored-caption", "c4-safe-authored-caption", "c4-positional-colour"])
            with self.assertRaisesRegex(AssertionError, "reader release"):
                paper_catalogue(project, project / "evidence/rc17/index.html")

    def test_rc19_uses_six_comparisons_then_new_manifests_without_repeating_featured_state(self):
        with TemporaryDirectory() as root:
            project = self.project(root, 19)
            groups = [("state-typography-cases", ["state-identifier-auto", "state-case"]),
                      ("state-refinement-cases", ["state-compact-identifiers"]),
                      ("sequence-refinement-cases", ["seq-self-six"]),
                      ("native-refinement-cases", ["native-twelve-fragments"]),
                      ("sequence-typography-cases", ["sequence-case"])]
            for folder, ids in groups:
                directory = project / "fixtures" / folder
                directory.mkdir(parents=True, exist_ok=True)
                (directory / "manifest.json").write_text(json.dumps({"cases": [{"id": id_, "anchors": [id_]} for id_ in ids]}))
                for id_ in ids: (directory / (id_ + ".mmd")).write_text(id_)
            rows = paper_catalogue(project, project / "evidence/rc19/index.html")
            expected = ["state-identifier-auto", "state-compact-identifiers", "seq-self-six",
                        "native-twelve-fragments", "request-path", "japanese-review-labels",
                        "state-case", "sequence-case"]
            self.assertEqual([row["id"] for row in rows], expected)
            validate_paper_catalogue(dict.fromkeys(expected, {}), rows, expected)
            with self.assertRaisesRegex(AssertionError, "reader release"):
                paper_catalogue(project, project / "evidence/rc18/index.html")
            manifest = project / "fixtures/state-typography-cases/manifest.json"
            data = json.loads(manifest.read_text())
            data["cases"].append(data["cases"][0])
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(AssertionError, "Duplicate source manifest ID"):
                paper_catalogue(project, project / "evidence/rc19/index.html")

    def test_current_entry_cannot_silently_open_the_previous_release(self):
        with TemporaryDirectory() as root:
            project = self.project(root)
            with self.assertRaisesRegex(AssertionError, "reader release"):
                paper_catalogue(project, project / "evidence/rc14/index.html")

    def test_rc20_uses_eight_baselines_and_every_new_state_and_sequence_source(self):
        with TemporaryDirectory() as root:
            project = self.project(root, 20)
            groups = [("state-refinement-cases", ["state-compact-identifiers"]),
                      ("state-typography-cases", ["state-identifier-rl", "state-identifier-auto"]),
                      ("sequence-typography-cases", ["seq-english-six-caption"]),
                      ("paper-cases", ["er-audit-lr-preserve", "er-fulfillment-lr-preserve"]),
                      ("state-identifier-fit-cases", ["state-one", "state-two", "state-later-addition"]),
                      ("sequence-caption-cases", ["sequence-one", "sequence-two"])]
            for folder, ids in groups:
                directory = project / "fixtures" / folder
                directory.mkdir(parents=True, exist_ok=True)
                (directory / "manifest.json").write_text(json.dumps({"cases": [{"id": id_, "anchors": [id_]} for id_ in ids]}))
                for id_ in ids: (directory / (id_ + ".mmd")).write_text(id_)
            reader = project / "evidence/rc20/index.html"
            rows = paper_catalogue(project, reader)
            expected = ["state-compact-identifiers", "state-identifier-rl", "state-identifier-auto",
                        "seq-english-six-caption", "er-audit-lr-preserve", "er-fulfillment-lr-preserve",
                        "request-path", "japanese-review-labels", "state-one", "state-two",
                        "state-later-addition", "sequence-one", "sequence-two"]
            self.assertEqual([row["id"] for row in rows], expected)
            validate_paper_catalogue(dict.fromkeys(expected, {}), rows, expected)
            with self.assertRaisesRegex(AssertionError, "reader release"):
                paper_catalogue(project, project / "evidence/rc19/index.html")
            (project / "fixtures/state-identifier-fit-cases/state-later-addition.mmd").unlink()
            with self.assertRaisesRegex(AssertionError, "Missing paper source"):
                paper_catalogue(project, reader)

    def test_rc21_uses_eight_comparisons_then_each_current_clearance_manifest(self):
        with TemporaryDirectory() as root:
            project = self.project(root, 21)
            groups = [("paper-cases", ["er-audit-lr-preserve", "er-fulfillment-lr-preserve"]),
                      ("sequence-caption-cases", ["seq-caption-critical-six", "seq-caption-authored-six"]),
                      ("state-refinement-cases", ["state-compact-identifiers"]),
                      ("state-identifier-fit-cases", ["state-fit-edge-lr"]),
                      ("state-marker-clearance-cases", ["state-clearance-one", "state-clearance-two"]),
                      ("er-paper-fit-cases", ["er-fit-one", "er-fit-two"]),
                      ("sequence-clearance-cases", ["sequence-clearance-one"])]
            for folder, ids in groups:
                directory = project / "fixtures" / folder
                directory.mkdir(parents=True, exist_ok=True)
                (directory / "manifest.json").write_text(json.dumps({"cases": [{"id": id_, "anchors": [id_]} for id_ in ids]}))
                for id_ in ids:
                    (directory / (id_ + ".mmd")).write_text(id_)
            reader = project / "evidence/rc21/index.html"
            expected = ["state-compact-identifiers", "state-fit-edge-lr", "er-audit-lr-preserve",
                        "er-fulfillment-lr-preserve", "seq-caption-critical-six", "seq-caption-authored-six",
                        "request-path", "japanese-review-labels", "state-clearance-one", "state-clearance-two",
                        "er-fit-one", "er-fit-two", "sequence-clearance-one"]
            rows = paper_catalogue(project, reader)
            self.assertEqual([row["id"] for row in rows], expected)
            validate_paper_catalogue(dict.fromkeys(expected, {}), rows, expected)
            with self.assertRaisesRegex(AssertionError, "reader release"):
                paper_catalogue(project, project / "evidence/rc20/index.html")
            directory = project / "fixtures/sequence-clearance-cases"
            manifest = json.loads((directory / "manifest.json").read_text())
            manifest["cases"].append({"id": "sequence-clearance-later", "anchors": ["later"]})
            (directory / "manifest.json").write_text(json.dumps(manifest))
            (directory / "sequence-clearance-later.mmd").write_text("later")
            self.assertEqual([row["id"] for row in paper_catalogue(project, reader)], expected + ["sequence-clearance-later"])
            (directory / "sequence-clearance-later.mmd").unlink()
            with self.assertRaisesRegex(AssertionError, "Missing paper source"):
                paper_catalogue(project, reader)

    def test_rc22_uses_the_eight_reported_er_sources_and_every_new_visibility_case(self):
        with TemporaryDirectory() as root:
            project = self.project(root, 22)
            reported = ["er-audit-lr-preserve", "er-fulfillment-lr-preserve", "er-fit-audit-rl",
                        "er-fit-fulfillment-rl", "er-fit-multiple-keys-lr", "er-fit-comments-lr",
                        "er-fit-styled-lr", "er-fit-unbroken-lr"]
            groups = [("paper-cases", reported[:2]),
                      ("er-paper-fit-cases", reported[2:] + ["not-featured-old-case"]),
                      ("er-visibility-cases", ["visible-first", "visible-second"])]
            for folder, ids in groups:
                directory = project / "fixtures" / folder
                directory.mkdir(parents=True, exist_ok=True)
                (directory / "manifest.json").write_text(json.dumps({"cases": [{"id": id_, "anchors": [id_]} for id_ in ids]}))
                for id_ in ids:
                    (directory / (id_ + ".mmd")).write_text(id_)
            reader = project / "evidence/rc22/index.html"
            expected = reported + ["visible-first", "visible-second"]
            rows = paper_catalogue(project, reader)
            self.assertEqual([row["id"] for row in rows], expected)
            validate_paper_catalogue(dict.fromkeys(expected, {}), rows, expected)
            with self.assertRaisesRegex(AssertionError, "reader release"):
                paper_catalogue(project, project / "evidence/rc21/index.html")
            directory = project / "fixtures/er-visibility-cases"
            manifest = json.loads((directory / "manifest.json").read_text())
            manifest["cases"].append({"id": "visible-later", "anchors": ["later"]})
            (directory / "manifest.json").write_text(json.dumps(manifest))
            (directory / "visible-later.mmd").write_text("later")
            self.assertEqual([row["id"] for row in paper_catalogue(project, reader)], expected + ["visible-later"])
            (directory / "visible-later.mmd").unlink()
            with self.assertRaisesRegex(AssertionError, "Missing paper source"):
                paper_catalogue(project, reader)

    def test_missing_manifest_or_source_and_duplicate_ids_are_rejected(self):
        for mutation in ("manifest", "source", "duplicate"):
            with self.subTest(mutation=mutation), TemporaryDirectory() as root:
                project = self.project(root)
                directory = project / "fixtures/chart-cases"
                if mutation == "manifest":
                    (directory / "manifest.json").unlink()
                elif mutation == "source":
                    (directory / "xy-data.mmd").unlink()
                else:
                    (directory / "manifest.json").write_text(json.dumps({"cases": [{"id": "class-readable", "anchors": ["x"]}]}))
                    (directory / "class-readable.mmd").write_text("x")
                with self.assertRaises((AssertionError, FileNotFoundError)):
                    paper_catalogue(project, project / "evidence/rc15/index.html")

    def test_missing_extra_reordered_and_duplicate_cards_are_rejected(self):
        wanted = [{"id": "a"}, {"id": "b"}]
        for docs, cards in (({"a": {}}, ["a"]),
                            ({"a": {}, "b": {}, "c": {}}, ["a", "b", "c"]),
                            ({"b": {}, "a": {}}, ["a", "b"]),
                            ({"a": {}, "b": {}}, ["b", "a"]),
                            ({"a": {}, "b": {}}, ["a", "b", "b"])):
            with self.subTest(docs=docs, cards=cards), self.assertRaises(AssertionError):
                validate_paper_catalogue(docs, wanted, cards)

    def test_start_here_links_resolve_inside_the_kit_including_reference_links(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "review").mkdir()
            (root / "OPEN.html").write_text("open")
            (root / "review/changes-since-rc18.patch").write_text("patch")
            (root / "START-HERE.md").write_text(
                "[Open](OPEN.html?paper=A5#diagram)\n[Diff][changes]\n"
                "[changes]: review/changes-since-rc18.patch\n"
                "[Section](#start)\n[Web](https://example.com/guide)\n"
            )
            self.assertEqual(set(validate_start_here_links(root)),
                             {"OPEN.html", "review/changes-since-rc18.patch", "START-HERE.md"})

    def test_start_here_rejects_the_missing_previous_patch_link(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "review").mkdir()
            (root / "review/changes-since-rc18.patch").write_text("current patch")
            (root / "START-HERE.md").write_text("[Diff](review/changes-since-rc17.patch)")
            with self.assertRaisesRegex(AssertionError, "Missing START-HERE target"):
                validate_start_here_links(root)

    def test_start_here_cannot_link_to_a_file_outside_the_expanded_kit(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            root = base / "kit"
            root.mkdir()
            (base / "outside.md").write_text("outside")
            (root / "START-HERE.md").write_text("[Outside](../outside.md)")
            with self.assertRaisesRegex(AssertionError, "outside kit"):
                validate_start_here_links(root)


if __name__ == "__main__":
    unittest.main()
