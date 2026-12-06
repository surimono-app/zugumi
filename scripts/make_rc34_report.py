"""Build a source-bound RC34 reader and physical proofs from full acceptance.

All new layout families compare with the exact final RC33 build. A
refused baseline has no invented SVG, and an overflowing baseline remains
identified as an inspection drawing. Current proof pages retain physical size.
"""

import argparse
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import quote
import xml.etree.ElementTree as ET

import fitz

from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from make_rc28_report import font_css, print_document
from make_rc30_report import validate_svg
from make_rc33_report import (
    STYLE, XML, digest, read, require, finite, within, remember,
    printed_characters, acceptance_input_digest,
)
from print_layout_specimens import PAPER
from reproduce_rc34 import (
    VERSION, BASELINE_VERSION, BASELINE_CORE, CATALOGUE_SHA256, HISTORICAL_CORES,
    ENGINES, catalogue_baseline, source_input_paths, stages, stage_baseline,
)


ENGINE_NAMES = {"chromium": "Chromium", "webkit": "WebKit"}
PAPERS = ("A4", "A5")
FOCUSED = {
    "sequence": ("sequence-tab-padding", 52, "directControls", 23),
    "state": ("state-terminals", 14, "directControls", 14),
    "c4": ("c4-occurrences", 8, "controls", 25),
    "c4-authored": ("c4-authored-captions", 8, "controls", 31),
}
CONTROL_NAMES = {
    "sequence": {
        "render-failure", "post-render-failure", "measurement-failure", "native-positive",
        "native-idempotent", "native-authored-positive", "native-authored-idempotent",
        "native-source-mismatch", "native-root-transform", "native-tab-shape", "native-tab-text",
        "native-duplicate-tab", "native-frame-id", "native-text-transform", "native-measurement-failure",
        "native-late-measurement-failure", "native-write-failure", "tab-event-new-activation",
        "tab-event-new-message", "tab-event-new-marker", "tab-event-existing-contact",
        "tab-event-unknown-owner", "tab-event-unmeasured-marker",
    },
    "state": {
        "available", "wide-paper", "reversed-edge", "missing-marker", "unknown-marker", "scaled-marker",
        "marker-transform", "thick-rule", "scaled-node", "clipped-node", "ambiguous-source",
        "authored-style", "changed-caption", "rollback",
    },
    "c4": {
        "fixed", "official", "authored-offset", "authored-colour", "numbered", "directional",
        "bidirectional", "markup", "svg-positive", "svg-missing-relation", "svg-wrong-caption",
        "svg-wrong-name", "svg-wrong-technology", "svg-wrong-description", "svg-duplicate-shape-id",
        "svg-missing-outline", "svg-rotated-shape", "svg-unknown-route", "svg-curved-route",
        "svg-multiple-quadratics", "svg-missing-marker", "svg-start-marker", "svg-reverse-endpoints",
        "svg-late-write-rollback", "svg-late-check-rollback",
    },
    "c4-authored": {
        *(f"{name}-{paper}-{mode}"
          for name in ("c4-author-position", "c4-one-authored-caption")
          for paper in PAPERS for mode in ("fixed", "padding")),
        *(f"{name}-{paper}-auto"
          for name in ("c4-safe-authored-caption", "c4-colour-with-auto-caption") for paper in PAPERS),
        "render-failure", "post-render-failure", "unknown-marker", "late-anchor-change",
        "custom-body-floor", "strict-below-floor",
        *("native-" + name for name in ("positive", "locked-x", "locked-y", "locked-style", "locked-text",
                                       "wrong-shape", "wrong-node-owner", "missing-relation", "unknown-marker",
                                       "marker-transform", "marker-paint", "reverse-arrow", "row-order")),
    },
}
C4_ISOLATION_KEYS = {
    "providerErrorRejected", "providerErrorSource", "afterError", "aborted", "abortSource", "queued",
    "afterAbort", "nextOk", "nextSource", "nextHasOccurrences",
}
C4_AUTHORED_ISOLATION_KEYS = {
    "delayed", "aborted", "abortSource", "queued", "nextOk", "nextSource", "nextHasAuthored", "siteRestored",
}
SPECIMENS = (
    dict(id="sequence-lowercase-tab", kind="sequence", case="seq-clearance-critical-long-six",
         path="fixtures/sequence-clearance-cases/seq-clearance-critical-long-six.mmd",
         title="A critical tab gains breathing room",
         note="The A5 candidate improves the conservative tab inset while preserving full condition text, participant geometry and physical type. The A4 drawing remains unchanged."),
    dict(id="sequence-uppercase-tab", kind="sequence", case="seq-identifier-unbroken-control",
         path="fixtures/sequence-identifier-cases/seq-identifier-unbroken-control.mmd",
         title="An intact identifier retains its size",
         note="An opaque uppercase identifier keeps its full spelling. Tab padding improves without adding word splits or measured caption and message contacts."),
    dict(id="sequence-authored-rows", kind="sequence", case="seq-height-authored-branches",
         path="fixtures/sequence-recovery-cases/seq-height-authored-branches.mmd",
         title="Nested conditions keep authored blank rows",
         note="The added candidate changes only the accepted tab geometry. Explicit blank rows, message order, participant boxes and existing successful candidates remain protected."),
    dict(id="state-terminal-placement", kind="state", case="unbroken-lr",
         path="fixtures/state-identifier-fit-cases/state-fit-unbroken-lr.mmd",
         title="State terminals release horizontal space",
         note="A bounded two-state horizontal chain places its initial marker above the first state and its final marker below the last. State order, complete labels, transition endpoints and arrowheads remain intact."),
    dict(id="c4-ordered-occurrences", kind="c4", case="reservation",
         path="fixtures/quality-cases/c4-reservation-dynamic.mmd",
         title="Repeated C4 calls keep every occurrence",
         note="The recognized C4Dynamic source retains all three calls in their original order, including two calls between the same pair of nodes. Unsupported source forms still return a diagnostic."),
    dict(id="c4-authored-position", kind="c4-authored", case="c4-author-position",
         path="fixtures/paper-cases/c4-author-position.mmd",
         title="C4 captions respect authored offsets",
         note="The recognized candidate retains the caption's native relation anchor, complete text and style. Unlocked captions can move within a bounded layout while the authored offset remains unchanged."),
    dict(id="c4-one-authored-caption", kind="c4-authored", case="c4-one-authored-caption",
         path="fixtures/c4-refinement-cases/c4-one-authored-caption.mmd",
         title="A fixed caption keeps its anchor",
         note="A4 gains a clean placement without changing the authored caption. On A5, the preceding drawing and its geometry warning remain when a safe improvement is unavailable. Fitting on paper does not establish clean geometry."),
)


def required_stages(evidence):
    distributions = {name: ROOT / "unused" / name for name in ("previous", *HISTORICAL_CORES)}
    return list(stages(distributions, evidence, ENGINES, ROOT / "unused-runtime.zip"))


def identified_json(path, inputs):
    """Bind the parsed bytes, including changes during validation, to their hash."""
    original = path.read_bytes()
    record = json.loads(original)
    remember(path, inputs, sha256(original).hexdigest())
    return record


def required_hash(value, description):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value),
            description + ": a SHA-256 identity is required")
    return value


def load_acceptance(evidence, core, inputs):
    path = evidence / "acceptance.json"
    receipt = identified_json(path, inputs)
    require(receipt.get("kind") == "rc34-browser-acceptance" and receipt.get("version") == VERSION,
            "The complete RC34 acceptance receipt is required")
    require(receipt.get("passed") is True and receipt.get("status") == "passed"
            and receipt.get("completeAcceptance") is True and receipt.get("fullAcceptanceRequested") is True,
            "Partial or failed acceptance cannot produce a release review")
    require(receipt.get("coreSHA256") == core and receipt.get("baselineCoreSHA256") == BASELINE_CORE
            and receipt.get("baselineVersion") == BASELINE_VERSION, "Acceptance build identities differ")
    expected = required_stages(evidence)
    names = [stage.name for stage in expected]
    steps = receipt.get("steps", [])
    require(receipt.get("requiredStages") == receipt.get("selectedStages") == names
            and [step.get("name") for step in steps] == names,
            f"All {len(expected)} ordered stages from both engines are required")
    baselines = {stage.name: stage_baseline(stage.baseline, core) for stage in expected}
    require(receipt.get("stageBaselines") == baselines, "A stage baseline has the wrong role")
    for stage, step in zip(expected, steps):
        require(step.get("status") == "passed" and step.get("exitCode") == 0
                and step.get("baseline") == baselines[stage.name], stage.name + ": stage did not pass")
        log = within(evidence, step.get("log"), stage.name)
        remember(log, inputs, required_hash(step.get("logSHA256"), stage.name + " log"))
        artifacts = step.get("artifactsSHA256", {})
        require(set(artifacts) == {stage.artifact}, stage.name + ": receipt inventory differs")
        for name, checksum in artifacts.items():
            artifact = within(evidence, name, stage.name)
            require(not artifact.is_symlink() and artifact.is_file(), stage.name + ": invalid receipt")
            remember(artifact, inputs, required_hash(checksum, stage.name + " receipt"))
    frozen = receipt.get("inputSHA256", {})
    aliases = {"bundleAudit": ROOT / "evidence/bundle-contents.json",
               "hostMermaid": ROOT / "comparison/vendor/mermaid-12.2.0.min.js",
               **{"catalogueBaseline-" + engine: catalogue_baseline(engine) for engine in ENGINES}}
    external = {"baseline-previous": BASELINE_CORE,
                **{"baseline-" + role: checksum for role, checksum in HISTORICAL_CORES.items()},
                "runtimeArchive": receipt.get("runtimeArchiveSHA256")}
    needed = {"package.json", "dist/zugumi.js", "dist/index.js", "dist/beautiful-1.1.3.js",
              "dist/surimono-bridge.js", "scripts/reproduce_rc34.py",
              "scripts/make_rc34_report.py", *aliases, *external}
    require(isinstance(frozen, dict) and needed <= set(frozen), "Accepted producer inputs are incomplete")
    folders = ("src/", "tests/", "scripts/", "fixtures/", "examples/", "comparison/")
    require({name for name in frozen if name.startswith(folders)} == set(source_input_paths()),
            "The accepted source inventory changed")
    require(all(frozen[key] == value for key, value in external.items()), "External build identities differ")
    for name, checksum in frozen.items():
        require(isinstance(checksum, str) and re.fullmatch(r"[0-9a-f]{64}", checksum), "Invalid hash: " + name)
        if name not in external:
            remember(aliases.get(name) or within(ROOT, name, "accepted input"), inputs, checksum)
    require(receipt.get("runnerSHA256") == frozen["scripts/reproduce_rc34.py"], "Runner identity differs")
    return receipt


def load_comparisons(evidence, core, inputs):
    comparisons = {}
    for engine in ENGINES:
        path = evidence / f"catalogue-comparison-{engine}.json"
        comparison = identified_json(path, inputs)
        before_path = catalogue_baseline(engine)
        after_path = evidence / f"development-{engine}.json"
        before, after = identified_json(before_path, inputs), identified_json(after_path, inputs)
        require(comparison.get("passed") is True and comparison.get("comparable") is True
                and comparison.get("regressions") == comparison.get("validationErrors") == [],
                engine + ": catalogue comparison did not pass")
        for row, version, checksum in ((comparison["before"], BASELINE_VERSION, BASELINE_CORE),
                                       (before, BASELINE_VERSION, BASELINE_CORE),
                                       (comparison["after"], VERSION, core), (after, VERSION, core)):
            require(row.get("version") == version and row.get("coreSHA256") == checksum,
                    engine + ": catalogue build identity differs")
        for row in (before, after):
            require(row.get("strictEnvironment") is True and row.get("browser", {}).get("engine") == engine,
                    engine + ": strict browser identity is missing")
        require(after.get("pageErrors") == after.get("externalRequests") == [], "Catalogue browser errors")
        require(comparison.get("recordSHA256") == {"before": digest(before_path), "after": digest(after_path)}
                and digest(before_path) == CATALOGUE_SHA256[engine], "Catalogue records changed")
        require(comparison.get("counts", {}).get("sharedDocuments") == 360
                and comparison["counts"].get("sharedConditions") == 720,
                "The unchanged 360-manuscript A4/A5 cohort is required")
        for item in (path, before_path, after_path):
            remember(item, inputs)
        comparisons[engine] = comparison
    return comparisons


def verify_record_artifacts(value, folder, inputs):
    """Reopen all recorded SVGs and screenshots, including unselected safeguards."""
    if isinstance(value, list):
        for item in value:
            verify_record_artifacts(item, folder, inputs)
    elif isinstance(value, dict):
        for name, item in value.items():
            if name.endswith("File") and name != "sourceFile" and isinstance(item, str):
                checksum = required_hash(value.get(name[:-4] + "SHA256"), item)
                remember(within(folder, item, "focused artifact"), inputs, checksum)
            elif isinstance(item, (dict, list)):
                verify_record_artifacts(item, folder, inputs)


def focused_controls(record, kind):
    controls = record[FOCUSED[kind][2]]
    require(set(controls) == CONTROL_NAMES[kind], kind + ": required safeguard names differ")

    def triggered(row):
        value = row.get("trips")
        return isinstance(value, int) and not isinstance(value, bool) and value > 0

    if kind == "c4-authored":
        baseline = required_hash(record.get("cases", {}).get("c4-author-position-A5", {}).get("before", {})
                                 .get("canonicalSHA256"), "Authored C4 fallback")
    for name, row in controls.items():
        if kind == "c4-authored":
            if name == "strict-below-floor":
                good = all(row.get(phase, {}).get("ok") is False
                           and row[phase].get("sourcePreserved") is True
                           and any(d.get("code") == "paper.below-minimum" for d in row[phase].get("diagnostics", []))
                           for phase in ("before", "after"))
            elif name == "custom-body-floor":
                before, after = row.get("before", {}), row.get("after", {})
                old_default, new_default = row.get("beforeDefault", {}), row.get("afterDefault", {})
                old_minimum = finite(before.get("actualSmallestTextPt"), name + " baseline", positive=True)
                new_minimum = finite(after.get("actualSmallestTextPt"), name, positive=True)
                required_hash(old_default.get("canonicalSHA256"), name + " default baseline")
                good = (row.get("request") == dict(paper="A5", scale=.875, minFontSizePt=7)
                        and before.get("sourcePreserved") is after.get("sourcePreserved") is True
                        and before.get("ok") is after.get("ok") is True and after.get("selectedAuthored") is True
                        and after.get("fits") is True and after.get("diagnostics") == []
                        and new_minimum >= max(7, old_minimum) - .01
                        and old_default.get("ok") is new_default.get("ok") is True
                        and old_default.get("sourcePreserved") is new_default.get("sourcePreserved") is True
                        and new_default.get("selectedAuthored") is False
                        and old_default["canonicalSHA256"] == new_default.get("canonicalSHA256")
                        and any(d.get("code") == "paper.below-minimum" for d in new_default.get("diagnostics", [])))
            elif name.startswith("native-"):
                good = (row.get("accepted") is (name == "native-positive")
                        and row.get("unmodifiedByAudit") is True
                        and (name != "native-positive" or row.get("complete") is True))
            elif name in ("render-failure", "post-render-failure", "unknown-marker", "late-anchor-change"):
                result = row.get("result", {})
                good = (triggered(result) and result.get("canonicalSHA256") == baseline
                        and result.get("sourcePreserved") is True and result.get("ok") is True
                        and result.get("selectedAuthored") is False)
            else:
                before, after = row.get("before", {}), row.get("after", {})
                required_hash(before.get("canonicalSHA256"), name + " baseline")
                good = (before.get("ok") is after.get("ok") is True
                        and before.get("sourcePreserved") is after.get("sourcePreserved") is True
                        and before["canonicalSHA256"] == after.get("canonicalSHA256")
                        and after.get("selectedAuthored") is False)
        elif kind == "state":
            if name == "available":
                good = (row.get("applied") is True and row.get("unchanged") is False
                        and row.get("idempotent") is True and row.get("again") is False)
            else:
                good = row.get("applied") is False and row.get("unchanged") is True
        elif kind == "c4":
            if name == "svg-positive":
                good = (row.get("accepted") is True and row.get("unchanged") is False
                        and row.get("secondAccepted") is False and row.get("secondUnchanged") is True)
            elif name.startswith("svg-"):
                good = (row.get("accepted") is False and row.get("unchanged") is True
                        and (not name.endswith("rollback") or triggered(row)))
            else:
                good = (row.get("ok") is False and row.get("sourcePreserved") is True
                        and any(item.get("code") == "c4-repeated-relation" for item in row.get("diagnostics", [])))
        elif name.startswith("tab-event-"):
            good = row.get("measureUnchanged") is True
            if name == "tab-event-existing-contact":
                good = (good and row.get("applied") is True and row.get("accepted") is True
                        and row.get("originalRetained") is False and row.get("added") == [])
            elif "-new-" in name:
                event = name.removeprefix("tab-event-new-")
                good = (good and row.get("applied") is True and row.get("accepted") is False
                        and row.get("originalRetained") is True and bool(row.get("before")) and bool(row.get("after"))
                        and any(event in key for key in row.get("added", [])))
            else:
                good = (good and row.get("accepted") is False and row.get("originalRetained") is True
                        and row.get("before") is None)
        elif name.startswith("native-"):
            good = row.get("actorsUnchanged") is True
            if name in ("native-positive", "native-authored-positive", "native-idempotent", "native-authored-idempotent"):
                good = (good and row.get("applied") is True
                        and row.get("unchanged") is name.endswith("idempotent"))
            else:
                good = (good and row.get("applied") is False and row.get("unchanged") is True
                        and (not name.endswith("failure") or triggered(row)))
        else:
            good = (row.get("unchanged") is True and triggered(row)
                    and row.get("result", {}).get("sourcePreserved") is True)
        require(good, kind + ": failed safeguard " + name)

    if kind == "c4":
        isolation = record.get("isolation", {})
        require(set(isolation) == C4_ISOLATION_KEYS and isolation.get("nextHasOccurrences") is False
                and all(value is True for key, value in isolation.items() if key != "nextHasOccurrences"),
                "C4 provider restoration checks are incomplete")
    if kind == "c4-authored":
        isolation = record.get("isolation", {})
        require(set(isolation) == C4_AUTHORED_ISOLATION_KEYS and isolation.get("nextHasAuthored") is False
                and all(value is True for key, value in isolation.items() if key != "nextHasAuthored"),
                "Authored C4 cancellation and restoration checks are incomplete")


def focused_records(evidence, core, inputs):
    records = {}
    for engine in ENGINES:
        records[engine] = {}
        for kind, (name, count, controls_key, controls_count) in FOCUSED.items():
            folder = evidence / name / engine
            path = folder / f"{name}-{engine}.json"
            record = identified_json(path, inputs)
            require(record.get("coreSHA256") == core and record.get("beforeSHA256") == BASELINE_CORE,
                    name + ": focused build identities differ")
            require(record.get("environment", {}).get("engine") == engine,
                    name + ": browser identity differs")
            require(record.get("externalRequests") == [] and record.get("pageErrors", []) == []
                    and record.get("failures", []) == [] and record.get("partial", False) is False,
                    name + ": focused inspection is partial or failed")
            require(len(record.get("cases", {})) == count
                    and len(record.get(controls_key, {})) == controls_count,
                    name + ": full comparisons and safeguards are required")
            focused_controls(record, kind)
            verify_record_artifacts(record, folder, inputs)
            if kind == "state":
                require(len(record.get("fixed", {})) == len(record.get("authoredPadding", {})) == 3
                        and len(record.get("customFloors", {})) == 6
                        and len(record.get("strictProofs", {})) == 2,
                        name + ": protected requests or strict proof cases are missing")
            if kind in ("c4", "c4-authored"):
                require(record.get("inputsBefore") == record.get("inputsAfter")
                        and bool(record.get("inputsBefore")), "C4 frozen input identities differ")
            remember(path, inputs)
            records[engine][kind] = (folder, record)
    return records


def measurements(row, kind, key):
    if kind == "sequence":
        audit = row.get("savedAudit", {})
        require(audit.get("complete") is True, key + ": saved readability audit is incomplete")
        values = {name: finite(row.get(name), key + ": " + name)
                  for name in ("fragmentTabInsetPt", "participantInsetPt")}
        saved = row.get("savedBoxAudit", {})
        require(all(abs(value - finite(saved.get(name), key)) < .02 for name, value in values.items()),
                key + ": reopened box measurements differ")
        return dict(wordSplits=audit["wordSplits"], captionContacts=row["captionContactCount"],
                    messageContacts=len(row["messageInkContacts"]), **values)
    if kind == "state":
        reopened = row.get("reopened", {})
        require(reopened.get("textPreserved") is True and reopened.get("finiteViewport") is True
                and reopened.get("brokenReferences") == [], key + ": reopened state SVG is incomplete")
        return dict(wordSplits=row["native"]["readability"]["wordSplits"],
                    compactTerminals=row["applied"], stateCount=len(row["nodes"]), transitionCount=len(row["edges"]))
    if kind == "c4-authored":
        audit = row.get("reopened", {})
        require(all(audit.get(name) is True for name in ("complete", "source", "lockedNativeAnchor", "lockedStyle")),
                key + ": saved authored C4 anchor or source audit failed")
        require(audit.get("relations") == len(row["relations"])
                and isinstance(audit.get("rows"), list)
                and audit["rows"] == audit.get("audit", {}).get("rows") == audit.get("nativeAudit", {}).get("rows"),
                key + ": saved authored C4 row or relation audit differs")
        return dict(relations=len(row["relations"]), authoredRows=audit["rows"],
                    lockedNativeAnchor=True, lockedStyle=True, geometry=row["native"]["c4Geometry"])
    require(row.get("reopened", {}).get("accepted") is True, key + ": saved C4 source audit failed")
    return dict(occurrences=len(row["relations"]),
                order=[relation["occurrence"] for relation in row["relations"]],
                geometry=row["native"]["c4Geometry"])


def select_row(output, folder, row, pair, spec, source, source_sha, paper, phase, engine, inputs):
    key = spec["id"] + "-" + engine + "-" + paper + "-" + phase
    kind = spec["kind"]
    require(row.get("sourcePreserved") is True, key + ": source preservation is missing")
    if kind == "sequence":
        require(pair.get("source") == source and pair.get("sourceSHA256") == source_sha,
                key + ": sequence source differs")
        require(pair.get("request") == dict(mode="view", paper=paper, plannedScale=1,
                                             paperFit="auto", theme="sumikei", appearance=None),
                key + ": sequence request differs")
    else:
        require(row.get("sourceSHA256") == source_sha, key + ": source hash differs")
    if kind == "c4-authored":
        require(pair.get("sourceSHA256") == source_sha
                and pair.get("request") == dict(paper=paper, scale=1),
                key + ": authored C4 source or physical request differs")
    if kind == "c4" and phase == "before":
        require(row.get("ok") is False and [d.get("code") for d in row.get("diagnostics", [])]
                == ["c4-repeated-relation"] and "svgFile" not in row,
                key + ": the refused baseline must remain an explicit refusal")
        return dict(rendered=False, fits=False, diagnostics=row["diagnostics"], measurements={})
    require(row.get("ok", True) is True and isinstance(row.get("fits"), bool), key + ": missing drawing")
    dimensions = row.get("dimensions") or {"widthPt": row.get("widthPt"), "heightPt": row.get("heightPt")}
    for name in ("widthPt", "heightPt"):
        finite(dimensions.get(name), key + ": " + name, positive=True)
    raw_path = within(folder, row.get("svgFile"), key)
    raw = raw_path.read_bytes()
    require(sha256(raw).hexdigest() == row.get("svgSHA256"), key + ": accepted SVG changed")
    document = validate_svg(raw, dimensions, key)
    require(not any(e.tag in (XML + "script", XML + "foreignObject") for e in document.iter()),
            key + ": selected proof must be static SVG")
    embedded = portable(raw.decode())
    proof = validate_svg(embedded, dimensions, key + " with embedded Japanese fonts")
    require(["".join(t.itertext()) for t in document.iter(XML + "text")]
            == ["".join(t.itertext()) for t in proof.iter(XML + "text")], key + ": embedding changed text")
    filename = "figures/" + key + ".svg"
    (output / filename).write_text(embedded)
    minimum = row[{"sequence": "minTextPt", "state": "smallestTextPt", "c4": "actualSmallestTextPt",
                   "c4-authored": "actualSmallestTextPt"}[kind]]
    finite(minimum, key, positive=True)
    remember(raw_path, inputs, row["svgSHA256"])
    return dict(rendered=True, file=filename, rawSvgSHA256=row["svgSHA256"], svgSHA256=digest(output / filename),
                widthPt=dimensions["widthPt"], heightPt=dimensions["heightPt"], minPt=minimum,
                fits=row["fits"], diagnostics=row.get("diagnostics", []), measurements=measurements(row, kind, key))


def selected_drawings(output, inputs, records):
    (output / "figures").mkdir()
    selected = []
    for spec in SPECIMENS:
        source_path = ROOT / spec["path"]
        original = source_path.read_bytes()
        source, source_sha = original.decode(), sha256(original).hexdigest()
        remember(source_path, inputs, source_sha)
        source_file = "figures/" + spec["id"] + ".mmd"
        (output / source_file).write_text(source)
        item = dict(id=spec["id"], kind=spec["kind"], title=spec["title"], note=spec["note"],
                    source=source_file, sourcePath=spec["path"], sourceSHA256=source_sha, browsers={})
        for engine in ENGINES:
            folder, record = records[engine][spec["kind"]]
            item["browsers"][engine] = {}
            for paper in PAPERS:
                key = spec["case"] + "-" + paper + ("-auto" if spec["kind"] == "sequence" else "")
                pair = record["cases"][key]
                item["browsers"][engine][paper] = {
                    phase: select_row(output, folder, pair[phase], pair, spec, source, source_sha,
                                      paper, phase, engine, inputs) for phase in ("before", "after")
                }
        selected.append(item)
    return selected


def metric(row, compact=False):
    if not row.get("rendered", True):
        return "Source refused; no drawing was emitted"
    text = f'{row["widthPt"]:.2f} × {row["heightPt"]:.2f} pt · min text {row["minPt"]:.3f} pt'
    text += " · Fits on paper" if row["fits"] else " · Recorded overflow"
    if compact:
        codes = ", ".join(item.get("code", "unknown") for item in row.get("diagnostics", [])) or "none"
        return text + " · Diagnostics: " + codes
    extra = row["measurements"]
    if "fragmentTabInsetPt" in extra:
        text += f' · tab inset {extra["fragmentTabInsetPt"]:.3f} pt'
    if "wordSplits" in extra:
        text += f' · {extra["wordSplits"]} word splits'
    if "occurrences" in extra:
        text += f' · {extra["occurrences"]} ordered calls'
    if "lockedNativeAnchor" in extra:
        text += f' · {extra["relations"]} relations · Authored anchor retained'
    return text


def html(output, core, selected, comparisons, focused, evidence_relative, proofs, stage_count):
    cards = []
    for item in selected:
        sections = []
        for engine in ENGINES:
            for paper in ("A5", "A4"):
                panels = []
                for phase, release in (("before", "RC33"), ("after", "RC34")):
                    row = item["browsers"][engine][paper][phase]
                    codes = ", ".join(d.get("code", "unknown") for d in row["diagnostics"]) or "none"
                    art = (f'<a class="art" href="{row["file"]}"><img loading="lazy" src="{row["file"]}" alt="{escape(item["title"])} — {engine} {paper} {release}"></a><a class="view-full" href="{row["file"]}">Open full-size SVG</a>'
                           if row["rendered"] else '<div class="refusal"><p>The source was refused because repeated endpoints could lose an earlier call. No baseline drawing was emitted.</p></div>')
                    panels.append(f'<section class="panel"><h4>{ENGINE_NAMES[engine]} · {paper} / {release}</h4><p class="metric">{escape(metric(row))}</p><p class="metric">Diagnostics: {escape(codes)}</p>{art}</section>')
                pair = '<div class="pair">' + "".join(panels) + '</div>'
                sections.append(pair if (engine, paper) == ("chromium", "A5") else f'<details><summary>Compare {ENGINE_NAMES[engine]} on {paper}</summary>{pair}</details>')
        edit_url = (os.path.relpath(ROOT / "comparison/index.html", output)
                    + "?sample=" + quote(Path(item["sourcePath"]).stem, safe=""))
        cards.append(f'<article class="case" id="{item["id"]}"><h3>{escape(item["title"])}</h3><p class="note">{escape(item["note"])}</p>{"".join(sections)}<p><a href="{escape(edit_url)}">Edit this manuscript</a> · <a href="{item["source"]}" download>Download the exact manuscript</a></p></article>')
    table = "".join(f'<tr><th>{ENGINE_NAMES[e]}</th><td>{c["counts"]["sharedDocuments"]}</td><td>{c["counts"]["sharedConditions"]}</td><td>{len(c["regressions"])}</td><td>{len(c["newPasses"])}</td><td>{c["counts"]["retainedDiagnosticConditions"]}</td></tr>' for e, c in comparisons.items())
    focus = "".join(f'<tr><th>{ENGINE_NAMES[e]} / {kind}</th><td>{row["comparisons"]}</td><td>{row["directControls"]}</td></tr>' for e, families in focused.items() for kind, row in families.items())
    links = '<a href="proof-A4.pdf">A4 proof PDF</a><a href="proof-A5.pdf">A5 proof PDF</a>' if proofs else ""
    proof_text = (f"Each {len(selected) * len(ENGINES)}-page PDF contains current drawings from both engines, printed by Chromium at 100% inside 15 mm margins. Any retained diagnostics are printed in its footer." if proofs else "PDF proofs were not generated for this reader.")
    playground = escape(os.path.relpath(ROOT / "examples/browser.html", output))
    notes = escape(os.path.relpath(ROOT / "docs/releases/rc34.md", output))
    body = f'''<main><p class="eyebrow">Zugumi · {VERSION} · MIT</p><h1>More room. Every call retained.</h1><p class="intro">RC34 improves sequence tab padding, fits a bounded state chain on A5, preserves repeated C4Dynamic calls and clears eligible C4 captions while retaining authored anchors. The original manuscripts remain unchanged. Compare the actual paper dimensions, physical text and diagnostics below.</p><nav class="actions"><a href="https://github.com/surimono-app/zugumi">GitHub repository</a><a href="{playground}">Offline playground</a>{links}<a href="{notes}">Release notes</a></nav><h2>Measured before and after</h2><p>Every specimen includes both paper sizes and browser engines. Screen previews resize to their columns; the recorded measurements describe the delivered SVG. {proof_text}</p><p class="note">Tab insets use a conservative rectangle that excludes the beveled corner. A negative inset alone does not establish visible glyph contact. Caption and message contacts are checked separately. The refused C4 baseline is shown as a diagnostic, without an invented before image.</p>{"".join(cards)}<h2>Focused safeguards</h2><div class="scroll" tabindex="0" role="region" aria-label="Focused verification"><table><thead><tr><th>Inspection</th><th>Before/after conditions</th><th>Direct controls</th></tr></thead><tbody>{focus}</tbody></table></div><p>Saved SVGs are reopened for source and geometry checks. Fault injection verifies rollback. State checks also cover fixed placement, explicit padding, host scales and custom minimum type. C4 checks restore provider methods after errors, cancellation and queued requests.</p><h2>Catalogue comparison against final RC33</h2><div class="scroll" tabindex="0" role="region" aria-label="Catalogue verification"><table><thead><tr><th>Browser</th><th>Unchanged manuscripts</th><th>Paper conditions</th><th>Regressions</th><th>New clean passes</th><th>Retained diagnostic conditions</th></tr></thead><tbody>{table}</tbody></table></div><p>The complete acceptance run contains {stage_count} stages. New changes compare against final RC33. Retained ER, class and timeline repairs use their original RC32, RC31, RC30 and RC29 defect controls; those historical results are not counted as new improvements.</p><h2>Scope and remaining limits</h2><p>State terminal relocation applies to a recognized two-state LR/RL chain. C4 occurrence preservation applies to a bounded plain C4Dynamic source with verified shapes, endpoints and relation order. Authored C4 caption candidates retain native relation anchors, rows and styles. When no safe improvement exists, the preceding drawing and its diagnostics remain. Unknown structures and unsupported styling retain their existing guarded behavior.</p><p>Browser-engine checks and digital PDFs do not establish native macOS WKWebView or physical-printer acceptance. Passing the measured corpus does not prove that every possible source is collision-free.</p><h2>Reproduce the release</h2><pre tabindex="0">bun install --frozen-lockfile
bun run check
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime.zip
python scripts/reproduce_rc34.py --previous-dist /path/to/rc33/dist \\
  --rc32-regression-dist /path/to/rc32/dist --rc31-regression-dist /path/to/rc31/dist \\
  --rc30-regression-dist /path/to/rc30/dist --rc29-regression-dist /path/to/rc29/dist \\
  --runtime /tmp/zugumi-runtime.zip --output /tmp/zugumi-rc34-acceptance
python scripts/make_rc34_report.py --evidence /tmp/zugumi-rc34-acceptance \\
  --output /tmp/zugumi-rc34-review --pdf</pre><p><a href="{escape(evidence_relative)}/acceptance.json">Complete browser acceptance</a> · <a href="report.json">Selected drawings and input hashes</a> · <a href="catalogue-comparison-chromium.json">Chromium comparison</a> · <a href="catalogue-comparison-webkit.json">WebKit comparison</a></p><p class="hash">Current core SHA-256<br><code>{core}</code></p><p class="footer">Original code: MIT. Bundled engines and Japanese font subsets retain their own licenses.</p></main>'''
    style = STYLE + '.refusal{padding:24px;background:#fff8e8;border:1px solid #d9c7a2;border-radius:6px}.panel{min-width:0}pre{overflow:auto}nav.actions{flex-wrap:wrap}'
    (output / "index.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zugumi RC34 — room and ordered calls</title><style>' + font_css(re.sub('<[^>]+>', '', body)) + style + '</style>' + body + '</html>')


def pdfs(output, core, selected):
    books = {}
    with browser_session(engine="chromium", strict=True) as (context, environment, network):
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        body_font = font_css(''.join(chr(c) for c in range(32, 127)) + '×·' + ''.join(item["title"] for item in selected))
        for paper in PAPERS:
            width, height = PAPER[paper]
            jobs = [(engine, item, item["browsers"][engine][paper]["after"]) for engine in ENGINES for item in selected]
            entries = []
            with fitz.open() as book:
                for number, (engine, item, row) in enumerate(jobs, 1):
                    require(row["rendered"] and row["fits"], "Current proof specimens must fit without reduction")
                    require(digest(output / row["file"]) == row["svgSHA256"]
                            and digest(output / item["source"]) == item["sourceSHA256"], "Selected proof input changed")
                    title = f'Zugumi RC34 · {ENGINE_NAMES[engine]} · {item["title"]}'
                    header = f'<header><span>{escape(title)}</span><span>{paper}</span></header>'
                    footer = f'<footer><span>{escape(metric(row, compact=True))}</span><span>{number} / {len(jobs)}</span></footer>'
                    svg = (output / row["file"]).read_text()
                    page.set_content(print_document(paper, header + '<div class="art">' + svg + '</div>' + footer, body_font))
                    page.evaluate("document.fonts.ready")
                    size = page.locator('.art > svg').evaluate('e=>{const r=e.getBoundingClientRect(),p=e.closest("article").getBoundingClientRect();return {widthPt:r.width*.75,heightPt:r.height*.75,marginsMm:[r.left-p.left,r.top-p.top,p.right-r.right,p.bottom-r.bottom].map(v=>v*25.4/96)}}')
                    require(min(size["marginsMm"]) >= 14.95 and abs(size["widthPt"] - row["widthPt"]) < .05
                            and abs(size["heightPt"] - row["heightPt"]) < .05, item["id"] + ": physical size changed")
                    entry = dict(id=item["id"], drawingBrowser=engine, page=number, sourceSHA256=item["sourceSHA256"],
                                 svgSHA256=row["svgSHA256"], drawingPrinted=True, fits=True,
                                 diagnostics=row["diagnostics"], measurements=row["measurements"], **size)
                    with fitz.open(stream=page.pdf(prefer_css_page_size=True, print_background=True), filetype="pdf") as one:
                        require(len(one) == 1, "A selected condition produced multiple pages")
                        one[0].set_mediabox(fitz.Rect(0, 0, width*72/25.4, height*72/25.4))
                        region = fitz.Rect(15*72/25.4-.1, 15*72/25.4-.1, (width-15)*72/25.4+.1, (height-15)*72/25.4+.1)
                        spans = [span for block in one[0].get_text("dict", clip=region)["blocks"] if "lines" in block
                                 for line in block["lines"] for span in line["spans"] if span["text"].strip()]
                        require(bool(spans), "Printed drawing has no searchable text")
                        minimum = min(span["size"] for span in spans)
                        require(abs(minimum-row["minPt"]) < .3, "Printed type size differs from the SVG")
                        drawing = ET.fromstring(svg)
                        expected = ''.join(''.join(text.itertext()) for text in drawing.iter(XML + "text"))
                        placeholders = sum(1 for element in drawing.iter()
                            if element.tag in (XML + "text", XML + "tspan") and not len(element)
                            and element.get("data-zg-sequence-blank") == "normalized" and element.text == '\u200b')
                        extracted = one[0].get_text(clip=region)
                        missing = printed_characters(expected, placeholders) - printed_characters(extracted, placeholders)
                        require(not missing, "Printed drawing is missing characters: " + str(dict(missing)))
                        entry.update(minPrintedTextPt=minimum, blankRowPlaceholders=dict(recognized=placeholders,
                            svgCount=expected.count('\u200b'), pdfExtractedCount=extracted.count('\u200b')))
                        book.insert_pdf(one)
                    entries.append(entry)
                book.set_metadata(dict(title=f"Zugumi RC34 {paper} physical proof", author="Zugumi",
                                       subject="Chromium print of Chromium and WebKit SVGs; no physical printer acceptance"))
                target = output / f"proof-{paper}.pdf"
                book.save(target, deflate=True, garbage=4, no_new_id=True)
            fonts = subprocess.check_output(["pdffonts", str(target)], text=True).splitlines()[2:]
            require(bool(fonts) and all(re.search(r"yes\s+yes\s+yes\s+\d+\s+\d+\s*$", row) for row in fonts),
                    "PDF fonts must be embedded subsets with Unicode maps")
            with fitz.open(target) as saved:
                require(len(saved) == len(entries) == len(jobs), "Proof page count differs")
                for index, sheet in enumerate(saved):
                    require(abs(sheet.rect.width-width*72/25.4) < .001 and abs(sheet.rect.height-height*72/25.4) < .001,
                            "Saved paper dimensions differ")
                    sheet.get_pixmap(matrix=fitz.Matrix(1.1, 1.1), alpha=False).save(output / f"proof-{paper}-{index+1}.png")
            books[paper] = dict(file=target.name, sha256=digest(target), pageCount=len(entries), pages=entries,
                               fonts=dict(embedded=True, subset=True, unicodeMaps=True, resources=fonts))
        require(not network and not errors, "Unexpected network access or browser errors during proof generation")
    write_json(output / "proofs.json", dict(kind="rc34-physical-proof", printBrowser="chromium",
        drawingBrowsers=list(ENGINES), coreSHA256=core, passed=True, books=books, environment=environment,
        externalRequests=network, pageErrors=errors, physicalPrinterChecked=False, macOSWKWebViewChecked=False))


def check_output_directory(output):
    """Allow existing acceptance evidence, but preserve every previous report product."""
    require(not output.is_symlink() and (not output.exists() or output.is_dir()),
            "Report output must be a directory, not a file or symlink")
    names = ["index.html", "report.json", "proofs.json", "figures",
             *[f"catalogue-comparison-{engine}.json" for engine in ENGINES],
             *[f"proof-{paper}.pdf" for paper in PAPERS]]
    products = [output / name for name in names]
    if output.exists():
        products.extend(output.glob("proof-*.png"))
    require(not any(path.exists() or path.is_symlink() for path in products),
            "A report artifact already exists; choose an output without previous or partial products")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pdf", action="store_true")
    args = parser.parse_args()
    check_output_directory(args.output)
    evidence, output = args.evidence.resolve(), args.output.resolve()
    core, inputs = digest(ROOT / "dist/zugumi.js"), {}
    require(read(ROOT / "package.json")["version"] == VERSION, "Build RC34 before generating its review")
    acceptance = load_acceptance(evidence, core, inputs)
    comparisons = load_comparisons(evidence, core, inputs)
    records = focused_records(evidence, core, inputs)
    check_output_directory(output)
    output.mkdir(parents=True, exist_ok=True)
    for engine in ENGINES:
        name = f"catalogue-comparison-{engine}.json"
        shutil.copyfile(evidence / name, output / name)
    selected = selected_drawings(output, inputs, records)
    focused = {engine: {kind: dict(comparisons=len(record["cases"]),
                                  directControls=len(record[FOCUSED[kind][2]]), passed=True)
                        for kind, (_, record) in families.items()} for engine, families in records.items()}
    if args.pdf:
        pdfs(output, core, selected)
        remember(output / "proofs.json", inputs)
    require(all(digest(ROOT / path) == checksum for path, checksum in inputs.items()),
            "Frozen inputs changed during report generation")
    html(output, core, selected, comparisons, focused, os.path.relpath(evidence, output), args.pdf,
         len(acceptance["steps"]))
    write_json(output / "report.json", dict(kind="rc34-review", version=VERSION, coreSHA256=core,
        baselineVersion=BASELINE_VERSION, baselineCoreSHA256=BASELINE_CORE,
        historicalRegressionCores=HISTORICAL_CORES, acceptedStageCount=len(acceptance["steps"]),
        acceptanceSHA256=digest(evidence / "acceptance.json"),
        acceptanceInputCount=len(acceptance["inputSHA256"]),
        acceptanceInputsSHA256=acceptance_input_digest(acceptance["inputSHA256"]),
        acceptedReportProducerSHA256=acceptance["inputSHA256"]["scripts/make_rc34_report.py"],
        generatorSHA256=digest(__file__),
        inputsSHA256={name: checksum for name, checksum in inputs.items() if name not in acceptance["inputSHA256"]},
        inputVerificationNote="Every locally addressable frozen input and accepted stage receipt was revalidated. External baseline and runtime identities remain bound in the complete acceptance receipt.",
        selected=selected, selectedSvgCount=sum(row["rendered"] for item in selected for papers in item["browsers"].values() for phases in papers.values() for row in phases.values()),
        focused=focused, summary={engine: dict(conditions=value["counts"]["sharedConditions"],
            regressions=len(value["regressions"]), newCleanPasses=len(value["newPasses"]),
            retainedDiagnosticConditions=value["counts"]["retainedDiagnosticConditions"]) for engine, value in comparisons.items()},
        proofPrintBrowser="chromium" if args.pdf else None, proofDrawingBrowsers=list(ENGINES) if args.pdf else [],
        physicalPrinterChecked=False, macOSWKWebViewChecked=False))
    print("Prepared", output / "index.html", flush=True)


if __name__ == "__main__":
    main()
