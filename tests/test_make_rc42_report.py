"""Synthetic controls for report selection, identity and proof pagination."""
from hashlib import sha256
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_rc42_report as report

# Independent ordered reader contract. A missing specimen must not reduce the target.
IDS = """er-comment-density same-row-self-calls ordinary-keyword-clearance nested-keyword-tabs
joint-nested-triple joint-critical-narrow joint-nested-caption authored-lr-comments
authored-lr-mixed-records authored-lr-mixed-tables authored-lr-limit nonuniform-rank-width
nonuniform-rank-width-floor10 plain-branch-rank-width plain-branch-rank-width-floor10
critical-activation-clearance compound-key-branch compound-key-branch-floor10
staggered-plain-branch staggered-plain-branch-floor10 upper-continuation-floor10
upper-continuation-floor8 lower-continuation-refusal queue-blocks block-batch-fanout""".split()


class ReportTests(unittest.TestCase):
    def test_order_and_counts(self):
        specs = report.registered_specs()
        self.assertEqual([item["id"] for item in specs], IDS)
        historical = json.dumps(specs[:23], sort_keys=True, separators=(",", ":"))
        self.assertEqual(sha256(historical.encode()).hexdigest(),
                         "b2c5b392e961a17fd24a4d9a8f74a292b7ffdf318d84822bc35efb85cbcb5e5b")
        self.assertEqual(specs[:23], report.retained.SPECS)
        self.assertEqual(report.proof_counts(specs), (50, 100))
        for bad in (specs[1:], specs[:-1] + specs[-2:-1], specs[:-2] + specs[-2:][::-1]):
            with self.assertRaises(ValueError):
                report.check_selection(bad)

    def test_empty_or_unregistered_family(self):
        with patch.object(report.release, "REQUIRED_FAMILIES", (*report.release.REQUIRED_FAMILIES, "extra")):
            with self.assertRaises(ValueError):
                report.registered_specs()
        with patch.dict(report.FAMILIES, {report.BLOCK: ((), None, None)}):
            with self.assertRaises(ValueError):
                report.registered_specs()

    def test_baseline_substitution(self):
        for spec, wrong in ((report.retained.SPECS[0], "0.1.0-rc.41"),
                            (report.BLOCK_SPECS[0], "0.1.0-rc.39")):
            with patch.object(report.release, "require_pins"), patch.object(report.release, "BASELINE_CORE", "4"*64):
                baseline = report.comparison_baseline(spec)
                report.check_baseline(spec, baseline | dict(role="another plan role"))
                for delta in (dict(version=wrong), dict(coreSHA256="0"*64)):
                    with self.assertRaises(ValueError):
                        report.check_baseline(spec, baseline | delta)

    def test_candidate_and_browser_substitution(self):
        receipt = dict(coreSHA256="a"*64, inputSHA256={"dist/index.js": "b"*64})
        for family, browser in (("er-comment-density", dict(engine="webkit")),
                                ("sequence-nested-keyword-tabs", "webkit"),
                                (report.BLOCK, dict(engine="webkit"))):
            record = dict(version=report.VERSION, coreSHA256="a"*64, moduleSHA256="b"*64,
                          browser=browser, environment=dict(engine="webkit"))
            report.check_identity(family, record, receipt, "webkit")
            for delta in (dict(version="0.1.0-rc.41"), dict(coreSHA256="c"*64), dict(browser="chromium")):
                with self.assertRaises(ValueError):
                    report.check_identity(family, record | delta, receipt, "webkit")
            if family == report.BLOCK:
                with self.assertRaises(ValueError):
                    report.check_identity(family, record | dict(moduleSHA256="c"*64), receipt, "webkit")

    def test_missing_registration_refuses_before_output(self):
        with tempfile.TemporaryDirectory() as temp:
            evidence = Path(temp) / "evidence"
            evidence.mkdir()
            output = Path(temp) / "report"
            with patch.object(report.release, "PREVIOUS_JS", {}), self.assertRaisesRegex(ValueError, "pins"):
                report.build_report(evidence, output)
            self.assertFalse(output.exists())

    def test_stage_baseline_readback_for_both_historical_encodings(self):
        planned = dict(version="0.1.0-rc.39", coreSHA256="a"*64)
        for record in (dict(baselineVersion=planned["version"], baselineCoreSHA256=planned["coreSHA256"]),
                       dict(runtimeVersions=dict(before=planned["version"]), beforeSHA256=planned["coreSHA256"])):
            report.check_record_baseline(record, planned)
            for bad in (dict(planned, version=report.VERSION), dict(planned, coreSHA256="b"*64)):
                with self.assertRaises(ValueError):
                    report.check_record_baseline(record, bad)

    def test_block_projection_binds_slots_bytes_dimensions_and_full_size(self):
        spec = report.BLOCK_SPECS[0]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "figures").mkdir()
            svg = root / f"{report.BLOCK}-webkit/{spec['id']}/A5/after/diagram.svg"
            svg.parent.mkdir(parents=True)
            svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="90pt" height="60pt"/>')
            row = dict(id=spec["id"], paper="A5", side="after", engine="webkit",
                       version=report.VERSION, svg=svg.relative_to(root).as_posix(), svgSHA256=report.digest(svg), widthPt=90, heightPt=60,
                       minPt=9, fits=True, diagnostics=[], settings={}, edges=[{}]*4)
            def project(data):
                return report.block_phase(root, root, spec, "A5", "webkit", "after", data)
            with patch.object(report, "embed_drawing", side_effect=lambda raw, dimensions: raw):
                selected = project(row)
                self.assertEqual(selected["version"], report.VERSION)
                self.assertEqual(selected["minPt"], 9)
                self.assertEqual(selected["rawSvgSHA256"], selected["svgSHA256"])
                self.assertEqual(selected["measurements"], dict(connectors=4))
                for delta in (dict(paper="A4"), dict(engine="chromium"), dict(side="before"),
                              dict(svgSHA256="0"*64), dict(widthPt=900), dict(fits=False), dict(minPt=False),
                              dict(version="0.1.0-rc.41"), dict(svg="./" + row["svg"])):
                    with self.subTest(delta=delta), self.assertRaises(ValueError):
                        project(dict(row, **delta))

    def test_gate_order_requires_real_registration_and_94_steps(self):
        pins = {name: "a"*64 for name in report.release.inherited.FROZEN_JS}
        with patch.multiple(report.release, PREVIOUS_JS=pins, BASELINE_CORE=pins["zugumi.js"],
                            CATALOGUE_SHA256={e: "c"*64 for e in report.ENGINES},
                            CATALOGUE_PATH="synthetic", FAMILY_GATES={}):
            with self.assertRaisesRegex(ValueError, "registered"):
                report.accepted_report_inputs(Path("unavailable"))
        for version, count in ((report.retained.VERSION, 94), (report.VERSION, 90), (report.VERSION, 93)):
            with patch.object(report.rc42_receipts, "verify", return_value=dict(
                    version=version, steps=[{}]*count, sourceCommit="a"*40)), self.assertRaises(ValueError):
                report.accepted_report_inputs(Path("synthetic"))

    def test_all_catalogue_labels_and_proof_version(self):
        self.assertEqual(report.CATALOGUES, (("accepted RC39", ""), ("frozen RC40 (unaccepted)", "rc40-"),
                                            ("accepted RC41", "rc41-")))
        comparison = dict(counts=dict(sharedConditions=720, retainedDiagnosticConditions=10),
                          regressions=[], newPasses=[])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(report, "checked_json", return_value=comparison) as read, \
                    patch.object(report.retained.retained, "remaining_controls", return_value=""), \
                    patch.object(report, "font_css", return_value=""):
                # The renderer gets one card per specimen from the already verified selector.
                with patch.object(report.retained, "specimen_cards", return_value=[]) as cards:
                    report.make_reader(root, root, dict(sourceCommit="a"*40, coreSHA256="b"*64),
                                       IDS, {}, True)
                    self.assertEqual(cards.call_args.args[:2], (IDS, "RC42"))
            self.assertEqual(len(read.call_args_list), 6)
            html = (root / "index.html").read_text()
            for phrase in ("accepted RC39", "frozen RC40 (unaccepted)", "accepted RC41",
                           "100 pages", "50 per book", "94 stages"):
                self.assertIn(phrase, html)

    def test_full_plan_comparison_for_all_25_specimens(self):
        from block_connector_receipts import build_stage, read_stage
        runner = report.release
        pins = {name: "a"*64 for name in runner.inherited.FROZEN_JS}
        controls = {role: Path(role) for role in ("previous", *runner.HISTORICAL_CORES, *runner.ADDITIONAL_BASELINES)}
        with patch.multiple(runner, PREVIOUS_JS=pins, BASELINE_CORE=pins["zugumi.js"],
                            CATALOGUE_SHA256={e: "c"*64 for e in report.ENGINES}, CATALOGUE_PATH="synthetic",
                            FAMILY_GATES={report.BLOCK: (build_stage, read_stage)}):
            plan = {stage.name: stage for stage in runner.stages(controls, Path("synthetic-output"),
                    report.ENGINES, Path("synthetic-runtime"), Path("synthetic-catalogue"))}
            self.assertEqual(len(plan), 94)
            for engine in report.ENGINES:
                for spec in report.registered_specs():
                    stage = plan[f'{spec["family"]}-{engine}']
                    report.check_baseline(spec, runner.stage_baseline(stage.baseline, "c"*64))
                    self.assertEqual(Path(stage.artifact), report.record_path(Path("."), spec["family"], engine))

    def test_selected_block_sources_and_duplicate_cases(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "figures").mkdir()
            inputs = dict(coreSHA256="a"*64, inputSHA256={"dist/index.js": "b"*64})
            records = {}
            for engine in report.ENGINES:
                path = report.record_path(root, report.BLOCK, engine)
                cases = []
                for spec in report.BLOCK_SPECS:
                    source_hash = report.digest(report.ROOT / spec["source"])
                    for paper in report.PAPERS:
                        pair = dict(id=spec["id"], paper=paper, sourcePath=spec["source"], sourceSHA256=source_hash)
                        for phase in ("before", "after"):
                            svg = path.parent / spec["id"] / paper / phase / "diagram.svg"
                            svg.parent.mkdir(parents=True)
                            svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="85pt" height="70pt"/>')
                            version = report.VERSION if phase == "after" else report.release.BASELINE_VERSION
                            pair[phase] = dict(id=spec["id"], paper=paper, side=phase, engine=engine, version=version,
                                svg=svg.relative_to(root).as_posix(), svgSHA256=report.digest(svg),
                                widthPt=85, heightPt=70, minPt=9, fits=True, diagnostics=[], settings={}, edges=[{}]*4)
                        cases.append(pair)
                records[engine] = dict(cases=cases, browser=dict(engine=engine), version=report.VERSION,
                                       coreSHA256="a"*64, moduleSHA256="b"*64)
                path.write_text(json.dumps(records[engine]))
            with patch.object(report.release, "require_pins"), patch.object(report.release, "BASELINE_CORE", "d"*64), \
                    patch.object(report, "embed_drawing", side_effect=lambda raw, dimensions: raw):
                result = report.select_blocks(root, root, inputs, report.BLOCK_SPECS)
                self.assertEqual([item["id"] for item in result], IDS[-2:])
                for item in result:
                    self.assertEqual((root / item["source"]).read_bytes(),
                                     (report.ROOT / item["sourcePath"]).read_bytes())
                    for papers in item["browsers"].values():
                        for phases in papers.values():
                            self.assertEqual(phases["before"]["version"], report.release.BASELINE_VERSION)
                            self.assertEqual(phases["after"]["version"], report.VERSION)
                record = records["webkit"]
                record["cases"].append(record["cases"][0])
                report.record_path(root, report.BLOCK, "webkit").write_text(json.dumps(record))
                with self.assertRaisesRegex(ValueError, "manuscript"):
                    report.select_blocks(root, root, inputs, report.BLOCK_SPECS)
