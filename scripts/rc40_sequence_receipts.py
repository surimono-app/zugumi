"""Validate the new sequence layouts without relaxing prior source contracts."""

from hashlib import sha256
import json
import xml.etree.ElementTree as ET

from rc37_receipts import same_json
from rc38_receipts import finite
from rc40_feature_conditions import TAB_CONTROLS
from rc40_receipt_common import compare_contacts, sequence_invariants
from sequence_same_row_contract import validate_same_row_pair
from sequence_header_contract import (JOINT_HEADER_OWNERS, validate_joint_header_pair,
                                      validate_joint_header_controls, validate_initial_owned_keyword_contact)
from sequence_keyword_geometry import validate_keyword_geometry
from sequence_critical_activation_receipts import (normalize_critical_frame_extension,
                                                   same_critical_frame_measurement,
                                                   validate_critical_frame_bevel_pair)
from verify_rc24 import canonical_svg_signature, compare_sequence_semantics

SAME_ROW_CONTROLS = {
    "available", "idempotent", "source-mismatch", "actor-alias", "authored-heading-break",
    "native-configuration", "root-transform", "heading-transform", "staggered-heading",
    "heading-overflow", "unknown-marker", "activation-owner", "insufficient-height",
    "oversized-caption-patch", "unknown-heading-child", "measurement-failure",
    "late-measurement-failure", "write-failure", "namespace-rollback",
    "late-heading-misalignment", "late-source-change", "callback-refusal", "callback-failure",
    "early-message-time", "early-lifeline-time", "early-activation-height", "early-heading-paint", "early-message-paint",
    "late-message-time", "late-lifeline-time", "late-activation-height", "late-heading-paint", "late-root-opacity",
    "late-root-viewshift", "late-root-height", "late-caption-time", "late-message-paint", "late-message-identity",
    "late-marker-paint", "late-caption-patch", "late-root-namespace", "nonfinite-paper",
}
SAME_ROW_TAB_CONTROLS = {
    "available", "idempotent", "missing-heading-marker", "unknown-heading-marker",
    "ordinary-scale", "paper-width", "paper-height", "nonfinite-paper",
    "requested-font-floor", "nonfinite-font-floor",
    "source-mismatch", "actor-alias", "frame-identity", "measurement-failure",
    "write-failure", "namespace-rollback", "late-caption-contact", "late-message-time",
    "late-heading-paint",
}
ORDINARY_TAB_CONTROLS = {
    "wrapped-heading-marker" if kind == "missing-heading-marker" else kind
    for kind in SAME_ROW_TAB_CONTROLS
}
TAB_POSITIVES = {"alt-six", "critical-wide", "opt-six", "break-six", "par-six", "nested-short", "nested-repeated", "sibling", "nested-four"}
COMPACT_CRITICAL_CASE = "critical-narrow-control-sumikei-A5-auto"


def tab_surroundings(root):
    """Ignore exactly the keyword coordinates and tab outline allowed to move."""
    copy = ET.fromstring(ET.tostring(root, encoding="unicode"))
    for element in copy.iter():
        classes = element.get("class", "").split()
        if element.tag.endswith("}polygon") and "labelBox" in classes:
            element.attrib.pop("points", None)
        if element.tag.endswith("}text") and "labelText" in classes:
            for descendant in element.iter():
                for axis in ("x", "y"):
                    descendant.attrib.pop(axis, None)
    return canonical_svg_signature(ET.tostring(copy, encoding="unicode"))


def same_row_ancestor_paint(root):
    """Keep root and heading ancestor appearance bound to the saved drawing."""
    allowed = {"id", "width", "height", "viewBox", "data-zg-sequence-columns",
               "data-zg-sequence-self-label", "data-zg-sequence-same-row-headings"}
    result = {"root": {key: value for key, value in root.attrib.items() if key not in allowed}, "ancestors": {}}
    parents = {child: parent for parent in root.iter() for child in parent}
    for element in root.iter():
        if element.get("data-et") != "participant":
            continue
        lineage, parent = [], element
        while parent is not None and parent is not root:
            lineage.append([parent.tag, {key: value for key, value in parent.attrib.items() if key != "id"}])
            parent = parents.get(parent)
        result["ancestors"][element.get("data-id")] = lineage
    return result


def saved_sequence_meaning(name, pair, roots, require):
    actual = compare_sequence_semantics(ET.tostring(roots["before"], encoding="unicode"),
                                       ET.tostring(roots["after"], encoding="unicode"), name)
    for field in ("semanticEvents", "semanticFrames"):
        require(same_json(actual[field], pair["after"].get(field)), "Sequence receipt differs from saved meaning: " + field)


def control_source(source, kind, *, headings):
    changes = {
        "source-mismatch": ("InventoryTransactionReady", "DifferentTransactionReady"),
        "actor-alias": ("受付窓口", "別の窓口"),
        "authored-heading-break": ("受付窓口", "受付<br/>窓口"),
        "native-configuration": ("sequenceDiagram", "%%{init: {sequence: {width: 90}}}%%\nsequenceDiagram"),
    } if headings else {
        "source-message": ("verify", "verifyChanged"),
        "source-alias": ("受付窓口", "別の窓口"),
        "source-kind": ("loop ready", "opt ready"),
        "source-condition": ("loop ready", "loop pending"),
    }
    return source.replace(*changes[kind], 1) if kind in changes else source


def transaction_controls(data, expected, source_for, require, read, *, headings):
    controls = data.get("directControls")
    require(isinstance(controls, dict) and set(controls) == set(expected), "Sequence transaction control matrix is incomplete")
    for name, kind in expected.items():
        row = controls[name]
        source = control_source(source_for(name), kind, headings=headings)
        require(isinstance(row, dict) and row.get("kind") == kind and row.get("passed") is True,
                "Sequence transaction control did not pass")
        require(row.get("source") == source and row.get("sourceSHA256") == sha256(source.encode()).hexdigest(),
                "Sequence transaction source differs")
        require(row.get("applied") is (kind == "available") and row.get("unchanged") is (kind != "available"),
                "Sequence transaction did not reach its expected decision")
        require(all(type(row.get(key)) is int and row[key] >= 0 for key in ("trips", "writes")),
                "Sequence transaction fault counters are incomplete")
        if kind == "idempotent":
            require(row.get("firstApplied") is True, "Sequence idempotence setup did not apply")
        injected = "failure" in kind or kind.startswith(("early-", "late-")) or kind in ("namespace-rollback", "callback-refusal")
        if injected:
            require(row["trips"] > 0, "Sequence injected fault was not reached")
        if kind == "available":
            require(row["writes"] > 0, "Sequence successful control did not reach a write")
            if headings:
                require(isinstance(row.get("audit"), dict) and row["audit"].get("contacts") == [],
                        "Self-call transaction retained a contact")
            else:
                tabs = row.get("tabs")
                require(isinstance(tabs, dict) and tabs.get("count") == 2 and finite(tabs.get("minimumInsetPx"))
                        and tabs["minimumInsetPx"] >= 3.18 and row.get("captionsClear") is True,
                        "Nested keyword transaction did not establish measured clearance")
        saved_roots = {phase: read(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
                       for phase in ("before", "after")}
        require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"],
                "Sequence rollback differs from its saved bytes")
        if not headings and kind in ("available", "idempotent"):
            measured = validate_keyword_geometry(saved_roots["after"], row.get("keywordGeometry"), require)
            tabs = row.get("tabs")
            require(isinstance(tabs, dict) and tabs.get("count") == 2
                    and finite(tabs.get("minimumInsetPx")) and tabs["minimumInsetPx"] >= 3.18
                    and abs(measured["minimumInsetPx"] - tabs["minimumInsetPx"]) < .02,
                    "Nested keyword control geometry differs from its measured inset")


def provider_budget(row, require):
    calls = row.get("providerCalls")
    require(isinstance(calls, dict) and calls.get("parse") == 1 and type(calls.get("render")) is int
            and calls["render"] == row.get("native", {}).get("considered") and 1 <= calls["render"] <= 5,
            "Sequence provider budget changed or was not measured")


def validate_same_row_keyword(before, after, root, require):
    """Bind the remaining scale-0.75 keyword repair to saved physical gutters."""
    for row in (before, after):
        require(finite(row.get("fragmentTabInsetPt")) and finite(row.get("keywordSizePt"))
                and row["keywordSizePt"] > 0 and isinstance(row.get("savedBoxAudit"), dict)
                and finite(row["savedBoxAudit"].get("fragmentTabInsetPt"))
                and abs(row["fragmentTabInsetPt"] - row["savedBoxAudit"]["fragmentTabInsetPt"]) < .01,
                "Same-row keyword clearance is incomplete or differs from the reopened SVG")
    require(before["fragmentTabInsetPt"] < 0
            and after["fragmentTabInsetPt"] >= after["keywordSizePt"] * .2 - .02,
            "Same-row keyword did not clear its reproduced overhang")
    compare_contacts(before, after, "tabEventContacts", require)
    measured = validate_keyword_geometry(root, after.get("keywordGeometry"), require)
    require(abs(measured["minimumInsetPt"] - after["fragmentTabInsetPt"]) < .02
            and abs(measured["minimumFontPt"] - after["keywordSizePt"]) < .01,
            "Same-row keyword geometry does not reproduce its measured physical inset or type")


def validate_ordinary_keyword_pair(before, after, roots, require):
    """A tab-only repair keeps every participant row and paper coordinate."""
    require(all(root.get("data-zg-sequence-same-row-headings") is None for root in roots.values()),
            "Ordinary keyword repair changed the participant-heading mode")
    require(isinstance(before.get("headings"), dict) and same_json(before["headings"], after.get("headings")),
            "Ordinary keyword repair changed its existing heading rows")
    require(isinstance(before.get("eventTimes"), list) and same_json(before["eventTimes"], after.get("eventTimes")),
            "Ordinary keyword repair changed native event times")
    for field in ("widthPt", "heightPt", "minPaintPt"):
        require(finite(before.get(field)) and finite(after.get(field)) and abs(before[field] - after[field]) < .001,
                "Ordinary keyword repair changed paper size or physical type: " + field)
    require(tab_surroundings(roots["before"]) == tab_surroundings(roots["after"]),
            "Ordinary keyword repair changed saved content outside its tab geometry")
    validate_same_row_keyword(before, after, roots["after"], require)


def validate_ordinary_tab_controls(data, cases, require, read):
    """Require scope refusals, idempotence and complete ordinary-tab rollback."""
    controls = data.get("ordinaryTabDirectControls")
    require(isinstance(controls, dict) and set(controls) == ORDINARY_TAB_CONTROLS,
            "Ordinary keyword transaction controls are incomplete")
    for kind in ORDINARY_TAB_CONTROLS:
        row = controls[kind]
        source = control_source(cases["benigara-A4-0.75-auto"]["source"], kind, headings=True)
        require(isinstance(row, dict) and row.get("kind") == kind and row.get("passed") is True,
                "Ordinary keyword transaction did not pass")
        require(row.get("source") == source and row.get("sourceSHA256") == sha256(source.encode()).hexdigest(),
                "Ordinary keyword control source differs")
        require(row.get("setupUnwrapped") is True and finite(row.get("setupTabInsetPx")) and row["setupTabInsetPx"] < 0,
                "Ordinary keyword control did not reproduce an unwrapped-heading overhang")
        require(row.get("applied") is (kind == "available") and row.get("unchanged") is (kind != "available"),
                "Ordinary keyword control decision differs")
        require(all(type(row.get(key)) is int and row[key] >= 0 for key in ("trips", "writes")),
                "Ordinary keyword control counters are incomplete")
        if kind == "idempotent":
            require(row.get("firstApplied") is True, "Ordinary keyword idempotence setup did not apply")
        if "failure" in kind or kind.startswith("late-") or kind == "namespace-rollback":
            require(row["trips"] > 0, "Ordinary keyword control did not reach its injected fault")
        roots = {phase: read(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
                 for phase in ("before", "after")}
        require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"],
                "Ordinary keyword restoration differs from saved bytes")
        if kind in ("available", "idempotent"):
            tabs = row.get("tabs")
            require(isinstance(tabs, dict) and tabs.get("count") == 1 and finite(tabs.get("minimumInsetPx"))
                    and tabs["minimumInsetPx"] >= 3.18 and isinstance(row.get("audit"), dict)
                    and row["audit"].get("contacts") == [], "Ordinary keyword control did not preserve measured clearance")
            measured = validate_keyword_geometry(roots["after"], row.get("keywordGeometry"), require)
            require(abs(measured["minimumInsetPx"] - tabs["minimumInsetPx"]) < .02,
                    "Ordinary keyword control geometry differs from its measured inset")
        if kind == "available":
            require(row["writes"] > 0 and all(root.get("data-zg-sequence-same-row-headings") is None for root in roots.values()),
                    "Ordinary keyword control changed its existing participant-heading mode")
            require(tab_surroundings(roots["before"]) == tab_surroundings(roots["after"]),
                    "Ordinary keyword control changed surrounding saved geometry or appearance")


def validate_same_row_tab_controls(data, cases, require, read):
    """Require scope refusals and atomic tab rollback after successful headings."""
    controls = data.get("tabDirectControls")
    expected = {theme + "-" + kind: kind for theme in ("sumikei", "benigara") for kind in SAME_ROW_TAB_CONTROLS}
    require(isinstance(controls, dict) and set(controls) == set(expected),
            "Same-row keyword transaction controls are incomplete")
    for name, kind in expected.items():
        row = controls[name]
        source = control_source(cases[name.split("-", 1)[0] + "-A5-0.75-auto"]["source"], kind, headings=True)
        require(isinstance(row, dict) and row.get("kind") == kind and row.get("passed") is True,
                "Same-row keyword transaction did not pass")
        require(row.get("source") == source and row.get("sourceSHA256") == sha256(source.encode()).hexdigest(),
                "Same-row keyword control source differs")
        require(row.get("setupApplied") is True and finite(row.get("setupTabInsetPx")) and row["setupTabInsetPx"] < 0,
                "Same-row keyword control did not first reproduce the wrapped-heading overhang")
        require(row.get("applied") is (kind == "available") and row.get("unchanged") is (kind != "available"),
                "Same-row keyword control decision differs")
        require(all(type(row.get(key)) is int and row[key] >= 0 for key in ("trips", "writes")),
                "Same-row keyword control counters are incomplete")
        if kind == "idempotent":
            require(row.get("firstApplied") is True, "Same-row keyword idempotence setup did not apply")
        if "failure" in kind or kind.startswith("late-") or kind == "namespace-rollback":
            require(row["trips"] > 0, "Same-row keyword control did not reach its injected fault")
        roots = {phase: read(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
                 for phase in ("before", "after")}
        require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"],
                "Same-row keyword restoration differs from saved bytes")
        if kind in ("available", "idempotent"):
            tabs = row.get("tabs")
            require(isinstance(tabs, dict) and tabs.get("count") == 1 and finite(tabs.get("minimumInsetPx"))
                    and tabs["minimumInsetPx"] >= 3.18 and isinstance(row.get("audit"), dict)
                    and row["audit"].get("contacts") == [], "Same-row keyword control did not preserve measured clearance")
            measured = validate_keyword_geometry(roots["after"], row.get("keywordGeometry"), require)
            require(abs(measured["minimumInsetPx"] - tabs["minimumInsetPx"]) < .02,
                    "Same-row keyword control geometry differs from its measured inset")
        if kind == "available":
            require(row["writes"] > 0 and roots["before"].get("data-zg-sequence-same-row-headings") == "wrapped"
                    and roots["after"].get("data-zg-sequence-same-row-headings") == "wrapped",
                    "Same-row keyword control did not repair a completed aligned-heading drawing")
            require(tab_surroundings(roots["before"]) == tab_surroundings(roots["after"]),
                    "Same-row keyword control changed surrounding saved geometry or appearance")


def validate_same_row(data, cases, roots, require, read):
    for name, pair in cases.items():
        before, after, request = pair["before"], pair["after"], pair["request"]
        sequence_invariants(before, after, require)
        saved_sequence_meaning(name, pair, roots[name], require)
        require(same_row_ancestor_paint(roots[name]["before"]) == same_row_ancestor_paint(roots[name]["after"]),
                "Same-row repair changed saved root or ancestor appearance")
        for row in (before, after):
            require(same_json(row.get("headings"), row.get("reopenedHeadings"))
                    and isinstance(row.get("headings"), dict), "Saved same-row heading measurements differ")
            require(same_json(row["messageInkContacts"], row.get("reopenedMessageContacts")), "Saved self-message contacts differ")
            provider_budget(row, require)
        applied = validate_same_row_pair(ET.tostring(roots[name]["before"], encoding="unicode"),
            ET.tostring(roots[name]["after"], encoding="unicode"), pair["source"], request, before, after)
        automatic = request["paperFit"] == "auto" and request["appearance"] is None
        target = automatic and request["paper"] == "A5" and request["plannedScale"] == .75
        if target:
            require(applied and len(before["messageInkContacts"]) == 6 and after["messageInkContacts"] == [],
                    "Same-row repair did not clear the reproduced six contacts")
            require(isinstance(before.get("eventTimes"), list) and same_json(before["eventTimes"], after.get("eventTimes")),
                    "Same-row repair changed native event times")
            validate_same_row_keyword(before, after, roots[name]["after"], require)
        if automatic and request["theme"] == "benigara" and request["paper"] == "A4" and request["plannedScale"] == .75:
            validate_ordinary_keyword_pair(before, after, roots[name], require)
        if automatic and request["theme"] == "sumikei" and request["paper"] == "A4" and request["plannedScale"] == .75:
            require(isinstance(before.get("canonicalSHA256"), str) and before["canonicalSHA256"] == after.get("canonicalSHA256"),
                    "Ordinary keyword clearance replaced an already padded participant candidate")
        if not automatic:
            require(isinstance(before.get("canonicalSHA256"), str) and before["canonicalSHA256"] == after.get("canonicalSHA256"),
                    "Explicit participant heading presentation changed")
    expected = {theme + "-" + kind: kind for theme in ("sumikei", "benigara") for kind in SAME_ROW_CONTROLS}
    transaction_controls(data, expected,
        lambda name: cases[name.split("-", 1)[0] + "-A5-0.75-auto"]["source"], require, read, headings=True)
    validate_same_row_tab_controls(data, cases, require, read)
    validate_ordinary_tab_controls(data, cases, require, read)


def joint_header_after_svg(name, pair, roots, require):
    """Compose the one audited frame-x repair with the existing header-y proof."""
    if name != "critical-narrow-control-sumikei-A4-auto":
        require("criticalFrameExtension" not in pair, "A different joint header claims a critical-frame extension")
        return roots["after"]
    require(pair.get("request") == dict(paper="A4", paperFit="auto", theme="sumikei", plannedScale=1, appearance=None),
            "Critical frame normalization is outside the admitted automatic A4 request")
    after = pair["after"]
    require(isinstance(after.get("criticalFrameGeometry"), dict)
            and same_critical_frame_measurement(after["criticalFrameGeometry"], after.get("reopenedCriticalFrameGeometry")),
            "Joint critical frame live and reopened geometry differ")
    normalized, extension = normalize_critical_frame_extension(
        roots["before"], roots["after"], after["criticalFrameGeometry"], require)
    require(same_json(extension, pair.get("criticalFrameExtension")),
            "Joint critical frame has a stale extension summary")
    return normalized


def validate_compact_critical_tab(name, pair, roots, require):
    """Admit only the A5 bevel repair; it has no condition-y normalization."""
    require(name == COMPACT_CRITICAL_CASE and pair.get("request") ==
            dict(paper="A5", paperFit="auto", theme="sumikei", plannedScale=1, appearance=None),
            "Compact critical normalization is outside the admitted automatic A5 request")
    require("shiftedHeaders" not in pair, "Compact critical repair cannot move a source condition")
    before, after = pair["before"], pair["after"]
    keywords = []
    body = dict(widthPt=118 * 72 / 25.4, heightPt=180 * 72 / 25.4, plannedScale=1)
    for phase in ("before", "after"):
        row = pair[phase]
        require(isinstance(row.get("criticalFrameGeometry"), dict)
                and same_critical_frame_measurement(row["criticalFrameGeometry"], row.get("reopenedCriticalFrameGeometry")),
                "Compact critical frame live and reopened geometry differ")
        keywords.append(validate_keyword_geometry(roots[phase], row.get("keywordGeometry"), require))
        measured = keywords[-1]
        require(abs(measured["minimumFontPt"] - 9) < .01 and measured["minimumInsetPx"] >= 3.18
                and abs(measured["minimumInsetPt"]-row["fragmentTabInsetPt"]) < .02,
                "Compact critical tab changed its 9 pt type or keyword gutter")
        require(same_json(row.get("paperBounds"), body) and row.get("fits") is True
                and row["widthPt"] <= body["widthPt"] + .01 and row["heightPt"] <= body["heightPt"] + .01,
                "Compact critical tab no longer fits its original A5 body")
        selected = [trial.get("strategy") for trial in row["native"].get("trials", []) if trial.get("selected") is True]
        require(row["native"].get("profile") == "compact" and selected == ["sequence-tab-padding"],
                "Compact critical tab replaced its selected native candidate")
    summary = validate_critical_frame_bevel_pair(roots["before"], roots["after"],
        before["criticalFrameGeometry"], after["criticalFrameGeometry"], require)
    require(same_json(summary, pair.get("criticalFrameExtension")), "Compact critical frame has a stale extension summary")
    require(abs(keywords[0]["minimumInsetPx"]-keywords[1]["minimumInsetPx"]) < .001,
            "Compact critical bevel changed its original keyword rectangle inset")
    require(before["tabEventContacts"] == [["i8", 5, "activation", 0], ["i8", 6, "activation", 0]]
            and after["tabEventContacts"] == [] and before["allCaptionContacts"] == after["allCaptionContacts"] == [],
            "Compact critical tab did not clear exactly the owned activation contacts")
    for field in ("widthPt", "heightPt", "minPaintPt", "fragmentTabInsetPt", "keywordSizePt"):
        require(finite(before.get(field)) and finite(after.get(field)) and abs(before[field]-after[field]) < .001,
                "Compact critical tab changed its physical placement: " + field)
    for field in ("eventGeometry", "frameMembers", "actorRows", "fragmentRows", "blankRows", "providerCalls"):
        require(same_json(before.get(field), after.get(field)), "Compact critical tab changed protected geometry or provider work: " + field)
    return summary


def validate_tabs(data, cases, roots, require, read):
    improvements = set()
    for name, pair in cases.items():
        before, after, request = pair["before"], pair["after"], pair["request"]
        sequence_invariants(before, after, require)
        saved_sequence_meaning(name, pair, roots[name], require)
        require(isinstance(before.get("blankRows"), list) and same_json(before["blankRows"], after.get("blankRows")), "Fragment blank rows changed")
        for row in (before, after):
            provider_budget(row, require)
            require(isinstance(row.get("savedAudit"), dict) and row["savedAudit"].get("complete") is True
                    and same_json(row["savedAudit"], row.get("native", {}).get("readability")), "Saved sequence readability differs")
            require(finite(row.get("fragmentTabInsetPt")) and finite(row.get("keywordSizePt"))
                    and row["keywordSizePt"] > 0 and isinstance(row.get("savedBoxAudit"), dict)
                    and finite(row["savedBoxAudit"].get("fragmentTabInsetPt"))
                    and abs(row["fragmentTabInsetPt"] - row["savedBoxAudit"]["fragmentTabInsetPt"]) < .01,
                    "Saved keyword clearance is incomplete or differs")
        compare_contacts(before, after, "tabEventContacts", require)
        require(all(type(row["savedAudit"].get("wordSplits")) is int and row["savedAudit"]["wordSplits"] >= 0
                    for row in (before, after)) and after["savedAudit"]["wordSplits"] <= before["savedAudit"]["wordSplits"],
                "Nested keyword repair split a source word or omitted its measurement")
        for field in ("outsideLabels", "overlappingLabels", "overfullLabels"):
            require(type(before["native"].get(field)) is int and before["native"][field] >= 0
                    and type(after["native"].get(field)) is int and after["native"][field] >= 0
                    and after["native"][field] <= before["native"][field], "Nested keyword geometry worsened: " + field)
        if after["fragmentTabInsetPt"] > before["fragmentTabInsetPt"] + .5:
            improvements.add(name)
        automatic = request["paperFit"] == "auto" and request["appearance"] is None
        case_name = name.rsplit("-" + request["theme"] + "-", 1)[0]
        positive = case_name in TAB_POSITIVES
        joint = automatic and case_name in JOINT_HEADER_OWNERS and request["paper"] == "A4"
        compact_critical = name == COMPACT_CRITICAL_CASE
        target = automatic and ((positive and (request["paper"] == "A4" or case_name == "nested-four")) or joint)
        if target:
            measured = validate_keyword_geometry(roots[name]["after"], after.get("keywordGeometry"), require)
            require(abs(measured["minimumInsetPt"] - after["fragmentTabInsetPt"]) < .02
                    and abs(measured["minimumFontPt"] - after["keywordSizePt"]) < .01,
                    "Nested keyword geometry differs from its measured physical inset or type")
            require(before["fragmentTabInsetPt"] < 0 and after["fragmentTabInsetPt"] >= after["keywordSizePt"] * .2 - .02
                    and name in improvements, "Keyword tab did not clear its reproduced overhang")
            require(isinstance(before.get("eventGeometry"), list) and same_json(before["eventGeometry"], after.get("eventGeometry")),
                    "Keyword clearance moved native event geometry")
            require(abs(after["widthPt"] - before["widthPt"]) < .01 and abs(after["heightPt"] - before["heightPt"]) < .01,
                    "Keyword clearance changed native paper dimensions")
            compare_contacts(before, after, "tabFrameContacts", require)
            require(after["providerCalls"]["render"] <= before["providerCalls"]["render"], "Keyword repair added a rerender")
            if joint:
                if case_name == "nested-caption-control":
                    validate_initial_owned_keyword_contact(roots[name]["before"], before.get("headerGeometry"),
                        before.get("keywordGeometry"), JOINT_HEADER_OWNERS[case_name], require)
                joint_after = joint_header_after_svg(name, pair, roots[name], require)
                shifted = validate_joint_header_pair(roots[name]["before"], joint_after,
                    before.get("headerGeometry"), after.get("headerGeometry"), require)
                require(set(shifted) == {JOINT_HEADER_OWNERS[case_name]} and same_json(shifted, pair.get("shiftedHeaders")),
                        "Joint keyword repair moved a different source condition or has a stale shift summary")
            else:
                require(tab_surroundings(roots[name]["before"]) == tab_surroundings(roots[name]["after"]),
                        "Keyword repair changed saved content outside its tab geometry")
        if compact_critical:
            validate_compact_critical_tab(name, pair, roots[name], require)
        if not target and not compact_critical:
            require(isinstance(before.get("canonicalSHA256"), str) and before["canonicalSHA256"] == after.get("canonicalSHA256"),
                    "Protected keyword presentation changed")
    require(set(data.get("improved", [])) == improvements, "Keyword improvement list differs from measurements")
    transaction_controls(data, {kind: kind for kind in TAB_CONTROLS},
        lambda _name: cases["nested-repeated-sumikei-A4-auto"]["source"], require, read, headings=False)
    if any(name + "-sumikei-A4-auto" in cases for name in JOINT_HEADER_OWNERS):
        validate_joint_header_controls(data, cases, require, read)
