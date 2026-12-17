"""Build an RC41 reader only after complete, frozen ninety-stage acceptance.

Retain all twenty RC40 specimens and add three four-table comparisons. New
comparisons preserve the frozen unaccepted RC40 result, the current separate
control and the opt-in result. Proofs print only current results at their saved
physical sizes; an overflow receives a diagnostic page instead of shrinking.
"""

import argparse
from hashlib import sha256
from html import escape
from pathlib import Path
import re
import shutil

from browser_env import ROOT, write_json
from er_staggered_continuation_receipts import LOWER, TARGET, continuation_conditions
from make_rc28_report import font_css
from make_rc33_report import STYLE, digest, finite, require, within
from make_rc36_report import checked_json, embed_drawing, metric, validate_paper_fit
import make_rc40_report as retained
from release_proofs import make_pdfs
import reproduce_rc41 as release
from verify_frozen_acceptance import verify_acceptance

VERSION = release.VERSION
BASELINE_VERSION = release.BASELINE_VERSION
BASELINE_CORE = release.BASELINE_CORE
ENGINES = release.ENGINES
PAPERS = retained.PAPERS
EXPECTED_STAGE_COUNT = 90
FAMILY = "er-staggered-continuation"
GENERATOR = "scripts/make_rc41_report.py"
GENERATOR_DEPENDENCIES = tuple(dict.fromkeys((
    retained.GENERATOR, *retained.GENERATOR_DEPENDENCIES,
    "scripts/reproduce_rc41.py", "scripts/rc41_receipts.py",
    "scripts/er_staggered_continuation_receipts.py",
    "scripts/frozen_acceptance.py", "scripts/frozen_acceptance_resume.py",
)))
NEW_SPECS = (
    dict(id="upper-continuation-floor10", family=FAMILY, case="upper-{paper}-10", source=TARGET,
         title="The original upper branch can continue at a 10 pt floor",
         note="The explicit four-table policy must fit the nominated A5 / 10 pt condition. "
              "It preserves authored LR center order, complete records, relation ownership and physical type. "
              "A4 is measured independently; the separate-layout control remains visible."),
    dict(id="upper-continuation-floor8", family=FAMILY, case="upper-{paper}-8", source=TARGET,
         title="An 8 pt request records each drawing engine's actual result",
         note="The same upper-continuation request can produce different eligibility decisions in Chromium "
              "and WebKit. Each saved result reports whether four tables were placed and whether the page "
              "fits. A refusal or overflow is retained without substituting the 10 pt result."),
    dict(id="lower-continuation-refusal", family=FAMILY, case="lower-{paper}-10", source=LOWER,
         title="An original lower continuation retains its preceding layout",
         note="The supported topology requires the original upper branch to continue. The lower-continuation "
              "control must remain unchanged at 10 pt on both papers. Its retained overflow receives a "
              "diagnostic proof page; this refusal is not counted as an improvement."),
)
SPECS = (*retained.SPECS, *NEW_SPECS)
REPORT_FAMILIES = (*retained.REPORT_FAMILIES, FAMILY)
EXPECTED_PROOF_PAGES = 92


def bind_report_source(receipt):
    """Report code and shared helpers must predate the accepted source freeze."""
    hashes = receipt.get("inputSHA256")
    require(isinstance(hashes, dict), "Frozen report inputs are missing")
    require(hashes.get(GENERATOR) == digest(__file__),
            "Report producer was not part of the accepted source")
    dependencies = {name: digest(ROOT / name) for name in GENERATOR_DEPENDENCIES}
    require(all(hashes.get(name) == checksum for name, checksum in dependencies.items()),
            "Shared report producers were not part of the accepted source")
    return dependencies


def accepted_report_inputs(evidence):
    receipt = verify_acceptance(evidence, release=release)
    require(isinstance(receipt.get("steps"), list) and len(receipt["steps"]) == EXPECTED_STAGE_COUNT,
            "The RC41 report requires all 90 accepted stages")
    require(isinstance(receipt.get("sourceCommit"), str)
            and re.fullmatch(r"[0-9a-f]{40}", receipt["sourceCommit"]),
            "The report requires the accepted source commit")
    require(len(retained.SPECS) == 20 and SPECS[:20] == retained.SPECS
            and SPECS[20:] == NEW_SPECS and len(SPECS) == 23
            and len({spec["id"] for spec in SPECS}) == 23
            and {spec["family"] for spec in SPECS} == set(REPORT_FAMILIES)
            and len(SPECS) * len(ENGINES) * len(PAPERS) == EXPECTED_PROOF_PAGES,
            "The report must retain twenty specimens and all three continuation specimens")
    return receipt, bind_report_source(receipt)


def comparison_baseline(spec):
    if spec["family"] != FAMILY:
        return retained.comparison_baseline(spec)
    return dict(label="Frozen RC40 checkpoint (unaccepted)",
                **release.stage_baseline(release.FROZEN_ROLE, "unused"))


def selected_case(spec, paper, record):
    """Select an exact named request, never a nearby successful condition."""
    require(paper in PAPERS and spec in NEW_SPECS, "Unknown continuation report specimen")
    key = spec["case"].format(paper=paper)
    source_file, request, expectation = continuation_conditions()[key]
    require(source_file == spec["source"], "Selected continuation fixture differs")
    cases = record.get("cases")
    require(isinstance(cases, dict) and isinstance(cases.get(key), dict),
            "Selected continuation condition is missing")
    pair = cases[key]
    source = (ROOT / source_file).read_bytes()
    require(pair.get("request") == request and pair.get("expectation") == expectation,
            "Selected continuation request or expectation differs")
    require(isinstance(pair.get("source"), str) and pair["source"].encode() == source
            and pair.get("sourceSHA256") == sha256(source).hexdigest()
            and pair.get("sourceFile") == source_file, "Selected continuation source differs")
    require(all(isinstance(pair.get(phase), dict) for phase in ("previous", "control", "after")),
            "Selected continuation comparison is missing a phase")
    return pair


def selected_measurements(row, request):
    minimum, roles = retained.saved_type_floors(row)
    gutters = retained.saved_er_gutters(row)
    count = row.get("continuationCount")
    tables = row.get("reopenedTables", {}).get("tables")
    require(type(count) is int and count in (0, 4)
            and type(row.get("reopenedContinuationCount")) is int
            and row["reopenedContinuationCount"] == count
            and isinstance(tables, list) and len(tables) == 4,
            "Saved continuation allocation is incomplete or inconsistent")
    native = row.get("native", {})
    require(native.get("sourceDirection") == native.get("selectedDirection") == "LR",
            "Selected continuation lost its authored LR direction")
    require(minimum >= request["minFontSizePt"] - .01,
            "Selected continuation lost its requested physical type floor")
    return minimum, dict(minimumTypeByRolePt=roles, continuationTables=count,
                        requestedMinFontSizePt=request["minFontSizePt"],
                        sourceDirection="LR", selectedDirection="LR", **gutters)


def select_continuation_drawings(evidence, output, receipt, *, expected_version=VERSION):
    """Keep all three saved phases; proof helpers consume only the after phase."""
    selected = []
    records = {}
    for engine in ENGINES:
        folder = evidence / FAMILY / engine
        record = checked_json(folder / f"{FAMILY}-{engine}.json")
        require(record.get("version") == expected_version and record.get("baselineVersion") == release.previous.VERSION
                and record.get("baselineAccepted") is False
                and record.get("baselineSourceCommit") == release.FROZEN_COMMIT
                and record.get("baselineCoreSHA256") == release.FROZEN_JS["zugumi.js"]
                and record.get("baselineModuleSHA256") == release.FROZEN_JS["index.js"]
                and record.get("coreSHA256") == receipt["coreSHA256"]
                and record.get("moduleSHA256") == receipt["inputSHA256"]["dist/index.js"]
                and record.get("browser", {}).get("engine") == engine,
                "Selected continuation release, engine or checkpoint identity differs")
        records[engine] = record
    for spec in NEW_SPECS:
        raw_source = (ROOT / spec["source"]).read_bytes()
        source_file = "figures/" + spec["id"] + ".mmd"
        (output / source_file).write_bytes(raw_source)
        item = {**spec, "baseline": comparison_baseline(spec), "sourcePath": spec["source"],
                "source": source_file, "sourceSHA256": sha256(raw_source).hexdigest(), "browsers": {}}
        for engine in ENGINES:
            folder = evidence / FAMILY / engine
            item["browsers"][engine] = {}
            for paper in PAPERS:
                pair = selected_case(spec, paper, records[engine])
                item["browsers"][engine][paper] = {}
                for phase in ("previous", "control", "after"):
                    row = pair[phase]
                    request = pair["request"] if phase == "after" else {**pair["request"], "erRankPolicy": "separate"}
                    require(row.get("ok") is True and row.get("sourcePreserved") is True
                            and row.get("broken") == [] and row.get("request") == request
                            and row.get("sourceFile") == spec["source"]
                            and row.get("sourceSHA256") == item["sourceSHA256"],
                            "Selected continuation phase or source differs")
                    validate_paper_fit(row, paper)
                    raw_path = within(folder, row["svgFile"], "selected continuation drawing")
                    require(digest(raw_path) == row["svgSHA256"], "Selected continuation SVG bytes changed")
                    dimensions = {key: finite(row.get(key), key, positive=True) for key in ("widthPt", "heightPt")}
                    minimum, measurements = selected_measurements(row, request)
                    filename = f'figures/{spec["id"]}-{engine}-{paper}-{phase}.svg'
                    (output / filename).write_text(embed_drawing(raw_path.read_text(), dimensions))
                    item["browsers"][engine][paper][phase] = dict(
                        file=filename, svgSHA256=digest(output / filename), rawSvgSHA256=row["svgSHA256"],
                        version=release.previous.VERSION if phase == "previous" else expected_version,
                        request=request, fits=row["fits"], minPt=minimum, diagnostics=row["diagnostics"],
                        measurements=measurements, **dimensions)
        selected.append(item)
    return selected


def select_drawings(evidence, output, receipt, *, expected_version=VERSION):
    selected = retained.select_drawings(evidence, output)
    require([item["id"] for item in selected] == [spec["id"] for spec in retained.SPECS],
            "Inherited representative selection differs")
    if expected_version == VERSION:
        return selected + select_continuation_drawings(evidence, output, receipt)
    return selected + select_continuation_drawings(evidence, output, receipt, expected_version=expected_version)


def measurement_text(row):
    values = row["measurements"]
    if "continuationTables" not in values:
        return retained.measurement_text(row)
    roles = values["minimumTypeByRolePt"]
    return (f'Continuation allocation {values["continuationTables"]} tables; '
            f'requested floor {values["requestedMinFontSizePt"]:g} pt; '
            f'body {roles["body"]:.3f} pt, heading {roles["heading"]:.3f} pt, '
            f'relationship {roles["relationship"]:.3f} pt; '
            f'vertical gutter {values["minimumVerticalClearancePt"]:.3f} pt; '
            f'horizontal gutter {values["minimumHorizontalClearancePt"]:.3f} pt.')


def focused_summary(evidence):
    focused = retained.focused_summary(evidence)
    for engine in ENGINES:
        path = evidence / FAMILY / engine / f"{FAMILY}-{engine}.json"
        record = checked_json(path)
        focused[engine][FAMILY] = dict(conditions=len(record["cases"]),
            directControls=len(record["directControls"]), receiptSHA256=digest(path))
    return focused


def specimen_cards(selected, release_label, describe):
    """Render saved phases with the label and measurements of the requested reader."""
    cards = []
    for item in selected:
        phases = (("previous", item["baseline"]["label"]), ("control", release_label + " separate control"), ("after", release_label + " opt-in")) \
            if item["family"] == FAMILY else (("before", item["baseline"]["label"]), ("after", release_label))
        groups = []
        for engine in ENGINES:
            for paper in PAPERS:
                panels = []
                for phase, label in phases:
                    row = item["browsers"][engine][paper][phase]
                    codes = ", ".join(entry.get("code", "unknown") for entry in row["diagnostics"]) or "none"
                    panels.append(f'<section class="panel"><h4>{engine.title()} · {paper} / {escape(label)}</h4>'
                        f'<p class="metric">{escape(metric(row))}</p><p>{escape(describe(item["family"], row))}</p>'
                        f'<p>Diagnostics: {escape(codes)}</p><a href="{row["file"]}"><img loading="lazy" '
                        f'src="{row["file"]}" alt="{escape(item["title"])}: {escape(label)}, {engine}, {paper}"></a>'
                        f'<p><a href="{row["file"]}">Open full-size SVG</a></p></section>')
                groups.append(f'<details><summary>{engine.title()} / {paper}</summary><div class="pair">{"".join(panels)}</div></details>')
        checkpoint = item["baseline"].get("sourceCommit")
        origin = f'<p>Unaccepted checkpoint source: <code>{checkpoint}</code>.</p>' if checkpoint else ""
        cards.append(f'<article class="case" id="{item["id"]}"><h3>{escape(item["title"])}</h3>'
                     f'<p>{escape(item["note"])}</p>{origin}{"".join(groups)}'
                     f'<p><a href="{item["source"]}" download>Download the exact manuscript</a></p></article>')
    return cards


def make_reader(evidence, output, receipt, selected, focused, proofs):
    cards = specimen_cards(selected, "RC41", lambda family, row: measurement_text(row))
    comparisons = {role: {engine: checked_json(evidence / f"{prefix}catalogue-comparison-{engine}.json")
                         for engine in ENGINES}
                   for role, prefix in (("accepted RC39", ""), ("frozen RC40 (unaccepted)", "rc40-"))}
    catalogue = retained.table(("Baseline", "Engine", "Conditions", "Regressions", "New clean passes", "Retained diagnostics"),
        [(role, engine.title(), row["counts"]["sharedConditions"], len(row["regressions"]),
          len(row["newPasses"]), row["counts"]["retainedDiagnosticConditions"])
         for role, engines in comparisons.items() for engine, row in engines.items()])
    focus = retained.table(("Engine", "Family", "Conditions", "Direct controls"),
        [(engine.title(), family, row["conditions"], row["directControls"])
         for engine, families in focused.items() for family, row in families.items()])
    source_url = "https://github.com/surimono-app/zugumi/blob/" + receipt["sourceCommit"]
    proof_note = ("The proof books contain 46 pages per paper, 92 pages in total: 23 current specimens from "
                  "each drawing engine, converted by Chromium at 100% with 15 mm margins. Overflow receives "
                  "a diagnostic page. <a href=\"proof-A4.pdf\">A4 proof</a> · <a href=\"proof-A5.pdf\">A5 proof</a>."
                  if proofs else "PDF proof books were not requested. Saved SVGs retain their accepted physical dimensions.")
    body = f'''<main><p class="eyebrow">Zugumi · {VERSION} · MIT</p>
<h1>Four-table upper continuation, with preserved controls.</h1>
<p>RC41 adds an explicit upper-continuation policy and retains all twenty RC40 representative specimens.
The three new specimens distinguish frozen RC40, the RC41 separate control and the RC41 opt-in result.
The frozen RC40 checkpoint is unaccepted; RC39 remains the accepted comparison baseline.</p>
<nav><a href="{source_url}/docs/rc41-acceptance.md">Acceptance procedure</a> ·
<a href="{source_url}/examples/browser.html">Browser example source</a> ·
<a href="acceptance.json">Complete acceptance receipt</a> · <a href="report.json">Report identities</a></nav>
<h2>Twenty-three representative specimens</h2><p>{proof_note}</p>
<p>Screen previews fit their columns. Downloadable drawings and printed proofs keep their saved dimensions.
Engine differences, refusals and measured diagnostics remain visible.</p>{''.join(cards)}
<h2>Eleven focused comparison families</h2>{focus}
<h2>One catalogue, two comparisons</h2>{catalogue}
<p>The frozen run contains {len(receipt['steps'])} stages: all 86 inherited stages, two continuation matrices
and two extra RC40 catalogue comparisons. The same 1,440 current drawings feed both catalogue comparisons;
these are not 2,880 rendered drawings. Historical RC29 through RC38 and inherited checkpoint controls remain included.</p>
<h2>Remaining measured limits</h2>{retained.remaining_controls(evidence)}
<p>The 8 pt upper case is observed separately for each engine. Lower continuation is a protected refusal.
Passing a retained control is not an improvement, and a fitting page does not prove zero visual contacts.
Linux browser and Chromium PDF evidence do not establish native macOS WKWebView or physical-printer acceptance.</p>
<p>Reproduce the complete run with <code>scripts/reproduce_rc41.py</code> from the linked source commit.
The full evidence inventory remains a separate reproducibility artifact.</p>
<p>Source commit: <code>{receipt['sourceCommit']}</code><br>Current core SHA-256: <code>{receipt['coreSHA256']}</code></p>
<p>Original code: MIT. Bundled engines and Japanese fonts retain their notices and corresponding sources.</p></main>'''
    style = STYLE + ".pair{display:flex;flex-wrap:wrap;gap:18px}.panel{flex:1 1 300px;min-width:0}.panel img{max-width:100%;height:auto}summary{cursor:pointer;padding:12px}details{margin:8px 0}code{overflow-wrap:anywhere}"
    (output / "index.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Zugumi RC41 review</title><style>'
        + font_css(re.sub('<[^>]+>', '', body)) + style + '</style>' + body + '</html>')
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
    require(len(selected) == 23, "The report requires all 23 representative specimens")
    focused = focused_summary(evidence)
    shutil.copyfile(evidence / "acceptance.json", output / "acceptance.json")
    for engine in ENGINES:
        for prefix in ("", "rc40-"):
            name = f"{prefix}catalogue-comparison-{engine}.json"
            shutil.copyfile(evidence / name, output / name)
    books = make_pdfs(output, selected, receipt["coreSHA256"], release_name="rc41", version=VERSION) if with_pdf else {}
    if with_pdf:
        require(set(books) == set(PAPERS) and all(books[paper].get("pageCount") == 46 for paper in PAPERS),
                "The RC41 proof books require 92 pages")
    comparisons = make_reader(evidence, output, receipt, selected, focused, bool(books))
    accepted_report_inputs(evidence)
    require(digest(evidence / "acceptance.json") == acceptance_hash, "Acceptance receipt changed during report generation")
    require(digest(output / "acceptance.json") == acceptance_hash, "Copied acceptance receipt differs")
    files = {path.relative_to(output).as_posix(): digest(path) for path in sorted(output.rglob("*")) if path.is_file()}
    report = dict(kind="rc41-review", version=VERSION, coreSHA256=receipt["coreSHA256"],
        sourceCommit=receipt["sourceCommit"], baselineVersion=BASELINE_VERSION, baselineCoreSHA256=BASELINE_CORE,
        additionalBaselines=release.ADDITIONAL_BASELINES, completeAcceptance=True,
        acceptedStageCount=len(receipt["steps"]), acceptanceSHA256=acceptance_hash,
        generatorSHA256=digest(__file__), generatorDependencies=dependencies,
        selected=selected, focused=focused, filesSHA256=files, proofs=books,
        expectedProofPages=EXPECTED_PROOF_PAGES, physicalPrinterChecked=False, macOSWKWebViewChecked=False,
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
