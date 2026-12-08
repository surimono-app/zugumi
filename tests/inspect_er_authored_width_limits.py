"""Fit supported authored LR branches and distinguish a proven word-width limit.

This focused check compares with RC39. It does not claim that every overflowing
LR graph is impossible: only measured, unbroken identifiers in a simple source
chain establish the reported lower bound. A safe comment branch may fit by
stacking each complete attribute within its original source rank.
"""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "scripts"),
               str(Path(__file__).resolve().parent)]
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_er_cell_padding import MEASURE, PADDING
from inspect_er_horizontal_clearance import NAME_BOUNDS, inspect_names, inspect_visibility
from inspect_er_paper_fit import TABLES, actual_floor, inspect_pair, same_geometry
from inspect_er_visibility import PROBE
from er_comment_branch_contract import TEXT_FLOORS, RECORD_GUTTERS, BRANCH_ROUTES, inspect_comment_branch_pair
from er_evidence_inputs import er_input_hashes

BASELINE_CORE = "9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2"
BASELINE_VERSION = "0.1.0-rc.39"
WIDTH_MODEL = "nonoverlapping-lr-ranks-at-requested-font-floor"
FIXTURES = {
    "authored-branch": "fixtures/rc36-er-cases/unbroken-lr.mmd",
    "unbroken-chain": "fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd",
}


def conditions():
    return {
        f"{name}-{paper}-{fit}-{floor}": (path, dict(
            paper=paper, fit=fit, orientation="preserve", minFontSizePt=floor))
        for name, path in FIXTURES.items()
        for paper in ("A4", "A5")
        for fit, floor in (("auto", 8), ("auto", 10), ("fixed", 8))
    }


def simple_lr_chain(source):
    """Return a complete acyclic chain, declining branches and unknown input."""
    tables, edges, current = {}, [], None
    direction = False
    for line in source.splitlines():
        line = line.strip()
        if not line or line.startswith("%%") or line == "erDiagram":
            continue
        if line == "direction LR" and current is None and not direction:
            direction = True
            continue
        if current is not None:
            if line == "}":
                current = None
                continue
            field = re.fullmatch(r"\S+\s+([A-Za-z_][A-Za-z_0-9]*)(?:\s+(?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))*)?(?:\s+\"[^\"<>\\]*\")?", line)
            if not field:
                return None
            tables[current].append(field[1])
            continue
        table = re.fullmatch(r"([A-Za-z_][A-Za-z_0-9]*)\s*\{", line)
        edge = re.fullmatch(r"([A-Za-z_][A-Za-z_0-9]*)\s+[|o}{]+(?:--|\.\.)[|o}{]+\s+([A-Za-z_][A-Za-z_0-9]*)\s*:\s*[^<>\\]+", line)
        if table and table[1] not in tables:
            current = table[1]
            tables[current] = []
        elif edge:
            edges.append((edge[1], edge[2]))
        else:
            return None
    if current is not None or not direction or len(tables) < 2 or len(edges) != len(tables) - 1:
        return None
    if any(not names for names in tables.values()):
        return None
    incoming = {name: [] for name in tables}
    outgoing = {name: [] for name in tables}
    for start, end in edges:
        if start not in tables or end not in tables or start == end:
            return None
        outgoing[start].append(end)
        incoming[end].append(start)
    if any(len(incoming[name]) > 1 or len(outgoing[name]) > 1 for name in tables):
        return None
    starts = [name for name in tables if not incoming[name]]
    if len(starts) != 1:
        return None
    order, current = [], starts[0]
    while current not in order:
        order.append(current)
        if not outgoing[current]:
            break
        current = outgoing[current][0]
    return [(name, tables[name]) for name in order] if len(order) == len(tables) else None


def identifier_lower_bound(source, row, floor, body_width):
    chain = simple_lr_chain(source)
    unknown = dict(status="not-proven", model=WIDTH_MODEL, minimumIdentifierWidthPt=None,
                   availableWidthPt=body_width, requestedFontFloorPt=floor,
                   reason="No complete, source-bound simple LR chain was measured.")
    if chain is None or any(not isinstance(value, (int, float)) or isinstance(value, bool)
                            or not math.isfinite(value) or value <= 0
                            for value in (floor, body_width)):
        return unknown
    if row.get("native", {}).get("sourceDirection") != "LR" or row["native"].get("selectedDirection") != "LR":
        return unknown
    tables = {table["name"]: table for table in row["tables"]}
    if len(tables) != len(row["tables"]) or set(tables) != {name for name, _ in chain}:
        return unknown
    parts = []
    for index, (name, names) in enumerate(chain):
        table = tables[name]
        if any(not isinstance(table["box"].get(key), (int, float))
               or isinstance(table["box"][key], bool) or not math.isfinite(table["box"][key])
               for key in ("x", "width")) or table["box"]["width"] <= 0:
            return unknown
        if index:
            prior = tables[chain[index - 1][0]]["box"]
            if prior["x"] + prior["width"] > table["box"]["x"] + .01:
                return unknown
        fields = [cell for record in table["rows"] for cell in record["cells"]
                  if cell["kind"] == "attribute-name"]
        if [cell["text"] for cell in fields] != names:
            return unknown
        widths = []
        for cell in fields:
            # Camel-case, underscores and punctuation have legal wrap points.
            # Omitting those cells makes this a lower bound; treating their
            # entire text as one indivisible word would overstate the limit.
            if not re.fullmatch(r"(?:[a-z]+|[A-Z]+)", cell["text"]):
                continue
            matches = [bound for bound in row["identifierBounds"]
                       if bound["text"] == cell["text"]]
            if len(matches) != 1 or matches[0]["lines"] != [cell["text"]]:
                return unknown
            bound = matches[0]
            if any(not isinstance(bound[key], (int, float)) or isinstance(bound[key], bool)
                   or not math.isfinite(bound[key]) or bound[key] <= 0
                   for key in ("fontPt", "widthPt")):
                return unknown
            widths.append((bound["widthPt"] * floor / bound["fontPt"], cell["text"]))
        width, identifier = max(widths) if widths else (0, None)
        parts.append(dict(table=name, identifier=identifier, widthAtFloorPt=width))
    lower = sum(part["widthAtFloorPt"] for part in parts)
    return dict(status="exceeds-page" if lower > body_width + .02 else "not-proven", model=WIDTH_MODEL,
                minimumIdentifierWidthPt=lower, availableWidthPt=body_width,
                requestedFontFloorPt=floor, parts=parts,
                reason="Retain nonoverlapping LR rank bands, indivisible ASCII words and their measured font face/style at the requested floor. Sum their verified word widths; unproved cells, other columns, padding, rules and gaps contribute zero. This is not a bound for a different rank model.")


def run(args):
    args.output = args.output.absolute()
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "svg").mkdir()
    before_core = sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest()
    assert before_core == BASELINE_CORE, "Expected the unchanged RC39 core"
    baseline_module = sha256((args.previous_dist / "index.js").read_bytes()).hexdigest()
    core = sha256((args.dist / "zugumi.js").read_bytes()).hexdigest()
    module = sha256((args.dist / "index.js").read_bytes()).hexdigest()
    producer = sha256(Path(__file__).read_bytes()).hexdigest()
    input_files = [*FIXTURES.values(), "tests/inspect_er_authored_width_limits.py"]
    inputs = er_input_hashes(ROOT, input_files)
    records, versions, failures, errors = {}, {}, [], []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        for phase, dist in (("before", args.previous_dist), ("after", args.dist)):
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on("pageerror", lambda error: errors.append(str(error)))
                versions[phase] = page.evaluate("Zugumi.version")
                if phase == "before":
                    assert versions[phase] == BASELINE_VERSION
                else:
                    assert versions[phase] == json.loads((ROOT / "package.json").read_text())["version"], "Runtime version differs from the candidate package"
                for key, (source_file, request) in conditions().items():
                    source = (ROOT / source_file).read_text()
                    pair = records.setdefault(key, dict(source=source, sourceFile=source_file,
                        sourceSHA256=sha256(source.encode()).hexdigest(), request=request))
                    row = page.evaluate(MEASURE, dict(source=source, **request))
                    pair[phase] = row
                    assert row["ok"], (key, phase, row)
                    row.update(sourceFile=source_file, sourceSHA256=pair["sourceSHA256"], request=request)
                    row.update(page.evaluate(TABLES))
                    row.update(row["dimensions"])
                    row["padding"] = page.evaluate(PADDING)
                    row["identifierBounds"] = page.evaluate(NAME_BOUNDS)
                    row.update(textFloors=page.evaluate(TEXT_FLOORS), recordGutters=page.evaluate(RECORD_GUTTERS),
                               branchRoutes=page.evaluate(BRANCH_ROUTES),
                               commentBranchTableCount=page.locator("[data-zg-er-comment-branch]").count())
                    row.update(page.evaluate("paper => {const p=Zugumi.paperPreset(paper);return {paperWidthPt:p.widthPt,paperHeightPt:p.heightPt}}", request["paper"]))
                    svg = row.pop("svg")
                    row["visibility"] = page.evaluate(PROBE, svg)
                    path = args.output / "svg" / f"{key}-{phase}.svg"
                    path.write_text(svg)
                    row.update(svgFile=path.relative_to(args.output).as_posix(),
                               svgSHA256=sha256(svg.encode()).hexdigest())
                    body_width = page.evaluate("paper => Zugumi.paperPreset(paper).widthPt", request["paper"])
                    row["widthConstraint"] = identifier_lower_bound(source, row, request["minFontSizePt"], body_width)
                    saved = context.new_page()
                    try:
                        saved.goto(path.as_uri())
                        saved.evaluate("document.fonts.ready")
                        row["reopenedTables"] = saved.evaluate(TABLES)
                        row["reopenedIdentifiers"] = saved.evaluate(NAME_BOUNDS)
                        for name, measurement, field in (("TextFloors", TEXT_FLOORS, "textFloors"),
                                                          ("RecordGutters", RECORD_GUTTERS, "recordGutters"),
                                                          ("BranchRoutes", BRANCH_ROUTES, "branchRoutes")):
                            row["reopened" + name] = saved.evaluate(measurement)
                            assert same_geometry(row[field], row["reopened" + name]), "Saved branch observation changed: " + field
                        assert same_geometry(row["tables"], row["reopenedTables"]["tables"]), "Saved tables changed"
                        assert same_geometry(row["identifierBounds"], row["reopenedIdentifiers"]), "Saved identifiers changed"
                        if args.artwork and request["fit"] == "auto" and request["minFontSizePt"] == 8:
                            image_path = args.output / f"{key}-{phase}.png"
                            saved.locator("svg").screenshot(path=str(image_path))
                            row.update(pngFile=image_path.name, pngSHA256=sha256(image_path.read_bytes()).hexdigest())
                    finally:
                        saved.close()
                    if phase == "after":
                        try:
                            old = pair["before"]
                            inspect_pair(old, row, key, fixed=request["fit"] == "fixed")
                            inspect_visibility(old, row)
                            assert row["native"]["sourceDirection"] == row["native"]["selectedDirection"] == "LR"
                            branch_target = key.startswith("authored-branch-A5-auto-") or key == "authored-branch-A4-auto-10"
                            if branch_target:
                                inspect_comment_branch_pair(old, row, floor=request["minFontSizePt"], require_improvement=True)
                            else:
                                for field in ("tables", "captions", "routes", "dimensions", "fits", "diagnostics"):
                                    assert same_geometry(old[field], row[field]), "Retained LR output changed: " + field
                            assert actual_floor(row) >= request["minFontSizePt"] - .01
                            if key.startswith("unbroken-chain"):
                                inspect_names(row, ["x" * 110, "y" * 100])
                                assert row["widthConstraint"]["status"] == "exceeds-page", "Unbroken chain bound was not established"
                                assert row["fits"] is False and any(d["code"] == "paper.overflow" for d in row["diagnostics"])
                            else:
                                assert row["widthConstraint"]["status"] == "not-proven", "A branch was incorrectly declared impossible"
                        except AssertionError as error:
                            failures.append(dict(case=key, reason=str(error)))
    assert sha256((args.dist / "zugumi.js").read_bytes()).hexdigest() == core
    assert sha256((args.dist / "index.js").read_bytes()).hexdigest() == module
    assert sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest() == before_core
    assert sha256((args.previous_dist / "index.js").read_bytes()).hexdigest() == baseline_module
    assert sha256(Path(__file__).read_bytes()).hexdigest() == producer
    assert inputs == er_input_hashes(ROOT, input_files)
    for pair in records.values():
        assert (ROOT / pair["sourceFile"]).read_text() == pair["source"]
    result = dict(kind="er-authored-width-limits-comparison", version=versions["after"],
        baselineVersion=versions["before"], coreSHA256=core, moduleSHA256=module,
        baselineCoreSHA256=before_core, baselineModuleSHA256=baseline_module, browser=environment, strictEnvironment=True,
        producerSHA256=producer, inputSHA256=inputs, conditions=len(records), cases=records,
        passed=not failures and not errors and not network, failures=failures,
        pageErrors=errors, externalRequests=network)
    write_json(args.output / f"er-authored-width-limits-{args.browser}.json", result)
    print(json.dumps({key: result[key] for key in ("conditions", "passed", "failures")}), flush=True)
    assert result["passed"], failures or errors or network


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--artwork", action="store_true")
    parser.add_argument("--strict-environment", action="store_true")
    run(parser.parse_args())
