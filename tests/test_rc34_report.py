"""Reject incomplete, mixed, or physically altered RC34 publication evidence."""

from contextlib import ExitStack, contextmanager
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_rc33_report as shared
import make_rc34_report as report
import reproduce_rc34 as runner


class ReportFiles(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="zugumi-rc34-report-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.evidence = self.root / "evidence/rc34/accepted"
        self.evidence.mkdir(parents=True)
        patches = ExitStack()
        self.addCleanup(patches.close)
        for module in (report, shared, runner):
            patches.enter_context(patch.object(module, "ROOT", self.root))

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    def write_json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))


class AcceptanceIdentityTests(ReportFiles):
    def setUp(self):
        super().setUp()
        names = ["package.json", "dist/zugumi.js", "dist/index.js", "dist/beautiful-1.1.3.js",
                 "dist/surimono-bridge.js", "scripts/reproduce_rc34.py", "scripts/make_rc34_report.py",
                 "tests/inspect_state_terminals.py", "tests/test_rc34_report.py", "src/index.ts"]
        for name in names:
            self.write(name, name + "\n")
        self.core = report.digest(self.root / "dist/zugumi.js")
        self.frozen = {name: report.digest(self.root / name) for name in names}
        aliases = {
            "bundleAudit": "evidence/bundle-contents.json",
            "hostMermaid": "comparison/vendor/mermaid-12.2.0.min.js",
            **{"catalogueBaseline-" + engine: f"evidence/rc33/acceptance-2/development-{engine}.json"
               for engine in report.ENGINES},
        }
        for name, path in aliases.items():
            self.frozen[name] = report.digest(self.write(path, "{}\n"))
        self.frozen.update({name: report.digest(path) for name, path in runner.source_input_paths().items()})
        self.frozen.update({"baseline-previous": report.BASELINE_CORE, "runtimeArchive": "a" * 64,
                            **{"baseline-" + role: value for role, value in report.HISTORICAL_CORES.items()}})
        expected = report.required_stages(self.evidence)
        stage_names = [stage.name for stage in expected]
        baselines = {stage.name: report.stage_baseline(stage.baseline, self.core) for stage in expected}
        steps = []
        for stage in expected:
            log = self.evidence / "logs" / (stage.name + ".log")
            self.write_json(log, {"stage": stage.name})
            artifact = self.evidence / stage.artifact
            self.write_json(artifact, {"passed": True, "stage": stage.name})
            steps.append(dict(name=stage.name, status="passed", exitCode=0, baseline=baselines[stage.name],
                              log=log.relative_to(self.evidence).as_posix(), logSHA256=report.digest(log),
                              artifactsSHA256={stage.artifact: report.digest(artifact)}))
        self.receipt = dict(
            kind="rc34-browser-acceptance", version=report.VERSION, status="passed", passed=True,
            completeAcceptance=True, fullAcceptanceRequested=True,
            coreSHA256=self.core, baselineCoreSHA256=report.BASELINE_CORE,
            baselineVersion=report.BASELINE_VERSION, runtimeArchiveSHA256="a" * 64,
            requiredStages=stage_names, selectedStages=stage_names, steps=steps,
            stageBaselines=baselines, inputSHA256=self.frozen,
            runnerSHA256=self.frozen["scripts/reproduce_rc34.py"],
        )

    def check(self):
        self.write_json(self.evidence / "acceptance.json", self.receipt)
        return report.load_acceptance(self.evidence, self.core, {})

    def test_complete_run_binds_every_stage_and_each_baseline_role(self):
        receipt = self.check()
        self.assertEqual(len(receipt["steps"]), len(report.required_stages(self.evidence)))
        self.assertEqual(receipt["stageBaselines"]["state-terminals-chromium"]["role"], "previous-release")
        self.assertEqual(receipt["stageBaselines"]["er-four-table-fit-webkit"]["version"], "0.1.0-rc.32")
        self.assertEqual(receipt["stageBaselines"]["runtime-webkit"]["role"], "current-build")

    def test_partial_failed_or_wrong_build_receipts_are_refused(self):
        original = deepcopy(self.receipt)
        for field, value in [("completeAcceptance", False), ("fullAcceptanceRequested", False),
                             ("status", "running"), ("passed", False), ("coreSHA256", "0" * 64),
                             ("baselineCoreSHA256", "0" * 64), ("baselineVersion", "0.1.0-rc.32")]:
            with self.subTest(field=field):
                self.receipt = deepcopy(original)
                self.receipt[field] = value
                with self.assertRaises(ValueError):
                    self.check()

    def test_missing_duplicate_or_reordered_stage_cannot_be_complete(self):
        original = deepcopy(self.receipt)
        for mutation in (lambda steps: steps.pop(),
                         lambda steps: steps.__setitem__(-1, deepcopy(steps[0])),
                         lambda steps: steps.reverse()):
            self.receipt = deepcopy(original)
            mutation(self.receipt["steps"])
            with self.assertRaisesRegex(ValueError, "ordered stages"):
                self.check()

    def test_a_historical_fix_cannot_claim_the_previous_release_as_its_control(self):
        name = "er-cycle-fit-chromium"
        self.receipt["stageBaselines"][name] = self.receipt["stageBaselines"]["state-terminals-chromium"]
        with self.assertRaisesRegex(ValueError, "wrong role"):
            self.check()

    def test_a_skipped_or_failed_process_cannot_claim_a_passed_stage(self):
        for field, value in [("status", "running"), ("exitCode", None), ("exitCode", 9)]:
            original = deepcopy(self.receipt["steps"][0])
            self.receipt["steps"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, "did not pass"):
                self.check()
            self.receipt["steps"][0] = original

    def test_modified_sources_and_new_source_inventory_are_refused(self):
        path = self.root / "src/index.ts"
        before = path.read_bytes()
        path.write_text("changed source")
        with self.assertRaisesRegex(ValueError, "identified input changed"):
            self.check()
        path.write_bytes(before)
        self.write("fixtures/new.mmd", "flowchart LR\nA --> B")
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            self.check()

    def test_omitted_build_assets_or_changed_external_identities_are_refused(self):
        original = deepcopy(self.frozen)
        for name in ("dist/beautiful-1.1.3.js", "dist/surimono-bridge.js"):
            with self.subTest(name=name):
                self.receipt["inputSHA256"] = {key: value for key, value in original.items() if key != name}
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    self.check()
        self.receipt["inputSHA256"] = deepcopy(original)
        self.receipt["inputSHA256"]["baseline-rc31"] = report.BASELINE_CORE
        with self.assertRaisesRegex(ValueError, "External build identities"):
            self.check()

    def test_changed_output_or_log_is_refused(self):
        step = self.receipt["steps"][0]
        for relative in (next(iter(step["artifactsSHA256"])), step["log"]):
            path = self.evidence / relative
            previous = path.read_bytes()
            path.write_text("changed after acceptance")
            with self.subTest(path=relative), self.assertRaisesRegex(ValueError, "identified input changed"):
                self.check()
            path.write_bytes(previous)

    def test_missing_or_malformed_output_and_log_hashes_are_refused(self):
        original = deepcopy(self.receipt["steps"][0])
        artifact = next(iter(original["artifactsSHA256"]))
        for missing in (True, False):
            for field in ("logSHA256", "artifactsSHA256"):
                step = self.receipt["steps"][0] = deepcopy(original)
                if field == "logSHA256":
                    if missing:
                        del step[field]
                    else:
                        step[field] = None
                else:
                    step[field] = {} if missing else {artifact: None}
                with self.subTest(field=field, missing=missing), self.assertRaises(ValueError):
                    self.check()

    def test_output_symlink_cannot_escape_accepted_evidence(self):
        artifact = next(iter(self.receipt["steps"][0]["artifactsSHA256"]))
        path = self.evidence / artifact
        outside = self.write("outside.json", path.read_bytes())
        path.unlink()
        path.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "leaves the evidence directory"):
            self.check()

    def test_acceptance_bytes_cannot_change_between_read_and_hash_registration(self):
        original = report.remember

        def change_receipt(path, inputs, expected=None):
            if Path(path).name == "acceptance.json":
                receipt = json.loads(Path(path).read_text())
                receipt["completeAcceptance"] = False
                Path(path).write_text(json.dumps(receipt))
            return original(path, inputs, expected)

        with patch.object(report, "remember", side_effect=change_receipt):
            with self.assertRaisesRegex(ValueError, "identified input changed"):
                self.check()


class CatalogueBindingTests(ReportFiles):
    def setUp(self):
        super().setUp()
        self.core = "b" * 64
        self.records = {}
        hashes = {}
        for engine in report.ENGINES:
            before = dict(version=report.BASELINE_VERSION, coreSHA256=report.BASELINE_CORE,
                          strictEnvironment=True, browser=dict(engine=engine))
            after = dict(version=report.VERSION, coreSHA256=self.core, strictEnvironment=True,
                         browser=dict(engine=engine), pageErrors=[], externalRequests=[])
            before_path = report.catalogue_baseline(engine)
            after_path = self.evidence / f"development-{engine}.json"
            self.write_json(before_path, before)
            self.write_json(after_path, after)
            hashes[engine] = report.digest(before_path)
            comparison = dict(passed=True, comparable=True, regressions=[], validationErrors=[],
                              before=before, after=after, newPasses=[],
                              counts=dict(sharedDocuments=360, sharedConditions=720, retainedDiagnosticConditions=0),
                              recordSHA256=dict(before=hashes[engine], after=report.digest(after_path)))
            path = self.evidence / f"catalogue-comparison-{engine}.json"
            self.write_json(path, comparison)
            self.records[engine] = comparison
        pin = patch.object(report, "CATALOGUE_SHA256", hashes)
        pin.start()
        self.addCleanup(pin.stop)

    def check(self):
        for engine, record in self.records.items():
            self.write_json(self.evidence / f"catalogue-comparison-{engine}.json", record)
        return report.load_comparisons(self.evidence, self.core, {})

    def test_catalogue_binds_both_engines_and_the_same_360_manuscripts(self):
        result = self.check()
        self.assertEqual(set(result), set(report.ENGINES))
        self.assertTrue(all(record["counts"]["sharedConditions"] == 720 for record in result.values()))

    def test_regression_partial_cohort_and_record_hash_changes_are_refused(self):
        original = deepcopy(self.records["chromium"])
        for field, value in (("passed", False), ("comparable", False), ("regressions", ["lost text"]),
                             ("counts", dict(sharedDocuments=359, sharedConditions=718)),
                             ("recordSHA256", dict(before="0" * 64, after="0" * 64))):
            self.records["chromium"] = deepcopy(original)
            self.records["chromium"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.check()

    def test_current_catalogue_cannot_be_replaced_after_comparison(self):
        path = self.evidence / "development-webkit.json"
        record = json.loads(path.read_text())
        record["laterChange"] = True
        self.write_json(path, record)
        with self.assertRaisesRegex(ValueError, "Catalogue records changed"):
            self.check()


class FocusedSafeguardTests(ReportFiles):
    @staticmethod
    def controls(kind):
        result = {}
        for name in report.CONTROL_NAMES[kind]:
            if kind == "c4-authored":
                if name == "strict-below-floor":
                    row = dict(ok=False, sourcePreserved=True, diagnostics=[dict(code="paper.below-minimum")])
                    result[name] = dict(before=deepcopy(row), after=deepcopy(row))
                elif name == "custom-body-floor":
                    row = dict(ok=True, sourcePreserved=True, actualSmallestTextPt=7.5, fits=True, diagnostics=[])
                    default = dict(ok=True, sourcePreserved=True, canonicalSHA256="c" * 64,
                                   selectedAuthored=False, diagnostics=[dict(code="paper.below-minimum")])
                    result[name] = dict(before=deepcopy(row), after=dict(**row, selectedAuthored=True),
                                        request=dict(paper="A5", scale=.875, minFontSizePt=7),
                                        beforeDefault=deepcopy(default), afterDefault=deepcopy(default))
                elif name.startswith("native-"):
                    result[name] = dict(accepted=name == "native-positive", unmodifiedByAudit=True, complete=True)
                elif name in ("render-failure", "post-render-failure", "unknown-marker", "late-anchor-change"):
                    result[name] = dict(result=dict(trips=1, canonicalSHA256="d" * 64,
                                                   sourcePreserved=True, ok=True, selectedAuthored=False))
                else:
                    row = dict(ok=True, sourcePreserved=True, canonicalSHA256="d" * 64, selectedAuthored=False)
                    result[name] = dict(before=deepcopy(row), after=deepcopy(row))
            elif kind == "state":
                result[name] = (dict(applied=True, unchanged=False, idempotent=True, again=False)
                                if name == "available" else dict(applied=False, unchanged=True))
            elif kind == "c4":
                if name == "svg-positive":
                    result[name] = dict(accepted=True, unchanged=False, secondAccepted=False, secondUnchanged=True)
                elif name.startswith("svg-"):
                    result[name] = dict(accepted=False, unchanged=True, trips=2 if name.endswith("rollback") else 0)
                else:
                    result[name] = dict(ok=False, sourcePreserved=True, diagnostics=[dict(code="c4-repeated-relation")])
            elif name.startswith("tab-event-"):
                if name == "tab-event-existing-contact":
                    result[name] = dict(applied=True, accepted=True, originalRetained=False, added=[])
                elif "-new-" in name:
                    result[name] = dict(applied=True, accepted=False, originalRetained=True,
                                        before={"complete": True}, after={"complete": True},
                                        added=[name.removeprefix("tab-event-new-")])
                else:
                    result[name] = dict(accepted=False, originalRetained=True, before=None)
                result[name]["measureUnchanged"] = True
            elif name.startswith("native-"):
                positive = name in ("native-positive", "native-authored-positive", "native-idempotent", "native-authored-idempotent")
                result[name] = dict(actorsUnchanged=True, applied=positive,
                                    unchanged=name.endswith("idempotent") if positive else True,
                                    trips=1 if name.endswith("failure") else 0)
            else:
                result[name] = dict(unchanged=True, trips=1, result=dict(sourcePreserved=True))
        return result

    def record(self, kind):
        record = {report.FOCUSED[kind][2]: self.controls(kind),
                  "isolation": {key: key != "nextHasOccurrences" for key in report.C4_ISOLATION_KEYS}}
        if kind == "c4-authored":
            record["isolation"] = {key: key != "nextHasAuthored" for key in report.C4_AUTHORED_ISOLATION_KEYS}
            record["cases"] = {"c4-author-position-A5": {"before": {"canonicalSHA256": "d" * 64}}}
        return record

    def test_every_named_safeguard_has_an_explicit_successful_outcome(self):
        for kind in report.CONTROL_NAMES:
            with self.subTest(kind=kind):
                report.focused_controls(self.record(kind), kind)

    def test_focused_records_cannot_substitute_wrong_build_browser_or_partial_results(self):
        core = "b" * 64
        path = self.evidence / "sequence-tab-padding/chromium/sequence-tab-padding-chromium.json"
        original = dict(coreSHA256=core, beforeSHA256=report.BASELINE_CORE,
                        environment=dict(engine="chromium"), externalRequests=[], failures=[], partial=False,
                        cases={str(number): {} for number in range(52)}, **self.record("sequence"))
        for field, value in (("coreSHA256", "0" * 64), ("beforeSHA256", "0" * 64),
                             ("environment", dict(engine="webkit")), ("partial", True),
                             ("failures", ["failed control"]), ("cases", {})):
            record = deepcopy(original)
            record[field] = value
            self.write_json(path, record)
            with self.subTest(field=field), self.assertRaises(ValueError):
                report.focused_records(self.evidence, core, {})

    def test_replacing_a_required_control_with_an_unrelated_one_is_refused(self):
        for kind in report.CONTROL_NAMES:
            record = self.record(kind)
            controls = record[report.FOCUSED[kind][2]]
            controls["unrelated"] = controls.pop(next(iter(controls)))
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "safeguard names"):
                report.focused_controls(record, kind)

    def test_rollback_failure_or_missing_failure_injection_cannot_claim_success(self):
        for kind, control, field, value in (
            ("state", "rollback", "unchanged", False),
            ("state", "available", "idempotent", False),
            ("sequence", "render-failure", "trips", 0),
            ("sequence", "native-write-failure", "unchanged", False),
            ("sequence", "tab-event-new-activation", "accepted", True),
            ("sequence", "tab-event-unmeasured-marker", "before", {"complete": False}),
            ("c4", "svg-late-write-rollback", "trips", 0),
            ("c4", "fixed", "sourcePreserved", False),
        ):
            record = self.record(kind)
            record[report.FOCUSED[kind][2]][control][field] = value
            with self.subTest(kind=kind, control=control), self.assertRaisesRegex(ValueError, "failed safeguard"):
                report.focused_controls(record, kind)

    def test_c4_isolation_cannot_omit_a_provider_restoration_check(self):
        record = self.record("c4")
        del record["isolation"]["providerErrorRejected"]
        with self.assertRaisesRegex(ValueError, "restoration checks"):
            report.focused_controls(record, "c4")

    def test_authored_c4_protection_and_cancellation_must_restore_the_previous_drawing(self):
        record = self.record("c4-authored")
        record["controls"]["render-failure"]["result"]["canonicalSHA256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "failed safeguard render-failure"):
            report.focused_controls(record, "c4-authored")
        record = self.record("c4-authored")
        record["controls"]["c4-author-position-A5-fixed"]["after"]["selectedAuthored"] = True
        with self.assertRaisesRegex(ValueError, "failed safeguard"):
            report.focused_controls(record, "c4-authored")
        record = self.record("c4-authored")
        del record["isolation"]["siteRestored"]
        with self.assertRaisesRegex(ValueError, "restoration checks"):
            report.focused_controls(record, "c4-authored")
        record = self.record("c4-authored")
        record["controls"]["custom-body-floor"]["afterDefault"]["selectedAuthored"] = True
        with self.assertRaisesRegex(ValueError, "failed safeguard custom-body-floor"):
            report.focused_controls(record, "c4-authored")

    def test_unselected_saved_artifacts_are_reopened_and_hash_checked(self):
        path = self.evidence / "svg/control.svg"
        self.write_json(path, {"fixture": "unselected control"})
        record = dict(controls={"control": dict(svgFile="svg/control.svg", svgSHA256=report.digest(path))})
        inputs = {}
        report.verify_record_artifacts(record, self.evidence, inputs)
        self.assertTrue(inputs)
        path.write_text("changed control bytes")
        with self.assertRaisesRegex(ValueError, "identified input changed"):
            report.verify_record_artifacts(record, self.evidence, {})
        del record["controls"]["control"]["svgSHA256"]
        with self.assertRaisesRegex(ValueError, "SHA-256 identity"):
            report.verify_record_artifacts(record, self.evidence, {})


class SelectedSvgTests(ReportFiles):
    def setUp(self):
        super().setUp()
        self.output = self.root / "review"
        (self.output / "figures").mkdir(parents=True)
        self.folder = self.evidence / "state"
        self.folder.mkdir()
        self.source = 'stateDiagram-v2\nstate "AB" as A\n'
        self.source_sha = sha256(self.source.encode()).hexdigest()
        self.spec = dict(id="fixture", kind="state")
        self.pair = {}
        self.svg = '<svg xmlns="http://www.w3.org/2000/svg" width="100pt" height="30pt" viewBox="0 0 100 30"><text x="2" y="12">AB</text></svg>'
        (self.folder / "drawing.svg").write_text(self.svg)
        self.row = dict(ok=True, sourcePreserved=True, sourceSHA256=self.source_sha, fits=True,
                        dimensions=dict(widthPt=100, heightPt=30), svgFile="drawing.svg",
                        svgSHA256=sha256(self.svg.encode()).hexdigest(), smallestTextPt=9,
                        native=dict(readability=dict(wordSplits=0)), applied=True, nodes=[{}, {}, {}, {}],
                        edges=[{}, {}, {}], reopened=dict(textPreserved=True, finiteViewport=True, brokenReferences=[]))
        self.embedding = patch.object(report, "portable", side_effect=lambda svg: svg)
        self.embedding.start()
        self.addCleanup(self.embedding.stop)

    def check(self, phase="after"):
        return report.select_row(self.output, self.folder, self.row, self.pair, self.spec,
                                 self.source, self.source_sha, "A5", phase, "chromium", {})

    def test_selected_svg_keeps_original_physical_dimensions_and_hashes(self):
        selected = self.check()
        self.assertEqual((selected["widthPt"], selected["heightPt"], selected["minPt"]), (100, 30, 9))
        self.assertEqual(selected["rawSvgSHA256"], self.row["svgSHA256"])
        self.assertEqual((self.output / selected["file"]).read_text(), self.svg)

    def test_source_hash_and_explicit_preservation_are_required(self):
        for field, value in (("sourcePreserved", False), ("sourceSHA256", "0" * 64)):
            previous = self.row[field]
            self.row[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "source"):
                self.check()
            self.row[field] = previous

    def test_altered_saved_svg_is_refused(self):
        (self.folder / "drawing.svg").write_text(self.svg.replace("AB", "AC"))
        with self.assertRaisesRegex(ValueError, "accepted SVG changed"):
            self.check()

    def test_physical_dimensions_cannot_be_changed_or_faked_with_boolean_values(self):
        for dimensions in (dict(widthPt=99, heightPt=30), dict(widthPt=float("nan"), heightPt=30),
                           dict(widthPt=True, heightPt=30)):
            self.row["dimensions"] = dimensions
            if dimensions["widthPt"] is True:
                altered = self.svg.replace('width="100pt"', 'width="1pt"')
                (self.folder / "drawing.svg").write_text(altered)
                self.row["svgSHA256"] = sha256(altered.encode()).hexdigest()
            with self.subTest(dimensions=dimensions), self.assertRaisesRegex(ValueError, "physical|finite"):
                self.check()

    def test_script_and_foreign_objects_cannot_enter_a_static_proof(self):
        for content in ("<script>1</script>", "<foreignObject><div>AB</div></foreignObject>"):
            altered = self.svg.replace("</svg>", content + "</svg>")
            (self.folder / "drawing.svg").write_text(altered)
            self.row["svgSHA256"] = sha256(altered.encode()).hexdigest()
            with self.subTest(content=content), self.assertRaisesRegex(ValueError, "static SVG"):
                self.check()

    def test_embedding_must_preserve_text_and_saved_audit_must_be_complete(self):
        with patch.object(report, "portable", return_value=self.svg.replace("AB", "AC")):
            with self.assertRaisesRegex(ValueError, "embedding changed text"):
                self.check()
        self.row["reopened"]["textPreserved"] = False
        with self.assertRaisesRegex(ValueError, "reopened state SVG"):
            self.check()

    def test_saved_svg_path_must_remain_inside_its_stage_directory(self):
        self.write("outside.svg", self.svg)
        self.row["svgFile"] = str(self.root / "outside.svg")
        with self.assertRaisesRegex(ValueError, "leaves the evidence directory"):
            self.check()

    def test_refused_c4_baseline_has_diagnostics_and_never_invents_a_drawing(self):
        self.spec["kind"] = "c4"
        self.row = dict(ok=False, sourcePreserved=True, sourceSHA256=self.source_sha,
                        diagnostics=[dict(code="c4-repeated-relation")])
        refusal = self.check("before")
        self.assertFalse(refusal["rendered"])
        self.assertNotIn("file", refusal)
        self.assertEqual(list((self.output / "figures").iterdir()), [])
        for field, value in (("ok", True), ("diagnostics", []), ("svgFile", "drawing.svg")):
            original = deepcopy(self.row)
            self.row[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "explicit refusal"):
                self.check("before")
            self.row = original

    def test_authored_c4_requires_the_same_anchor_style_rows_and_physical_request(self):
        self.spec["kind"] = "c4-authored"
        self.pair = dict(sourceSHA256=self.source_sha, request=dict(paper="A5", scale=1))
        rows = [["a", "b"]]
        self.row.update(actualSmallestTextPt=9, relations=[{}, {}, {}],
                        reopened=dict(complete=True, source=True, lockedNativeAnchor=True, lockedStyle=True,
                                      rows=rows, relations=3, audit=dict(rows=rows), nativeAudit=dict(rows=rows)))
        self.row["native"]["c4Geometry"] = dict(complete=True)
        result = self.check()
        self.assertTrue(result["measurements"]["lockedNativeAnchor"])
        self.assertEqual(result["measurements"]["authoredRows"], rows)
        for key in ("complete", "source", "lockedNativeAnchor", "lockedStyle"):
            self.row["reopened"][key] = False
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "anchor or source audit failed"):
                self.check()
            self.row["reopened"][key] = True
        self.row["reopened"]["nativeAudit"]["rows"] = [["b", "a"]]
        with self.assertRaisesRegex(ValueError, "row or relation audit differs"):
            self.check()
        self.pair["request"]["scale"] = .75
        with self.assertRaisesRegex(ValueError, "physical request differs"):
            self.check()


class ReportOutputTests(ReportFiles):
    def test_edit_links_use_catalogue_fixture_names_for_every_selected_manuscript(self):
        output = self.root / "evidence/rc34"
        selected = []
        row = dict(rendered=False, diagnostics=[])
        for spec in report.SPECIMENS:
            selected.append(dict(id=spec["id"], title=spec["title"], note=spec["note"], sourcePath=spec["path"],
                                 source="figures/" + spec["id"] + ".mmd",
                                 browsers={engine: {paper: {phase: deepcopy(row) for phase in ("before", "after")}
                                                     for paper in report.PAPERS} for engine in report.ENGINES}))
        with patch.object(report, "font_css", return_value=""):
            report.html(output, "b" * 64, selected, {}, {}, "accepted", True, 38)
        html = (output / "index.html").read_text()
        links = re.findall(r'<a href="([^"]+)">Edit this manuscript</a>', html)
        self.assertEqual(len(links), 7)
        samples = set()
        for link in links:
            parsed = urlsplit(link)
            self.assertEqual((output / parsed.path).resolve(), self.root / "comparison/index.html")
            samples.update(parse_qs(parsed.query)["sample"])
        self.assertEqual(samples, {
            "seq-clearance-critical-long-six", "seq-identifier-unbroken-control", "seq-height-authored-branches",
            "state-fit-unbroken-lr", "c4-reservation-dynamic", "c4-author-position", "c4-one-authored-caption",
        })
        self.assertIn("Each 14-page PDF", html)

    def test_existing_evidence_is_allowed_when_no_generated_artifact_exists(self):
        self.write("evidence/rc34/preflight/receipt.json", '{"historical":true}')
        destination = self.root / "evidence/rc34"
        report.check_output_directory(destination)
        self.assertTrue((destination / "preflight/receipt.json").is_file())

    def test_existing_products_and_partial_products_are_never_overwritten(self):
        for name in ("index.html", "report.json", "proofs.json", "proof-A4.pdf", "proof-A5.pdf",
                     "proof-A4-1.png", "proof-A5-10.png", "catalogue-comparison-chromium.json", "figures"):
            path = self.evidence / name
            if name == "figures":
                path.mkdir()
            else:
                path.write_text("keep these bytes")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "already exists"):
                report.check_output_directory(self.evidence)
            if name == "figures":
                path.rmdir()
            else:
                self.assertEqual(path.read_text(), "keep these bytes")
                path.unlink()

    def test_symlinked_or_non_directory_output_is_refused(self):
        for name, linked in (("file", False), ("alias", True)):
            path = self.root / name
            if linked:
                path.symlink_to(self.evidence, target_is_directory=True)
            else:
                path.write_text("preserve")
            with self.subTest(name=name), self.assertRaises(ValueError):
                report.check_output_directory(path)


class PhysicalProofTests(ReportFiles):
    """Exercise publication guards with real PDF text and controlled browser geometry."""

    def setUp(self):
        super().setUp()
        self.output = self.root / "proof"
        self.output.mkdir()
        self.selected = []
        self.width, self.height, self.minimum = 100, 30, 9
        self.geometry_width = self.width
        self.margin = 15
        self.printed_text = "AB"
        self.printed_minimum = self.minimum
        self.printed_pages = 1
        self.fonts = "Fixture TrueType Identity-H yes yes yes 5 0"
        self.documents = []
        for number in range(2):
            source = f"fixture {number}\n"
            source_path = self.write(f"proof/figure-{number}.mmd", source)
            svg = '<svg xmlns="http://www.w3.org/2000/svg" width="100pt" height="30pt"><text>AB</text></svg>'
            svg_path = self.write(f"proof/figure-{number}.svg", svg)
            row = dict(rendered=True, fits=True, file=svg_path.name, svgSHA256=report.digest(svg_path),
                       widthPt=self.width, heightPt=self.height, minPt=self.minimum,
                       diagnostics=[], measurements={})
            self.selected.append(dict(id=f"fixture-{number}", title=f"Fixture {number}", source=source_path.name,
                                      sourceSHA256=report.digest(source_path),
                                      browsers={engine: {paper: {"after": deepcopy(row)} for paper in report.PAPERS}
                                                for engine in report.ENGINES}))

    def run_proof(self):
        owner = self

        class Locator:
            def evaluate(self, _script):
                return dict(widthPt=owner.geometry_width, heightPt=owner.height, marginsMm=[owner.margin] * 4)

        class Page:
            paper = "A4"

            def on(self, *_args):
                pass

            def set_content(self, content):
                self.paper = "A4" if "size:210mm 297mm" in content else "A5"
                owner.documents.append(content)

            def evaluate(self, _script):
                return True

            def locator(self, _selector):
                return Locator()

            def pdf(self, **_kwargs):
                width, height = report.PAPER[self.paper]
                with fitz.open() as pdf:
                    for _ in range(owner.printed_pages):
                        page = pdf.new_page(width=width * 72 / 25.4, height=height * 72 / 25.4)
                        page.insert_text((60, 70), owner.printed_text, fontsize=owner.printed_minimum)
                    return pdf.tobytes()

        class Context:
            def new_page(self):
                return Page()

        @contextmanager
        def browser(**_kwargs):
            yield Context(), {"engine": "chromium", "fixture": True}, []

        font_rows = "column headings\nseparator\n" + self.fonts + "\n"
        with patch.object(report, "browser_session", browser), \
             patch.object(report, "font_css", return_value=""), \
             patch.object(report.subprocess, "check_output", return_value=font_rows):
            report.pdfs(self.output, "b" * 64, self.selected)

    def test_pdf_keeps_page_dimensions_and_searchable_type_for_each_engine(self):
        self.run_proof()
        proofs = json.loads((self.output / "proofs.json").read_text())
        self.assertTrue(proofs["passed"])
        self.assertFalse(proofs["physicalPrinterChecked"])
        for paper, book in proofs["books"].items():
            self.assertEqual(book["pageCount"], len(self.selected) * len(report.ENGINES))
            self.assertEqual(book["sha256"], report.digest(self.output / book["file"]))
            with fitz.open(self.output / book["file"]) as pdf:
                width, height = report.PAPER[paper]
                for page in pdf:
                    self.assertAlmostEqual(page.rect.width, width * 72 / 25.4, places=3)
                    self.assertAlmostEqual(page.rect.height, height * 72 / 25.4, places=3)
                    self.assertIn("AB", page.get_text())
            self.assertTrue(all(abs(row["minPrintedTextPt"] - 9) < .01 for row in book["pages"]))

    def test_browser_reduction_and_lost_margins_cannot_claim_physical_size(self):
        for width, margin in ((99, 15), (100, 14)):
            self.geometry_width, self.margin = width, margin
            with self.subTest(width=width, margin=margin), self.assertRaisesRegex(ValueError, "physical size changed"):
                self.run_proof()
            self.assertFalse((self.output / "proofs.json").exists())

    def test_retained_geometry_warning_is_visible_in_the_print_footer(self):
        for paper in report.PAPERS:
            for engine in report.ENGINES:
                self.selected[0]["browsers"][engine][paper]["after"]["diagnostics"] = [dict(code="c4-geometry")]
        self.run_proof()
        warning_pages = [content for content in self.documents if "Diagnostics: c4-geometry" in content]
        self.assertEqual(len(warning_pages), len(report.PAPERS) * len(report.ENGINES))
        self.assertTrue(all("Fits on paper" in content for content in warning_pages))
        proofs = json.loads((self.output / "proofs.json").read_text())
        self.assertTrue(all(page["diagnostics"] == [dict(code="c4-geometry")]
                            for book in proofs["books"].values() for page in book["pages"] if page["id"] == "fixture-0"))

    def test_pdf_text_size_and_missing_letters_are_refused(self):
        for text, minimum, message in (("AB", 8, "Printed type size"), ("A", 9, "missing characters")):
            self.printed_text, self.printed_minimum = text, minimum
            with self.subTest(text=text, minimum=minimum), self.assertRaisesRegex(ValueError, message):
                self.run_proof()
            self.assertFalse((self.output / "proofs.json").exists())

    def test_multiple_printed_pages_cannot_be_normalized_into_one_proof(self):
        self.printed_pages = 2
        with self.assertRaisesRegex(ValueError, "multiple pages"):
            self.run_proof()

    def test_unembedded_or_unmapped_fonts_cannot_claim_a_portable_proof(self):
        for flags in ("no yes yes", "yes no yes", "yes yes no"):
            self.fonts = "Fixture TrueType Identity-H " + flags + " 5 0"
            with self.subTest(flags=flags), self.assertRaisesRegex(ValueError, "embedded subsets"):
                self.run_proof()
            self.assertFalse((self.output / "proofs.json").exists())


if __name__ == "__main__":
    unittest.main()
