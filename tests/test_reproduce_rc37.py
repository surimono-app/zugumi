"""RC37 must execute all retained controls with their original defect builds."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import rc37_receipts as receipts
import reproduce_rc36 as previous
import reproduce_rc37 as release
import verify_frozen_acceptance as verifier
from reproduce_rc34 import Stage
from test_verify_frozen_acceptance import AcceptanceFixture


class ReleasePlanTests(unittest.TestCase):
    def test_new_plan_preserves_all_fifty_previous_checks_and_adds_six(self):
        root = Path("/fictional-source")
        output = root / "evidence/rc37/new"
        controls = {role: root / role for role in ("previous", *release.HISTORICAL_CORES)}
        stages = list(release.stages(controls, output, release.ENGINES,
                                     root / "runtime.zip", root / release.CATALOGUE_PATH))
        inherited = {"previous": controls["rc35"],
                     **{role: controls[role] for role in previous.HISTORICAL_CORES}}
        old = list(previous.stages(inherited, output, release.ENGINES,
                                   root / "runtime.zip", root / release.CATALOGUE_PATH))
        self.assertEqual(len(old), 50)
        self.assertEqual(len(stages), 56)
        self.assertEqual(len({stage.name for stage in stages}), 56)
        self.assertEqual(len({stage.artifact for stage in stages}), 56)
        current = {stage.name: stage for stage in stages}
        for before in old:
            with self.subTest(stage=before.name):
                after = current[before.name]
                if before.name.startswith("catalogue-comparison-"):
                    self.assertEqual(after.baseline, "previous")
                    values = list(after.command)
                    self.assertEqual(values[values.index("--before-version") + 1], previous.VERSION)
                    self.assertEqual(values[values.index("--after-version") + 1], release.VERSION)
                    self.assertEqual(values[values.index("--before-bundle") + 1], controls["previous"] / "zugumi.js")
                else:
                    self.assertEqual(after.command, before.command)
                    self.assertEqual(after.baseline, "rc35" if before.baseline == "previous" else before.baseline)
        self.assertEqual(set(current) - {s.name for s in old}, {
            family + "-" + engine for family, _ in release.NEW_FOCUSED_STAGES for engine in release.ENGINES
        })

    def test_baseline_and_catalogue_pins_identify_exact_final_rc36(self):
        self.assertEqual(release.BASELINE_VERSION, "0.1.0-rc.36")
        self.assertEqual(release.BASELINE_CORE, "3b8a685623ad9e2cae3b91ff49ed2460013e70b9ec5a58205dd64784b9d528b8")
        self.assertEqual(release.HISTORICAL_CORES["rc35"], previous.BASELINE_CORE)
        self.assertEqual(len(release.HISTORICAL_CORES), 7)
        root = Path(__file__).resolve().parents[1]
        for engine, checksum in release.CATALOGUE_SHA256.items():
            self.assertEqual(sha256((root / release.CATALOGUE_PATH / f"development-{engine}.json").read_bytes()).hexdigest(), checksum)

    def test_an_older_receipt_cannot_be_relabelled_as_current_acceptance(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = AcceptanceFixture(Path(directory))
            with self.assertRaisesRegex(ValueError, "kind"):
                verifier.verify_acceptance(fixture.evidence, fixture.root, release=release)


class FeatureReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="rc37-receipt-")
        self.addCleanup(self.temporary.cleanup)
        self.output = Path(self.temporary.name)
        self.root = Path(__file__).resolve().parents[1]
        self.family = "sequence-self-label-clearance"
        self.stage = Stage(self.family + "-chromium", (), "feature/chromium.json", "previous")
        self.path = self.output / self.stage.artifact
        self.path.parent.mkdir()
        self.lock = json.loads((self.root / "scripts/browser-lock.json").read_text())
        environment = {"engine": "chromium", **{k: self.lock[k] for k in ("chromium", "playwrightPython", "pillowPython")},
                       "fonts": {name: {"family": name, "sha256": value, **self.lock["fontFaces"][name]}
                                 for name, value in self.lock["fonts"].items()}}
        theme_file = "fixtures/themes/shiokaze.json"
        self.theme = json.loads((self.root / theme_file).read_text())
        self.identities = {"dist/zugumi.js": "a" * 64, receipts.FEATURE_PRODUCERS[self.family]: "c" * 64,
                           theme_file: sha256((self.root / theme_file).read_bytes()).hexdigest()}
        self.baseline = {"coreSHA256": "b" * 64, "version": release.BASELINE_VERSION}
        cases = {}
        for name in ("self-tight", "self-markers", "self-authored-frame", "self-authored-message-control"):
            for paper in ("A4", "A5"):
                for suffix, fit, appearance in (("auto", "auto", None), ("fixed", "fixed", None), ("padding", "auto", {"paddingPt": 8})):
                    key = f"{name}-{paper}-{suffix}"
                    cases[key] = self.pair(key, f"fixtures/rc37-sequence-self-cases/{name}.mmd",
                        dict(paper=paper, paperFit=fit, theme="sumikei", plannedScale=1, appearance=appearance))
        for name, theme in (("benigara", "benigara"), ("shiokaze", self.theme)):
            for paper in ("A4", "A5"):
                for fit in ("auto", "fixed"):
                    key = f"self-tight-theme-{name}-{paper}-{fit}"
                    cases[key] = self.pair(key, "fixtures/rc37-sequence-self-cases/self-tight.mmd",
                        dict(paper=paper, paperFit=fit, theme=theme, plannedScale=1, appearance=None))
        for scale, suffix in ((.75, "075"), (1.25, "125")):
            for fit in ("auto", "fixed"):
                key = f"self-tight-scale-{suffix}-A5-{fit}"
                cases[key] = self.pair(key, "fixtures/rc37-sequence-self-cases/self-tight.mmd",
                    dict(paper="A5", paperFit=fit, theme="sumikei", plannedScale=scale, appearance=None))
        self.assertEqual(len(cases), 36)
        self.data = dict(passed=True, version=release.VERSION, environment=environment,
                         coreSHA256="a" * 64, beforeSHA256="b" * 64, producerSHA256="c" * 64,
                         cases=cases, failures=[])
        controls = {}
        for name in ("available", "idempotent", "source-mismatch", "actor-alias", "frame-identity", "root-transform",
                     "actor-transform", "unknown-curve", "unknown-marker", "activation-owner", "actor-box-overflow",
                     "oversized-caption-patch", "invalid-paper-width", "measurement-failure", "late-measurement-failure", "write-failure"):
            for paper in ("A4", "A5"):
                key = name + "-" + paper
                source = cases[f"self-tight-{paper}-auto"]["source"]
                row = dict(passed=True, kind=name, source=source, sourceSHA256=sha256(source.encode()).hexdigest(),
                           applied=name == "available", unchanged=name != "available",
                           firstApplied=True if name == "idempotent" else None,
                           trips=1 if "failure" in name else 0,
                           writes=1 if name in ("available", "late-measurement-failure", "write-failure") else 0,
                           audit=dict(signature="fictional audit", contacts=[]))
                for phase in ("before", "after"):
                    filename = f"control-{key}-{phase}.svg"
                    attr = ' data-changed="true"' if name == "available" and phase == "after" else ''
                    checksum = self.save(filename, '<svg xmlns="http://www.w3.org/2000/svg"' + attr + '/>')
                    row[phase + "SVGFile"] = filename
                    row[phase + "SVGSHA256"] = checksum
                controls[key] = row
        self.data["directControls"] = controls
        self.key = "self-tight-A4-auto"

    def save(self, filename, raw):
        (self.path.parent / filename).write_text(raw)
        return sha256(raw.encode()).hexdigest()

    def pair(self, key, source_file, request):
        # These small fictional drawings exercise receipt identity only.
        source = "sequenceDiagram\nparticipant A\nA->>A: Fictional message\n"
        source_hash = sha256(source.encode()).hexdigest()
        self.identities[source_file] = source_hash
        result = dict(source=source, sourceFile=source_file, sourceSHA256=source_hash, request=request)
        for phase in ("before", "after"):
            filename = f"{key}-{phase}.svg"
            checksum = self.save(filename, '<svg xmlns="http://www.w3.org/2000/svg"><text>Fictional receipt only</text></svg>')
            result[phase] = dict(sourcePreserved=True, fits=True, widthPt=100, heightPt=120,
                                 svgFile=filename, svgSHA256=checksum)
        return result

    def validate(self):
        self.path.write_text(json.dumps(self.data))
        receipts.validate_stage_receipt(self.stage, self.output, self.identities,
                                        self.baseline, release.VERSION, self.lock)

    def test_complete_source_bound_saved_comparison_is_accepted(self):
        self.validate()

    def test_failed_or_incomplete_feature_cannot_pass(self):
        original = deepcopy(self.data)
        for change in ({"passed": False}, {"cases": {}}, {"producerSHA256": "d" * 64},
                       {"partial": True}, {"developmentOnly": True}, {"directControls": {}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.data = {**deepcopy(original), **change}
                self.validate()

    def test_changed_source_and_saved_svg_are_rejected(self):
        row = self.data["cases"][self.key]
        source = row["source"]
        row["source"] += "A->>A: not recorded\n"
        with self.assertRaisesRegex(ValueError, "frozen fixture|control source differs"):
            self.validate()
        row["source"] = source
        (self.path.parent / row["after"]["svgFile"]).write_text("different bytes")
        with self.assertRaisesRegex(ValueError, "SVG differs"):
            self.validate()

    def test_duplicate_saved_paths_do_not_stand_in_for_separate_conditions(self):
        self.data["cases"]["self-tight-A4-fixed"]["after"] = self.data["cases"][self.key]["after"].copy()
        with self.assertRaisesRegex(ValueError, "reuse"):
            self.validate()

    def test_unsafe_paths_or_symlinked_saved_drawings_are_rejected(self):
        row = self.data["cases"][self.key]["after"]
        name = row["svgFile"]
        row["svgFile"] = "../../outside.svg"
        with self.assertRaises(ValueError):
            self.validate()
        row["svgFile"] = name
        target = self.path.parent / name
        target.unlink()
        target.symlink_to(self.path.parent / self.data["cases"][self.key]["before"]["svgFile"])
        with self.assertRaisesRegex(ValueError, "SVG differs"):
            self.validate()

    def test_equal_count_cannot_replace_a_required_self_condition(self):
        self.data["cases"]["replacement-auto"] = self.data["cases"].pop("self-tight-A5-fixed")
        with self.assertRaises(ValueError):
            self.validate()

    def test_self_request_and_fixture_must_match_the_named_condition(self):
        original = deepcopy(self.data)
        mutations = (("self-tight-A4-fixed", "request", dict(paper="A4", paperFit="auto", theme="sumikei", plannedScale=1, appearance=None)),
                     ("self-tight-theme-shiokaze-A5-auto", "request", dict(paper="A5", paperFit="auto", theme="sumikei", plannedScale=1, appearance=None)),
                     ("self-tight-scale-075-A5-auto", "request", dict(paper="A5", paperFit="auto", theme="sumikei", plannedScale=1, appearance=None)),
                     ("self-authored-frame-A4-auto", "sourceFile", "fixtures/rc37-sequence-self-cases/self-tight.mmd"))
        for key, field, value in mutations:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.data = deepcopy(original)
                self.data["cases"][key][field] = value
                self.validate()

    def test_equal_count_cannot_replace_a_required_self_control(self):
        self.data["directControls"]["invented-A4"] = self.data["directControls"].pop("write-failure-A4")
        with self.assertRaises(ValueError):
            self.validate()

    def test_direct_self_controls_require_observed_success_and_rollback(self):
        original = deepcopy(self.data)
        mutations = (("available-A4", {"applied": False}), ("idempotent-A5", {"firstApplied": None}),
                     ("unknown-curve-A4", {"unchanged": False}), ("actor-alias-A5", {"sourceSHA256": "0" * 64}),
                     ("source-mismatch-A4", {"kind": "actor-alias"}))
        for key, fields in mutations:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.data = deepcopy(original)
                self.data["directControls"][key].update(fields)
                self.validate()

    def test_direct_self_faults_must_reach_measurement_or_write_failure(self):
        original = deepcopy(self.data)
        for key, fields in (("measurement-failure-A4", {"trips": 0}),
                            ("write-failure-A5", {"trips": 0}),
                            ("late-measurement-failure-A5", {"writes": 0})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.data = deepcopy(original)
                self.data["directControls"][key].update(fields)
                self.validate()

    def er_receipt(self):
        self.family = "er-single-table-width"
        self.stage = Stage(self.family + "-chromium", (), "feature/chromium.json", "previous")
        self.identities[receipts.FEATURE_PRODUCERS[self.family]] = "c" * 64
        sources = {name: f"fixtures/rc37-er-single-table-cases/{name}.mmd" for name in
                   ("audit-table", "event-log", "authored-rows", "two-tables", "no-comments", "long-identifier")}
        sources.update({"unbroken-name": "fixtures/rc31-er-cases/unbroken-name-control.mmd",
                        "unbroken-reference": "fixtures/rc36-er-cases/unbroken-reference-tb.mmd"})
        cases = {}
        for name, source in sources.items():
            for paper in ("A4", "A5"):
                for fit in ("auto", "fixed"):
                    key = f"{name}-{paper}-{fit}"
                    cases[key] = self.pair(key, source, dict(paper=paper, fit=fit, orientation="auto" if name == "unbroken-name" else "preserve"))
        extras = {
            "padding": {"appearance": {"paddingPt": 12}},
            "required-padding": {"theme": {"schemaVersion": 1, "id": "er-single-table-padding", "version": "1", "sizes": {"paddingPt": 12}, "requiredProperties": ["sizes.paddingPt"]}},
            "font-floor": {"minFontSizePt": 10}, "scale-08": {"plannedScale": .8}, "scale-12": {"plannedScale": 1.2},
            "benigara": {"themeName": "benigara"},
            "custom-theme": {"theme": {"schemaVersion": 1, "id": "er-single-table-colors", "version": "1", "colors": {"paper": "#f5f0e8", "ink": "#263849", "rule": "#536577"}}},
            "strict-proof": {"mode": "proof"}, "candidate-render-failure": {"failCandidate": "render"},
            "candidate-measure-failure": {"failCandidate": "measurement"}}
        for suffix, extra in extras.items():
            key = "audit-table-A5-" + suffix
            cases[key] = self.pair(key, sources["audit-table"], dict(paper="A5", fit="auto", orientation="preserve", **extra))
        self.assertEqual(len(cases), 42)
        self.data["cases"] = cases

    def test_complete_er_matrix_is_accepted(self):
        self.er_receipt()
        self.validate()

    def test_equal_count_and_wrong_options_cannot_hide_missing_er_controls(self):
        self.er_receipt()
        original = deepcopy(self.data)
        self.data["cases"]["replacement"] = self.data["cases"].pop("audit-table-A5-required-padding")
        with self.assertRaises(ValueError):
            self.validate()
        self.data = original
        self.data["cases"]["audit-table-A5-candidate-render-failure"]["request"]["failCandidate"] = "measurement"
        with self.assertRaises(ValueError):
            self.validate()

    def language_receipt(self):
        import inspect_svg_language_context as language
        self.family = "svg-language-context"
        self.stage = Stage(self.family + "-chromium", (), "feature/chromium.json", "previous")
        self.identities[receipts.FEATURE_PRODUCERS[self.family]] = "c" * 64
        self.identities["tests/browser_svg_language_context.ts"] = "e" * 64
        self.data["probeSHA256"] = "e" * 64
        cases = {}
        metric = dict(text="Fictional", width=12, height=8, x=1, y=2)
        for paper in ("A4", "A5"):
            pair = self.pair("language-" + paper, "fixtures/rc37-er-single-table-cases/audit-table.mmd", dict(paper=paper, theme="benigara", paperFit="auto"))
            for phase in ("before", "after"):
                lang = None if phase == "before" else "ja"
                attr = '' if lang is None else ' lang="ja"'
                raw = '<svg xmlns="http://www.w3.org/2000/svg"' + attr + '><text>Fictional</text></svg>'
                row = pair[phase]
                row["svgSHA256"] = self.save(row["svgFile"], raw)
                row.update(live=[metric.copy()], reopened=[metric.copy()], metricsMatch=True, language=lang)
                if phase == "before":
                    row["reopened"][0]["width"] = 12.8
                    row["metricsMatch"] = False
            cases[paper] = pair
        self.data["cases"] = cases
        controls = {}
        for name, spec in language.controls().items():
            attrs = ''
            if spec["expected"] is not None:
                attrs += ' lang="' + spec["expected"] + '"'
            if "expectedXml" in spec:
                attrs += ' xml:lang="' + spec["expectedXml"] + '"'
            raw = '<svg xmlns="http://www.w3.org/2000/svg"' + attrs + '><text>Fictional</text><text ' + spec.get("child", "") + '>Fictional</text></svg>'
            filename = "language-control-" + name + ".svg"
            values = [dict(metric, language=None, xmlLanguage=None, font="Test"), dict(metric, language=None, xmlLanguage=None, font="Test")]
            if name == "nested-lang": values[1]["language"] = "en"
            if name == "nested-xml": values[1]["xmlLanguage"] = "ja"
            observed = dict(language=spec["expected"], xmlLanguage=spec.get("expectedXml"), texts=values)
            controls[name] = dict(passed=True, context=spec, live=deepcopy(observed), reopened=deepcopy(observed),
                                 svgFile=filename, svgSHA256=self.save(filename, raw))
        self.data["controls"] = controls

    def test_language_receipt_requires_complete_context_and_probe(self):
        self.language_receipt()
        self.validate()
        del self.data["controls"]["root-empty"]
        with self.assertRaisesRegex(ValueError, "inheritance controls"):
            self.validate()

    def test_language_receipt_rejects_a_changed_saved_language(self):
        self.language_receipt()
        self.data["cases"]["A4"]["after"]["language"] = "en"
        with self.assertRaises(ValueError):
            self.validate()

    def test_language_baseline_must_reproduce_its_standalone_measurement_defect(self):
        self.language_receipt()
        row = self.data["cases"]["A4"]["before"]
        row["reopened"] = deepcopy(row["live"])
        row["metricsMatch"] = True
        with self.assertRaises(ValueError):
            self.validate()

    def test_saved_xml_cannot_contradict_an_unchanged_passing_language_row(self):
        self.language_receipt()
        row = self.data["cases"]["A4"]["after"]
        path = self.path.parent / row["svgFile"]
        row["svgSHA256"] = self.save(row["svgFile"], path.read_text().replace('lang="ja"', 'lang="en"'))
        with self.assertRaises(ValueError):
            self.validate()

    def test_language_metrics_are_recomputed_and_finite(self):
        self.language_receipt()
        original = deepcopy(self.data)
        for changed in (dict(width=12.5), dict(x=float("nan")), dict(height=True), dict(text="Another label")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.data = deepcopy(original)
                self.data["cases"]["A5"]["after"]["reopened"][0].update(changed)
                self.validate()

    def test_control_declarations_and_nested_author_language_are_bound_to_xml(self):
        self.language_receipt()
        row = self.data["controls"]["nested-lang"]
        path = self.path.parent / row["svgFile"]
        row["svgSHA256"] = self.save(row["svgFile"], path.read_text().replace('<text lang="en">', '<text lang="ja">'))
        with self.assertRaises(ValueError):
            self.validate()

    def test_equal_count_cannot_replace_a_language_paper(self):
        self.language_receipt()
        self.data["cases"]["extra-A4"] = self.data["cases"].pop("A5")
        with self.assertRaises(ValueError):
            self.validate()


if __name__ == "__main__":
    unittest.main()
