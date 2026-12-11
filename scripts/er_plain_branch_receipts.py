"""Independently verify the bounded plain-branch width allocation and its controls."""

import json
import math

from er_layout_width_budget_receipts import validate_stage_width_budgets

from rc39_receipts import same_geometry
from rc40_er_receipts import records_equal
from rc40_er_saved import validate_saved_er_phase
from rc40_receipt_common import bind_pairs, file_reader
from rc37_receipts import same_json

BASELINE_CORE = "0c5542a1f1ebb7113fc74d22f65b8bb2bcad9cda0ca58dd8fb6a300f4f0f62df"
TARGET = "fixtures/rc32-er-cases/branch-unbroken-control.mmd"
TARGETS = {"long-word-A4-auto-8", "long-word-A4-auto-10"}
CONTROL_NAMES = {
    "positive", "width-limit", "height-limit", "missing-source", "source-record",
    "source-cardinality", "unknown-route", "unknown-transform", "unknown-marker",
    "authored-comment", "first-content", "first-paint", "first-marker",
    "allocated-content", "allocated-paint", "route-write-corruption",
    "node-write-corruption", "caption-write-corruption", "late-caption",
    "final-nonfinite", "final-write-throw", "final-write-content", "final-write-root",
    "namespace-final-write", "late-cell-position", "nonfinite-cell",
    "narrow-cell-gutter", "late-measurement",
}
FAULT_CONTROLS = CONTROL_NAMES - {"positive", "width-limit", "height-limit", "missing-source",
                                  "source-record", "source-cardinality", "unknown-route",
                                  "unknown-transform", "unknown-marker", "authored-comment"}

GEOMETRY_ATTRIBUTES = {
    "id", "class", "d", "transform", "x", "y", "x1", "x2", "y1", "y2", "dx", "dy",
    "cx", "cy", "r", "rx", "ry", "width", "height", "points", "viewBox", "markerWidth",
    "markerHeight", "refX", "refY", "orient", "markerUnits", "textLength", "lengthAdjust",
    "preserveAspectRatio", "style",
}


def validate_saved_plain_branch_geometry(root, row, require):
    """Bind measured table positions and routes to the delivered XML attributes."""
    elements = list(root.iter())
    indices = {element: index for index, element in enumerate(elements)}
    parents = {child: indices[parent] for parent in elements for child in parent}
    expected = [dict(tag=element.tag.rsplit("}", 1)[-1], parent=parents.get(element, -1), attributes={name: value
                    for name, value in element.attrib.items() if name in GEOMETRY_ATTRIBUTES})
                for element in elements]
    require(same_json(row.get("geometry"), expected)
            and same_json(row.get("reopenedGeometry"), expected),
            "Plain-branch saved route or table geometry attributes differ")


def plain_branch_conditions():
    """Declare every accepted request independently of the browser producer."""
    result = {
        f"long-word-{paper}-{fit}-{floor}": (TARGET, dict(paper=paper, fit=fit, orientation="preserve", minFontSizePt=floor))
        for paper in ("A4", "A5") for fit, floor in (("auto", 8), ("auto", 10), ("fixed", 8))
    }
    result["long-word-appearance"] = (TARGET, dict(paper="A4", fit="auto", orientation="preserve",
        minFontSizePt=8, appearance={"paddingPt": 12}))
    result["long-word-required-padding"] = (TARGET, dict(paper="A4", fit="auto", orientation="preserve", minFontSizePt=8,
        theme={"schemaVersion": 1, "id": "plain-branch-protected", "version": "1", "sizes": {"paddingPt": 12},
               "requiredProperties": ["sizes.paddingPt"]}))
    controls = {
        "ordinary": "fixtures/er-paper-fit-cases/er-fit-branch-lr.mmd",
        "mirrored": "fixtures/rc32-er-cases/branch-rl.mmd",
        "keys": "fixtures/rc32-er-cases/branch-keys.mmd",
        "comments": "fixtures/rc33-er-cases/four-table-comments.mmd",
        "authored-break": "fixtures/rc33-er-cases/four-table-authored-break-control.mmd",
        "heavy-rule": "fixtures/rc33-er-cases/four-table-heavy-rule-control.mmd",
        "continuation": "fixtures/rc33-er-cases/four-table-unbroken-control.mmd",
        "extreme-chain": "fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd",
    }
    result.update({f"{name}-{paper}": (source, dict(paper=paper, fit="auto", orientation="preserve", minFontSizePt=8))
                   for name, source in controls.items() for paper in ("A4", "A5")})
    return result


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_plain_branch_geometry(before, after, require, *, floor=8):
    """Require a source-owned two-rank drawing at the retained physical type."""
    require(before.get("fits") is False or (finite(before.get("actualSmallestTextPt"))
            and before["actualSmallestTextPt"] < 8.99),
            "Plain-branch baseline did not reproduce overflow or loss of ordinary type")
    require(after.get("fits") is True and not any(d.get("code") == "paper.overflow" for d in after.get("diagnostics", [])),
            "Plain-branch drawing still overflows")
    dimensions = after.get("dimensions", {})
    # These target requests use the ordinary A4 body with 15 mm margins.
    # A true fit flag does not replace checking the saved physical extent.
    for field, available in (("widthPt", 180 * 72 / 25.4), ("heightPt", 267 * 72 / 25.4)):
        value = dimensions.get(field)
        require(finite(value) and 0 < value <= available + .01,
                "Plain-branch physical output exceeds its A4 body: " + field)
    require(after.get("plainBranchCount") == 3,
            "Plain-branch allocation is partial or absent")
    values = [cell.get("fontPt") for table in after.get("tables", []) for row in table.get("rows", [])
              for cell in row.get("cells", []) if cell.get("text", "").strip()]
    require(values and all(finite(value) and value >= max(8.99, floor - .01) for value in values),
            "Plain-branch body type fell below its ordinary or requested size")
    require(finite(after.get("actualSmallestTextPt")) and abs(after["actualSmallestTextPt"] - min(values)) <= .01,
            "Plain-branch body type summary differs")
    require(all(after.get("native", {}).get(key) == "LR" for key in ("sourceDirection", "selectedDirection")),
            "Plain-branch source direction changed")
    tables = {table.get("name"): table for table in after.get("tables", [])}
    require(set(tables) == {"OPERATOR", "AUDIT_EVENT", "DOCUMENT"} and len(after["tables"]) == 3,
            "Plain-branch table inventory differs")
    require(all(isinstance(table.get("box"), dict) and all(finite(table["box"].get(key)) for key in ("x", "y", "width", "height"))
                and table["box"]["width"] > 0 and table["box"]["height"] > 0 for table in tables.values()),
            "Plain-branch table bounds are incomplete")
    boxes = {name: table["box"] for name, table in tables.items()}
    require(boxes["OPERATOR"]["x"] + boxes["OPERATOR"]["width"] < min(boxes[name]["x"] for name in ("AUDIT_EVENT", "DOCUMENT"))
            and boxes["AUDIT_EVENT"]["y"] + boxes["AUDIT_EVENT"]["height"] < boxes["DOCUMENT"]["y"],
            "Plain-branch drawing changed its two ranks or leaf order")
    rows = tables["OPERATOR"].get("rows")
    require(isinstance(rows, list) and len(rows) == 2 and len(rows[1].get("cells", [])) == 4,
            "Plain-branch OPERATOR records are incomplete")
    name = rows[1]["cells"][1]
    require(name.get("kind") == "attribute-name" and name.get("text") == "UNINTERRUPTEDORGANIZATIONIDENTIFIERWITHOUTBREAKS"
            and name.get("lines") == [name["text"]], "Plain-branch long identifier was split or moved")
    padding = after.get("padding", {})
    require(padding.get("complete") is True and same_geometry(padding, after.get("reopenedPadding")),
            "Plain-branch saved cell gutters differ")
    for key in ("minimumClearancePt", "minimumTitleClearancePt"):
        values = padding.get(key)
        require(isinstance(values, dict) and set(values) == {"left", "right", "top", "bottom"}
                and all(finite(value) and value >= 1.98 for value in values.values()),
                "Plain-branch physical glyph gutter is incomplete or too small")
    visibility = after.get("visibility", {})
    require(visibility.get("markerInkTextContacts") == 0 and visibility.get("opaqueOccludedInkSamples") == 0
            and visibility.get("captionConflicts") == [], "Plain-branch marker or caption contacts remain")
    routes = after.get("routes", {})
    branch = after.get("branchRoutes", {})
    require(routes.get("crossingPairs") == [] and routes.get("nodeTraversals") == []
            and branch.get("crossings") == [] and branch.get("horizontalTangents") is True
            and same_geometry(branch, after.get("reopenedBranchRoutes")), "Plain-branch route geometry is unproved")


def validate_plain_branch_controls(data, require, read, *, case_name="long-word-A4-fixed-8"):
    controls = data.get("directControls")
    require(isinstance(controls, dict) and set(controls) == CONTROL_NAMES, "Plain-branch fault matrix is incomplete")
    for name, row in controls.items():
        require(isinstance(row, dict) and all(type(row.get(key)) is int and row[key] >= 0
                for key in ("restores", "shapes", "trips")), "Plain-branch fault counters are incomplete")
        positive = name == "positive"
        require(row.get("accepted") is positive and row.get("unchanged") is (not positive), "Plain-branch transaction decision differs")
        if positive:
            require(row["restores"] == 0 and row["shapes"] == 6
                    and row.get("secondAccepted") is False and row.get("secondUnchanged") is True,
                    "Plain-branch two-pass shaping or idempotence was not reached")
        else:
            require(row.get("attributesRestored") is True, "Plain-branch namespace attributes were not restored")
            if name in FAULT_CONTROLS:
                require(row["trips"] == 1 and row["restores"] == 1,
                        "Plain-branch injected fault did not reach its intended trial")
                if name.startswith("first-"):
                    require(row["shapes"] == 3, "Plain-branch mutation was hidden by a retry")
        for phase in ("before", "after"):
            read(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
        require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"],
                "Plain-branch rollback differs from its saved bytes")
    inputs = data.get("directControlInputs")
    require(isinstance(inputs, dict) and inputs.get("sourceSHA256") == data["cases"][case_name]["sourceSHA256"],
            "Plain-branch control source differs")
    require(inputs.get("rawSVGSHA256") == data["cases"][case_name]["before"]["svgSHA256"],
            "Plain-branch control input differs from the original fixed drawing")
    read(inputs.get("rawSVGFile"), inputs.get("rawSVGSHA256"))
    read(inputs.get("probeFile"), inputs.get("probeSHA256"), svg=False)


def validate_plain_branch_data(data, identities, require, read, *, expected_version="0.1.0-rc.40"):
    require(data.get("kind") == "er-plain-branch-width-comparison" and data.get("passed") is True
            and data.get("version") == expected_version and data.get("strictEnvironment") is True
            and data.get("targetOnly") is False and data.get("failures") == []
            and data.get("pageErrors") == [] and data.get("externalRequests") == [], "Plain-branch execution did not complete")
    require(data.get("baselineCoreSHA256") == BASELINE_CORE == identities.get("baseline-rc40-checkpoint/zugumi.js")
            and data.get("baselineModuleSHA256") == identities.get("baseline-rc40-checkpoint/index.js")
            and isinstance(data.get("baselineModuleSHA256"), str)
            and data.get("baselineVersion") == "0.1.0-rc.40", "Plain-branch checkpoint baseline differs")
    require(data.get("coreSHA256") == identities.get("dist/zugumi.js")
            and data.get("moduleSHA256") == identities.get("dist/index.js"), "Plain-branch candidate bundle differs")
    expected = plain_branch_conditions()
    hashes = data.get("inputSHA256")
    required = {name for name in identities if name.startswith("src/") and name.endswith(".ts")}
    required.update(path for path, _request in expected.values())
    required.update({"package.json", "bun.lock", "scripts/browser_env.py", "scripts/browser-lock.json",
        "tests/inspect_er_plain_branch_width.py", "tests/er_plain_branch_controls.py", "tests/browser_er_plain_branch.ts",
        "tests/inspect_er_four_table_fit.py", "tests/inspect_er_cell_padding.py", "tests/inspect_er_paper_fit.py",
        "tests/inspect_er_visibility.py", "tests/browser_er_visibility.js", "tests/inspect_er_horizontal_clearance.py",
        "tests/er_comment_branch_contract.py", "tests/er_evidence_inputs.py",
        "comparison/vendor/mermaid-12.2.0.min.js"})
    require(isinstance(hashes, dict) and required <= set(hashes)
            and all(name in identities and value == identities[name] for name, value in hashes.items()),
            "Plain-branch source or measurement inventory differs")
    cases, roots = bind_pairs(data, expected, identities, require, read)
    for name, pair in cases.items():
        before, after = pair["before"], pair["after"]
        records_equal(before, after, require)
        for phase in ("before", "after"):
            row, root = pair[phase], roots[name][phase]
            # The one immutable heavy-rule fixture has these two known source
            # style declarations. Bind its records separately; byte identity
            # and unchanged measured paint remain checked on the original.
            projected = pair
            if name.startswith("heavy-rule-"):
                suffix = " classDef heavy stroke-width:4px\n class ACCOUNT heavy\n"
                require(pair["source"].endswith(suffix), "Heavy-rule control source differs")
                projected = {**pair, "source": pair["source"][:-len(suffix)]}
            validate_saved_er_phase(root, row, projected, require)
            validate_saved_plain_branch_geometry(root, row, require)
            require(same_geometry(row.get("tables"), row.get("reopenedTables", {}).get("tables"))
                    and same_geometry(row.get("identifierBounds"), row.get("reopenedIdentifiers")),
                    "Plain-branch saved table or identifier geometry differs")
            for marker, field in (("data-zg-er-plain-branch", "plainBranchCount"),):
                marked = [element for element in root.iter() if marker in element.attrib]
                require(type(row.get(field)) is int and row[field] == len(marked)
                        and all(element.get(marker) == "true" and element.get("data-zg-er-row-layout") == "stacked" for element in marked),
                        "Plain-branch layout claim differs from saved SVG")
        if name in TARGETS:
            validate_plain_branch_geometry(before, after, require, floor=pair["request"]["minFontSizePt"])
        elif name == "keys-A5":
            from er_compound_branch_receipts import validate_compound_branch_geometry
            validate_compound_branch_geometry(before, after, require)
        else:
            require(after["plainBranchCount"] == 0, "Protected control used the new allocation")
            for field in ("tables", "captions", "routes", "dimensions", "fits", "diagnostics"):
                require(same_geometry(before.get(field), after.get(field)), "Protected plain-branch output changed: " + field)
    validate_plain_branch_controls(data, require, read)
    return cases, roots


def validate_plain_branch_stage(stage, output, identities, *, expected_version="0.1.0-rc.40"):
    path = output / stage.artifact
    def require(condition, message):
        if not condition:
            raise ValueError(stage.name + ": " + message)
    require(stage.baseline == "rc40-checkpoint", "Plain-branch stage has no checkpoint baseline role")
    data = json.loads(path.read_text())
    read = file_reader(path.parent, require)
    result = validate_plain_branch_data(data, identities, require, read, expected_version=expected_version)
    validate_stage_width_budgets(data, identities, require, read, "three-table-branch")
    return result
