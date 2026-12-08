"""The next candidate must keep every historical stage and exact baseline."""

from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reproduce_rc39 as previous
import reproduce_rc40 as release


class ReleasePlanTests(unittest.TestCase):
    def plan(self):
        root = Path("/fictional-source")
        output = Path("/fictional-results")
        controls = {role: root / role for role in ("previous", *release.HISTORICAL_CORES)}
        current = list(release.stages(controls, output, release.ENGINES, root / "runtime.zip", root / release.CATALOGUE_PATH))
        inherited = {"previous": controls["rc38"], **{role: controls[role] for role in previous.HISTORICAL_CORES}}
        old = list(previous.stages(inherited, output, release.ENGINES, root / "runtime.zip", root / release.CATALOGUE_PATH))
        return controls, current, old

    def test_retains_all_sixty_six_stages_and_their_original_commands(self):
        controls, current, old = self.plan()
        self.assertEqual(len(old), 66)
        self.assertEqual(len(current), 76)
        self.assertEqual(len({stage.name for stage in current}), 76)
        self.assertEqual(len({stage.artifact for stage in current}), 76)
        by_name = {stage.name: stage for stage in current}
        for before in old:
            after = by_name[before.name]
            with self.subTest(stage=before.name):
                if before.name.startswith("catalogue-comparison-"):
                    expected = previous.replace_argument(before.command, "--before-version", previous.VERSION)
                    expected = previous.replace_argument(expected, "--after-version", release.VERSION)
                    expected = previous.replace_argument(expected, "--before-bundle", controls["previous"] / "zugumi.js")
                    self.assertEqual(after.command, expected)
                    self.assertEqual(after.baseline, "previous")
                else:
                    self.assertEqual(after.command, before.command)
                    self.assertEqual(after.baseline, "rc38" if before.baseline == "previous" else before.baseline)

    def test_catalogue_runs_once_for_each_engine(self):
        _, current, _ = self.plan()
        self.assertEqual([stage.name for stage in current if stage.name.startswith("catalogue-")],
                         ["catalogue-chromium", "catalogue-comparison-chromium", "catalogue-webkit", "catalogue-comparison-webkit"])

    def test_new_families_have_separate_source_bound_rc39_comparisons(self):
        controls, current, old = self.plan()
        new = [stage for stage in current if stage.name not in {item.name for item in old}]
        self.assertEqual({stage.name for stage in new},
            {f"{family}-{engine}" for family, _ in release.NEW_FOCUSED_STAGES for engine in release.ENGINES})
        for stage in new:
            self.assertEqual(stage.baseline, "previous")
            self.assertIn("--strict-environment", stage.command)
            self.assertEqual(stage.command[stage.command.index("--previous-dist") + 1], controls["previous"])

    def test_pins_all_ten_historical_inputs_and_the_latest_catalogues(self):
        self.assertEqual(set(release.HISTORICAL_CORES), {f"rc{n}" for n in range(29, 39)})
        self.assertEqual(release.HISTORICAL_CORES["rc38"], previous.BASELINE_CORE)
        self.assertEqual(release.BASELINE_VERSION, "0.1.0-rc.39")
        root = Path(__file__).resolve().parents[1]
        for engine, checksum in release.CATALOGUE_SHA256.items():
            path = root / release.CATALOGUE_PATH / f"development-{engine}.json"
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), checksum)

    def test_partial_engine_and_single_stage_cannot_request_full_acceptance(self):
        for extra in (("--browser", "chromium"), ("--only", "er-comment-density-chromium")):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                argv = ["reproduce_rc40.py", "--previous-dist", str(root / "rc39"),
                        "--runtime", str(root / "runtime.zip"), "--output", str(root / "results")]
                for role in release.HISTORICAL_CORES:
                    argv += ["--" + role + "-regression-dist", str(root / role)]
                with patch.object(sys, "argv", argv + list(extra)), patch.object(release, "run_frozen_acceptance", return_value=0) as run:
                    self.assertEqual(release.main(), 0)
                self.assertFalse(run.call_args.kwargs["full_requested"])
                self.assertLess(len(run.call_args.kwargs["selected"]), len(run.call_args.kwargs["required"]))

    def test_unknown_baseline_role_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown baseline"):
            release.stage_baseline("rc28", "candidate")

    def test_output_alias_cannot_write_acceptance_evidence_inside_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            alias = root / "source-alias"
            alias.symlink_to(release.ROOT, target_is_directory=True)
            argv = ["reproduce_rc40.py", "--previous-dist", str(root / "rc39"),
                    "--runtime", str(root / "runtime.zip"), "--output", str(alias / "evidence" / "fresh")]
            for role in release.HISTORICAL_CORES:
                argv += ["--" + role + "-regression-dist", str(root / role)]
            with patch.object(sys, "argv", argv), patch.object(release, "run_frozen_acceptance") as run:
                with self.assertRaisesRegex(ValueError, "outside the source checkout"):
                    release.main()
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
