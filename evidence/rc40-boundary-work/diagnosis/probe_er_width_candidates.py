"""Unexecuted six-request probe for shorter authored-LR long-word controls.

This development probe records observations only. It neither changes source
nor constitutes release acceptance. Run each engine serially after the frozen
release focus has completed, and require its exact core and module explicitly.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


def require_completed_focus(checkpoint):
    families = (
        "er-comment-density", "er-comment-branch", "sequence-same-row-headings",
        "sequence-nested-keyword-tabs", "er-authored-width-limits", "sequence-scaled-clearance",
        "er-horizontal-clearance", "sequence-keyword-tab-clearance", "sequence-self-label-variants",
        "er-identifier-clearance", "er-unbroken-padding",
    )
    expected = [family + "-" + engine for engine in ("chromium", "webkit") for family in families]
    steps = checkpoint.get("steps")
    if not (checkpoint.get("status") == "passed" and checkpoint.get("passed") is True
            and checkpoint.get("completeAcceptance") is False
            and checkpoint.get("selectedStages") == expected
            and isinstance(steps, list) and len(steps) == 22
            and [step.get("name") for step in steps] == expected
            and all(step.get("status") == "passed" and step.get("exitCode") == 0 for step in steps)):
        raise ValueError("The exact 22-stage focused run must be complete and passed before this probe starts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--focus", type=Path, required=True)
    parser.add_argument("--expected-core", required=True)
    parser.add_argument("--expected-module", required=True)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source, dist, output = args.source.resolve(), args.dist.resolve(), args.output.resolve()
    if output.exists() or output.is_relative_to(source):
        raise ValueError("Use a new output directory outside the source checkout")
    core = sha256((dist / "zugumi.js").read_bytes()).hexdigest()
    module = sha256((dist / "index.js").read_bytes()).hexdigest()
    if core != args.expected_core or module != args.expected_module:
        raise ValueError("The candidate core/module differs from the explicitly requested build")
    focus_file = args.focus.resolve() / "acceptance.json"
    checkpoint = json.loads(focus_file.read_text())
    require_completed_focus(checkpoint)
    if checkpoint["coreSHA256"] != core or checkpoint["inputSHA256"]["dist/index.js"] != module:
        raise ValueError("The candidate core/module differs from the frozen focus")
    sys.path[:0] = [str(source / "tests"), str(source / "scripts")]
    from browser_env import browser_session, clean_consumer
    from inspect_er_cell_padding import MEASURE, PADDING
    from inspect_er_horizontal_clearance import NAME_BOUNDS
    from inspect_er_paper_fit import TABLES, same_geometry
    from er_comment_branch_contract import TEXT_FLOORS, RECORD_GUTTERS
    from er_evidence_inputs import er_input_hashes

    fixtures = {
        "two-leaf-long-word": "fixtures/rc32-er-cases/branch-unbroken-control.mmd",
        "continuation-long-word": "fixtures/rc33-er-cases/four-table-unbroken-control.mmd",
    }
    conditions = [(name, paper, "auto", 8) for name in fixtures for paper in ("A4", "A5")]
    conditions += [("two-leaf-long-word", "A5", "fixed", 8),
                   ("continuation-long-word", "A4", "auto", 10)]
    inputs = er_input_hashes(source, list(fixtures.values()))
    if any(checkpoint["inputSHA256"].get(key) != value for key, value in inputs.items()):
        raise ValueError("Probe source or measurement input differs from the frozen focus")
    output.mkdir(parents=True)
    rows, page_errors = {}, []
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        with clean_consumer(context, dist=dist, with_beautiful=False) as page:
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            for name, paper, fit, floor in conditions:
                fixture = fixtures[name]
                manuscript = (source / fixture).read_text()
                key = f"{name}-{paper}-{fit}-{floor}"
                request = dict(paper=paper, fit=fit, orientation="preserve", minFontSizePt=floor)
                row = page.evaluate(MEASURE, dict(source=manuscript, **request))
                if not row.get("ok"):
                    raise ValueError((key, "Native render did not succeed", row.get("diagnostics")))
                svg = row.pop("svg")
                row.update(page.evaluate(TABLES))
                measurements = (("identifiers", NAME_BOUNDS), ("padding", PADDING),
                                ("textFloors", TEXT_FLOORS), ("recordGutters", RECORD_GUTTERS))
                for field, probe in measurements:
                    row[field] = page.evaluate(probe)
                target = output / f"{key}.svg"
                target.write_text(svg)
                reopened = context.new_page()
                reopened.on("pageerror", lambda error: page_errors.append(str(error)))
                try:
                    reopened.goto(target.as_uri())
                    reopened.evaluate("document.fonts.ready")
                    row["reopenedTables"] = reopened.evaluate(TABLES)
                    if not same_geometry(row["tables"], row["reopenedTables"]["tables"]):
                        raise ValueError((key, "Saved table geometry differs"))
                    for field, probe in measurements:
                        measured = reopened.evaluate(probe)
                        if not same_geometry(row[field], measured):
                            raise ValueError((key, "Saved measurement differs", field))
                finally:
                    reopened.close()
                rows[key] = dict(sourceFile=fixture, sourceSHA256=sha256(manuscript.encode()).hexdigest(),
                    request=request, svgFile=target.name, svgSHA256=sha256(svg.encode()).hexdigest(), result=row)
                print(json.dumps(dict(case=key, fits=row["fits"], dimensions=row["dimensions"],
                                      selectedDirection=row["native"]["selectedDirection"])), flush=True)
    if core != sha256((dist / "zugumi.js").read_bytes()).hexdigest() or module != sha256((dist / "index.js").read_bytes()).hexdigest():
        raise ValueError("Build changed while the probe was running")
    if inputs != er_input_hashes(source, list(fixtures.values())):
        raise ValueError("Probe inputs changed while rendering")
    result = dict(kind="er-long-word-development-observation", acceptance=False, coreSHA256=core,
        moduleSHA256=module, sourceCommit=checkpoint["sourceCommit"],
        focusFile=str(focus_file), inputSHA256=inputs,
        probeSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
        browser=environment, externalRequests=network, pageErrors=page_errors, cases=rows,
        passed=len(rows) == 6 and not page_errors and not network,
        note="Only these six public requests were observed. No full release, candidate-helper or fault-injection acceptance is claimed.")
    (output / "observations.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if not result["passed"]:
        raise ValueError("The observation contains incomplete requests, page errors or external requests")


if __name__ == "__main__":
    main()
