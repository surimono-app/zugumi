"""Validate measured ER density and authored-width evidence for RC40."""

from rc37_receipts import same_json
from rc38_receipts import finite, minimum_gutters
from rc39_receipts import er_content, same_geometry
from rc40_feature_conditions import ER_CONTROLS
from er_comment_branch_receipts import validate_comment_branch_pair
from rc40_er_saved import validate_saved_er_phase

TARGET_COMMENT = "決済を再照会するための受付番号"
DONOR_COMMENT = "購入を行った利用者の識別子"


def relationship_visibility(before, after, require):
    old, current = before.get("visibility"), after.get("visibility")
    require(isinstance(old, dict) and isinstance(current, dict), "ER relationship ink is unmeasured")
    for row in (old, current):
        require(row.get("idsUnique") is True and row.get("labelsMapped") is True
                and row.get("unknown") == [] and isinstance(row.get("markers"), list)
                and isinstance(row.get("captionConflicts"), list), "ER relationship geometry is incomplete")
    for field in ("markerInkTextContacts", "opaqueOccludedInkSamples"):
        require(type(old.get(field)) is int and old[field] >= 0 and type(current.get(field)) is int
                and 0 <= current[field] <= old[field], "ER relationship ink interference increased")
    require(len(current["captionConflicts"]) <= len(old["captionConflicts"]), "ER relationship caption interference increased")
    require(len(current["markers"]) == len(old["markers"]), "ER relationship marker count changed")
    for a, b in zip(old["markers"], current["markers"]):
        require(all(field in a and field in b and same_geometry(a[field], b[field])
                    for field in ("edgeId", "side", "markerClass", "definition", "units", "refX", "refY")),
                "ER relationship marker identity changed")
        require(isinstance(a.get("parts"), list) and isinstance(b.get("parts"), list)
                and a["parts"] and len(a["parts"]) == len(b["parts"])
                and all("paint" in part for part in a["parts"] + b["parts"])
                and same_geometry([part["paint"] for part in a["parts"]], [part["paint"] for part in b["parts"]]),
                "ER relationship marker paint changed")


def records_equal(before, after, require):
    old_records, old_type = er_content(before, require)
    records, physical_type = er_content(after, require)
    require(same_json(old_records, records), "ER record association, text or paint changed")
    require(physical_type >= old_type - .01, "ER body type became smaller")
    relationship_visibility(before, after, require)
    for field in ("text", "edges"):
        require(isinstance(before.get(field), list) and same_json(before[field], after.get(field)), "ER diagram meaning changed: " + field)
    for row in (before, after):
        routes = row.get("routes")
        require(isinstance(routes, dict) and all(isinstance(routes.get(field), list)
                for field in ("endpoints", "crossingPairs", "nodeTraversals")), "ER relationship measurement is incomplete")
    require(same_json(before["routes"]["endpoints"], after["routes"]["endpoints"]), "ER relationship ownership changed")
    for field in ("crossingPairs", "nodeTraversals"):
        require(len(after["routes"][field]) <= len(before["routes"][field]), "ER route contacts increased")
    for field in ("sourceDirection", "selectedDirection"):
        require(field in before.get("native", {}) and before["native"][field] == after.get("native", {}).get(field), "ER direction changed")


def comment_rows(row, comment, require):
    cells = [cell for table in row["tables"] for record in table["rows"] for cell in record["cells"]
             if cell["kind"] == "attribute-comment" and cell["text"] == comment]
    require(len(cells) == 1 and isinstance(cells[0].get("lines"), list) and cells[0]["lines"],
            "ER comment rows cannot be bound to one source record")
    require("".join(cells[0]["lines"]) == comment, "ER comment rows lost source characters")
    return len(cells[0]["lines"])


def validate_density(data, cases, roots, require, read):
    for name, pair in cases.items():
        before, after = pair["before"], pair["after"]
        for phase in ("before", "after"):
            validate_saved_er_phase(roots[name][phase], pair[phase], pair, require)
        records_equal(before, after, require)
        if name == "authored-LR-A5":
            validate_comment_branch_pair(before, after, require)
            saved_branch(roots[name]["after"], after, require)
        else:
            require(same_json(before.get("diagnostics"), after.get("diagnostics")), "ER density changed diagnostics")
            require(abs(before["widthPt"] - after["widthPt"]) < .02, "ER density changed outer width")
        for phase, row in (("before", before), ("after", after)):
            require(row.get("sourceFile") == pair["sourceFile"] and row.get("sourceSHA256") == pair["sourceSHA256"]
                    and same_json(row.get("request"), pair["request"]), "ER phase identity differs from its condition")
            require(same_geometry(row.get("padding"), row.get("reopenedPadding"))
                    and isinstance(row.get("reopenedTables"), dict)
                    and same_geometry(row["tables"], row["reopenedTables"].get("tables"))
                    and same_geometry(row.get("captions"), row["reopenedTables"].get("captions")),
                    "Reopened ER cell geometry differs")
            require(isinstance(row.get("identifierBounds"), list)
                    and same_geometry(row["identifierBounds"], row.get("reopenedIdentifierBounds")),
                    "Reopened ER identifiers differ")
            identifiers = [item for item in row["identifierBounds"] if item.get("text") == "paymentattemptidentifier"]
            require(len(identifiers) == 1 and identifiers[0].get("lines") == ["paymentattemptidentifier"], "ER identifier was split or lost")
            floors = row.get("textFloors")
            require(isinstance(floors, list) and floors and same_geometry(floors, row.get("reopenedTextFloors")),
                    "Reopened ER type measurements differ")
            for text in floors:
                require(isinstance(text, dict) and text.get("role") in ("relationship", "heading", "body")
                        and finite(text.get("fontPt")), "ER text role or size is unmeasured")
                floor = 7.5 if text["role"] == "relationship" else pair["request"].get("minFontSizePt", 8)
                require(text["fontPt"] >= floor - .01, "ER role-specific type floor was not retained")
            joint = sum("data-zg-er-joint-width" in element.attrib for element in roots[name][phase].iter())
            require(type(row.get("jointTableCount")) is int and row["jointTableCount"] == joint, "ER joint-width claim differs from saved SVG")
        if name in {"fixed-A5", "padding-A5", "required-padding-A5", "authored-comment-A5"}:
            for field in ("tables", "captions", "routes", "dimensions", "fits"):
                require(same_geometry(before.get(field), after.get(field)), "Protected ER geometry changed: " + field)
        if name in {"reduced-A5", "authored-TB-A5"}:
            require(comment_rows(before, TARGET_COMMENT, require) >= 8, "ER baseline did not reproduce the dense comment")
            require(comment_rows(after, TARGET_COMMENT, require) <= 5 and comment_rows(after, DONOR_COMMENT, require) <= 4,
                    "ER comment row reduction or donor bound failed")
            require(after["heightPt"] <= before["heightPt"] - 20 and after["jointTableCount"] == 2 and after["fits"],
                    "ER final drawing did not become materially shorter")
        if after["jointTableCount"]:
            vertical, horizontal = minimum_gutters(after, require)
            require(after["heightPt"] < before["heightPt"] - .5 and min(vertical, horizontal) >= 1.48,
                    "ER joint plan lost height or glyph clearance")
    controls = data.get("directControls")
    require(isinstance(controls, dict) and set(controls) == ER_CONTROLS, "ER transaction control matrix is incomplete")
    for name, row in controls.items():
        positive = name in {"positive", "uniform-comment-paint", "uniform-comment-opacity", "uniform-comment-decoration"}
        require(isinstance(row, dict) and row.get("accepted") is positive
                and row.get("unchanged") is (not positive), "ER transaction decision differs")
        require(type(row.get("trips")) is int and row["trips"] >= 0, "ER fault counter is missing")
        require(row.get("paintPreserved") is True, "ER character paint was not preserved")
        if positive:
            require(row.get("jointTableCount") == 2 and row.get("secondAccepted") is False and row.get("secondUnchanged") is True,
                    "ER joint plan or idempotence was not exercised")
        else:
            require(row.get("attributesRestored") is True, "ER root attributes were not restored")
            if name.endswith("rollback"):
                require(row["trips"] > 0, "ER injected fault was not reached")
        for phase in ("before", "after"):
            read(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
        require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"], "ER rollback differs from saved bytes")
    inputs = data.get("directControlInputs")
    require(isinstance(inputs, dict) and inputs.get("sourceSHA256") == cases["reduced-A5"]["sourceSHA256"],
            "ER transaction source identity differs")
    read(inputs.get("rawSVGFile"), inputs.get("rawSVGSHA256"))
    read(inputs.get("probeFile"), inputs.get("probeSHA256"), svg=False)


def validate_width(cases, roots, require):
    for name, pair in cases.items():
        before, after = pair["before"], pair["after"]
        for phase in ("before", "after"):
            validate_saved_er_phase(roots[name][phase], pair[phase], pair, require)
        records_equal(before, after, require)
        if name.startswith("authored-branch-A5-auto-") or name == "authored-branch-A4-auto-10":
            validate_comment_branch_pair(before, after, require, floor=pair["request"]["minFontSizePt"], paper=pair["request"]["paper"])
            saved_branch(roots[name]["after"], after, require)
        else:
            for field in ("tables", "captions", "routes", "dimensions", "fits", "diagnostics"):
                require(same_geometry(before.get(field), after.get(field)), "Retained authored-LR output changed: " + field)
        for row in (before, after):
            require(row["native"]["sourceDirection"] == row["native"]["selectedDirection"] == "LR", "Authored LR was not retained")
            require(isinstance(row.get("reopenedTables"), dict)
                    and same_geometry(row["tables"], row["reopenedTables"].get("tables"))
                    and isinstance(row.get("identifierBounds"), list)
                    and same_geometry(row["identifierBounds"], row.get("reopenedIdentifiers")), "Saved LR measurements differ")
            constraint = row.get("widthConstraint")
            available = (210 - 30 if pair["request"]["paper"] == "A4" else 148 - 30) * 72 / 25.4
            require(isinstance(constraint, dict) and constraint.get("requestedFontFloorPt") == pair["request"]["minFontSizePt"]
                    and constraint.get("model") == "nonoverlapping-lr-ranks-at-requested-font-floor"
                    and finite(constraint.get("availableWidthPt")) and abs(constraint["availableWidthPt"] - available) < .0001,
                    "LR width constraint is incomplete or uses a different paper budget")
            if name.startswith("unbroken-chain-"):
                parts = constraint.get("parts")
                require(isinstance(parts, list) and [part.get("table") for part in parts] == ["CUSTOMER", "PURCHASE", "SHIPMENT", "TRACKING_EVENT"],
                        "Unbroken chain ranks differ")
                require(parts[0].get("identifier") == "x" * 110 and parts[1].get("identifier") == "y" * 100
                        and all(finite(part.get("widthAtFloorPt")) and part["widthAtFloorPt"] >= 0 for part in parts), "Unbroken chain identifiers or widths differ")
                require([part.get("identifier") for part in parts[2:]] == [None, None]
                        and all(part["widthAtFloorPt"] == 0 for part in parts[2:]), "A legally wrappable identifier overstated the width bound")
                for part in parts[:2]:
                    measured = [bound for bound in row["identifierBounds"] if bound.get("text") == part["identifier"]]
                    require(len(measured) == 1 and measured[0].get("lines") == [part["identifier"]]
                            and all(finite(measured[0].get(field)) and measured[0][field] > 0 for field in ("widthPt", "fontPt")),
                            "Unbroken width bound has no matching measured whole identifier")
                    actual = measured[0]["widthPt"] * pair["request"]["minFontSizePt"] / measured[0]["fontPt"]
                    require(abs(part["widthAtFloorPt"] - actual) < .0001, "Unbroken width bound differs from the measured identifier")
                lower = sum(part["widthAtFloorPt"] for part in parts)
                require(constraint.get("status") == "exceeds-page" and finite(constraint.get("minimumIdentifierWidthPt"))
                        and abs(lower - constraint["minimumIdentifierWidthPt"]) < .0001 and lower > constraint["availableWidthPt"] + .02,
                        "Unbroken chain lower bound does not establish the width limit")
                require(row["fits"] is False and any(value.get("code") == "paper.overflow" for value in row.get("diagnostics", [])),
                        "Unbroken chain lost the precise overflow diagnostic")
            else:
                require(constraint.get("status") == "not-proven" and constraint.get("minimumIdentifierWidthPt") is None,
                        "A branched LR diagram was incorrectly declared impossible")


def saved_branch(root, row, require, table_count=3):
    marked = [element for element in root.iter() if "data-zg-er-comment-branch" in element.attrib]
    require(table_count in (3, 4) and type(row.get("commentBranchTableCount")) is int and len(marked) == row["commentBranchTableCount"] == table_count
            and all(element.get("data-zg-er-comment-branch") == "true"
                    and element.get("data-zg-er-row-layout") == "stacked" for element in marked),
            "Saved comment branch is partial or differs from its reported layout")


BRANCH_TARGETS = {"lr-A5", "lr-floor10-A5", "lr-scale08-A5", "lr-renamed-A5", "lr-markers-A5",
                  "lr-three-leaves-A5", "lr-three-leaves-A4", "lr-three-leaves-floor10-A5",
                  "lr-three-leaves-floor10-A4", "lr-three-leaves-scale08-A5",
                  "lr-three-leaves-tall-upper-A5", "lr-three-leaves-tall-lower-A5",
                  "lr-mixed-rows-A5", "lr-mixed-rows-floor10-A5",
                  "lr-three-leaves-mixed-comments-A5", "lr-three-leaves-mixed-comments-floor10-A5"}
BRANCH_CONTROLS = {
    "positive", "disabled", "mismatched-record", "mismatched-comment", "authored-comment",
    "mismatched-endpoint", "mismatched-cardinality", "mismatched-dash", "mismatched-caption",
    "changed-direction", "unknown-transform", "unknown-route", "unknown-marker", "unknown-effect",
    "short-paper", "late-measurement-rollback", "namespace-rollback", "nonfinite-cell-rollback", "write-rollback",
    "late-record-rollback", "late-comment-rollback", "late-caption-rollback", "late-font-rollback",
    "late-cardinality-rollback", "late-marker-definition-rollback", "late-route-owner-rollback",
    "late-caption-owner-rollback", "late-paint-rollback", "late-root-opacity-rollback",
    "last-measurement-caption-rollback", "last-write-caption-rollback", "last-write-route-rollback",
    "route-write-rollback", "record-measurement-route-rollback",
}


FANOUT_CONTROLS = BRANCH_CONTROLS | {
    "third-record-mismatch", "third-endpoint-mismatch", "third-cardinality-mismatch", "third-dash-mismatch",
    "third-table-write-rollback", "late-third-caption-rollback", "late-third-marker-rollback",
    "middle-caption-contact-rollback",
}
MIXED_ROW_CONTROLS = {
    "positive", "disabled", "mismatched-record", "mismatched-comment",
    "invented-empty-comment", "late-empty-comment-rollback",
    "late-comment-rollback", "last-write-route-rollback",
}
MIXED_TABLE_CONTROLS = MIXED_ROW_CONTROLS | {
    "invented-table-comment", "late-retry-empty-comment-rollback", "retry-final-write-rollback",
}

def validate_branch(data, cases, roots, require, read):
    for name, pair in cases.items():
        before, after = pair["before"], pair["after"]
        for phase in ("before", "after"):
            validate_saved_er_phase(roots[name][phase], pair[phase], pair, require)
        records_equal(before, after, require)
        if name in BRANCH_TARGETS:
            table_count = 4 if pair['sourceFile'].startswith('fixtures/rc40-er-cases/lr-comment-three-leaves') else 3
            validate_comment_branch_pair(before, after, require, floor=pair["request"]["minFontSizePt"],
                                         paper=pair['request']['paper'], table_count=table_count,
                                         require_improvement=name != 'lr-three-leaves-A4')
            saved_branch(roots[name]["after"], after, require, table_count)
        else:
            for field in ("tables", "captions", "routes", "dimensions", "fits", "diagnostics"):
                require(same_geometry(before.get(field), after.get(field)), "Protected comment-branch geometry changed: " + field)
            require(not any("data-zg-er-comment-branch" in element.attrib for element in roots[name]["after"].iter()),
                    "Protected comment-branch request was marked as transformed")
    validate_branch_control_group(data, cases, require, read)
    validate_branch_control_group(data, cases, require, read, controls_key="fanoutDirectControls",
                                  inputs_key="fanoutDirectControlInputs", required_controls=FANOUT_CONTROLS,
                                  table_count=4, case_name="lr-three-leaves-A5")
    validate_branch_control_group(data, cases, require, read, controls_key="mixedRowDirectControls",
                                  inputs_key="mixedRowDirectControlInputs", required_controls=MIXED_ROW_CONTROLS,
                                  table_count=3, case_name="lr-mixed-rows-A5")
    validate_branch_control_group(data, cases, require, read, controls_key="mixedTableDirectControls",
                                  inputs_key="mixedTableDirectControlInputs", required_controls=MIXED_TABLE_CONTROLS,
                                  table_count=4, case_name="lr-three-leaves-mixed-comments-A5")


def validate_branch_control_group(data, cases, require, read, *, controls_key="directControls", inputs_key="directControlInputs",
                                  required_controls=BRANCH_CONTROLS, table_count=3, case_name="lr-A5"):
    controls = data.get(controls_key)
    require(isinstance(controls, dict) and set(controls) == required_controls, "Comment-branch transaction control matrix is incomplete")
    for name, row in controls.items():
        require(isinstance(row, dict) and row.get("accepted") is (name == "positive")
                and row.get("unchanged") is (name != "positive"), "Comment-branch transaction decision differs")
        require(type(row.get("trips")) is int and row["trips"] >= 0, "Comment-branch fault counter is missing")
        if name == "positive":
            require(row.get("commentBranchTableCount") == table_count and row.get("secondAccepted") is False and row.get("secondUnchanged") is True,
                    "Comment-branch idempotence was not exercised")
        else:
            require(row.get("attributesRestored") is True, "Comment-branch root attributes were not restored")
            if name.endswith("rollback"):
                require(row["trips"] > 0, "Comment-branch injected fault was not reached")
            if name == "middle-caption-contact-rollback":
                require(table_count == 4 and row["trips"] == 4,
                        "Middle caption control did not reach the four-table geometry audit")
            if name in ("late-retry-empty-comment-rollback", "retry-final-write-rollback"):
                require(table_count == 4 and type(row.get("branchWrites")) is int and row["branchWrites"] > table_count,
                        "Mixed-table fault did not reach a retry")
        for phase in ("before", "after"):
            read(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
        require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"], "Comment-branch rollback differs from saved bytes")
    inputs = data.get(inputs_key)
    require(isinstance(inputs, dict) and inputs.get("sourceSHA256") == cases[case_name]["sourceSHA256"]
            and inputs.get("captureRenderer") == "baseline"
            and inputs.get("captureCoreSHA256") == data.get("baselineCoreSHA256"),
            "Comment-branch transaction does not identify its saved baseline input")
    read(inputs.get("rawSVGFile"), inputs.get("rawSVGSHA256"))
    read(inputs.get("probeFile"), inputs.get("probeSHA256"), svg=False)
