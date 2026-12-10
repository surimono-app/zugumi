"""Implementation evidence must not silently become release acceptance."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reproduce_rc40 as release
import run_rc40_focus as focus
import verify_rc40_focus as reader


class FocusPlanTests(unittest.TestCase):
    def test_focus_retains_related_historical_checks_without_catalogue_execution(self):
        roots = {role: Path("/inputs") / role for role in ("previous", *release.HISTORICAL_CORES, *release.ADDITIONAL_BASELINES)}
        plan = list(release.stages(roots, Path("/results"), release.ENGINES,
                                  Path("/runtime.zip"), Path("/catalogue")))
        selected = [stage for stage in plan if stage.name.rsplit("-", 1)[0] in focus.FAMILIES]
        self.assertEqual(len(plan), 86)
        self.assertEqual(len(selected), 36)
        self.assertEqual(focus.FAMILIES, reader.FAMILIES)
        self.assertFalse(any(stage.name.startswith("catalogue-") for stage in selected))
        for engine in release.ENGINES:
            self.assertIn("er-rank-width-" + engine, {stage.name for stage in selected})
            self.assertIn("er-four-table-fit-" + engine, {stage.name for stage in selected})
            old = next(stage for stage in selected if stage.name == "er-four-table-fit-" + engine)
            self.assertEqual(old.baseline, "rc32")

    def test_whole_focus_and_one_stage_never_request_complete_acceptance(self):
        for extra in ([], ["--stage", "er-rank-width-chromium"]):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                argv = ["run_rc40_focus.py", "--source", str(ROOT), "--assets", str(root / "assets"),
                        "--reference", str(root / "rc39"), "--checkpoint", str(root / "rc40-checkpoint"), "--runtime", str(root / "runtime.zip"),
                        "--pre-a5", str(root / "rc40-pre-a5"),
                        "--output", str(root / "results"), *extra]
                with patch.object(sys, "argv", argv), patch("frozen_acceptance.run_frozen_acceptance", return_value=0) as run:
                    self.assertEqual(focus.main(), 0)
                self.assertIs(run.call_args.kwargs["full_requested"], False)
                self.assertEqual(len(run.call_args.kwargs["required"]), 86)
                self.assertEqual(len(run.call_args.kwargs["selected"]), 1 if extra else 36)

    def test_joint_controls_must_be_counted_and_unvalidated_collections_are_rejected(self):
        data = {"directControls": dict.fromkeys(range(25)), "jointDirectControls": dict.fromkeys(range(50))}
        self.assertEqual(reader.control_counts("sequence-nested-keyword-tabs", data),
                         {"directControls": 25, "jointDirectControls": 50})
        for invalid in ({"directControls": data["directControls"]}, {**data, "unknownControls": {}}):
            with self.assertRaisesRegex(ValueError, "missing or unvalidated"):
                reader.control_counts("sequence-nested-keyword-tabs", invalid)

    def test_stale_external_wrapper_is_rejected_before_starting_focused_stages(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / "old-focus.py"
            wrapper.write_text("# Fictional earlier focus wrapper, not the maintained plan.\n")
            argv = ["run_rc40_focus.py", "--source", str(ROOT), "--assets", str(root / "assets"),
                    "--reference", str(root / "rc39"), "--checkpoint", str(root / "rc40-checkpoint"), "--runtime", str(root / "runtime.zip"),
                    "--pre-a5", str(root / "rc40-pre-a5"),
                    "--output", str(root / "results")]
            with patch.object(sys, "argv", argv), patch.object(focus, "__file__", str(wrapper)), \
                    patch("frozen_acceptance.run_frozen_acceptance") as run:
                with self.assertRaisesRegex(ValueError, "maintained source"):
                    focus.main()
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
