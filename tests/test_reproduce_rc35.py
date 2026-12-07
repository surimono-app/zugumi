"""Acceptance must reject mixed builds, altered drawings and incomplete plans."""

from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import frozen_acceptance as executor
import reproduce_rc35 as runner
from rc35_receipts import validate_stage_receipt
from reproduce_rc34 import Stage


class FrozenAcceptanceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="zugumi-rc35-acceptance-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.number = 0
        for name in ("dist/zugumi.js", "runtime.zip", "src/layout.ts"):
            self.write(name, "fictional original " + name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def run_case(self, *, selected=None, full=True, action=None, output=None, preparation=None):
        self.number += 1
        output = output or self.root / f"attempt-{self.number}"
        required = [Stage(name, ("fixture", name), name + ".json") for name in ("first", "second")]
        selected = required if selected is None else [required[i] for i in selected]
        executed = []

        def prepare():
            if preparation:
                preparation()
            paths = {"dist/zugumi.js": self.root / "dist/zugumi.js",
                     "runtimeArchive": self.root / "runtime.zip"}
            return paths, executor.input_hashes(paths)

        def sources():
            return {path.relative_to(self.root).as_posix(): path for path in (self.root / "src").rglob("*.ts")}

        def dispatch(command, **kwargs):
            name = command[1]
            target = output / (name + ".json")
            target.write_text(json.dumps({"passed": True, "cases": ["fictional"],
                                          "coreSHA256": executor.digest(self.root / "dist/zugumi.js")}))
            drawing = output / "drawings" / (name + ".svg")
            drawing.parent.mkdir(exist_ok=True)
            drawing.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text>fictional</text></svg>')
            kwargs["stdout"].write("fixture " + name + "\n")
            executed.append(name)
            code = action(name, target, output) if action else 0
            return subprocess.CompletedProcess(command, code or 0)

        def validate(stage, directory, identities, baseline):
            data = json.loads((directory / stage.artifact).read_text())
            if (data.get("passed") is not True or not data.get("cases")
                    or data.get("coreSHA256") != identities["dist/zugumi.js"]):
                raise ValueError("Missing positive execution evidence or incorrect current core")

        with ExitStack() as stack:
            stack.enter_context(patch.object(executor.subprocess, "run", side_effect=dispatch))
            stack.enter_context(patch.object(executor, "optional_source_commit", return_value=None))
            stack.enter_context(redirect_stdout(io.StringIO()))
            code = executor.run_frozen_acceptance(
                root=self.root, version=runner.VERSION,
                previous_version=runner.BASELINE_VERSION, previous_core="fictional previous",
                runner_path=Path(runner.__file__), output=output, required=required, selected=selected,
                full_requested=full, prepare_inputs=prepare, source_paths=sources,
                baseline_for=lambda role, core: {"role": role, "coreSHA256": core},
                validate_receipt=validate,
                scope="Fictional test only; no browser or printer acceptance.",
            )
        return code, executed, json.loads((output / "acceptance.json").read_text())

    def test_full_run_records_saved_drawings_logs_and_complete_plan(self):
        code, executed, record = self.run_case()
        self.assertEqual((code, executed), (0, ["first", "second"]))
        self.assertTrue(record["passed"])
        self.assertTrue(record["completeAcceptance"])
        self.assertEqual(record["kind"], "rc35-browser-acceptance")
        self.assertFalse(record["physicalPrinterChecked"])
        self.assertFalse(record["macosWKWebViewChecked"])
        self.assertIn("drawings/first.svg", record["steps"][0]["filesSHA256"])
        self.assertIn("logs/first.log", record["steps"][0]["filesSHA256"])
        self.assertIn("src/layout.ts", record["inputSHA256"])

    def test_partial_plan_or_partial_request_cannot_claim_complete_acceptance(self):
        for selected, full in (([0], True), ([0, 1], False)):
            with self.subTest(selected=selected, full=full):
                code, _, record = self.run_case(selected=selected, full=full)
                self.assertEqual(code, 0)
                self.assertTrue(record["passed"])
                self.assertFalse(record["completeAcceptance"])

    def test_changed_source_build_and_runtime_stop_after_the_first_stage(self):
        for file in ("src/layout.ts", "dist/zugumi.js", "runtime.zip"):
            with self.subTest(file=file):
                code, executed, record = self.run_case(
                    action=lambda *_: self.write(file, f"changed in attempt {self.number}"))
                self.assertEqual((code, len(executed)), (1, 1))
                self.assertFalse(record["passed"])
                self.assertIn("inputs changed", record["error"])

    def test_new_source_file_is_also_an_input_change(self):
        code, executed, record = self.run_case(action=lambda *_: self.write("src/added.ts", "new input"))
        self.assertEqual((code, len(executed)), (1, 1))
        self.assertFalse(record["completeAcceptance"])

    def test_a_later_stage_cannot_modify_an_earlier_svg_or_log(self):
        for file in ("drawings/first.svg", "logs/first.log", "first.json"):
            with self.subTest(file=file):
                def alter(name, target, output):
                    if name == "second":
                        (output / file).write_text("changed evidence")
                code, executed, record = self.run_case(action=alter)
                self.assertEqual((code, len(executed)), (1, 2))
                self.assertFalse(record["completeAcceptance"])
                self.assertIn("Earlier acceptance output changed", record["error"])

    def test_missing_false_partial_and_invalid_receipts_fail_even_with_zero_exit(self):
        for content in (None, '{}', '{"passed":true,"coreSHA256":"obsolete-build"}',
                        '{"passed":false}', '{"partial":true}', '[]', 'invalid JSON'):
            with self.subTest(content=content):
                def alter(name, target, output):
                    target.unlink() if content is None else target.write_text(content)
                code, executed, record = self.run_case(action=alter)
                self.assertEqual((code, len(executed)), (1, 1))
                self.assertFalse(record["passed"])

    def test_linked_drawing_is_not_accepted_as_regular_evidence(self):
        def alter(name, target, output):
            (output / "outside.svg").symlink_to(self.root / "runtime.zip")
        code, _, record = self.run_case(action=alter)
        self.assertEqual(code, 1)
        self.assertIn("symbolic link", record["error"])

    def test_process_failure_and_interruption_keep_failed_receipts(self):
        code, executed, record = self.run_case(action=lambda *_: 7)
        self.assertEqual((code, len(executed)), (1, 1))
        self.assertEqual(record["steps"][0]["exitCode"], 7)
        self.assertEqual(record["steps"][0]["status"], "failed")
        def interrupt(*_):
            raise KeyboardInterrupt()
        code, _, record = self.run_case(action=interrupt)
        self.assertEqual(code, 130)
        self.assertEqual(record["status"], "interrupted")
        self.assertFalse(record["completeAcceptance"])

    def test_preflight_failure_runs_no_stage_and_preserves_a_failure_record(self):
        def fail():
            raise ValueError("wrong baseline")
        code, executed, record = self.run_case(preparation=fail)
        self.assertEqual((code, executed), (1, []))
        self.assertIn("wrong baseline", record["error"])

    def test_optimized_child_environment_is_rejected_before_any_stage(self):
        with patch.dict(os.environ, {"PYTHONOPTIMIZE": "1"}):
            code, executed, record = self.run_case()
        self.assertEqual((code, executed), (1, []))
        self.assertIn("assertions must stay enabled", record["error"])
        self.assertFalse(record["completeAcceptance"])

    def test_optimized_parent_is_rejected_even_without_an_environment_flag(self):
        command = [sys.executable, "-O", "-c",
                   "import sys; sys.path.insert(0, sys.argv[1]); "
                   "from frozen_acceptance import require_assertions_enabled; require_assertions_enabled()",
                   str(runner.ROOT / "scripts")]
        result = subprocess.run(command, capture_output=True, text=True,
                                env={key: value for key, value in os.environ.items() if key != "PYTHONOPTIMIZE"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("assertions must stay enabled", result.stderr)

    def test_existing_output_and_output_symlinks_are_never_reused(self):
        output = self.root / "existing"
        self.run_case(output=output)
        original = (output / "acceptance.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "never overwritten"):
            self.run_case(output=output)
        self.assertEqual((output / "acceptance.json").read_bytes(), original)
        link = self.root / "linked"
        link.symlink_to(self.root / "missing", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "never overwritten"):
            self.run_case(output=link)


class Rc35PlanTests(unittest.TestCase):
    def plan(self):
        root = Path("/fictional")
        distributions = {role: root / role for role in ("previous", *runner.HISTORICAL_CORES)}
        return list(runner.stages(distributions, root / "output", runner.ENGINES,
                                  root / "runtime.zip", root / "catalogue"))

    def test_new_and_historical_comparisons_keep_distinct_baseline_roles(self):
        plan = self.plan()
        by_name = {stage.name: stage for stage in plan}
        self.assertEqual(len(plan), 44)
        self.assertEqual(len({stage.artifact for stage in plan}), 44)
        for engine in runner.ENGINES:
            for name in ("c4-authored-paper", "sequence-inline-activation", "catalogue-comparison"):
                self.assertEqual(by_name[f"{name}-{engine}"].baseline, "previous")
            self.assertEqual(by_name[f"c4-authored-captions-{engine}"].baseline, "rc33")
            self.assertEqual(by_name[f"er-cycle-fit-{engine}"].baseline, "rc32")
            self.assertEqual(by_name[f"request-validation-{engine}"].baseline, "current")
            self.assertIn("--strict-environment", by_name[f"c4-authored-paper-{engine}"].command)
            self.assertIn("--allow-grouped-paper-fit", by_name[f"c4-authored-captions-{engine}"].command)

    def test_pinned_core_cannot_be_replaced_by_another_distribution(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            distributions = {}
            for role in ("previous", *runner.HISTORICAL_CORES):
                distributions[role] = root / role
                distributions[role].mkdir()
                (distributions[role] / "zugumi.js").write_text("wrong core")
            with self.assertRaisesRegex(ValueError, "pinned previous"):
                runner.bind_baselines(distributions, (), root, {}, {})


class Rc35ReceiptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="zugumi-rc35-receipt-")
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name)
        self.lock = json.loads((runner.ROOT / "scripts/browser-lock.json").read_text())
        self.environment = {key: self.lock[key] for key in ("chromium", "playwrightPython", "pillowPython")}
        self.environment.update(engine="chromium", fonts={
            name: {"family": name, "sha256": value, **self.lock["fontFaces"][name]}
            for name, value in self.lock["fonts"].items()
        })
        self.identities = {"dist/zugumi.js": "current-core", "dist/index.js": "current-module",
                           "runtimeArchive": "current-runtime", "hostMermaid": "current-mermaid",
                           "catalogueBaseline-chromium": "previous-catalogue"}
        self.baseline = {"version": runner.BASELINE_VERSION, "coreSHA256": "previous-core"}
        self.data = dict(
            passed=True, coreSHA256="current-core", baselineCoreSHA256="previous-core",
            baselineVersion=runner.BASELINE_VERSION, browser=self.environment,
            strictEnvironment=True, cases={"A4": {}, "A5": {}},
            controls={str(i): {} for i in range(35)}, failures=[], pageErrors=[], externalRequests=[],
        )

    def validate(self, data, family="c4-authored-paper", baseline="previous"):
        stage = Stage(family + "-chromium", (), "receipt.json", baseline)
        (self.output / stage.artifact).write_text(json.dumps(data))
        validate_stage_receipt(stage, self.output, self.identities, self.baseline, runner.VERSION, self.lock)

    def test_matching_positive_receipt_is_accepted(self):
        self.validate(self.data)

    def test_request_validation_requires_new_controls_and_no_unhandled_rejections(self):
        data = {**self.data, "controls": [{"passed": True}] * 20,
                "accepted": [{"passed": True}] * 7, "unhandledRejections": []}
        self.validate(data, "request-validation", "current")
        for changes in ({"controls": [{"passed": True}] * 14},
                        {"accepted": [{"passed": True}] * 4},
                        {"unhandledRejections": ["observer cleanup failed"]},
                        {"unhandledRejections": None}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.validate({**data, **changes}, "request-validation", "current")

    def test_empty_stale_and_wrong_baseline_receipts_are_rejected(self):
        for changes in ({"coreSHA256": "obsolete"}, {"baselineCoreSHA256": "different-baseline"},
                        {"baselineVersion": "0.1.0-rc.33"}, {"passed": False},
                        {"cases": {}}, {"controls": {}}, {"partial": True}, {"failures": ["failure"]}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.validate({**self.data, **changes})
        with self.assertRaises(ValueError):
            self.validate({})
        with self.assertRaises(ValueError):
            self.validate({"passed": True, "coreSHA256": "obsolete-build"})

    def test_browser_and_font_identity_mismatches_are_rejected(self):
        for field, value in (("engine", "webkit"), ("chromium", "different version")):
            data = deepcopy(self.data)
            data["browser"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.validate(data)
        data = deepcopy(self.data)
        data["browser"]["fonts"]["Noto Sans CJK JP"]["sha256"] = "different font"
        with self.assertRaises(ValueError):
            self.validate(data)

    def test_module_receipts_bind_the_module_bundle_instead_of_the_browser_bundle(self):
        data = dict(version=runner.VERSION, environment=self.environment, moduleSHA256="current-module",
                    exports=list(range(19)), cases=[{}] * 6, missingOptionalEngine={"refused": True},
                    pageErrors=[], externalRequests=[])
        self.validate(data, "module", "current")
        data["moduleSHA256"] = "obsolete-module"
        with self.assertRaises(ValueError):
            self.validate(data, "module", "current")

    def test_browser_api_requires_each_check_to_pass_and_current_assets(self):
        data = dict(environment=self.environment, bundleSHA256={"dist/zugumi.js": "current-core"},
                    checks=[{"pass": True} for _ in range(26)], networkRequests=[])
        self.validate(data, "browser-api", "current")
        data["checks"][3]["pass"] = False
        with self.assertRaises(ValueError):
            self.validate(data, "browser-api", "current")
        data["checks"][3]["pass"] = True
        data["bundleSHA256"]["dist/zugumi.js"] = "obsolete-core"
        with self.assertRaises(ValueError):
            self.validate(data, "browser-api", "current")

    def test_runtime_requires_the_executed_archive_and_packaged_core(self):
        data = dict(environment=self.environment, strictEnvironment=True,
                    archiveSHA256="current-runtime", hostMermaidSHA256="current-mermaid",
                    runtime={"version": runner.VERSION, "scripts": {"dist/zugumi.js": "current-core"}},
                    outcome={"version": runner.VERSION, "bridge": True,
                             "rows": [{"sourcePreserved": True, "terminalLabel": True}] * 3},
                    cyclicProof=[{}] * 4, heightThroughHost={"sourcePreserved": True})
        self.validate(data, "runtime", "current")
        data["archiveSHA256"] = "obsolete-runtime"
        with self.assertRaises(ValueError):
            self.validate(data, "runtime", "current")

    def test_catalogue_comparison_binds_both_receipts_and_complete_coverage(self):
        current = self.output / "development-chromium.json"
        current.write_text('{"fictional":"catalogue"}')
        data = dict(passed=True, comparable=True,
                    before={"version": runner.BASELINE_VERSION, "coreSHA256": "previous-core", "strictEnvironment": True},
                    after={"version": runner.VERSION, "coreSHA256": "current-core", "strictEnvironment": True},
                    recordSHA256={"before": "previous-catalogue", "after": executor.digest(current)},
                    counts={"beforeDocuments": 360, "afterDocuments": 360, "sharedDocuments": 360, "sharedConditions": 720})
        self.validate(data, "catalogue-comparison")
        data["counts"]["sharedConditions"] = 0
        with self.assertRaises(ValueError):
            self.validate(data, "catalogue-comparison")
        data["counts"]["sharedConditions"] = 720
        current.write_text('{"fictional":"changed catalogue"}')
        with self.assertRaises(ValueError):
            self.validate(data, "catalogue-comparison")


if __name__ == "__main__":
    unittest.main()
