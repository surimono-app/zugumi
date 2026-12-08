"""Bind RC36 feature records to their frozen source and saved SVG bytes."""

from hashlib import sha256
import json
import math

from package_oss_handoff import safe_name
from rc35_receipts import validate_stage_receipt as validate_retained_receipt
from reproduce_rc28 import digest
from er_comment_branch_receipts import validate_legacy_comment_branch


FEATURE_PRODUCERS = {
    "sequence-page-height": "tests/inspect_sequence_page_height.py",
    "sequence-caption-readability": "tests/inspect_sequence_caption_readability.py",
    "er-unbroken-padding": "tests/inspect_er_unbroken_padding.py",
}
MINIMUM_CASES = {"sequence-page-height": 36, "sequence-caption-readability": 36,
                 "er-unbroken-padding": 24}
ER_CONTROL_NAMES = {"positive", "missing-source", "mismatched-record", "authored-comment",
                    "duplicate-entity", "unknown-route", "unknown-node-child", "unknown-transform",
                    "unknown-marker", "heavy-rule", "height-limit", "late-measurement-rollback",
                    "namespace-rollback"}


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    validate_retained_receipt(stage, output, identities, baseline, version, lock)
    family, _engine = stage.name.rsplit("-", 1)
    if family not in FEATURE_PRODUCERS:
        return
    data = json.loads((output / stage.artifact).read_text())

    def require(condition, message):
        if not condition:
            raise ValueError(stage.name + ": " + message)

    producer = FEATURE_PRODUCERS[family]
    require(data.get("producerSHA256") == identities.get(producer) and producer in identities,
            "Feature producer differs from the frozen source")
    cases = data.get("cases")
    require(isinstance(cases, dict) and len(cases) >= MINIMUM_CASES[family],
            "Feature conditions are missing or incomplete")
    if family == "sequence-caption-readability":
        controls = data.get("controls")
        require(isinstance(controls, dict) and len(controls) >= 24
                and all(isinstance(row, dict) and row.get("passed") is True for row in controls.values()),
                "Caption transaction controls are missing, incomplete or unsuccessful")
    if family == "er-unbroken-padding":
        controls = data.get("directControls")
        require(isinstance(controls, dict) and ER_CONTROL_NAMES <= set(controls),
                "ER candidate controls are missing or incomplete")
        for name in ER_CONTROL_NAMES:
            row = controls[name]
            require(isinstance(row, dict) and row.get("accepted") is (name == "positive"),
                    "ER candidate control did not reach its expected decision")
            if name == "positive":
                require(row.get("secondAccepted") is False and row.get("secondUnchanged") is True,
                        "ER padding must remain stable on repeated application")
            else:
                require(row.get("unchanged") is True and row.get("attributesRestored") is True,
                        "Rejected ER padding must preserve the complete prior drawing")
        for name in ("late-measurement-rollback", "namespace-rollback"):
            require(type(controls[name].get("trips")) is int and controls[name]["trips"] > 0,
                    "ER rollback control did not reach its fault")
    papers = set()
    for name, pair in cases.items():
        require(isinstance(pair, dict), "Feature condition must be an object: " + name)
        source, source_file = pair.get("source"), pair.get("sourceFile")
        require(isinstance(source, str) and isinstance(source_file, str)
                and source_file.startswith("fixtures/") and source_file in identities,
                "Feature source must identify a frozen fixture")
        require(sha256(source.encode()).hexdigest() == pair.get("sourceSHA256") == identities[source_file],
                "Feature source differs from its frozen fixture")
        request = pair.get("request")
        require(isinstance(request, dict) and request.get("paper") in ("A4", "A5"),
                "Feature paper request is missing")
        papers.add(request["paper"])
        for phase in ("before", "after"):
            row = pair.get(phase)
            require(isinstance(row, dict) and row.get("sourcePreserved") is True
                    and isinstance(row.get("fits"), bool), "Feature rendering is incomplete")
            for field in ("widthPt", "heightPt"):
                value = row.get(field)
                require(type(value) in (int, float) and math.isfinite(value) and value > 0,
                        "Feature dimensions must be finite and positive")
            filename = row.get("svgFile")
            require(isinstance(filename, str), "Saved feature SVG is missing")
            safe_name(filename)
            path = output / stage.artifact
            saved = path.parent / filename
            require(saved.is_file() and not saved.is_symlink() and digest(saved) == row.get("svgSHA256"),
                    "Saved feature SVG differs from its record")
        if family == "er-unbroken-padding":
            validate_legacy_comment_branch(name, pair, (output / stage.artifact).parent, require)
    require(papers == {"A4", "A5"}, "Both paper sizes must receive feature acceptance")
