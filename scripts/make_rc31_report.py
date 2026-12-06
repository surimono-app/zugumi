"""Build the English RC31 padding review from complete, frozen acceptance.

Four manuscripts retain both browser engines, both paper sizes, and the actual
RC30/current SVGs. Optional A4 and A5 books each contain eight current pages:
four manuscripts from Chromium and four from WebKit, printed by Chromium.
Oversized drawings are reported explicitly rather than scaled to manufacture a
successful physical proof.
"""

import argparse
from collections import Counter
from hashlib import sha256
from html import escape
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import fitz

from browser_env import ROOT, browser_session, write_json
from make_development_reader import portable
from make_rc28_report import font_css, print_document
from make_rc30_report import STYLE, validate_svg
from print_layout_specimens import PAPER
from reproduce_rc31 import (
    VERSION, BASELINE_VERSION, RC30_CORE, RC30_CATALOGUE_SHA256,
    RC29_REGRESSION_CORE, RC29_REGRESSION_VERSION, baseline_for_stage,
)


ENGINES = ("chromium", "webkit")
ENGINE_NAMES = {"chromium": "Chromium", "webkit": "WebKit"}
PAPERS = ("A4", "A5")
SIDES = ("left", "right", "top", "bottom")
XML = "{http://www.w3.org/2000/svg}"
STAGE_KINDS = (
    "er-cell-padding", "box-padding", "sequence-caption-replies", "class-authored-titles",
    "native-provider-errors", "request-isolation", "module", "example", "runtime",
    "catalogue", "catalogue-comparison",
)
SPECIMENS = (
    dict(id="er-comment-branch", kind="er", case="comment-branch",
         title="ER comments gain room inside their cells",
         note="The branching ER manuscript keeps its text size, diagram width, relationships and markers. Cell clearance is measured from the text bounding box to the inside of the painted rule.",
         path="fixtures/paper-cases/er-comment-direction.mmd", options={}),
    dict(id="er-styled-branch", kind="er", case="branch-styled",
         title="Authored ER rules and colors remain intact",
         note="A second branching manuscript retains its authored 2 px rules and colors while gaining cell space. Separate chain and stacked layouts remain protected controls in the full inspection.",
         path="fixtures/rc31-er-cases/branch-styled.mmd", options={}),
    dict(id="class-explicit-padding", kind="box", case="class-explicit-10",
         title="An explicit 10 pt class inset is preserved",
         note="The host requests appearance.paddingPt = 10. A supported plain class chain reserves that clearance in its title, attribute and method compartments, preserving the physical type size.",
         path="fixtures/rc30-class-cases/plain-chain.mmd", options={"appearance": {"paddingPt": 10}}),
    dict(id="class-default-control", kind="box", case="class-default",
         title="The healthy default class layout is unchanged",
         note="The same manuscript without an explicit padding request is an unchanged control. Its geometry, text paint and diagnostics remain the same as RC30.",
         path="fixtures/rc30-class-cases/plain-chain.mmd", options={}),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def remember(path, inputs):
    if inputs is not None:
        inputs[os.path.relpath(path, ROOT)] = digest(path)


def finite(value, description, positive=False):
    require(isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and (not positive or value > 0),
            description + ": a finite physical measurement is required")
    return value


def within(directory, name, description):
    require(isinstance(name, str) and bool(name), description + ": missing relative file path")
    path = (directory / name).resolve()
    require(not Path(name).is_absolute() and path.is_relative_to(directory.resolve()),
            description + ": the path leaves its evidence directory")
    return path


def catalogue_baseline(engine):
    return ROOT / f"evidence/rc30/acceptance-1/development-{engine}.json"


def required_stages():
    return [f"{name}-{engine}" for engine in ENGINES for name in STAGE_KINDS]


def load_acceptance(evidence, core, inputs):
    path = evidence / "acceptance.json"
    receipt = read(path)
    require(receipt.get("passed") is True and receipt.get("completeAcceptance") is True
            and receipt.get("fullAcceptanceRequested") is True and receipt.get("status") == "passed",
            "A complete successful RC31 acceptance run is required before preparing a report")
    require(receipt.get("kind") == "rc31-browser-acceptance" and receipt.get("version") == VERSION,
            "The acceptance release identity differs")
    require(receipt.get("coreSHA256") == core and receipt.get("baselineCoreSHA256") == RC30_CORE
            and receipt.get("baselineVersion") == BASELINE_VERSION
            and receipt.get("regressionCoreSHA256") == RC29_REGRESSION_CORE
            and receipt.get("regressionBaselineVersion") == RC29_REGRESSION_VERSION,
            "Acceptance does not identify the current build and separate RC30/RC29 baselines")
    expected = required_stages()
    selected = receipt.get("selectedStages", [])
    steps = receipt.get("steps", [])
    require(receipt.get("requiredStages") == expected and len(selected) == len(expected)
            and set(selected) == set(expected) and [step.get("name") for step in steps] == selected,
            "All 22 distinct required stages must be present")
    expected_baselines = {name: baseline_for_stage(name, core) for name in expected}
    require(receipt.get("stageBaselines") == expected_baselines,
            "Acceptance stage baselines mix release improvements with historical regressions")
    for step in steps:
        require(step.get("status") == "passed" and step.get("exitCode") == 0
                and step.get("baseline") == expected_baselines[step["name"]],
                step["name"] + ": the required stage did not pass with its declared baseline")
        log = within(evidence, step.get("log"), step["name"])
        require(digest(log) == step.get("logSHA256"), step["name"] + ": the stage log changed")
        remember(log, inputs)
    identities = receipt.get("inputSHA256", {})
    aliases = {
        "bundleAudit": ROOT / "evidence/bundle-contents.json",
        "hostMermaid": ROOT / "comparison/vendor/mermaid-12.2.0.min.js",
        **{f"catalogueBaseline-{engine}": catalogue_baseline(engine) for engine in ENGINES},
    }
    required = {
        "package.json", "dist/zugumi.js", "dist/index.js", "scripts/reproduce_rc31.py",
        "scripts/make_rc31_report.py", "tests/inspect_er_cell_padding.py",
        "tests/inspect_box_padding.py", "previousCore", "historicalRegressionCore",
        "runtimeArchive", *aliases,
    }
    require(isinstance(identities, dict) and required <= set(identities),
            "The acceptance input hashes do not cover the report and its producers")
    require(identities["dist/zugumi.js"] == core and identities["previousCore"] == RC30_CORE
            and identities["historicalRegressionCore"] == RC29_REGRESSION_CORE
            and identities["runtimeArchive"] == receipt.get("runtimeArchiveSHA256"),
            "The acceptance bundle identities differ from their declared roles")
    for name, checksum in identities.items():
        require(isinstance(checksum, str) and re.fullmatch(r"[0-9a-f]{64}", checksum),
                name + ": invalid input SHA-256")
        if name in ("previousCore", "historicalRegressionCore", "runtimeArchive"):
            continue  # These external input identities were checked by the complete runner.
        original = aliases.get(name) or within(ROOT, name, "acceptance input")
        require(digest(original) == checksum, name + ": acceptance input changed after the run")
        remember(original, inputs)
    require(receipt.get("runnerSHA256") == identities["scripts/reproduce_rc31.py"],
            "The acceptance runner identity differs from its frozen input")
    remember(path, inputs)
    return receipt


def load_comparisons(evidence, core, inputs):
    comparisons = {}
    for engine in ENGINES:
        path = evidence / f"catalogue-comparison-{engine}.json"
        comparison = read(path)
        baseline, current = catalogue_baseline(engine), evidence / f"development-{engine}.json"
        before, after = read(baseline), read(current)
        require(comparison.get("passed") is True and comparison.get("comparable") is True
                and comparison.get("regressions") == [] and comparison.get("validationErrors") == [],
                engine + ": the RC30 catalogue comparison did not pass")
        for row, version, checksum in ((comparison["before"], BASELINE_VERSION, RC30_CORE),
                                       (comparison["after"], VERSION, core),
                                       (before, BASELINE_VERSION, RC30_CORE), (after, VERSION, core)):
            require(row.get("version") == version and row.get("coreSHA256") == checksum,
                    engine + ": catalogue build identities differ")
        for row in (before, after):
            require(row.get("strictEnvironment") is True and row.get("browser", {}).get("engine") == engine,
                    engine + ": catalogue browser identity differs")
        require(after.get("pageErrors") == after.get("externalRequests") == [],
                engine + ": current catalogue has browser errors")
        require(comparison.get("recordSHA256") == {"before": digest(baseline), "after": digest(current)}
                and digest(baseline) == RC30_CATALOGUE_SHA256[engine],
                engine + ": catalogue records changed after comparison")
        for item in (path, baseline, current):
            remember(item, inputs)
        comparisons[engine] = comparison
    return comparisons


def focused_records(evidence, core, inputs):
    records = {}
    for engine in ENGINES:
        records[engine] = {}
        for kind, name in (("er", "er-cell-padding"), ("box", "box-padding")):
            folder = evidence / name / engine
            path = folder / f"{name}-{engine}.json"
            record = read(path)
            baseline = record.get("baselineCoreSHA256") if kind == "er" else record.get("previousSHA256")
            environment = record.get("browser", {}) if kind == "er" else record.get("environment", {})
            require(record.get("coreSHA256") == core and baseline == RC30_CORE,
                    str(path) + ": comparison builds do not match")
            require(record.get("passed") is True and record.get("failures") == []
                    and record.get("pageErrors") == record.get("externalRequests") == [],
                    str(path) + ": the focused inspection did not pass")
            require(environment.get("engine") == engine, str(path) + ": browser identity differs")
            if kind == "er":
                controls = record.get("directControls") or {}
                require(record.get("strictEnvironment") is True and record.get("paddingProbe") is None
                        and record.get("conditions") == len(record["cases"]) == 53
                        and len(controls) == 13 and controls.get("positive", {}).get("accepted") is True,
                        str(path) + ": full ER and rollback checks are required")
                for name, control in controls.items():
                    if name == "positive":
                        require(control.get("secondAccepted") is False and control.get("secondUnchanged") is True,
                                str(path) + ": ER idempotence control failed")
                    else:
                        require(control.get("accepted") is False and control.get("unchanged") is True
                                and control.get("attributesRestored") is True,
                                str(path) + ": an ER refusal or rollback control failed")
            else:
                direct = record.get("direct") or {}
                require(record.get("targetOnly") is False and len(record["cases"]) == 46
                        and direct.get("passed") is True and direct.get("failures") == []
                        and len(direct.get("cases", [])) == 14
                        and all(row.get("passed") is True for row in direct["cases"]),
                        str(path) + ": full box and rollback checks are required")
            remember(path, inputs)
            records[engine][kind] = (folder, record)
    return records


def clearance(row, kind, description):
    if kind == "er":
        measured, reopened = row.get("padding", {}), row.get("reopenedPadding", {})
        require(measured.get("complete") is True and reopened.get("complete") is True,
                description + ": cell clearance measurement is incomplete")
        require(measured.get("units") == reopened.get("units") == "pt-at-delivered-svg-size",
                description + ": cell clearance is not expressed at the delivered physical size")
        box = {side: finite(measured["minimumClearancePt"][side], description) for side in SIDES}
        require(all(abs(box[side] - finite(reopened["minimumClearancePt"][side], description)) < .02
                    for side in SIDES), description + ": reopening changed the measured clearance")
        return dict(bboxMinimumPt=min(box.values()), inkMinimumPt=None, bboxBySidePt=box,
                    inkBySidePt=None, kind="ER attribute-cell SVG text bounding boxes", reopenedVerified=True)
    labels = row.get("labels", [])
    require(bool(labels) and row.get("unknown") == [], description + ": box measurement is incomplete")
    box = {side: min(finite(label["box"][side], description) for label in labels) for side in SIDES}
    ink = {side: min(finite(label["ink"][side], description) for label in labels) for side in SIDES}
    require(abs(min(box.values()) - finite(row.get("minBoxPt"), description)) < .02
            and abs(min(ink.values()) - finite(row.get("minInkPt"), description)) < .02,
            description + ": clearance summaries differ from their measured labels")
    return dict(bboxMinimumPt=row["minBoxPt"], inkMinimumPt=row["minInkPt"], bboxBySidePt=box,
                inkBySidePt=ink, kind="Class SVG text boxes and Canvas glyph bounds", reopenedVerified=False)


def selected_drawings(evidence, output, core, inputs=None, records=None):
    records = records or focused_records(evidence, core, inputs)
    (output / "figures").mkdir(parents=True, exist_ok=True)
    selected = []
    for spec in SPECIMENS:
        original_source = ROOT / spec["path"]
        source = original_source.read_text()
        source_sha = sha256(source.encode()).hexdigest()
        remember(original_source, inputs)
        source_file = f'figures/{spec["id"]}.mmd'
        options_file = f'figures/{spec["id"]}-options.json'
        (output / source_file).write_text(source)
        (output / options_file).write_text(json.dumps(spec["options"], indent=2) + "\n")
        item = dict(id=spec["id"], title=spec["title"], note=spec["note"], kind=spec["kind"],
                    source=source_file, sourcePath=spec["path"], sourceSHA256=source_sha,
                    requestOptions=spec["options"], optionsFile=options_file, browsers={})
        for engine in ENGINES:
            folder, record = records[engine][spec["kind"]]
            item["browsers"][engine] = {}
            for paper in PAPERS:
                key = spec["case"] + "-" + paper
                pair = record["cases"][key]
                if spec["kind"] == "box":
                    require(pair.get("source") == source and pair.get("sourceSHA256") == source_sha
                            and pair.get("family") == "class" and pair.get("options") == spec["options"],
                            key + ": manuscript or explicit request options differ")
                item["browsers"][engine][paper] = {}
                for phase in ("before", "after"):
                    row = pair[phase]
                    require(row.get("ok") is True and row.get("sourcePreserved") is True,
                            key + ": rendering or source preservation failed")
                    if spec["kind"] == "er":
                        require(row.get("sourceFile") == spec["path"] and row.get("sourceSHA256") == source_sha
                                and row.get("request") == {"paper": paper, "fit": "auto", "orientation": "auto"},
                                key + ": manuscript or default ER request differs")
                    original = within(folder, row.get("svgFile") if spec["kind"] == "er" else row.get("svg"), key)
                    raw = original.read_bytes()
                    require(sha256(raw).hexdigest() == row.get("svgSHA256"), key + ": saved SVG changed after inspection")
                    for field in ("widthPt", "heightPt"):
                        finite(row["dimensions"].get(field), key, positive=True)
                    document = validate_svg(raw, row["dimensions"], key)
                    remember(original, inputs)
                    embedded = portable(raw.decode())
                    proof = validate_svg(embedded, row["dimensions"], key + " embedded fonts")
                    require(["".join(text.itertext()) for text in document.iter(XML + "text")]
                            == ["".join(text.itertext()) for text in proof.iter(XML + "text")],
                            key + ": font embedding changed displayed text")
                    filename = f'figures/{spec["id"]}-{engine}-{paper}-{phase}.svg'
                    (output / filename).write_text(embedded)
                    minimum = row["native"]["smallestTextPt"] if spec["kind"] == "er" else row["smallestTextPt"]
                    finite(minimum, key, positive=True)
                    require(isinstance(row.get("fits"), bool), key + ": missing paper-fit observation")
                    measured = clearance(row, spec["kind"], key)
                    item["browsers"][engine][paper][phase] = dict(
                        file=filename, rawSvgSHA256=row["svgSHA256"], svgSHA256=digest(output / filename),
                        widthPt=row["dimensions"]["widthPt"], heightPt=row["dimensions"]["heightPt"],
                        minPt=minimum, fits=row["fits"], diagnostics=row.get("diagnostics", []), clearance=measured,
                    )
        selected.append(item)
    return selected


def focused_summary(records):
    result = {}
    for engine in ENGINES:
        result[engine] = {}
        for kind, (_, record) in records[engine].items():
            overflows = []
            for name, pair in record["cases"].items():
                before, after = pair["before"], pair["after"]
                if after.get("ok") is True and after.get("fits") is False:
                    overflows.append(dict(case=name, beforeFits=before.get("fits"), afterFits=False,
                                          dimensions=after["dimensions"], diagnostics=after.get("diagnostics", [])))
            direct = len(record["directControls"]) if kind == "er" else len(record["direct"]["cases"])
            result[engine][kind] = dict(comparisons=len(record["cases"]), directControls=direct,
                                       passed=True, overflows=overflows)
    return result


def metric(row):
    text = f'{row["widthPt"]:.2f} × {row["heightPt"]:.2f} pt · min text {row["minPt"]:.3f} pt'
    text += " · Fits the text area" if row["fits"] else " · Exceeds the text area"
    measured = row["clearance"]
    text += f' · text-box inset {measured["bboxMinimumPt"]:.3f} pt'
    if measured["inkMinimumPt"] is not None:
        text += f' · glyph-bound inset {measured["inkMinimumPt"]:.3f} pt'
    return text


def clearance_table(row):
    measured = row["clearance"]
    rows = '<tr><th>SVG text box</th>' + ''.join(f'<td>{measured["bboxBySidePt"][side]:.3f}</td>' for side in SIDES) + '</tr>'
    if measured["inkBySidePt"] is not None:
        rows += '<tr><th>Canvas glyph bounds</th>' + ''.join(f'<td>{measured["inkBySidePt"][side]:.3f}</td>' for side in SIDES) + '</tr>'
    return '<table><thead><tr><th>Inside-rule clearance (pt)</th><th>Left</th><th>Right</th><th>Top</th><th>Bottom</th></tr></thead><tbody>' + rows + '</tbody></table>'


def html(output, core, selected, comparisons, focused, evidence_relative, proofs=False):
    cards = []
    for item in selected:
        sections = []
        for engine in ENGINES:
            for paper in ("A5", "A4"):
                panels = []
                for phase, release in (("before", "RC30"), ("after", "RC31")):
                    row = item["browsers"][engine][paper][phase]
                    diagnostics = ', '.join(d.get("code", "unknown") for d in row["diagnostics"]) or "none"
                    panels.append(f'<div class="panel"><h4>{ENGINE_NAMES[engine]} · {paper} / {release}</h4><p class="metric">{escape(metric(row))}</p>{clearance_table(row)}<p class="metric">Diagnostics: {escape(diagnostics)}</p><a class="art" href="{escape(row["file"])}"><img loading="lazy" src="{escape(row["file"])}" alt="{escape(item["title"])} — {engine} {paper} {release}"></a></div>')
                pair = '<div class="pair">' + ''.join(panels) + '</div>'
                sections.append(pair if (engine, paper) == ("chromium", "A5") else f'<details><summary>Compare {ENGINE_NAMES[engine]} on {paper}</summary>{pair}</details>')
        cards.append(f'<article class="case" id="{item["id"]}"><h3>{escape(item["title"])}</h3><p class="note">{escape(item["note"])}</p>{"".join(sections)}<p>Request options: <code>{escape(json.dumps(item["requestOptions"], sort_keys=True))}</code></p><p><a href="{item["source"]}" download>Download the exact manuscript</a> · <a href="{item["optionsFile"]}" download>Download request options</a></p></article>')
    catalogue_rows = ''.join(f'<tr><th>{ENGINE_NAMES[engine]}</th><td>{value["counts"]["sharedDocuments"]}</td><td>{value["counts"]["sharedConditions"]}</td><td>{len(value["regressions"])}</td><td>{len(value["newPasses"])}</td><td>{value["counts"]["retainedDiagnosticConditions"]}</td></tr>' for engine, value in comparisons.items())
    focus_rows, overflow_rows = [], []
    for engine, families in focused.items():
        for kind, record in families.items():
            focus_rows.append(f'<tr><th>{ENGINE_NAMES[engine]} / {"ER cells" if kind == "er" else "Class, state and flowchart boxes"}</th><td>{record["comparisons"]}</td><td>{record["directControls"]}</td><td>{len(record["overflows"])}</td></tr>')
            for row in record["overflows"]:
                codes = ', '.join(d.get("code", "unknown") for d in row["diagnostics"]) or "none recorded"
                dimensions = row["dimensions"]
                overflow_rows.append(f'<tr><th>{ENGINE_NAMES[engine]} / {escape(row["case"])}</th><td>{"Fits" if row["beforeFits"] else "Exceeds"} → Exceeds</td><td>{dimensions["widthPt"]:.2f} × {dimensions["heightPt"]:.2f} pt</td><td>{escape(codes)}</td></tr>')
    proof_links = '<a href="proof-A4.pdf">A4 physical proof</a><a href="proof-A5.pdf">A5 physical proof</a>' if proofs else ''
    proof_description = ('Each eight-page PDF contains the four current drawings from both engines, printed by Chromium at 100% inside 15 mm margins. It is not a native WebKit print test.' if proofs else 'PDF proofs have not been generated for this report.')
    proof_record = '<a href="proofs.json">PDF dimensions and fonts</a> · ' if proofs else ''
    playground = escape(os.path.relpath(ROOT / "examples/browser.html", output))
    release_notes = escape(os.path.relpath(ROOT / "docs/releases/rc31.md", output))
    body = f'''<main><p class="eyebrow">Zugumi · {VERSION} · MIT</p><h1>Room inside the rules.</h1><p class="intro">RC31 adds measured cell clearance to supported branching ER tables and preserves a host's explicit padding request when plain class chains are reflowed. Existing healthy layouts remain protected controls.</p><nav class="actions"><a href="https://github.com/surimono-app/zugumi">Open the GitHub repository</a><a href="{playground}">Try the offline playground</a>{proof_links}<a href="{release_notes}">Release notes</a></nav><h2>Measured before and after</h2><p>All four manuscripts include RC30 and RC31 SVGs for A4, A5, Chromium and WebKit. Screen previews resize to the column; the measurements are physical points at the delivered SVG size. {proof_description}</p><p>ER clearance uses the SVG text bounding box, including its font box. Class measurements separately retain that box and Canvas actual glyph bounds. Both measure inward from the painted rule after subtracting half its stroke width. They are not interchangeable measurements; a positive ink result cannot conceal a text-box intrusion. Negative values indicate intrusion.</p>{''.join(cards)}<h2>Focused inspection and limits</h2><div class="scroll"><table><thead><tr><th>Browser / inspection</th><th>Before/after conditions</th><th>Direct controls</th><th>Current overflow conditions</th></tr></thead><tbody>{''.join(focus_rows)}</tbody></table></div><div class="limits"><p>Explicit padding can make a diagram taller than the page. The class-height-overflow control preserves its 10 pt inset and 9 pt text, returns the complete SVG, and reports paper.overflow. It must not be described as fitting simply because rendering succeeded.</p><p>ER chains, stacked layouts, fixed layouts and conservative refusal cases remain separate controls. The box audit also retains state and flowchart controls. Rounded-node checks use their rectangular content envelope; this is not an exhaustive curved-outline clearance proof.</p></div><details open><summary>All recorded overflow conditions</summary><div class="scroll"><table><thead><tr><th>Condition</th><th>RC30 → RC31</th><th>Current physical dimensions</th><th>Diagnostics</th></tr></thead><tbody>{''.join(overflow_rows) or '<tr><td colspan="4">No focused condition reports paper overflow.</td></tr>'}</tbody></table></div></details><h2>Catalogue comparison against RC30</h2><div class="scroll"><table><thead><tr><th>Browser</th><th>Unchanged manuscripts</th><th>Paper conditions</th><th>New regressions</th><th>New clean passes</th><th>Retained diagnostic conditions</th></tr></thead><tbody>{catalogue_rows}</tbody></table></div><p>The complete run contains 22 stages. The new padding inspections and catalogue comparisons use the exact final RC30 build. Inherited sequence, authored-heading and provider-error contracts separately use final RC29 to reproduce their original defects. Those older fixes are regression controls, not new RC31 improvements, and are not included in the catalogue improvement counts above.</p><p>Passing paper-fit and focused clearance checks do not prove that every possible collision is absent. Browser-generated digital proofs do not establish macOS WKWebView or physical-printer acceptance.</p><h2>Reproduce the results</h2><pre>bun install --frozen-lockfile
bun run check
bun run build
python tests/inspect_bundle.py
python scripts/package_runtime.py /tmp/zugumi-runtime.zip
python scripts/reproduce_rc31.py --previous-dist /path/to/rc30/dist \\
  --regression-dist /path/to/rc29/dist --runtime /tmp/zugumi-runtime.zip \\
  --output /tmp/zugumi-rc31-acceptance
python scripts/make_rc31_report.py --evidence /tmp/zugumi-rc31-acceptance \\
  --output /tmp/zugumi-rc31-review --pdf</pre><p><a href="{escape(evidence_relative)}/acceptance.json">Complete 22-stage browser run</a> · <a href="report.json">Selected drawings and frozen input hashes</a> · {proof_record}<a href="catalogue-comparison-chromium.json">Chromium catalogue</a> · <a href="catalogue-comparison-webkit.json">WebKit catalogue</a></p><p class="hash">Current core SHA-256<br><code>{escape(core)}</code></p><p class="footer">Original code: MIT. Bundled engines and fonts retain their own licenses. Japanese fonts are embedded in the selected drawings.</p></main>'''
    page = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zugumi RC31 — measured padding review</title><style>' + font_css(re.sub('<[^>]+>', '', body)) + STYLE + '</style>' + body + '</html>'
    (output / "index.html").write_text(page)


def proof_jobs(selected, paper):
    return [(engine, item, item["browsers"][engine][paper]["after"])
            for engine in ENGINES for item in selected]


def pdfs(output, core, selected):
    books = {}
    with browser_session(engine="chromium", strict=True) as (context, environment, network):
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        body_font = font_css(''.join(chr(c) for c in range(32, 127)) + '×·' + ''.join(item['title'] for item in selected))
        for paper in PAPERS:
            width, height = PAPER[paper]
            jobs, entries = proof_jobs(selected, paper), []
            with fitz.open() as book:
                for number, (engine, item, row) in enumerate(jobs, 1):
                    require(digest(output / row["file"]) == row["svgSHA256"], "Proof SVG changed after selection")
                    require(digest(output / item["source"]) == item["sourceSHA256"], "Proof manuscript changed after selection")
                    title = f'Zugumi RC31 · {ENGINE_NAMES[engine]} · {item["title"]}'
                    header = f'<header><span>{escape(title)}</span><span>{paper}</span></header>'
                    footer = f'<footer><span>{escape(metric(row))}</span><span>{number} / {len(jobs)}</span></footer>'
                    entry = dict(id=item["id"], drawingBrowser=engine, page=number, sourceSHA256=item["sourceSHA256"],
                                 svgSHA256=row["svgSHA256"], fits=row["fits"], diagnostics=row["diagnostics"],
                                 clearance=row["clearance"], drawingPrinted=row["fits"])
                    svg = (output / row["file"]).read_text()
                    if row["fits"]:
                        content = header + '<div class="art">' + svg + '</div>' + footer
                    else:
                        content = header + '<div class="diagnosis"><h1>Recorded paper overflow</h1><p>The complete SVG is available in the reader. It is not reduced or clipped into this proof page.</p><p>' + escape(metric(row)) + '</p><p>Diagnostics: ' + escape(', '.join(d.get('code', 'unknown') for d in row['diagnostics'])) + '</p></div>' + footer
                    page.set_content(print_document(paper, content, body_font))
                    page.evaluate("document.fonts.ready")
                    if row["fits"]:
                        size = page.locator('.art > svg').evaluate('e=>{const r=e.getBoundingClientRect(),p=e.closest("article").getBoundingClientRect();return {widthPt:r.width*.75,heightPt:r.height*.75,marginsMm:[r.left-p.left,r.top-p.top,p.right-r.right,p.bottom-r.bottom].map(v=>v*25.4/96)}}')
                        require(min(size["marginsMm"]) >= 14.95 and abs(size["widthPt"] - row["widthPt"]) < .05
                                and abs(size["heightPt"] - row["heightPt"]) < .05,
                                f'{engine} {paper} {item["id"]}: proof dimensions or margins differ')
                        entry.update(size)
                    with fitz.open(stream=page.pdf(prefer_css_page_size=True, print_background=True), filetype="pdf") as one:
                        require(len(one) == 1, "A selected condition produced multiple PDF pages")
                        one[0].set_mediabox(fitz.Rect(0, 0, width*72/25.4, height*72/25.4))
                        if row["fits"]:
                            region = fitz.Rect(15*72/25.4-.1, 15*72/25.4-.1, (width-15)*72/25.4+.1, (height-15)*72/25.4+.1)
                            spans = [span for block in one[0].get_text("dict", clip=region)["blocks"] if "lines" in block
                                     for line in block["lines"] for span in line["spans"] if span["text"].strip()]
                            require(bool(spans), "Printed drawing has no searchable text")
                            minimum = min(span["size"] for span in spans)
                            require(abs(minimum-row["minPt"]) < .3, "Printed type size differs from the measured SVG")
                            expected = ''.join(''.join(text.itertext()) for text in ET.fromstring(svg).iter(XML + "text"))
                            missing = Counter(c for c in expected if not c.isspace()) - Counter(c for c in one[0].get_text(clip=region) if not c.isspace())
                            require(not missing, "Printed drawing is missing source characters: " + str(dict(missing)))
                            entry["minPrintedTextPt"] = minimum
                        else:
                            require("Recorded paper overflow" in one[0].get_text(), "The overflow proof page lost its diagnostic")
                        book.insert_pdf(one)
                    entries.append(entry)
                book.set_metadata({"title": f"Zugumi RC31 {paper} physical proof", "author": "Zugumi",
                                   "subject": "Chromium print of Chromium and WebKit drawings; no physical printer acceptance"})
                target = output / f"proof-{paper}.pdf"
                book.save(target, deflate=True, garbage=4, no_new_id=True)
            font_rows = subprocess.check_output(["pdffonts", str(target)], text=True).splitlines()[2:]
            require(bool(font_rows) and all(re.search(r"yes\s+yes\s+yes\s+\d+\s+\d+\s*$", row) for row in font_rows),
                    "Proof fonts must be embedded subsets with Unicode maps")
            with fitz.open(target) as saved:
                require(len(saved) == len(entries) == len(selected)*len(ENGINES), "Proof page count differs")
                for index, sheet in enumerate(saved):
                    require(abs(sheet.rect.width-width*72/25.4) < .001 and abs(sheet.rect.height-height*72/25.4) < .001,
                            "Saved proof paper dimensions differ")
                    sheet.get_pixmap(matrix=fitz.Matrix(1.1, 1.1), alpha=False).save(output / f"proof-{paper}-{index+1}.png")
            books[paper] = dict(file=target.name, sha256=digest(target), pageCount=len(entries), pages=entries,
                                fonts=dict(embedded=True, subset=True, unicodeMaps=True, resources=font_rows))
        require(not network and not errors, "Unexpected network access or browser errors during proof generation")
    write_json(output / "proofs.json", dict(kind="rc31-physical-proof", printBrowser="chromium",
        drawingBrowsers=list(ENGINES), coreSHA256=core, passed=True, books=books, environment=environment,
        pageErrors=errors, externalRequests=network, physicalPrinterChecked=False, macOSWKWebViewChecked=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc31")
    parser.add_argument("--pdf", action="store_true")
    args = parser.parse_args()
    evidence, output = args.evidence.resolve(), args.output.resolve()
    core = digest(ROOT / "dist/zugumi.js")
    inputs = {}
    acceptance = load_acceptance(evidence, core, inputs)
    require(read(ROOT / "package.json")["version"] == VERSION, "Build RC31 before generating its report")
    comparisons = load_comparisons(evidence, core, inputs)
    records = focused_records(evidence, core, inputs)
    require(not any((output / name).exists() for name in ("report.json", "index.html", "proofs.json")),
            "Choose a new report destination; a previous review must not be overwritten")
    output.mkdir(parents=True, exist_ok=True)
    for engine in ENGINES:
        name = f"catalogue-comparison-{engine}.json"
        if evidence / name != output / name:
            shutil.copyfile(evidence / name, output / name)
    selected = selected_drawings(evidence, output, core, inputs, records)
    focused = focused_summary(records)
    if args.pdf:
        pdfs(output, core, selected)
        remember(output / "proofs.json", inputs)
    require(all(digest(ROOT / path) == checksum for path, checksum in inputs.items()),
            "Frozen evidence or source inputs changed during report generation")
    require(digest(ROOT / "dist/zugumi.js") == core, "The build changed during report generation")
    html(output, core, selected, comparisons, focused, os.path.relpath(evidence, output), proofs=args.pdf)
    write_json(output / "report.json", dict(kind="rc31-review", version=VERSION, coreSHA256=core,
        baselineVersion=BASELINE_VERSION, baselineCoreSHA256=RC30_CORE,
        regressionBaselineVersion=RC29_REGRESSION_VERSION, regressionCoreSHA256=RC29_REGRESSION_CORE,
        acceptanceSHA256=digest(evidence / "acceptance.json"), acceptedStageCount=len(acceptance["steps"]),
        inputsSHA256={name: checksum for name, checksum in inputs.items()
                     if name not in acceptance["inputSHA256"] or name in {
                         "package.json", "dist/zugumi.js", "dist/index.js", "scripts/make_rc31_report.py",
                     }},
        acceptanceInputCount=len(acceptance["inputSHA256"]),
        acceptanceInputsSHA256=sha256(json.dumps(acceptance["inputSHA256"], sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        inputVerificationNote="All locally addressable frozen source and build inputs were revalidated. Their full hash list remains in the acceptance receipt identified by acceptanceSHA256; it is not duplicated here.",
        generatorSHA256=digest(__file__), selected=selected,
        selectedSvgCount=len(selected)*len(ENGINES)*len(PAPERS)*2, focused=focused,
        proofPrintBrowser="chromium" if args.pdf else None,
        proofDrawingBrowsers=list(ENGINES) if args.pdf else [],
        summary={engine: dict(conditions=value["counts"]["sharedConditions"], regressions=len(value["regressions"]),
            newCleanPasses=len(value["newPasses"]), retainedDiagnosticConditions=value["counts"]["retainedDiagnosticConditions"])
                 for engine, value in comparisons.items()},
        physicalPrinterChecked=False, macOSWKWebViewChecked=False))
    print("Prepared", output / "index.html", flush=True)


if __name__ == "__main__":
    main()
