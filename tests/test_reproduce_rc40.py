"""The next candidate must keep every historical stage and exact baseline."""

from contextlib import redirect_stderr
from hashlib import sha256
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reproduce_rc39 as previous
import reproduce_rc40 as release
from rc40_feature_conditions import FEATURE_PRODUCERS
from rc40_feature_inputs import expected_inputs
from verify_frozen_acceptance import source_inputs


class ReleasePlanTests(unittest.TestCase):
    def plan(self):
        root = Path("/fictional-source")
        output = Path("/fictional-results")
        controls = {role: root / role for role in ("previous", *release.HISTORICAL_CORES, *release.ADDITIONAL_BASELINES)}
        current = list(release.stages(controls, output, release.ENGINES, root / "runtime.zip", root / release.CATALOGUE_PATH))
        inherited = {"previous": controls["rc38"], **{role: controls[role] for role in previous.HISTORICAL_CORES}}
        old = list(previous.stages(inherited, output, release.ENGINES, root / "runtime.zip", root / release.CATALOGUE_PATH))
        return controls, current, old

    def test_retains_all_sixty_six_stages_and_their_original_commands(self):
        controls, current, old = self.plan()
        self.assertEqual(len(old), 66)
        self.assertEqual(len(current), 86)
        self.assertEqual(len({stage.name for stage in current}), 86)
        self.assertEqual(len({stage.artifact for stage in current}), 86)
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

    def test_new_families_keep_their_accepted_or_checkpoint_comparison_roles(self):
        controls, current, old = self.plan()
        new = [stage for stage in current if stage.name not in {item.name for item in old}]
        self.assertEqual({stage.name for stage in new},
            {f"{family}-{engine}" for family, _ in release.NEW_FOCUSED_STAGES for engine in release.ENGINES})
        for stage in new:
            family = stage.name.rsplit("-", 1)[0]
            role = (release.PRE_A5_ROLE if family == "er-compound-branch" else
                    release.CHECKPOINT_ROLE if family in release.CHECKPOINT_FAMILIES else "previous")
            self.assertEqual(stage.baseline, role)
            self.assertIn("--strict-environment", stage.command)
            self.assertEqual(stage.command[stage.command.index("--previous-dist") + 1], controls[role])

    def test_pins_all_ten_historical_inputs_and_the_latest_catalogues(self):
        self.assertEqual(set(release.HISTORICAL_CORES), {f"rc{n}" for n in range(29, 39)})
        self.assertEqual(release.HISTORICAL_CORES["rc38"], previous.BASELINE_CORE)
        self.assertEqual(release.BASELINE_VERSION, "0.1.0-rc.39")
        root = Path(__file__).resolve().parents[1]
        for engine, checksum in release.CATALOGUE_SHA256.items():
            path = root / release.CATALOGUE_PATH / f"development-{engine}.json"
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), checksum)

    def test_every_focused_measurement_input_is_in_both_frozen_inventories(self):
        runner = release.source_input_paths()
        verifier = source_inputs(release.ROOT, release=release)
        self.assertEqual(runner, verifier)
        # Both runtime preflight and the independent verifier separately bind
        # package.json before adding this complete source inventory.
        frozen = {**runner, "package.json": release.ROOT / "package.json"}
        verified = {**verifier, "package.json": release.ROOT / "package.json"}
        for family in FEATURE_PRODUCERS:
            required = expected_inputs(family, frozen)
            with self.subTest(family=family, reader="runner"):
                self.assertLessEqual(required, set(frozen))
            with self.subTest(family=family, reader="independent verifier"):
                self.assertLessEqual(required, set(verified))
        javascript = {path.relative_to(release.ROOT).as_posix()
                      for path in (release.ROOT / "tests").rglob("*.js")}
        self.assertIn("tests/browser_er_visibility.js", javascript)
        self.assertEqual(set(runner) - set(previous.source_input_paths()), javascript)
        self.assertLessEqual(set(previous.source_input_paths()), set(runner))
        compound = {"scripts/er_compound_branch_receipts.py", "tests/inspect_er_compound_branch.py",
                    "tests/er_compound_branch_controls.py", "tests/browser_er_compound_branch.ts",
                    "tests/test_er_compound_branch_receipts.py", "fixtures/rc40-er-compound-branch/renamed-keys.mmd"}
        self.assertLessEqual(compound, set(runner))
        self.assertLessEqual(compound, set(verifier))

    def test_partial_engine_and_single_stage_cannot_request_full_acceptance(self):
        for extra in (("--browser", "chromium"), ("--only", "er-comment-density-chromium")):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                argv = ["reproduce_rc40.py", "--previous-dist", str(root / "rc39"),
                        "--checkpoint-dist", str(root / "rc40-checkpoint"),
                        "--pre-a5-dist", str(root / "rc40-pre-a5"),
                        "--runtime", str(root / "runtime.zip"), "--output", str(root / "results")]
                for role in release.HISTORICAL_CORES:
                    argv += ["--" + role + "-regression-dist", str(root / role)]
                with patch.object(sys, "argv", argv + list(extra)), patch.object(release, "run_frozen_acceptance", return_value=0) as run:
                    self.assertEqual(release.main(), 0)
                self.assertFalse(run.call_args.kwargs["full_requested"])
                self.assertLess(len(run.call_args.kwargs["selected"]), len(run.call_args.kwargs["required"]))

    def test_full_engine_options_keep_the_required_order_even_when_reversed_or_repeated(self):
        for engines in (("chromium", "webkit"), ("webkit", "chromium"),
                        ("webkit", "chromium", "webkit")):
            with self.subTest(engines=engines), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                argv = ["reproduce_rc40.py", "--previous-dist", str(root / "rc39"),
                        "--checkpoint-dist", str(root / "rc40-checkpoint"),
                        "--pre-a5-dist", str(root / "rc40-pre-a5"),
                        "--runtime", str(root / "runtime.zip"), "--output", str(root / "results")]
                for role in release.HISTORICAL_CORES:
                    argv += ["--" + role + "-regression-dist", str(root / role)]
                for engine in engines:
                    argv += ["--browser", engine]
                with patch.object(sys, "argv", argv), patch.object(release, "run_frozen_acceptance", return_value=0) as run:
                    self.assertEqual(release.main(), 0)
                self.assertTrue(run.call_args.kwargs["full_requested"])
                self.assertEqual(run.call_args.kwargs["selected"], run.call_args.kwargs["required"])

    def cli(self, root):
        argv = ["reproduce_rc40.py", "--previous-dist", str(root / "rc39"),
                "--checkpoint-dist", str(root / "rc40-checkpoint"),
                "--pre-a5-dist", str(root / "rc40-pre-a5"),
                "--runtime", str(root / "runtime.zip"), "--output", str(root / "results")]
        for role in release.HISTORICAL_CORES:
            argv += ["--" + role + "-regression-dist", str(root / role)]
        return argv

    def test_full_run_enables_new_protocol_without_changing_the_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(sys, "argv", self.cli(root)), patch.object(release, "run_frozen_acceptance", return_value=0) as run:
                self.assertEqual(release.main(), 0)
            options = run.call_args.kwargs
            self.assertIs(options["resumable"], True)
            self.assertIs(options["resume"], False)
            self.assertIsNone(options["max_stages"])
            self.assertEqual(options["required"], options["selected"])
            self.assertEqual(len(options["required"]), 86)

    def test_resume_and_bound_are_scheduling_options_for_the_same_full_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(sys, "argv", self.cli(root) + ["--resume", "--max-stages", "10"]), patch.object(release, "run_frozen_acceptance", return_value=75) as run:
                self.assertEqual(release.main(), 75)
            options = run.call_args.kwargs
            self.assertIs(options["resumable"], True)
            self.assertIs(options["resume"], True)
            self.assertEqual(options["max_stages"], 10)
            self.assertIs(options["full_requested"], True)
            self.assertEqual(len(options["selected"]), 86)
            self.assertEqual(options["plan_context"]["output"], str(root / "results"))
            self.assertEqual(set(options["plan_context"]["distributions"]),
                             {"previous", *release.HISTORICAL_CORES, *release.ADDITIONAL_BASELINES})

    def test_resume_and_bound_cannot_reclassify_a_focused_subset(self):
        for scheduling in (["--resume"], ["--max-stages", "10"]):
            for subset in (["--only", "er-staggered-branch-chromium"], ["--browser", "chromium"]):
                with self.subTest(scheduling=scheduling, subset=subset), tempfile.TemporaryDirectory() as directory:
                    with patch.object(sys, "argv", self.cli(Path(directory)) + scheduling + subset), patch.object(release, "run_frozen_acceptance") as run, redirect_stderr(io.StringIO()):
                        with self.assertRaises(SystemExit) as error:
                            release.main()
                        self.assertEqual(error.exception.code, 2)
                        run.assert_not_called()

    def test_zero_negative_and_noninteger_execution_bounds_are_rejected(self):
        for limit in ("0", "-1", "1.0", "true", "nan"):
            with self.subTest(limit=limit), tempfile.TemporaryDirectory() as directory:
                with patch.object(sys, "argv", self.cli(Path(directory)) + ["--max-stages", limit]), patch.object(release, "run_frozen_acceptance") as run, redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as error:
                        release.main()
                    self.assertEqual(error.exception.code, 2)
                    run.assert_not_called()

    def test_unknown_baseline_role_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown baseline"):
            release.stage_baseline("rc28", "candidate")

    def test_output_alias_cannot_write_acceptance_evidence_inside_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            alias = root / "source-alias"
            alias.symlink_to(release.ROOT, target_is_directory=True)
            argv = ["reproduce_rc40.py", "--previous-dist", str(root / "rc39"),
                        "--checkpoint-dist", str(root / "rc40-checkpoint"),
                        "--pre-a5-dist", str(root / "rc40-pre-a5"),
                    "--runtime", str(root / "runtime.zip"), "--output", str(alias / "evidence" / "fresh")]
            for role in release.HISTORICAL_CORES:
                argv += ["--" + role + "-regression-dist", str(root / role)]
            with patch.object(sys, "argv", argv), patch.object(release, "run_frozen_acceptance") as run:
                with self.assertRaisesRegex(ValueError, "outside the source checkout"):
                    release.main()
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
