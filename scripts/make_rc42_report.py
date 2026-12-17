"""Build the RC42 comparison reader from the fully verified 94-stage evidence."""

import argparse
from html import escape
from pathlib import Path
import re
import shutil

from browser_env import ROOT, write_json
import make_rc41_report as retained
from make_rc28_report import font_css
from make_rc33_report import STYLE, digest, finite, require, within
from make_rc36_report import checked_json, embed_drawing, validate_paper_fit
import rc42_receipts
from release_proofs import make_pdfs
import reproduce_rc42 as release

VERSION = release.VERSION
PAPERS, ENGINES = retained.PAPERS, release.ENGINES
BLOCK = "block-connector-clearance"
BLOCK_SPECS = (
    dict(id="queue-blocks", family=BLOCK, source="fixtures/development-formats/queue-blocks.mmd",
         title="Connector clearance in a block queue",
         note="Compare the saved queue connectors and their labels at the original paper size."),
    dict(id="block-batch-fanout", family=BLOCK, source="fixtures/quality-cases/block-batch-fanout.mmd",
         title="Connector clearance in a batch fan-out",
         note="Follow the individual connections across the fan-out and inspect their saved arrows."),
)
CATALOGUES = (("accepted RC39", ""), ("frozen RC40 (unaccepted)", "rc40-"), ("accepted RC41", "rc41-"))
GENERATOR = "scripts/make_rc42_report.py"
GENERATOR_DEPENDENCIES = (*retained.GENERATOR_DEPENDENCIES, retained.GENERATOR,
    "scripts/reproduce_rc42.py", "scripts/rc42_receipts.py", "scripts/block_connector_receipts.py",
    "scripts/block_connector_pixels.py", "tests/inspect_block_connector.py")


def comparison_baseline(spec):
    if spec["family"] == BLOCK:
        return dict(label="Accepted RC41", **release.stage_baseline("previous", "unused"))
    return retained.comparison_baseline(spec)


def check_baseline(spec, planned):
    baseline = comparison_baseline(spec)
    require(all(planned.get(key) == baseline[key] for key in ("version", "coreSHA256")),
            "Planned comparison baseline differs for " + spec["id"])


def check_record_baseline(record, planned):
    version = record.get("baselineVersion", record.get("runtimeVersions", {}).get("before"))
    core = record.get("baselineCoreSHA256", record.get("beforeSHA256"))
    require(version == planned["version"] and core == planned["coreSHA256"],
            "Selected stage record does not identify its planned baseline")


def check_identity(family, record, receipt, engine):
    browser = record.get("browser")
    if isinstance(browser, str):
        matches_engine = browser == engine and record.get("environment", {}).get("engine") == engine
    else:
        matches_engine = isinstance(browser, dict) and browser.get("engine") == engine
    require(record.get("version") == VERSION and record.get("coreSHA256") == receipt["coreSHA256"]
            and matches_engine, "Selected candidate or engine differs for " + family)
    if family == BLOCK:
        require(record.get("moduleSHA256") == receipt["inputSHA256"]["dist/index.js"],
                "Selected block module differs")


def record_path(evidence, family, engine):
    name = f"{family}-{engine}"
    folder = evidence / name if family == BLOCK else evidence / family / engine
    return folder / (name + ".json")


def block_phase(evidence, output, spec, paper, engine, phase, row):
    version = VERSION if phase == "after" else release.BASELINE_VERSION
    expected = dict(side=phase, id=spec["id"], paper=paper, engine=engine, version=version,
                    svg=f'{BLOCK}-{engine}/{spec["id"]}/{paper}/{phase}/diagram.svg')
    require(all(row.get(key) == value for key, value in expected.items()), "Block drawing identity differs")
    raw_path = within(evidence, row["svg"], "block drawing")
    require(digest(raw_path) == row["svgSHA256"], "Block drawing hash differs")
    validate_paper_fit(row, paper)
    dimensions = {key: row[key] for key in ("widthPt", "heightPt")}
    filename = f'figures/{spec["id"]}-{engine}-{paper}-{phase}.svg'
    (output / filename).write_text(embed_drawing(raw_path.read_text(), dimensions))
    return dict(file=filename, svgSHA256=digest(output / filename), rawSvgSHA256=row["svgSHA256"],
                version=version,
                request=row["settings"], fits=row["fits"], diagnostics=row["diagnostics"], minPt=finite(row["minPt"], "block type", positive=True),
                measurements=dict(connectors=len(row["edges"])), **dimensions)


def select_blocks(evidence, output, receipt, specs):
    records = {engine: checked_json(record_path(evidence, BLOCK, engine)) for engine in ENGINES}
    items = []
    for spec in specs:
        baseline = comparison_baseline(spec)
        source = ROOT / spec["source"]
        source_file = "figures/" + spec["id"] + ".mmd"
        shutil.copyfile(source, output / source_file)
        checksum = digest(source)
        item = dict(spec, baseline=baseline, sourcePath=spec["source"], source=source_file,
                    sourceSHA256=checksum, browsers={})
        for engine, record in records.items():
            check_identity(BLOCK, record, receipt, engine)
            item["browsers"][engine] = {}
            for paper in PAPERS:
                pairs = [case for case in record["cases"] if (case["id"], case["paper"]) == (spec["id"], paper)]
                require(len(pairs) == 1 and pairs[0]["sourcePath"] == spec["source"]
                        and pairs[0]["sourceSHA256"] == checksum, "Selected block manuscript differs")
                item["browsers"][engine][paper] = {
                    phase: block_phase(evidence, output, spec, paper, engine, phase, pairs[0][phase])
                    for phase in ("before", "after")}
        items.append(item)
    return items


def block_measurement(row):
    return f'Saved drawing: {row["measurements"]["connectors"]} connectors.'


# The original 23 specimens and their selectors stay in the preceding release.
# Every additional release gate must independently register a visible specimen.
FAMILIES = {BLOCK: (BLOCK_SPECS, select_blocks, block_measurement)}


def registered_specs():
    require(tuple(FAMILIES) == release.REQUIRED_FAMILIES, "Required report families differ")
    specs = list(retained.SPECS)
    for family, (extra, select, describe) in FAMILIES.items():
        require(extra and callable(select) and callable(describe) and all(spec["family"] == family for spec in extra),
                "Missing specimens or selector for " + family)
        specs.extend(extra)
    require(len({spec["id"] for spec in specs}) == len(specs), "Duplicate specimen")
    return tuple(specs)


def check_selection(items):
    require([item["id"] for item in items] == [spec["id"] for spec in registered_specs()],
            "Selected specimens or their order differ")


def proof_counts(specs):
    per_book = len(specs) * len(ENGINES)
    return per_book, per_book * len(PAPERS)


def select_drawings(evidence, output, receipt):
    specs = registered_specs()
    for family in dict.fromkeys(spec["family"] for spec in specs):
        for engine in ENGINES:
            record = checked_json(record_path(evidence, family, engine))
            check_identity(family, record, receipt, engine)
            planned = receipt["stageBaselines"][f"{family}-{engine}"]
            check_record_baseline(record, planned)
            for spec in specs:
                if spec["family"] == family:
                    check_baseline(spec, planned)
    selected = retained.select_drawings(evidence, output, receipt, expected_version=VERSION)
    for extra, select, _ in FAMILIES.values():
        selected.extend(select(evidence, output, receipt, extra))
    check_selection(selected)
    return selected


def bind_report_source(receipt):
    hashes = receipt["inputSHA256"]
    dependencies = {name: digest(ROOT / name) for name in GENERATOR_DEPENDENCIES}
    require(hashes.get(GENERATOR) == digest(__file__)
            and all(hashes.get(name) == value for name, value in dependencies.items()),
            "The report generator or its dependencies differ from the frozen source")
    return dependencies


def accepted_report_inputs(evidence):
    receipt = rc42_receipts.verify(evidence)
    require(receipt["version"] == VERSION and len(receipt["steps"]) == 94
            and re.fullmatch("[0-9a-f]{40}", receipt["sourceCommit"]),
            "The report needs the complete RC42 acceptance")
    registered_specs()
    return receipt, bind_report_source(receipt)


def focused_summary(evidence):
    focused = retained.focused_summary(evidence)
    for engine in ENGINES:
        path = record_path(evidence, BLOCK, engine)
        record = checked_json(path)
        focused[engine][BLOCK] = dict(conditions=len(record["cases"]), directControls=len(record["controls"]),
                                      receiptSHA256=digest(path))
    return focused


def make_reader(evidence, output, receipt, selected, focused, proofs):
    def describe(family, row):
        if family in FAMILIES:
            return FAMILIES[family][2](row)
        return retained.measurement_text(row)
    cards = retained.specimen_cards(selected, "RC42", describe)
    comparisons = {role: {engine: checked_json(evidence / f"{prefix}catalogue-comparison-{engine}.json")
                   for engine in ENGINES} for role, prefix in CATALOGUES}
    table = retained.retained.table
    catalogue = table(("Comparison", "Engine", "Conditions", "Regressions", "New clean passes", "Retained diagnostics"),
        [(role, engine, row["counts"]["sharedConditions"], len(row["regressions"]), len(row["newPasses"]),
          row["counts"]["retainedDiagnosticConditions"])
         for role, engines in comparisons.items() for engine, row in engines.items()])
    focus = table(("Engine", "Family", "Conditions", "Direct controls"),
                  [(engine, family, row["conditions"], row["directControls"])
        for engine, families in focused.items() for family, row in families.items()])
    per_book, total = proof_counts(selected)
    proof_links = (f'<p>{total} pages printed at saved size or marked as overflow, {per_book} per book. '
                   '<a href="proof-A4.pdf">A4 proof</a> · <a href="proof-A5.pdf">A5 proof</a></p>'
                   if proofs else '<p>PDF proof books were not requested.</p>')
    source_url = 'https://github.com/surimono-app/zugumi/blob/' + receipt['sourceCommit']
    body = f'''<main><h1>Zugumi RC42 · Block connector clearance</h1>
<p>The two block manuscripts compare accepted RC41 and RC42. The preceding 23 specimens keep
their original historical comparisons. Each paper and browser retains its own drawing and physical measurements.</p>
<nav><a href="{source_url}/docs/rc42-acceptance.md">Acceptance procedure</a> ·
<a href="{source_url}/examples/browser.html">Browser example source</a> ·
<a href="acceptance.json">Acceptance receipt</a> · <a href="report.json">Report identities</a></nav>
<h2>{len(selected)} specimens</h2>{proof_links}{''.join(cards)}
<h2>Focused checks</h2>{focus}<h2>Catalogue comparisons</h2>{catalogue}
<p>The three catalogue comparisons use the same current drawings. The 94 stages include the 90 retained stages,
two comparisons against the RC41 catalogue and two block checks.</p>
<h2>Remaining measured limits</h2>{retained.retained.remaining_controls(evidence)}
<p>The Linux browser proofs leave native macOS WKWebView and physical printing unverified.</p>
<p>Source commit <code>{escape(receipt["sourceCommit"])}</code> · core SHA-256 <code>{escape(receipt["coreSHA256"])}</code></p>
<p>Original code: MIT. Bundled engines and Japanese fonts retain their notices and corresponding sources.</p></main>'''
    (output / "index.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Zugumi RC42 review</title><style>'
        + font_css(re.sub('<[^>]+>', '', body)) + STYLE + '.panel img{max-width:100%;height:auto}code{overflow-wrap:anywhere}'
        + '</style>' + body + '</html>')
    return comparisons


def build_report(evidence, output, *, with_pdf=False):
    require(not output.exists() and not output.is_symlink(), "Choose a fresh report directory")
    evidence, output = evidence.absolute(), output.resolve()
    require(not output.is_relative_to(ROOT), "Choose a report directory outside the source checkout")
    require(not output.is_relative_to(evidence.resolve()), "Choose a report directory outside the frozen evidence")
    receipt, dependencies = accepted_report_inputs(evidence)
    acceptance_hash = digest(evidence / "acceptance.json")
    output.mkdir(parents=True)
    selected = select_drawings(evidence, output, receipt)
    check_selection(selected)
    per_book, total = proof_counts(registered_specs())
    focused = focused_summary(evidence)
    shutil.copyfile(evidence / "acceptance.json", output / "acceptance.json")
    for engine in ENGINES:
        for _, prefix in CATALOGUES:
            name = f"{prefix}catalogue-comparison-{engine}.json"
            shutil.copyfile(evidence / name, output / name)
    books = make_pdfs(output, selected, receipt["coreSHA256"], release_name="rc42", version=VERSION) if with_pdf else {}
    if with_pdf:
        require(set(books) == set(PAPERS) and all(books[paper].get("pageCount") == per_book for paper in PAPERS),
                "Incomplete RC42 proof books")
    comparisons = make_reader(evidence, output, receipt, selected, focused, bool(books))
    accepted_report_inputs(evidence)
    require(digest(evidence / "acceptance.json") == acceptance_hash, "Acceptance receipt changed during report generation")
    require(digest(output / "acceptance.json") == acceptance_hash, "Copied acceptance receipt differs")
    files = {path.relative_to(output).as_posix(): digest(path) for path in sorted(output.rglob("*")) if path.is_file()}
    report = dict(kind="rc42-review", version=VERSION, coreSHA256=receipt["coreSHA256"],
        sourceCommit=receipt["sourceCommit"], baselineVersion=release.BASELINE_VERSION, baselineCoreSHA256=release.BASELINE_CORE,
        additionalBaselines=release.ADDITIONAL_BASELINES, completeAcceptance=True,
        acceptedStageCount=len(receipt["steps"]), acceptanceSHA256=acceptance_hash,
        generatorSHA256=digest(__file__), generatorDependencies=dependencies,
        selected=selected, focused=focused, filesSHA256=files, proofs=books,
        expectedProofPages=total, physicalPrinterChecked=False, macOSWKWebViewChecked=False,
        summary={role: {engine: dict(conditions=row["counts"]["sharedConditions"], regressions=len(row["regressions"]),
                    newCleanPasses=len(row["newPasses"]), retainedDiagnosticConditions=row["counts"]["retainedDiagnosticConditions"])
                 for engine, row in engines.items()} for role, engines in comparisons.items()})
    write_json(output / "report.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pdf", action="store_true")
    args = parser.parse_args()
    build_report(args.evidence, args.output, with_pdf=args.pdf)
    print("Prepared", args.output / "index.html", flush=True)


if __name__ == "__main__":
    main()
