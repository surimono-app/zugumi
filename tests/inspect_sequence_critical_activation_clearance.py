"""Reproduce the critical tab/activation overlap through the public API.

The target must remove the two existing A4 contacts at unchanged type, event
times, columns and page dimensions. A5 may use a shorter bevel at unchanged
keyword insets; explicit presentation remains protected.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
from browser_env import browser_session, clean_consumer, write_json
from inspect_sequence_participant_wrap import capture
from inspect_sequence_self_label_clearance import INSTALL_COUNTER, COUNTER
from inspect_sequence_tab_padding import tab_event_contacts
from inspect_sequence_lanes import INK
from sequence_keyword_measurement import KEYWORD_GEOMETRY
from sequence_critical_activation_measurement import CRITICAL_FRAME_GEOMETRY
from sequence_critical_activation_controls import DIRECT
from sequence_critical_activation_receipts import (BASELINE_CORE, BASELINE_SOURCE, CONTROL_NAMES, COMPACT_CONTROL_NAMES,
    critical_activation_conditions, critical_activation_inputs, validate_critical_frame_pair, validate_critical_frame_bevel_pair)


def require(condition, message):
    if not condition:
        raise ValueError(message)

def receipt_versions(version, observed):
    """Keep the observed comparison runtime separate from the candidate."""
    return dict(version=version, runtimeVersion=observed["after"],
                baselineRuntimeVersion=observed["before"], baselineVersion=observed["before"])


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "svg").mkdir(exist_ok=True)
    distributions = {"before": args.previous_dist, "after": args.dist}
    hashes = {phase: sha256((dist / "zugumi.js").read_bytes()).hexdigest() for phase, dist in distributions.items()}
    modules = {phase: sha256((dist / "index.js").read_bytes()).hexdigest() for phase, dist in distributions.items()}
    distribution_hashes = {phase: {name: sha256((dist / name).read_bytes()).hexdigest()
        for name in ("zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js")} for phase, dist in distributions.items()}
    assert hashes["before"] == BASELINE_CORE, "Expected the unaccepted RC40 source checkpoint."
    inputs = critical_activation_inputs(ROOT)
    frozen = {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in inputs}
    cases, controls, compact_controls, failures, errors, versions = {}, {}, {}, [], [], {}
    with tempfile.TemporaryDirectory(prefix="zugumi-critical-activation-") as temp:
        temporary = Path(temp)
        for entry, output in (("browser_native_readability.ts", "audit.js"), ("browser_sequence_critical_activation.ts", "critical.js")):
            subprocess.run(["bun", "build", str(ROOT / "tests" / entry), "--target", "browser", "--format", "iife",
                            "--outfile", str(temporary / output)], check=True, capture_output=True, text=True)
        (args.output / "probes").mkdir(exist_ok=True)
        compiled = {}
        for name in ("audit.js", "critical.js"):
            content = (temporary / name).read_bytes()
            (args.output / "probes" / name).write_bytes(content)
            compiled[name] = sha256(content).hexdigest()
        (temporary / "host.html").write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><script src="audit.js"></script><script src="critical.js"></script><body></body></html>')
        with browser_session(engine=args.browser, strict=args.strict_environment) as (context, environment, network):
            saved = context.new_page()
            saved.on("pageerror", lambda error: errors.append(str(error)))
            saved.goto((temporary / "host.html").as_uri())
            saved.evaluate("()=>{globalThis.captureCriticalFrameGeometry=(" + CRITICAL_FRAME_GEOMETRY + ");globalThis.captureKeywordGeometry=(" + KEYWORD_GEOMETRY + ");}")
            for phase, dist in distributions.items():
                with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    local_probe = Path(unquote(urlparse(page.url).path)).parent / "critical-frame-probe.js"
                    local_probe.write_bytes((temporary / "critical.js").read_bytes())
                    page.add_script_tag(url=local_probe.as_uri())
                    versions[phase] = page.evaluate("()=>Zugumi.version")
                    for key, (source_file, request) in critical_activation_conditions().items():
                        if args.focus and args.focus not in key:
                            continue
                        source = (ROOT / source_file).read_text()
                        changes = {name: request[name] for name in ("appearance", "minFontSizePt") if request.get(name) is not None}
                        page.evaluate(INSTALL_COUNTER)
                        try:
                            row, svg = capture(page, saved, source, request["paper"], request["paperFit"], request["theme"],
                                               request["plannedScale"], changes, args.output / "svg" / f"{key}-{phase}.svg", args.output)
                        finally:
                            provider = page.evaluate(COUNTER)
                        row.update(providerCalls=provider, keywordGeometry=saved.evaluate(KEYWORD_GEOMETRY),
                                   tabEventContacts=sorted(tab_event_contacts(row)),
                                   criticalFrameGeometry=page.evaluate(CRITICAL_FRAME_GEOMETRY),
                                   reopenedCriticalFrameGeometry=saved.evaluate(CRITICAL_FRAME_GEOMETRY),
                                   reopenedTabEventContacts=sorted(tab_event_contacts(saved.evaluate(INK))))
                        row["keywordSizePt"] = min(text["sizePt"] for text in row["textSizes"] if text["class"] == "labelText")
                        pair = cases.setdefault(key, dict(source=source, sourceFile=source_file,
                            sourceSHA256=sha256(source.encode()).hexdigest(), request=request,
                            improved=key in ("critical-narrow-A4-auto", "critical-narrow-A5-auto")))
                        pair[phase] = row
                        if key in ("critical-narrow-A4-auto", "critical-narrow-A5-auto"):
                            path = args.output / f"{key}-{phase}.png"
                            page.locator("svg").screenshot(path=str(path))
                            row.update(pngFile=path.name, pngSHA256=sha256(path.read_bytes()).hexdigest())
                        if phase == "after":
                            before = pair["before"]
                            pair["changed"] = before["canonicalSHA256"] != row["canonicalSHA256"]
                            if pair["improved"]:
                                if len(before["tabEventContacts"]) != 2:
                                    failures.append([key, "baseline-contact-not-reproduced"])
                                if row["tabEventContacts"]:
                                    failures.append([key, "critical-activation-contact"])
                                for field in ("widthPt", "heightPt", "minPaintPt"):
                                    if abs(row[field] - before[field]) > .001:
                                        failures.append([key, "changed-" + field])
                                if row["native"]["profile"] != before["native"]["profile"]:
                                    failures.append([key, "changed-candidate"])
                                try:
                                    validator = validate_critical_frame_bevel_pair if key == "critical-narrow-A5-auto" else validate_critical_frame_pair
                                    pair["frameExtension"] = validator(
                                        ET.fromstring((args.output / before["svgFile"]).read_text()), ET.fromstring(svg),
                                        before["criticalFrameGeometry"], row["criticalFrameGeometry"], require)
                                except ValueError as error:
                                    failures.append([key, "saved-critical-frame", str(error)])
                            elif pair["changed"]:
                                failures.append([key, "protected-final-svg"])
            for target_key, compact, names, destination in (
                ("critical-narrow-A4-auto", False, CONTROL_NAMES, controls),
                ("critical-narrow-A5-auto", True, COMPACT_CONTROL_NAMES, compact_controls),
            ):
                if target_key not in cases:
                    continue
                target = cases[target_key]
                markup = (args.output / target["before"]["svgFile"]).read_text()
                last_box_call = None
                for kind in ["available", *sorted(names - {"available"})]:
                    row = saved.evaluate(DIRECT, dict(svg=markup, source=target["source"], kind=kind,
                        paper=target["before"]["paperBounds"], lastBoxCall=last_box_call, compact=compact))
                    if kind == "available":
                        last_box_call = row["lateBoxCalls"]
                    row["sourceSHA256"] = sha256(row["source"].encode()).hexdigest()
                    for phase, field in (("before", "inputSVG"), ("after", "svg")):
                        text = row.pop(field)
                        path = args.output / "svg" / f"direct-{'compact-' if compact else ''}{kind}-{phase}.svg"
                        path.write_text(text)
                        row[phase + "SVGFile"] = path.relative_to(args.output).as_posix()
                        row[phase + "SVGSHA256"] = sha256(text.encode()).hexdigest()
                    injected = kind.startswith(("late-", "early-")) or "failure" in kind
                    row["passed"] = (row["applied"] is (kind == "available") and row["unchanged"] is (kind != "available")
                        and not row["thrown"] and (not injected or row["trips"] > 0)
                        and (kind != "idempotent" or row["firstApplied"]))
                    destination[kind] = row
                    if not row["passed"]:
                        failures.append([target_key, kind, "direct-control", row["applied"], row["unchanged"], row["trips"], row["thrown"]])
            failures.extend([["page-error", str(error)] for error in errors] + [["external-request", item] for item in network])
    version = json.loads((ROOT / "package.json").read_text())["version"]
    if frozen != {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in inputs}:
        failures.append(["source-changed-during-comparison"])
    if any(sha256((dist / "zugumi.js").read_bytes()).hexdigest() != hashes[phase]
           or sha256((dist / "index.js").read_bytes()).hexdigest() != modules[phase] for phase, dist in distributions.items()):
        failures.append(["distribution-changed-during-comparison"])
    if versions != {"before": "0.1.0-rc.40", "after": version}:
        failures.append(["runtime-version-mismatch"])
    receipt = dict(kind="sequence-critical-activation-clearance", **receipt_versions(version, versions),
        coreSHA256=hashes["after"], moduleSHA256=modules["after"],
        baselineCoreSHA256=hashes["before"], baselineModuleSHA256=modules["before"],
        baselineRole="unaccepted-checkpoint", baselineSourceCommit=BASELINE_SOURCE,
        browser=args.browser, strictEnvironment=args.strict_environment, environment=environment,
        cases=cases, conditions=len(cases), passed=not failures, failures=failures, pageErrors=errors,
        externalRequests=network, developmentOnly=bool(args.focus), directControls=controls, directControlsCompact=compact_controls,
        inputSHA256=frozen, producerSHA256=frozen["tests/inspect_sequence_critical_activation_clearance.py"],
        probeSHA256=frozen["tests/browser_sequence_critical_activation.ts"], compiledProbeSHA256=compiled,
        compiledProbeFiles={name: "probes/" + name for name in compiled}, improved=[name for name, pair in cases.items() if pair["improved"]],
        distributionSHA256=distribution_hashes["after"], baselineDistributionSHA256=distribution_hashes["before"])
    write_json(args.output / f"sequence-critical-activation-clearance-{args.browser}.json", receipt)
    print(json.dumps(dict(passed=not failures, cases=len(cases), directControls=len(controls), directControlsCompact=len(compact_controls), failures=failures), ensure_ascii=False))
    return not failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--focus")
    raise SystemExit(0 if run(parser.parse_args()) else 1)
