"""Focused evidence must identify the committed producer and source bytes.

These are local identity controls. They execute neither browsers nor release
acceptance and do not contribute rendering observations.
"""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import verify_rc40_focus as reader
import run_rc40_focus as producer
import reproduce_rc40 as release
from verify_frozen_acceptance import expected_stages


class FocusPlanTests(unittest.TestCase):
    def test_complete_focus_adds_both_compound_key_stages_without_dropping_prior_families(self):
        prior = {"er-comment-density", "er-comment-branch", "sequence-same-row-headings",
                 "sequence-nested-keyword-tabs", "er-authored-width-limits", "sequence-scaled-clearance",
                 "er-horizontal-clearance", "sequence-keyword-tab-clearance", "sequence-self-label-variants",
                 "er-identifier-clearance", "er-unbroken-padding", "er-rank-width", "er-four-table-fit",
                 "er-plain-branch-width", "er-branch-fit", "sequence-critical-activation-clearance"}
        self.assertEqual(set(reader.FAMILIES), prior | {"er-compound-branch", "er-staggered-branch"})
        self.assertEqual(producer.FAMILIES, reader.FAMILIES)
        stages = expected_stages(Path("/source"), Path("/evidence"), release)
        selected = [stage for stage in stages if stage.name.rsplit("-", 1)[0] in reader.FAMILIES]
        self.assertEqual(len(stages), 86)
        self.assertEqual(len(selected), 36)
        self.assertFalse(any(stage.name.startswith("catalogue-") for stage in selected))

    def test_control_inventory_counts_both_compact_and_flow_transactions(self):
        cases = (
            ("sequence-critical-activation-clearance", {"directControls": [None] * 34, "directControlsCompact": [None] * 37},
             {"directControls": 34, "directControlsCompact": 37}),
            ("er-compound-branch", {"directControls": [None] * 28, "flowControls": [None] * 3},
             {"directControls": 28, "flowControls": 3}),
        )
        for family, data, expected in cases:
            with self.subTest(family=family):
                self.assertEqual(reader.control_counts(family, data), expected)
                for key in data:
                    with self.assertRaisesRegex(ValueError, "missing or unvalidated"):
                        reader.control_counts(family, {name: value for name, value in data.items() if name != key})
                with self.assertRaisesRegex(ValueError, "missing or unvalidated"):
                    reader.control_counts(family, data | {"unverifiedControls": []})

    def test_focus_cli_binds_the_explicit_pre_a5_dist_without_requesting_release_acceptance(self):
        for extra, count in (([], 36), (["--stage", "er-compound-branch-chromium"], 1)):
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                argv = ["run_rc40_focus.py", "--source", str(ROOT)]
                for option in ("assets", "reference", "checkpoint", "pre-a5", "runtime", "output"):
                    argv += ["--" + option, str(root / option)]
                with patch.object(sys, "argv", argv + extra), \
                        patch("frozen_acceptance.run_frozen_acceptance", return_value=0) as run:
                    self.assertEqual(producer.main(), 0)
                options = run.call_args.kwargs
                self.assertFalse(options["full_requested"])
                self.assertEqual(len(options["required"]), 86)
                self.assertEqual(len(options["selected"]), count)
                target = next(stage for stage in options["selected"] if stage.name == "er-compound-branch-chromium")
                self.assertEqual(target.command[target.command.index("--previous-dist") + 1], root / "pre-a5")


class FocusProducerIdentityTests(unittest.TestCase):
    def fixture(self):
        identities = {reader.FOCUS_RUNNER: "a" * 64, "focusRunner": "a" * 64,
                      "scripts/frozen_acceptance.py": "b" * 64}
        receipt = dict(runnerSHA256=identities["focusRunner"],
                       executorSHA256=identities["scripts/frozen_acceptance.py"])
        return receipt, identities

    def test_current_producer_and_executor_match_the_committed_inputs(self):
        receipt, identities = self.fixture()
        reader.producer_identity(receipt, identities)

    def test_stale_wrapper_cannot_match_only_its_own_recorded_identity(self):
        receipt, identities = self.fixture()
        identities["focusRunner"] = "c" * 64
        receipt["runnerSHA256"] = "c" * 64
        with self.assertRaisesRegex(ValueError, "maintained"):
            reader.producer_identity(receipt, identities)

    def test_omitted_or_malformed_producer_inputs_are_rejected(self):
        for field in (reader.FOCUS_RUNNER, "focusRunner", "scripts/frozen_acceptance.py"):
            for value in (None, "", "not-a-sha256"):
                with self.subTest(field=field, value=value):
                    receipt, identities = self.fixture()
                    identities[field] = value
                    if field == "focusRunner":
                        receipt["runnerSHA256"] = value
                    if field == "scripts/frozen_acceptance.py":
                        receipt["executorSHA256"] = value
                    with self.assertRaises(ValueError):
                        reader.producer_identity(receipt, identities)

    def test_receipt_cannot_name_another_producer_or_executor(self):
        for field in ("runnerSHA256", "executorSHA256"):
            receipt, identities = self.fixture()
            receipt[field] = "c" * 64
            with self.subTest(field=field), self.assertRaises(ValueError):
                reader.producer_identity(receipt, identities)


class FocusCommittedSourceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="zugumi-focused-source-")
        self.addCleanup(temporary.cleanup)
        self.source = Path(temporary.name)
        self.input = self.source / "renderer.ts"
        self.input.write_text("// Fictional committed source identity control.\n")
        self.command("init", "-q")
        self.command("add", "renderer.ts")
        self.command("-c", "user.name=Zugumi identity test", "-c", "user.email=test@example.invalid",
                     "commit", "-q", "-m", "Create fictional identity input")
        self.head = self.command("rev-parse", "HEAD").strip()

    def command(self, *arguments):
        return subprocess.check_output(["git", "-C", str(self.source), *arguments], text=True)

    def verify(self, **extra):
        return reader.committed_source(self.source, {"renderer.ts": self.input, **extra}, self.head)

    def test_exact_committed_source_passes(self):
        self.assertEqual(self.verify(), self.head)

    def test_changes_hidden_from_git_diff_still_fail_blob_identity(self):
        self.command("update-index", "--skip-worktree", "renderer.ts")
        self.input.write_text("// Different source bytes hidden by the index flag.\n")
        self.assertEqual(self.command("diff", "HEAD", "--"), "")
        with self.assertRaisesRegex(ValueError, "differs from its commit"):
            self.verify()

    def test_uncommitted_new_input_cannot_borrow_the_current_head(self):
        extra = self.source / "measurement.py"
        extra.write_text("# Fictional uncommitted measurement input.\n")
        with self.assertRaisesRegex(ValueError, "not a committed regular file"):
            self.verify(**{"measurement.py": extra})


if __name__ == "__main__":
    unittest.main()
