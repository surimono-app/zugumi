"""Timing receipts must retain every sample and match their measured inputs."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark_typography import CASES, CANDIDATE_CAPS, comparisons, phase_summary
from verify_typography_timing import RC18_CORE_SHA256, check, validate_record


class TypographyTimingTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory(prefix="typography-timing-check-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        for name, data in (
            ("dist/zugumi.js", b"current render bundle"),
            ("comparison/vendor/mermaid-12.2.0.min.js", b"pinned Mermaid bundle"),
            ("scripts/benchmark_typography.py", b"the measured benchmark script"),
            ("scripts/browser-lock.json", (ROOT / "scripts/browser-lock.json").read_bytes()),
            ("package.json", b'{"version":"0.1.0-rc.19"}'),
        ):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        pin = json.loads((self.root / "scripts/browser-lock.json").read_text())
        self.record = {
            "environment": {
                "engine": "chromium", "chromium": pin["chromium"],
                "playwrightPython": pin["playwrightPython"],
                "pillowPython": pin["pillowPython"],
                "fonts": {name: {"family": name, "sha256": digest, **pin["fontFaces"][name]}
                          for name, digest in pin["fonts"].items()},
            },
            "startedAtUTC": "2026-12-04T10:00:00+00:00",
            "finishedAtUTC": "2026-12-04T10:01:00+00:00",
            "loadAverageBefore": [1, 2, 3], "loadAverageAfter": [1, 2, 3],
            "paper": "A5", "theme": "sumikei", "mode": "view", "paperFit": "auto",
            "nativeOrientation": "preserve", "plannedScale": 1,
            "samplesPerBuildAndCase": 4, "speedRatioIsGate": False,
            "coldDefinition": "First call in a fresh document; assets already loaded.",
            "warmDefinition": "Three subsequent calls, alternating build order.",
            "timerDefinition": "Maximum interval and final partial interval during render.",
            "percentileDefinition": "Nearest rank; three warm samples so p95 is maximum.",
            "timingScope": "Complete renderDiagram call, excludes result inspection.",
            "scriptSHA256": self.hash("scripts/benchmark_typography.py"),
            "bundleSHA256": {"before": RC18_CORE_SHA256, "after": self.hash("dist/zugumi.js"),
                             "mermaid": self.hash("comparison/vendor/mermaid-12.2.0.min.js")},
            "pageErrors": [], "externalRequests": [], "cases": {},
        }
        for index, (family, folder, name) in enumerate(CASES):
            relative = f"fixtures/{folder}/{name}.mmd"
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"fixture {name}\n" + ("direction LR\n" if family in ("state", "er") else ""))
            row = {
                "id": name, "family": family, "sourcePath": relative,
                "sourceSHA256": self.hash(relative),
                "candidateCaps": {phase: caps[family] for phase, caps in CANDIDATE_CAPS.items()},
                "sampleOrder": [(["after", "before"] if (index + sample) % 2 else ["before", "after"])
                                for sample in range(4)],
            }
            for phase, release, multiplier in (("before", "18", 1), ("after", "19", 3)):
                samples = []
                for sample in range(4):
                    elapsed = (40 + sample * 10) * multiplier
                    samples.append({
                        "ok": True, "version": "0.1.0-rc." + release,
                        "elapsedMs": elapsed, "maxTimerGapMs": elapsed / 2,
                        "maxTimerLagMs": max(0, elapsed / 2 - 16), "timerTicks": 2,
                        "renderCalls": 1, "considered": 1, "sourcePreserved": True,
                        "diagnostics": [], "fits": True,
                        "dimensions": {"widthPt": 200, "heightPt": 100}, "svgBytes": 100,
                        "smallestTextPt": 9, "layoutScale": 1, "profile": "standard",
                        "sourceDirection": "LR" if family in ("state", "er") else None,
                        "selectedDirection": "LR" if family in ("state", "er") else None,
                        "trials": [{"strategy": "standard", "rendered": True, "selected": True}],
                        "textInventorySHA256": "a" * 64,
                    })
                row[phase] = phase_summary(samples)
            row["comparison"] = comparisons(row["before"], row["after"])
            self.record["cases"][name] = row
        self.first = self.record["cases"][CASES[0][2]]

    def hash(self, relative):
        return sha256((self.root / relative).read_bytes()).hexdigest()

    def validate(self, record=None):
        return validate_record(record or self.record, root=self.root, browser="chromium")

    def test_complete_record_allows_a_threefold_observed_latency(self):
        self.assertIs(self.validate(), self.record)
        path = self.root / "timing.json"
        path.write_text(json.dumps(self.record))
        self.assertEqual(check(path, root=self.root, browser="chromium"), self.record)

    def rc20_record(self):
        """Use another frozen baseline without changing the legacy default."""
        previous = self.root / "baseline-rc19"
        previous.mkdir()
        (previous / "zugumi.js").write_bytes(b"frozen RC19 render bundle")
        checksum = self.hash("baseline-rc19/zugumi.js")
        self.record["bundleSHA256"]["before"] = checksum
        (self.root / "package.json").write_text('{"version":"0.1.0-rc.20"}')
        for case in self.record["cases"].values():
            for phase, release in (("before", "19"), ("after", "20")):
                for row in case[phase]["samples"]:
                    row["version"] = "0.1.0-rc." + release
                case[phase] = phase_summary(case[phase]["samples"])
            case["comparison"] = comparisons(case["before"], case["after"])
        return previous, checksum

    def test_explicit_baseline_verifies_rc19_to_rc20_without_a_speed_gate(self):
        previous, checksum = self.rc20_record()
        options = dict(root=self.root, browser="chromium", previous_dist=previous,
                       baseline_core=checksum, baseline_version="0.1.0-rc.19")
        self.assertIs(validate_record(self.record, **options), self.record)
        path = self.root / "rc20-timing.json"
        path.write_text(json.dumps(self.record))
        self.assertEqual(check(path, **options), self.record)
        self.assertEqual(self.first["comparison"]["warmMedianLatencyRatio"], 3)
        with self.assertRaisesRegex(ValueError, "baseline bytes"):
            self.validate()

    def test_explicit_baseline_rejects_other_release_hash_version_or_file(self):
        previous, checksum = self.rc20_record()
        options = dict(root=self.root, browser="chromium", previous_dist=previous,
                       baseline_core=checksum, baseline_version="0.1.0-rc.19")
        for replacement, message in (({"baseline_core": RC18_CORE_SHA256}, "baseline bytes"),
                                     ({"baseline_version": "0.1.0-rc.18"}, "SDK version")):
            with self.subTest(replacement=replacement), self.assertRaisesRegex(ValueError, message):
                validate_record(self.record, **{**options, **replacement})
        (previous / "zugumi.js").write_bytes(b"modified baseline render bundle")
        with self.assertRaisesRegex(ValueError, "baseline file"):
            validate_record(self.record, **options)

    def test_missing_case_or_warm_sample_is_rejected(self):
        bad = deepcopy(self.record)
        del bad["cases"][CASES[-1][2]]
        with self.assertRaisesRegex(ValueError, "case inventory"):
            self.validate(bad)
        self.first["after"]["samples"].pop()
        with self.assertRaisesRegex(ValueError, "four samples"):
            self.validate()

    def test_changed_source_hash_or_file_is_rejected(self):
        self.first["sourceSHA256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "source"):
            self.validate()
        self.first["sourceSHA256"] = self.hash(self.first["sourcePath"])
        (self.root / self.first["sourcePath"]).write_text("changed fixture\n")
        with self.assertRaisesRegex(ValueError, "source"):
            self.validate()

    def test_changed_renderer_baseline_script_or_browser_is_rejected(self):
        for key in ("after", "before", "mermaid"):
            bad = deepcopy(self.record)
            bad["bundleSHA256"][key] = "0" * 64
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.validate(bad)
        for key, value in (("scriptSHA256", "0" * 64), ("environment", {"engine": "webkit"})):
            bad = deepcopy(self.record)
            bad[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.validate(bad)

    def test_candidate_inventory_is_required_for_both_releases(self):
        # RC18 already publishes candidate trials. Neither cold nor warm rows
        # may retain the older RC17 exemption from the inventory proof.
        for phase in ("before", "after"):
            for sample_index in (0, 1):
                for mutation in ("missing", "duplicate", "unselected", "count", "counter", "budget", "unrendered", "direction"):
                    bad = deepcopy(self.record)
                    sample = bad["cases"][CASES[0][2]][phase]["samples"][sample_index]
                    if mutation == "missing":
                        del sample["trials"]
                    elif mutation == "duplicate":
                        sample.update(renderCalls=2, considered=2)
                        sample["trials"].append(dict(sample["trials"][0]))
                    elif mutation == "unselected":
                        sample["trials"][0]["selected"] = False
                    elif mutation == "count":
                        sample.update(renderCalls=2, considered=2)
                    elif mutation == "counter":
                        sample["considered"] = 2
                    elif mutation == "budget":
                        sample.update(renderCalls=5, considered=5)
                    elif mutation == "unrendered":
                        sample["trials"][0]["rendered"] = False
                    else:
                        sample["trials"][0]["strategy"] = "direction"
                    # Recompute the aggregate receipt too. An invalid trial
                    # must be rejected on its own, not merely because counts
                    # or comparisons still describe the pre-mutation sample.
                    changed = bad["cases"][CASES[0][2]]
                    changed[phase] = phase_summary(changed[phase]["samples"])
                    changed["comparison"] = comparisons(changed["before"], changed["after"])
                    with self.subTest(phase=phase, sample=sample_index, mutation=mutation), self.assertRaises(ValueError):
                        self.validate(bad)

    def test_rc17_version_is_not_an_rc18_baseline(self):
        self.first["before"]["samples"][1]["version"] = "0.1.0-rc.17"
        with self.assertRaisesRegex(ValueError, "SDK version"):
            self.validate()

    def test_forged_latency_and_timer_summaries_are_rejected(self):
        for metric, field in (("latency", "medianMs"), ("latency", "p95Ms"),
                              ("maxTimerGap", "maxMs"), ("maxTimerLag", "minMs")):
            bad = deepcopy(self.record)
            bad["cases"][CASES[0][2]]["after"]["warm"][metric][field] = 1
            with self.subTest(metric=metric, field=field), self.assertRaisesRegex(ValueError, "statistics"):
                self.validate(bad)

    def test_timer_gap_larger_than_elapsed_is_rejected_after_reaggregation(self):
        samples = self.first["after"]["samples"]
        row = samples[1]
        row["maxTimerGapMs"] = row["elapsedMs"] * 2
        row["maxTimerLagMs"] = row["maxTimerGapMs"] - 16
        self.first["after"] = phase_summary(samples)
        self.first["comparison"] = comparisons(self.first["before"], self.first["after"])
        with self.assertRaisesRegex(ValueError, "timer intervals"):
            self.validate()

    def test_zero_ticks_require_full_elapsed_gap_after_reaggregation(self):
        samples = self.first["after"]["samples"]
        samples[1]["timerTicks"] = 0
        # The synthetic gap is half the elapsed time. With no fired callback,
        # the measured final partial interval must instead cover the full call.
        self.first["after"] = phase_summary(samples)
        self.first["comparison"] = comparisons(self.first["before"], self.first["after"])
        with self.assertRaisesRegex(ValueError, "timer intervals"):
            self.validate()

    def test_nonfinite_timings_and_forged_ratio_are_rejected(self):
        for field in ("elapsedMs", "maxTimerGapMs", "maxTimerLagMs"):
            for value in (float("nan"), float("inf")):
                bad = deepcopy(self.record)
                bad["cases"][CASES[0][2]]["after"]["samples"][1][field] = value
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, "finite"):
                    self.validate(bad)
        self.first["comparison"]["warmMedianLatencyRatio"] = 1
        with self.assertRaisesRegex(ValueError, "comparison"):
            self.validate()

    def test_cold_duplicate_source_direction_and_inventory_are_checked(self):
        for mutation in ("cold", "source", "direction", "inventory"):
            bad = deepcopy(self.record)
            phase = bad["cases"][CASES[0][2]]["after"]
            if mutation == "cold":
                phase["cold"] = {**phase["cold"], "elapsedMs": 1}
            elif mutation == "source":
                phase["samples"][1]["sourcePreserved"] = False
            elif mutation == "direction":
                phase["samples"][1]["selectedDirection"] = "RL"
            else:
                phase["samples"][1]["textInventorySHA256"] = "b" * 64
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.validate(bad)


if __name__ == "__main__":
    unittest.main()
