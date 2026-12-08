"""Bind RC38 layout repairs to their exact conditions and reopened drawings.

Sequence variants may retain a bounded preceding candidate; at least one
automatic condition must actually remove contacts. ER vertical-only repairs
must prove their top/bottom gutters separately from the retained horizontal
space. Earlier feature contracts remain part of the complete release plan.
"""

from hashlib import sha256
import json
import math
import xml.etree.ElementTree as ET

from package_oss_handoff import safe_name
from rc36_receipts import ER_CONTROL_NAMES as PREVIOUS_ER_CONTROL_NAMES
from rc37_receipts import SELF_CONTROLS, same_json, validate_stage_receipt as validate_retained_receipt
from reproduce_rc28 import digest
from er_comment_branch_receipts import validate_legacy_comment_branch


FEATURE_PRODUCERS = {
    "sequence-self-label-variants": "tests/inspect_sequence_self_label_variants.py",
    "er-identifier-clearance": "tests/inspect_er_identifier_clearance.py",
}
ER_TARGETS = {name + "-A5-auto" for name in ("unbroken-auto", "unbroken-lr", "unbroken-tb")}
ER_CONTROL_NAMES = PREVIOUS_ER_CONTROL_NAMES | {
    "horizontal-measurement-rollback", "horizontal-nonfinite-rollback",
    "initial-root-nonfinite-rollback", "final-root-nonfinite-rollback",
    "commentless-layout", "four-table-layout",
}
SEQUENCE_CONTROL_NAMES = {name.rsplit("-", 1)[0] for name in SELF_CONTROLS} | {"late-frame-curve-clipping"}
SVG_TAG = "{http://www.w3.org/2000/svg}svg"


def feature_conditions(family):
    """Declare requests independently of the feature producer's output."""
    cases = {}
    if family == "sequence-self-label-variants":
        source = "fixtures/rc37-sequence-self-cases/self-tight.mmd"
        for theme in ("sumikei", "benigara"):
            for scale, suffix in ((.75, "075"), (1, "100"), (1.25, "125")):
                for paper in ("A4", "A5"):
                    for name, fit, appearance in (("auto", "auto", None), ("fixed", "fixed", None),
                                                   ("padding", "auto", {"paddingPt": 8})):
                        key = f"self-tight-{theme}-scale-{suffix}-{paper}-{name}"
                        cases[key] = (source, dict(paper=paper, paperFit=fit, theme=theme,
                                                  plannedScale=scale, appearance=appearance))
        for name in ("self-markers", "self-authored-frame"):
            source = f"fixtures/rc37-sequence-self-cases/{name}.mmd"
            for paper in ("A4", "A5"):
                for suffix, fit, appearance in (("auto", "auto", None), ("fixed", "fixed", None),
                                                 ("padding", "auto", {"paddingPt": 8})):
                    key = f"{name}-benigara-scale-100-{paper}-{suffix}"
                    cases[key] = (source, dict(paper=paper, paperFit=fit, theme="benigara", plannedScale=1,
                                              appearance=appearance))
    elif family == "er-identifier-clearance":
        sources = {
            "unbroken-auto": ("fixtures/rc31-er-cases/unbroken-name-control.mmd", "auto"),
            "unbroken-lr": ("fixtures/rc36-er-cases/unbroken-lr.mmd", "preserve"),
            "unbroken-tb": ("fixtures/rc36-er-cases/unbroken-tb.mmd", "preserve"),
            "unbroken-reference-tb": ("fixtures/rc36-er-cases/unbroken-reference-tb.mmd", "preserve"),
            "unbroken-limit": ("fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd", "preserve"),
        }
        for name, (source, orientation) in sources.items():
            for paper in ("A4", "A5"):
                for fit in ("auto", "fixed"):
                    cases[f"{name}-{paper}-{fit}"] = (source, dict(paper=paper, fit=fit, orientation=orientation))
        extras = (
            {"appearance": {"paddingPt": 12}},
            {"theme": {"schemaVersion": 1, "id": "unbroken-er-padding", "version": "1",
                       "sizes": {"paddingPt": 12}, "requiredProperties": ["sizes.paddingPt"]}},
            {"minFontSizePt": 10}, {"plannedScale": .8},
        )
        for index, extra in enumerate(extras, 20):
            cases[f"unbroken-auto-A5-auto-option-{index}"] = (
                sources["unbroken-auto"][0], dict(paper="A5", fit="auto", orientation="auto", **extra))
    else:
        raise ValueError("Unknown RC38 feature family: " + family)
    return cases


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def minimum_gutters(row, require):
    padding = row.get("reopenedPadding")
    require(isinstance(padding, dict) and padding.get("complete") is True,
            "Saved ER padding measurement is incomplete")
    values = []
    for field in ("minimumClearancePt", "minimumTitleClearancePt"):
        item = padding.get(field)
        require(isinstance(item, dict) and all(finite(item.get(side)) for side in ("left", "right", "top", "bottom")),
                "Saved ER gutter measurements must be finite")
        values.append(item)
    return (min(item[side] for item in values for side in ("top", "bottom")),
            min(item[side] for item in values for side in ("left", "right")))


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
    require(producer in identities and data.get("producerSHA256") == identities[producer],
            "Feature producer differs from the frozen source")
    require(data.get("developmentOnly") is not True and data.get("targetOnly") is not True,
            "A focused development run is incomplete")
    expected = feature_conditions(family)
    cases = data.get("cases")
    require(isinstance(cases, dict) and set(cases) == set(expected),
            "Feature conditions are missing, unexpected or incomplete")
    folder = (output / stage.artifact).parent
    seen = set()

    def saved_svg(filename, checksum):
        require(isinstance(filename, str), "Saved feature SVG is missing")
        safe_name(filename)
        require(filename not in seen, "Feature conditions reuse a saved SVG path")
        seen.add(filename)
        path = folder / filename
        require(path.is_file() and not path.is_symlink()
                and all(not p.is_symlink() for p in path.parents if p != folder and p.is_relative_to(folder))
                and digest(path) == checksum, "Saved feature SVG differs from its record")
        try:
            root = ET.fromstring(path.read_bytes())
        except ET.ParseError as error:
            raise ValueError(stage.name + ": Saved feature SVG is malformed") from error
        require(root.tag == SVG_TAG, "Saved feature document is not an SVG")

    if family == "sequence-self-label-variants":
        controls = data.get("directControls")
        require(isinstance(controls, dict) and set(controls) == SEQUENCE_CONTROL_NAMES,
                "Themed self-message transaction controls are missing or incomplete")
        for name, row in controls.items():
            require(isinstance(row, dict) and row.get("passed") is True and row.get("kind") == name,
                    "Themed self-message transaction control failed")
            expected_source = cases["self-tight-benigara-scale-100-A5-auto"]["source"]
            if name == "source-mismatch":
                expected_source = expected_source.replace("InventoryTransactionReady", "DifferentTransactionReady")
            elif name == "actor-alias":
                expected_source = expected_source.replace("受付窓口", "別の窓口")
            require(row.get("source") == expected_source
                    and row.get("sourceSHA256") == sha256(expected_source.encode()).hexdigest(),
                    "Themed self-message control source differs")
            require(row.get("applied") is (name == "available") and row.get("unchanged") is (name != "available"),
                    "Themed self-message control did not reach its expected decision")
            require(all(type(row.get(field)) is int and row[field] >= 0 for field in ("trips", "writes")),
                    "Themed self-message fault counters are missing")
            if name in ("available", "idempotent"):
                require(isinstance(row.get("audit"), dict) and row["audit"].get("contacts") == [],
                        "Themed self-message positive control retained contacts")
            if name == "idempotent":
                require(row.get("firstApplied") is True, "Themed idempotence setup did not apply")
            if "failure" in name or name == "late-frame-curve-clipping":
                require(row["trips"] > 0, "Themed self-message fault was not reached")
            if name in ("available", "late-measurement-failure", "write-failure", "late-frame-curve-clipping"):
                require(row["writes"] > 0, "Themed self-message control did not reach a write")
            require(isinstance(row.get("beforeFrameMembers"), list)
                    and same_json(row["beforeFrameMembers"], row.get("afterFrameMembers")),
                    "Themed self-message repair changed frame membership")
            for phase in ("before", "after"):
                saved_svg(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
            require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"],
                    "Themed self-message rollback differs from its saved drawings")
    if family == "er-identifier-clearance":
        controls = data.get("directControls")
        require(isinstance(controls, dict) and set(controls) == ER_CONTROL_NAMES,
                "Vertical ER transaction controls are missing or incomplete")
        for name, row in controls.items():
            require(isinstance(row, dict) and row.get("accepted") is (name == "positive"),
                    "Vertical ER control did not reach its expected decision")
            if name == "positive":
                require(row.get("unchanged") is False and row.get("secondAccepted") is False
                        and row.get("secondUnchanged") is True, "Vertical ER repeated application changed the drawing")
            else:
                require(row.get("unchanged") is True and row.get("attributesRestored") is True,
                        "Rejected vertical ER repair failed to restore the original drawing")
            if name in ("late-measurement-rollback", "namespace-rollback", "horizontal-measurement-rollback",
                        "horizontal-nonfinite-rollback", "initial-root-nonfinite-rollback",
                        "final-root-nonfinite-rollback"):
                require(type(row.get("trips")) is int and row["trips"] > 0,
                        "Vertical ER rollback control did not reach its fault")
    improvements = 0
    for name, pair in cases.items():
        source_file, request = expected[name]
        require(isinstance(pair, dict) and pair.get("sourceFile") == source_file
                and source_file in identities and isinstance(pair.get("source"), str),
                "Feature source must identify its frozen fixture")
        require(sha256(pair["source"].encode()).hexdigest() == pair.get("sourceSHA256") == identities[source_file],
                "Feature source differs from its frozen fixture")
        require(same_json(pair.get("request"), request), "Feature request differs from its named condition")
        for phase in ("before", "after"):
            row = pair.get(phase)
            require(isinstance(row, dict) and row.get("sourcePreserved") is True
                    and isinstance(row.get("fits"), bool), "Feature rendering is incomplete")
            require(all(finite(row.get(key)) and row[key] > 0 for key in ("widthPt", "heightPt")),
                    "Feature dimensions must be finite and positive")
            saved_svg(row.get("svgFile"), row.get("svgSHA256"))
        before, after = pair["before"], pair["after"]
        require(not before["fits"] or after["fits"], "Feature repair lost an established paper fit")
        if family == "sequence-self-label-variants":
            for row in (before, after):
                require(isinstance(row.get("messageInkContacts"), list)
                        and isinstance(row.get("allCaptionContacts"), list),
                        "Sequence contact measurements are missing")
                require(same_json(row["messageInkContacts"], row.get("reopenedMessageInkContacts"))
                        and same_json(row["allCaptionContacts"], row.get("reopenedCaptionContacts")),
                        "Saved sequence contact measurements differ from the live drawing")
                require(finite(row.get("minPaintPt")) and row["minPaintPt"] > 0,
                        "Sequence physical type measurement is incomplete")
                require(isinstance(row.get("savedAudit"), dict) and row["savedAudit"].get("complete") is True,
                        "Saved sequence readability is incomplete")
            for field in ("semanticEvents", "semanticFrames", "frameMembers", "messages", "activations", "actorRows", "fragmentRows"):
                require(isinstance(before.get(field), list) and same_json(before[field], after.get(field)),
                        "Sequence source meaning changed: " + field)
            require(type(before.get("actors")) is int and before["actors"] > 0
                    and after.get("actors") == before["actors"], "Sequence participant count changed")
            require(after["minPaintPt"] >= before["minPaintPt"] - .01, "Sequence physical type became smaller")
            message_ids = lambda row: {json.dumps(value, sort_keys=True) for value in row["messageInkContacts"]}
            def caption_ids(row):
                contacts = row["allCaptionContacts"]
                require(all(isinstance(value, dict) and all(key in value for key in ("condition", "kind", "index"))
                            for value in contacts), "Sequence caption contact identities are incomplete")
                return {(value["condition"], value["kind"], value["index"]) for value in contacts}
            require(message_ids(after) <= message_ids(before) and caption_ids(after) <= caption_ids(before),
                    "Sequence repair introduced another contact")
            if request["paperFit"] == "fixed" or request["appearance"]:
                require(isinstance(before.get("canonicalSHA256"), str)
                        and before["canonicalSHA256"] == after.get("canonicalSHA256"),
                        "Explicit sequence presentation changed")
            else:
                improvements += len(after["messageInkContacts"]) < len(before["messageInkContacts"])
        else:
            if validate_legacy_comment_branch(name, pair, folder, require):
                improvements += 1
                continue
            if not before.get("reopenedPadding", {}).get("complete"):
                require(name.startswith("unbroken-limit-") and not before["fits"] and not after["fits"]
                        and after.get("reopenedPadding", {}).get("complete") is False,
                        "An incomplete ER control was promoted to a measured repair")
                require(any(item.get("code") == "paper.overflow" for item in after.get("diagnostics", [])),
                        "The retained ER width limit lost its overflow diagnostic")
                continue
            old_vertical, old_horizontal = minimum_gutters(before, require)
            vertical, horizontal = minimum_gutters(after, require)
            require(horizontal >= old_horizontal - .05, "ER horizontal clearance became smaller")
            if name in ER_TARGETS:
                require(old_vertical < 1.48 and vertical >= 1.48, "ER vertical clearance repair was not established")
                require(after["fits"] == before["fits"] and abs(after["widthPt"] - before["widthPt"]) < .02,
                        "ER vertical repair changed width or the existing paper-fit result")
                improvements += 1
    require(improvements > 0, "Feature stage did not demonstrate an actual improvement")
