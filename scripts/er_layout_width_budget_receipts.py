"""Read source-bound ER width budgets without treating them as impossibility proofs.

The numbers describe one refused separate-rank attempt at its measured type and
host scale. They do not describe all presentations, the requested-floor optimum,
or the geometry of the selected final SVG. Existing SVG and overflow checks stay
in their original receipt readers.
"""

import ast
from hashlib import sha256
import math
from pathlib import Path

from rc40_er_source import source_records
from er_width_trial_receipts import validate_width_trial_evidence


MODEL = "separate-horizontal-ranks"
TOPOLOGIES = {"three-table-branch": (3, 2), "four-table-continuation": (4, 3)}


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def close(left, right, tolerance=0.0001):
    return finite(left) and finite(right) and abs(left - right) <= tolerance


def validate_budget(budget, source, request, require, *, available_width=None):
    """Independently bind ownership and recompute every combined width."""
    require(isinstance(budget, dict), "ER width budget is not an object")
    require(budget.get("version") == 1 and type(budget.get("version")) is int
            and budget.get("model") == MODEL and budget.get("scope") == "refused-stacked-record-trial"
            and budget.get("units") == "pt"
            and budget.get("direction") == "LR" and budget.get("source") == source,
            "ER width budget model, source or units differ")
    topology = budget.get("topology")
    require(topology in TOPOLOGIES, "ER width budget topology is unknown")
    table_count, rank_count = TOPOLOGIES[topology]
    require(request.get("fit") == "auto" and request.get("orientation", "preserve") == "preserve"
            and "appearance" not in request and "theme" not in request,
            "ER width budget was attached to a protected layout")
    scale = budget.get("plannedScale")
    require(finite(scale) and scale > 0 and close(scale, request.get("plannedScale", 1)),
            "ER width budget host scale differs")
    require(close(budget.get("requestedMinFontSizePt"), request.get("minFontSizePt", 8))
            and finite(budget.get("measuredMinBodyPt"))
            and budget["measuredMinBodyPt"] + .00001 >= budget["requestedMinFontSizePt"],
            "ER width budget requested or measured type is missing")
    paper_width = available_width if available_width is not None else {
        "A4": 180 * 72 / 25.4, "A5": 118 * 72 / 25.4}.get(request.get("paper"))
    require(paper_width is not None and close(budget.get("availableWidthPt"), paper_width),
            "ER width budget available paper width differs")
    records, edges, direction = source_records(source, require)
    require(direction == "LR" and len(records) == table_count and len(edges) == table_count - 1
            and all(not record[3] for rows in records.values() for record in rows),
            "ER width budget source is outside the plain LR model")
    tables = budget.get("tables")
    require(isinstance(tables, list) and len(tables) == table_count
            and all(isinstance(table, dict) for table in tables),
            "ER width budget table inventory is incomplete")
    names = [table.get("name") for table in tables]
    require(len(set(names)) == table_count and set(names) == set(records),
            "ER width budget duplicates, omits or invents a table")
    by_name = {table["name"]: table for table in tables}
    for table in tables:
        rank = table.get("rank")
        require(type(rank) is int and 0 <= rank < rank_count, "ER width budget rank is invalid")
        require(finite(table.get("minimumWidthPt")) and table["minimumWidthPt"] > 0
                and finite(table.get("wholeWordMinimumPt")) and table["wholeWordMinimumPt"] >= 0
                and table["minimumWidthPt"] + .0001 >= table["wholeWordMinimumPt"],
                "ER width budget table minimum or whole-word width is invalid")
        expected = [dict(type=t, name=n, keys=k, comment=c) for t, n, k, c in records[table["name"]]]
        require(table.get("records") == expected, "ER width budget record ownership differs from source")
        fonts = table.get("fonts")
        require(isinstance(fonts, list) and fonts and all(isinstance(font, dict) for font in fonts),
                "ER width budget font measurements are missing")
        for font in fonts:
            require(all(isinstance(font.get(key), str) and font[key].strip()
                        for key in ("family", "weight", "style"))
                    and font.get("role") in ("heading", "body")
                    and finite(font.get("sizePt"))
                    and font["sizePt"] + .00001 >= budget["requestedMinFontSizePt"],
                    "ER width budget font identity or size is incomplete")
        require(any(font["role"] == "body" for font in fonts), "ER width budget body font is missing")
    minimum_body = min(font["sizePt"] for table in tables for font in table["fonts"] if font["role"] == "body")
    require(close(budget["measuredMinBodyPt"], minimum_body), "ER width budget body font summary differs")
    # Rank membership must realize the source graph. A three-table star has a
    # single hub followed by two leaves. Its four-table extension adds exactly
    # one continuation beyond one middle table.
    groups = [[table["name"] for table in tables if table["rank"] == rank]
              for rank in range(rank_count)]
    require([len(group) for group in groups] == ([1, 2] if table_count == 3 else [1, 2, 1]),
            "ER width budget rank membership differs from the recognized topology")
    adjacency = {name: set() for name in records}
    for start, end, *_ in edges:
        require(start != end and end not in adjacency[start]
                and abs(by_name[start]["rank"] - by_name[end]["rank"]) == 1,
                "ER width budget source relationship does not join adjacent ranks")
        adjacency[start].add(end)
        adjacency[end].add(start)
    require(adjacency[groups[0][0]] == set(groups[1]), "ER width budget hub ownership differs")
    if table_count == 4:
        require(len(adjacency[groups[2][0]]) == 1
                and adjacency[groups[2][0]] <= set(groups[1]),
                "ER width budget continuation ownership differs")
    ranks = budget.get("ranks")
    require(isinstance(ranks, list) and len(ranks) == rank_count, "ER width budget rank minima are incomplete")
    for index, rank in enumerate(ranks):
        require(isinstance(rank, dict) and type(rank.get("index")) is int and rank["index"] == index
                and isinstance(rank.get("tableNames"), list)
                and len(rank["tableNames"]) == len(groups[index])
                and set(rank["tableNames"]) == set(groups[index])
                and close(rank.get("minimumWidthPt"), max(by_name[name]["minimumWidthPt"] for name in groups[index])),
                "ER width budget rank minimum does not match its complete tables")
    corridors = budget.get("corridors")
    require(isinstance(corridors, list) and len(corridors) == rank_count - 1,
            "ER width budget relation corridors are incomplete")
    for index, corridor in enumerate(corridors):
        require(isinstance(corridor, dict) and type(corridor.get("index")) is int and corridor["index"] == index,
                "ER width budget corridor index differs")
        components = [corridor.get(key) for key in ("policyMinimumPt", "captionMinimumPt", "markerMinimumPt")]
        require(all(finite(value) and value >= 0 for value in components)
                and close(corridor.get("policyMinimumPt"), (88 if table_count == 3 else 64) * .75 * scale)
                and close(corridor.get("minimumWidthPt"), max(components)),
                "ER width budget corridor does not include all measured constraints")
    outer = budget.get("outerAllowancePt")
    require(close(outer, 21 * .75 * scale), "ER width budget outer allowance differs")
    required = sum(rank["minimumWidthPt"] for rank in ranks) + sum(row["minimumWidthPt"] for row in corridors) + outer
    require(close(budget.get("requiredWidthPt"), required)
            and close(budget.get("shortfallPt"), required - budget["availableWidthPt"])
            and budget["shortfallPt"] > 0,
            "ER width budget is not a measured refusal or its total differs")
    return budget


def validate_pair_width_budgets(pair, require, *, required=False):
    """Validate all supplied trials and require the declared refused targets."""
    request, source = pair["request"], pair["source"]
    trials = pair["after"].get("native", {}).get("trials")
    require(isinstance(trials, list), "ER width budget trial inventory is missing")
    budgets = []
    for trial in trials:
        require(isinstance(trial, dict), "ER width budget trial is malformed")
        if "erWidthBudget" not in trial:
            continue
        require(trial.get("rendered") is True, "An unrendered ER trial reports a measured budget")
        budget = validate_budget(trial["erWidthBudget"], source, request, require)
        strategies = {"wrapped"} if budget["topology"] == "three-table-branch" else {"wrapped", "er-readable"}
        require(trial.get("strategy") in strategies, "ER width budget belongs to an unrelated trial strategy")
        budgets.append(budget)
    require(not required or budgets, "The supported refused ER trial has no width budget")
    return budgets


CONTROL_NAMES = {
    "positive", "scaled", "below-floor-scale", "requested-floor-above-body", "missing-source",
    "source-record", "source-cardinality", "source-caption", "source-direction", "unknown-route",
    "unknown-transform", "missing-marker", "unmeasured-paint", "font-size-invalid", "font-family-missing",
    "body-bbox-nonfinite", "canvas-word-nonfinite", "measurement-throw", "first-content", "first-paint",
    "first-marker", "rollback-write-throw", "rollback-corruption", "observer-throw", "invalid-width",
    "invalid-height", "invalid-scale", "invalid-floor", "infinite-floor", "negative-floor",
}
SOURCE_FAULTS = {"missing-source", "source-record", "source-cardinality", "source-caption", "source-direction"}
TRIPPED = {"font-size-invalid", "font-family-missing", "body-bbox-nonfinite", "canvas-word-nonfinite",
           "measurement-throw", "first-content", "first-paint", "first-marker", "rollback-write-throw",
           "rollback-corruption", "observer-throw"}


def validate_width_budget_controls(data, identities, require, read, topology):
    """Check the complete fault matrix and bind every saved before/after SVG."""
    controls = data.get("widthBudgetControls")
    require(isinstance(controls, dict) and set(controls) == CONTROL_NAMES,
            "ER width budget fault matrix is incomplete")
    pair = data["cases"]["long-word-A4-fixed-8"]
    inputs = data.get("widthBudgetControlInputs")
    require(isinstance(inputs, dict) and inputs.get("sourceSHA256") == pair["sourceSHA256"]
            and inputs.get("rawSVGSHA256") == pair["before"]["svgSHA256"]
            and inputs.get("parameters") == dict(topology=topology, availableWidthPt=300,
                                                plannedScale=1, requestedMinFontSizePt=8),
            "ER width budget direct controls use different input or parameters")
    read(inputs.get("rawSVGFile"), inputs.get("rawSVGSHA256"))
    read(inputs.get("probeFile"), inputs.get("probeSHA256"), svg=False)
    hashes = data.get("inputSHA256", {})
    for path in ("tests/browser_er_width_budget.ts", "tests/er_width_budget_controls.py",
                 "scripts/er_layout_width_budget_receipts.py"):
        require(path in identities and hashes.get(path) == identities[path],
                "ER width budget producer or reader is not source-bound")
    producer_path = "tests/er_width_budget_controls.py"
    producer_bytes = (Path(__file__).resolve().parents[1] / producer_path).read_bytes()
    require(sha256(producer_bytes).hexdigest() == identities[producer_path],
            "ER width budget control producer changed before readback")
    literals = [ast.literal_eval(node.value) for node in ast.parse(producer_bytes).body
                if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "SCRIPT"
                                                       for target in node.targets)]
    require(len(literals) == 1 and isinstance(literals[0], str)
            and sha256(literals[0].encode()).hexdigest() == inputs.get("scriptSHA256"),
            "ER width budget executed control script differs from its frozen source")
    for name, row in controls.items():
        require(isinstance(row, dict) and row.get("observerAfterRollback") is True,
                "ER width budget escaped before the original SVG was restored")
        require(all(type(row.get(key)) is int and row[key] >= 0 for key in ("shapes", "restores", "trips")),
                "ER width budget fault counters are incomplete")
        for phase in ("before", "after"):
            read(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
        equal = row["beforeSVGSHA256"] == row["afterSVGSHA256"]
        require(row.get("unchanged") is equal, "ER width budget rollback claim differs from saved bytes")
        if name == "rollback-corruption":
            require(not equal and row["trips"] == 1, "The injected rollback corruption was not reached")
        else:
            require(equal and row.get("attributesRestored") is True, "ER width budget changed the protected SVG")
        if name == "rollback-write-throw":
            require(isinstance(row.get("exception"), str) and "Injected restored-content write failure" in row["exception"],
                    "The injected rollback exception was not reached")
        else:
            require(row.get("accepted") is False and row.get("exception") is None,
                    "A refused width-budget trial was accepted or escaped")
        if name in TRIPPED:
            require(row["trips"] >= 1 if name == "body-bbox-nonfinite" else row["trips"] == 1,
                    "An ER width budget injected fault was not reached")
        if name in SOURCE_FAULTS:
            require(row.get("sourceChanged") is True, "An ER width budget source mutation was not reached")
        budgets = row.get("budgets")
        expected = name in ("positive", "scaled", "observer-throw")
        require(isinstance(budgets, list) and len(budgets) == (1 if expected else 0),
                "ER width budget availability contradicts the injected fault")
        for budget in budgets:
            request = dict(paper="A5", fit="auto", orientation="preserve", minFontSizePt=8,
                           plannedScale=1.25 if name == "scaled" else 1)
            validate_budget(budget, pair["source"], request, require, available_width=300)
            require(budget["topology"] == topology, "ER width budget control topology differs")
        if name == "positive":
            require(row.get("secondAccepted") is False and row.get("secondUnchanged") is True
                    and row.get("repeatedBudgetIdentical") is True, "ER width budget repetition changed its result")


def validate_stage_width_budgets(data, identities, require, read, topology):
    for path in ("tests/er_width_budget_measurements.py", "scripts/er_width_trial_receipts.py"):
        require(path in identities and data.get("inputSHA256", {}).get(path) == identities[path],
                "Refused ER trial observer or reader is not source-bound")
    for name, pair in data["cases"].items():
        budgets = validate_pair_width_budgets(pair, require,
            required=name in ("long-word-A5-auto-8", "long-word-A5-auto-10"))
        if name.startswith("long-word-"):
            require(all(budget["topology"] == topology for budget in budgets),
                    "ER width budget public target topology differs")
        validate_width_trial_evidence(pair, identities, require, read)
    validate_width_budget_controls(data, identities, require, read, topology)
