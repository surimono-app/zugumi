"""Check timing receipt inputs, complete raw samples and derived statistics.

This does not remeasure rendering or certify the runner's load. Recorded timer
gaps are finite observations; no latency ratio is a pass/fail performance target.
The release receipt requires one first-document call and three warm calls.
"""

import argparse
from datetime import datetime, timedelta
from hashlib import sha256
import json
from math import ceil, isclose, isfinite
from pathlib import Path
import re
from statistics import median


ROOT = Path(__file__).resolve().parents[1]
RC18_CORE_SHA256 = "56d808781c5a12d7f2163cd7dd8d3af3ab61e4146fc04fdb7cf6fa07068ac10b"
RC18_VERSION = "0.1.0-rc.18"

# Keep the release inventory independent of the producer's aggregation helpers.
CASES = (
    ("state", "state-typography-cases", "state-identifier-description"),
    ("state", "state-typography-cases", "state-identifier-implicit"),
    ("sequence", "sequence-refinement-cases", "seq-self-six"),
    ("sequence", "sequence-typography-cases", "seq-opt-two-short"),
    ("sequence", "native-refinement-cases", "native-twelve-fragments"),
    ("sequence", "sequence-refinement-cases", "seq-notes-ten"),
    ("er", "paper-cases", "er-audit-lr-preserve"),
    ("c4", "paper-cases", "c4-author-position"),
)
CAPS = {
    "before": {"state": 4, "sequence": 4, "er": 4, "c4": 3},
    "after": {"state": 4, "sequence": 4, "er": 4, "c4": 3},
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def statistics(values):
    ordered = sorted(values)
    return {
        "samples": len(values),
        "medianMs": round(median(ordered), 3),
        "p95Ms": round(ordered[ceil(.95 * len(ordered)) - 1], 3),
        "minMs": round(ordered[0], 3),
        "maxMs": round(ordered[-1], 3),
    }


def validate_environment(env, pin, browser):
    require(browser in ("chromium", "webkit"), "timing: expected browser")
    require(env["engine"] == browser and env[browser] == pin[browser], "timing: browser version")
    for key in ("playwrightPython", "pillowPython"):
        require(env[key] == pin[key], "timing: " + key)
    require(set(env["fonts"]) == set(pin["fonts"]), "timing: font inventory")
    for name, checksum in pin["fonts"].items():
        face = env["fonts"][name]
        require(face["family"] == name and face["sha256"] == checksum, "timing: font bytes")
        for key, value in pin["fontFaces"][name].items():
            require(face[key] == value, "timing: font face")


def validate_sample(row, *, label, family, phase, version, direction):
    require(row["ok"] is True and row["sourcePreserved"] is True, label + ": source/render result")
    require(row["version"] == version, label + ": SDK version")
    for key in ("elapsedMs", "maxTimerGapMs", "maxTimerLagMs"):
        require(finite(row[key]) and row[key] >= 0, label + ": finite " + key)
    require(row["elapsedMs"] > 0 and row["maxTimerGapMs"] > 0, label + ": positive elapsed/gap")
    require(isclose(row["maxTimerLagMs"], max(0, row["maxTimerGapMs"] - 16), rel_tol=0, abs_tol=1e-7),
            label + ": timer lag calculation")
    require(integer(row["timerTicks"]) and row["timerTicks"] >= 0, label + ": timer ticks")
    # Fired intervals plus the final partial interval partition the measured
    # call. Their maximum lies between their average and the whole duration;
    # with zero callbacks it equals the duration. This is an identity check,
    # not a latency ceiling or a requirement that the timer fires promptly.
    elapsed, gap, ticks = row["elapsedMs"], row["maxTimerGapMs"], row["timerTicks"]
    require(elapsed / (ticks + 1) - 1e-7 <= gap <= elapsed + 1e-7,
            label + ": timer intervals inconsistent with elapsed time/ticks")
    calls, considered = row["renderCalls"], row["considered"]
    require(integer(calls) and integer(considered) and calls == considered and 1 <= calls <= CAPS[phase][family],
            label + ": candidate count/budget differs from render calls")
    if phase in ("before", "after"):
        trials = row["trials"]
        require(isinstance(trials, list) and len(trials) == calls, label + ": candidate trial inventory")
        allowed = {"standard", "compact", "wrapped"}
        allowed.update({"state": ["state-layout"], "sequence": ["sequence-fragments"],
                        "er": ["er-readable"], "c4": []}[family])
        strategies = [trial["strategy"] for trial in trials]
        require(len(set(strategies)) == len(strategies) and set(strategies) <= allowed,
                label + ": candidate strategy inventory")
        require(all(isinstance(trial["rendered"], bool) and isinstance(trial["selected"], bool)
                    for trial in trials), label + ": candidate flags")
        selected = [trial for trial in trials if trial["selected"]]
        require(len(selected) == 1 and selected[0]["rendered"], label + ": selected candidate")
    require(row.get("sourceDirection") == direction and row.get("selectedDirection") == direction,
            label + ": authored direction")
    require(isinstance(row["fits"], bool), label + ": observed fit flag")
    require(row["profile"] in ("standard", "compact"), label + ": native profile")
    for key in ("smallestTextPt", "layoutScale"):
        require(finite(row[key]) and row[key] > 0, label + ": finite " + key)
    for key in ("widthPt", "heightPt"):
        require(finite(row["dimensions"][key]) and row["dimensions"][key] > 0,
                label + ": finite physical dimensions")
    require(integer(row["svgBytes"]) and row["svgBytes"] > 0, label + ": SVG bytes")
    require(isinstance(row["textInventorySHA256"], str) and re.fullmatch(r"[a-f0-9]{64}", row["textInventorySHA256"]),
            label + ": SVG character inventory digest")
    require(isinstance(row["diagnostics"], list) and all(
        isinstance(item, dict) and all(isinstance(item.get(key), str) and item[key] for key in ("code", "path"))
        for item in row["diagnostics"]), label + ": observed diagnostics")


def validate_phase(record, *, label, family, phase, version, direction):
    samples = record["samples"]
    require(isinstance(samples, list) and len(samples) == 4, label + ": four samples (cold one, warm three)")
    for index, row in enumerate(samples):
        validate_sample(row, label=f"{label} sample {index}", family=family, phase=phase,
                        version=version, direction=direction)
    require(record["cold"] == samples[0], label + ": cold row differs from first raw sample")
    require(record["version"] == version, label + ": phase SDK version")
    warm = samples[1:]
    expected = {
        "latency": statistics([row["elapsedMs"] for row in warm]),
        "maxTimerGap": statistics([row["maxTimerGapMs"] for row in warm]),
        "maxTimerLag": statistics([row["maxTimerLagMs"] for row in warm]),
        "renderCalls": [row["renderCalls"] for row in warm],
        "considered": [row["considered"] for row in warm],
    }
    require(record["warm"] == expected, label + ": recomputed warm statistics differ")
    return expected


def validate_record(record, *, root=ROOT, browser=None, previous_dist=None,
                    baseline_core=RC18_CORE_SHA256, baseline_version=RC18_VERSION,
                    case_specs=CASES, producer_path="scripts/benchmark_typography.py"):
    """Return an accepted receipt; raise ValueError for missing or stale evidence.

No browser is started. Optional previous_dist additionally binds the baseline
file on disk; otherwise the supplied immutable release hash is required in the
receipt. RC18 remains the default for the existing RC19 verification workflow.
"""
    try:
        return _validate_record(record, Path(root), browser, previous_dist, baseline_core, baseline_version,
                                case_specs, producer_path)
    except (KeyError, TypeError, IndexError, AttributeError, OSError) as error:
        raise ValueError(f"timing: malformed or missing evidence: {error}") from error


def _validate_record(record, root, browser, previous_dist, baseline_core, baseline_version,
                     case_specs, producer_path):
    pin = json.loads((root / "scripts/browser-lock.json").read_text())
    browser = browser or record["environment"]["engine"]
    validate_environment(record["environment"], pin, browser)
    require(record["pageErrors"] == [] and record["externalRequests"] == [], "timing: runtime/network")
    require(record["bundleSHA256"] == {
        "before": baseline_core,
        "after": digest(root / "dist/zugumi.js"),
        "mermaid": digest(root / "comparison/vendor/mermaid-12.2.0.min.js"),
    }, "timing: renderer/core/baseline bytes")
    if previous_dist is not None:
        require(digest(Path(previous_dist) / "zugumi.js") == baseline_core, "timing: baseline file")
    producer = root / producer_path
    shared_producer = root / "scripts/benchmark_typography.py"
    require(record["scriptSHA256"] == digest(producer), "timing: measured script bytes")
    if producer.resolve() != shared_producer.resolve():
        require(record["sharedProducerSHA256"] == digest(shared_producer), "timing: shared producer bytes")
    for key, expected in {"paper": "A5", "theme": "sumikei", "mode": "view", "paperFit": "auto",
                          "nativeOrientation": "preserve", "plannedScale": 1,
                          "samplesPerBuildAndCase": 4}.items():
        require(record[key] == expected and not isinstance(record[key], bool), "timing: request " + key)
    require(record["speedRatioIsGate"] is False, "timing: ratio must remain observational")
    for key in ("coldDefinition", "warmDefinition", "timerDefinition", "percentileDefinition", "timingScope"):
        require(isinstance(record[key], str) and record[key].strip(), "timing: missing method " + key)
    times = [datetime.fromisoformat(record[key]) for key in ("startedAtUTC", "finishedAtUTC")]
    require(all(value.utcoffset() == timedelta(0) for value in times) and times[1] >= times[0], "timing: UTC interval")
    for key in ("loadAverageBefore", "loadAverageAfter"):
        value = record[key]
        require(value is None or isinstance(value, list) and len(value) == 3 and all(finite(v) and v >= 0 for v in value),
                "timing: finite observed load")
    require(set(record["cases"]) == {name for _, _, name in case_specs}, "timing: exact case inventory")
    versions = {"before": baseline_version, "after": json.loads((root / "package.json").read_text())["version"]}
    for index, (family, folder, name) in enumerate(case_specs):
        case = record["cases"][name]
        label = "timing " + name
        relative = f"fixtures/{folder}/{name}.mmd"
        source = (root / relative).read_bytes()
        require(case["id"] == name and case["family"] == family and case["sourcePath"] == relative,
                label + ": source identity")
        require(case["sourceSHA256"] == sha256(source).hexdigest(), label + ": source bytes")
        require(case["candidateCaps"] == {phase: caps[family] for phase, caps in CAPS.items()},
                label + ": declared candidate caps")
        expected_order = [(["after", "before"] if (index + sample) % 2 else ["before", "after"])
                          for sample in range(4)]
        require(case["sampleOrder"] == expected_order, label + ": alternating pair order")
        directions = re.findall(r"^\s*direction\s+(LR|RL|TB|BT)\s*$", source.decode("utf-8"), re.MULTILINE)
        direction = directions[0] if family in ("state", "er") and len(directions) == 1 else None
        for phase in ("before", "after"):
            validate_phase(case[phase], label=label + " " + phase, family=family, phase=phase,
                           version=versions[phase], direction=direction)
        samples = case["before"]["samples"] + case["after"]["samples"]
        require(len({row["textInventorySHA256"] for row in samples}) == 1, label + ": SVG character inventory differs")
        before, after = case["before"], case["after"]
        ratio = lambda new, old: round(new / old, 4) if old > 0 else None
        expected_comparison = {
            "coldLatencyRatio": ratio(after["cold"]["elapsedMs"], before["cold"]["elapsedMs"]),
            "warmMedianLatencyRatio": ratio(after["warm"]["latency"]["medianMs"], before["warm"]["latency"]["medianMs"]),
            "warmP95LatencyRatio": ratio(after["warm"]["latency"]["p95Ms"], before["warm"]["latency"]["p95Ms"]),
            "warmMaxTimerGapRatio": ratio(after["warm"]["maxTimerGap"]["maxMs"], before["warm"]["maxTimerGap"]["maxMs"]),
            "coldRenderCallDelta": after["cold"]["renderCalls"] - before["cold"]["renderCalls"],
            "warmMedianRenderCallDelta": median(after["warm"]["renderCalls"]) - median(before["warm"]["renderCalls"]),
        }
        require(case["comparison"] == expected_comparison, label + ": recomputed comparison differs")
    return record


def check(path, *, root=ROOT, previous_dist=None, browser=None,
          baseline_core=RC18_CORE_SHA256, baseline_version=RC18_VERSION,
          case_specs=CASES, producer_path="scripts/benchmark_typography.py"):
    """Load and validate one engine's receipt; return the verified record."""
    record = json.loads(Path(path).read_text())
    return validate_record(record, root=root, previous_dist=previous_dist, browser=browser,
                           baseline_core=baseline_core, baseline_version=baseline_version,
                           case_specs=case_specs, producer_path=producer_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--previous-dist", type=Path)
    parser.add_argument("--browser", choices=("chromium", "webkit"))
    parser.add_argument("--baseline-core", default=RC18_CORE_SHA256)
    parser.add_argument("--baseline-version", default=RC18_VERSION)
    args = parser.parse_args()
    record = check(args.receipt, root=args.root, previous_dist=args.previous_dist, browser=args.browser,
                   baseline_core=args.baseline_core, baseline_version=args.baseline_version)
    print(record["environment"]["engine"], "8 native cases / 64 samples verified; ratios are observational")
