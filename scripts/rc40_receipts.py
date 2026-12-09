"""Reject stale or incomplete RC40 focused evidence before full acceptance."""

import json
import re

from rc39_receipts import validate_stage_receipt as validate_retained_receipt
from rc40_feature_conditions import FEATURE_PRODUCERS, feature_conditions
from rc40_feature_inputs import TAB_MEASUREMENTS, expected_inputs
from rc40_receipt_common import bind_pairs, file_reader, source_input_hashes
from rc40_er_receipts import validate_branch, validate_density, validate_width
from rc40_er_legacy_receipts import validate_retained_er_stage
from rc40_sequence_receipts import validate_same_row, validate_tabs
from er_rank_width_receipts import validate_rank_width_stage
from er_plain_branch_receipts import validate_plain_branch_stage
from sequence_critical_activation_receipts import validate_critical_activation_stage


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    validate_retained_receipt(stage, output, identities, baseline, version, lock)
    validate_retained_er_stage(stage, output, identities)
    family, _engine = stage.name.rsplit("-", 1)
    if family == "er-rank-width":
        validate_rank_width_stage(stage, output, identities)
        return
    if family == "er-plain-branch-width":
        validate_plain_branch_stage(stage, output, identities)
        return
    if family == "sequence-critical-activation-clearance":
        validate_critical_activation_stage(stage, output, identities)
        return
    if family not in FEATURE_PRODUCERS:
        return
    data = json.loads((output / stage.artifact).read_text())

    def require(condition, message):
        if not condition:
            raise ValueError(stage.name + ": " + message)

    require(data.get("developmentOnly") is not True and data.get("targetOnly") is not True,
            "A focused subset cannot authorize full acceptance")
    kind = family + "-comparison" if family.startswith("er-") else family
    require(data.get("kind") == kind, "Focused receipt kind differs")
    producer = FEATURE_PRODUCERS[family]
    require(producer in identities and data.get("producerSHA256") == identities[producer], "Focused producer differs from the frozen source")
    require(data.get("version") == version and data.get("moduleSHA256") == identities.get("dist/index.js"),
            "Focused runtime or module identity differs")
    for field in ("failures", "pageErrors", "externalRequests"):
        require(data.get(field) == [], "Focused execution has missing or failed status: " + field)
    source_input_hashes(data, identities, expected_inputs(family, identities), require)
    require(data.get("baselineModuleSHA256") == identities.get("baseline-previous/index.js")
            and "baseline-previous/index.js" in identities, "Focused baseline module differs")
    if family.startswith("sequence-"):
        if family == "sequence-same-row-headings":
            require(data.get("runtimeVersions") == {"before": baseline["version"], "after": version}, "Same-row runtime versions differ")
            probe = "tests/browser_sequence_same_row_headings.ts"
        else:
            require(data.get("runtimeVersion") == version and data.get("baselineRuntimeVersion") == baseline["version"], "Nested-tab runtime versions differ")
            probe = "tests/browser_sequence_keyword_tabs.ts"
        require(data.get("probeSHA256") == identities.get(probe) and probe in identities, "Focused browser probe differs")
        compiled = data.get("compiledProbeSHA256")
        names = {"audit.js", "boxes.js", "headings.js" if family == "sequence-same-row-headings" else "tabs.js"}
        require(isinstance(compiled, dict) and set(compiled) == names and all(
            isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) for value in compiled.values()),
            "Compiled focused browser probe identity is incomplete")
        if family == "sequence-same-row-headings":
            modules = {name: identities[name] for name in expected_inputs(family, identities) if name.startswith("src/")}
            require(data.get("sourceModuleSHA256") == modules, "Same-row source module inventory differs")
        else:
            require(data.get("measurementSHA256") == {name: identities[name] for name in TAB_MEASUREMENTS},
                    "Nested-tab measurement source inventory differs")
    read = file_reader((output / stage.artifact).parent, require)
    cases, roots = bind_pairs(data, feature_conditions(family), identities, require, read)
    if family in ("er-comment-density", "er-comment-branch", "sequence-same-row-headings"):
        require(isinstance(data.get("measurementSHA256"), str) and re.fullmatch(r"[0-9a-f]{64}", data["measurementSHA256"]), "ER measurement identity is missing")
    if family == "er-comment-density":
        validate_density(data, cases, roots, require, read)
    elif family == "er-comment-branch":
        validate_branch(data, cases, roots, require, read)
    elif family == "er-authored-width-limits":
        validate_width(cases, roots, require)
    elif family == "sequence-same-row-headings":
        validate_same_row(data, cases, roots, require, read)
    else:
        validate_tabs(data, cases, roots, require, read)
