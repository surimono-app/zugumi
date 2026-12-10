"""Build the RC40 reader only from complete, frozen 86-stage acceptance.

Seven comparison families retain RC39; three incremental families use two exact
unaccepted RC40 checkpoints in addition to those retained tests. Representative
drawings keep their accepted physical dimensions, and optional proof books use
diagnostic pages for overflow. Focused exchange-one results cannot authorize a
release reader. This producer and its dependencies must exist before acceptance
freezes the source; adding or editing them afterwards requires a new full run.
"""

import argparse
from hashlib import sha256
from html import escape
from pathlib import Path
import re
import shutil

from browser_env import ROOT, write_json
from er_rank_width_receipts import rank_width_conditions
from er_plain_branch_receipts import plain_branch_conditions
from er_compound_branch_receipts import compound_branch_conditions
from er_staggered_branch_receipts import staggered_branch_conditions
from sequence_critical_activation_receipts import critical_activation_conditions
from make_rc28_report import font_css
from make_rc33_report import STYLE, digest, finite, require, within
from make_rc36_report import checked_json, embed_drawing, metric, validate_paper_fit
from rc40_feature_conditions import FEATURE_PRODUCERS, feature_conditions
from release_proofs import make_pdfs
import reproduce_rc40 as release
from verify_frozen_acceptance import verify_acceptance

VERSION = release.VERSION
BASELINE_VERSION = release.BASELINE_VERSION
BASELINE_CORE = release.BASELINE_CORE
ENGINES = release.ENGINES
PAPERS = ("A4", "A5")
EXPECTED_STAGE_COUNT = 86
REPORT_FAMILIES = (*FEATURE_PRODUCERS, "er-rank-width", "er-plain-branch-width",
                   "sequence-critical-activation-clearance", "er-compound-branch", "er-staggered-branch")
GENERATOR = "scripts/make_rc40_report.py"
GENERATOR_DEPENDENCIES = (
    "scripts/reproduce_rc40.py", "scripts/verify_frozen_acceptance.py",
    "scripts/rc40_feature_conditions.py", "scripts/er_rank_width_receipts.py",
    "scripts/er_plain_branch_receipts.py", "scripts/er_compound_branch_receipts.py",
    "scripts/er_staggered_branch_receipts.py", "scripts/er_layout_width_budget_receipts.py",
    "scripts/er_width_trial_receipts.py",
    "scripts/sequence_critical_activation_receipts.py", "scripts/release_proofs.py",
    "scripts/make_rc36_report.py", "scripts/make_rc33_report.py",
    "scripts/make_rc30_report.py", "scripts/make_rc28_report.py",
    "scripts/make_development_reader.py", "scripts/make_systems_fonts.py",
    "scripts/print_layout_specimens.py", "scripts/browser_env.py",
    "scripts/browser-lock.json", "comparison/font-data.js",
)
SPECS = (
    dict(id="er-comment-density", family="er-comment-density", case="reduced-{paper}",
         source="fixtures/rc31-er-cases/unbroken-name-control.mmd",
         title="Fewer comment rows reduce ER height",
         note="At scale 0.8, measured width allocation and vertical layout work together. Complete identifiers, source records, relationships, physical type and outer width are preserved; comment row counts and actual height are reported separately."),
    dict(id="same-row-self-calls", family="sequence-same-row-headings", case="sumikei-{paper}-0.75-auto",
         source="fixtures/rc37-sequence-self-cases/self-tight.mmd",
         title="Self calls clear aligned participant headings",
         note="At scale 0.75, an automatic two-row Japanese heading can release width for complete self-message words. All heading boxes share one top and height; their original bottoms, lifelines and event times remain fixed. The additional height stays within the page."),
    dict(id="ordinary-keyword-clearance", family="sequence-same-row-headings", case="benigara-{paper}-0.75-auto",
         source="fixtures/rc37-sequence-self-cases/self-tight.mmd",
         title="Reduced-scale keywords keep their existing participant rows",
         note="A naturally fitting A4 self-call drawing can clear its keyword without rewrapping participant headings, changing type, or moving events. The A5 case retains the existing aligned-heading repair. Both saved keyword gutters are measured in physical points."),
    dict(id="nested-keyword-tabs", family="sequence-nested-keyword-tabs", case="nested-four-sumikei-{paper}-auto",
         source="fixtures/rc40-sequence-tab-cases/nested-four.mmd",
         title="Nested keywords stay inside their own tabs",
         note="Measured keyword ink controls each supported frame tab. Source frame ownership, nested messages, activation geometry and diagram dimensions stay intact. Unsupported or newly colliding candidates retain the preceding drawing."),
    dict(id="joint-nested-triple", family="sequence-nested-keyword-tabs", case="nested-triple-control-sumikei-{paper}-auto",
         source="fixtures/rc40-sequence-tab-cases/nested-triple.mmd",
         title="A nested condition shares its header with the wider keyword tab",
         note="An eligible A4 header places its existing condition and paper background below the enlarged tab without moving the first nested frame, messages or outer dimensions. The A5 result retains any measured limitation; a protected or colliding request keeps its preceding drawing."),
    dict(id="joint-critical-narrow", family="sequence-nested-keyword-tabs", case="critical-narrow-control-sumikei-{paper}-auto",
         source="fixtures/sequence-caption-cases/seq-caption-critical-six.mmd",
         title="A narrow critical header keeps both its keyword and condition",
         note="The supported A4 header may place its complete condition within the available header. A bounded A5 repair moves the keyword tab and frame top clear of the unchanged activation and first marker while preserving the existing condition and paper background. Event coordinates, frame ownership and physical type remain fixed; saved geometry is checked for each paper."),
    dict(id="joint-nested-caption", family="sequence-nested-keyword-tabs", case="nested-caption-control-sumikei-{paper}-auto",
         source="fixtures/sequence-caption-cases/seq-caption-nested-six.mmd",
         title="An existing nested caption retains its source ownership",
         note="The accepted joint header placement keeps the original nested condition, its background and the surrounding frame structure. It may use only the measured room before the first event or nested frame; page fit and remaining contacts are reported for each paper."),
    dict(id="authored-lr-comments", family="er-comment-branch", case="lr-{paper}",
         source="fixtures/rc36-er-cases/unbroken-lr.mmd",
         title="Comment-bearing ER branches retain authored LR ranks",
         note="The bounded three-table branch can use stacked record rows when its authored LR layout otherwise exceeds A5. Whole identifiers, comment text, relationship ownership and type floors remain intact. The A4 default condition and protected explicit settings retain their established presentation."),
    dict(id="authored-lr-mixed-records", family="er-comment-branch", case="lr-mixed-rows-{paper}",
         source="fixtures/rc40-er-cases/lr-comment-mixed-rows.mmd",
         title="Optional ER comments keep their attribute ownership",
         note="A three-table LR branch may stack records even when only some attributes have comments. Empty comments remain empty, complete field text stays with its source record, and fixed or explicit-padding requests keep their existing layout."),
    dict(id="authored-lr-mixed-tables", family="er-comment-branch", case="lr-three-leaves-mixed-comments-{paper}",
         source="fixtures/rc40-er-cases/lr-comment-three-leaves-mixed-comments.mmd",
         title="A table without comments can share the bounded LR layout",
         note="A four-table branch may include a table with no comments. A small, bounded hub-padding trial can separate a newly close caption and route, while preserving LR ranks, physical type, all source records and the final page budget."),
    dict(id="authored-lr-limit", family="er-authored-width-limits", case="unbroken-chain-{paper}-auto-8",
         source="fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd",
         title="Unbroken LR identifiers retain a measured width limit",
         note="The sum of verified indivisible word widths exceeds the page under the retained nonoverlapping LR-rank model and type floor. This is a bound for that model, not a claim about every possible layout. An overflow remains visible and receives a diagnostic proof page."),
    dict(id="nonuniform-rank-width", family="er-rank-width", case="long-word-{paper}-auto-8",
         source="fixtures/rc33-er-cases/four-table-unbroken-control.mmd",
         title="Four LR tables share width according to their complete identifiers",
         note="A bounded four-table continuation can allocate nonuniform rank widths on A4 while preserving whole identifiers, authored LR order, physical type and saved cell gutters. The actual number of allocated tables is reported. An unchanged A5 overflow remains a measured result, not a general impossibility claim."),
    dict(id="nonuniform-rank-width-floor10", family="er-rank-width", case="long-word-{paper}-auto-10",
         source="fixtures/rc33-er-cases/four-table-unbroken-control.mmd",
         title="The same four-table allocation respects a 10 pt type floor",
         note="A4 width allocation also retains the requested 10 pt floor, complete source records, relationships and saved physical gutters. The A5 comparison keeps its overflow when that bounded allocation does not fit; the report does not substitute a smaller type size."),
    dict(id="plain-branch-rank-width", family="er-plain-branch-width", case="long-word-{paper}-auto-8",
         source="fixtures/rc32-er-cases/branch-unbroken-control.mmd",
         title="A three-table LR branch keeps its ordinary type on A4",
         note="Two authored LR ranks share width according to complete identifiers while retaining the original relationship corridor. The A4 automatic layout can keep its ordinary type by using more height. A5 and explicit or fixed requests retain their established presentation. This incremental comparison uses the identified unaccepted RC40 checkpoint."),
    dict(id="plain-branch-rank-width-floor10", family="er-plain-branch-width", case="long-word-{paper}-auto-10",
         source="fixtures/rc32-er-cases/branch-unbroken-control.mmd",
         title="The three-table allocation also respects a 10 pt floor",
         note="The A4 candidate must fit both paper dimensions at the requested 10 pt floor, with complete records, source-owned relationships and measured cell gutters. A5 retains its preceding result when this bounded allocation cannot fit. The preceding drawing comes from the identified RC40 checkpoint."),
    dict(id="critical-activation-clearance", family="sequence-critical-activation-clearance", case="critical-narrow-{paper}-auto",
         source="fixtures/sequence-caption-cases/seq-caption-critical-six.mmd",
         title="A critical frame can release room beside an unchanged activation",
         note="Eligible A4 and A5 critical frames use measured room beside the existing activation. The bounded A5 repair also lowers the keyword tab and frame top enough to clear the first message marker. The condition and its paper background remain unchanged, as do all events, participants, activation geometry, physical type, right boundary, dividers and frame bottom. Fixed and explicit-setting requests retain their preceding drawing; saved event contacts are reported separately."),
    dict(id="compound-key-branch", family="er-compound-branch", case="compound-{paper}-auto-8",
         source="fixtures/rc32-er-cases/branch-keys.mmd",
         title="Compound keys can spend height to keep ordinary type on A5",
         note="A source-owned three-table LR branch can stack its type and compound keys above each complete identifier after the ordinary column attempt refuses. A5 keeps ordinary approximately 9 pt body text, complete key roles, leaf order, marker geometry and measured gutters. A4 retains its preceding layout. The comparison uses the separate pre-A5 RC40 checkpoint."),
    dict(id="compound-key-branch-floor10", family="er-compound-branch", case="compound-{paper}-auto-10",
         source="fixtures/rc32-er-cases/branch-keys.mmd",
         title="The compound-key A5 layout retains a requested 10 pt floor",
         note="The same bounded fallback must fit both A5 dimensions at the separately requested 10 pt minimum. It preserves every source-owned field and relationship, and rejects insufficient room rather than reducing the type floor. A4, fixed layout and explicit settings retain their established behavior."),
    dict(id="staggered-plain-branch", family="er-staggered-branch", case="long-word-{paper}-auto-8",
         source="fixtures/rc32-er-cases/branch-unbroken-control.mmd",
         title="An explicit staggered LR policy can fit the long three-table branch on A5",
         note="The opt-in policy preserves source direction and the order of table centers, while placing complete tables in disjoint vertical bands. Side ports and source-owned markers remain intact; orthogonal routes use measured free space around the tables. The default separate-rank policy, fixed layout and explicit padding keep their preceding presentation. An 8 pt request retains the selected trial's actual approximately 9 pt body text."),
    dict(id="staggered-plain-branch-floor10", family="er-staggered-branch", case="long-word-{paper}-auto-10",
         source="fixtures/rc32-er-cases/branch-unbroken-control.mmd",
         title="The opt-in staggered branch retains a requested 10 pt floor",
         note="The bounded fallback also measures a smaller outer allowance and shorter straight marker legs when the ordinary margins do not fit. It must retain at least 2 pt of physical cell clearance and keep every painted marker, rule and label within the actual paper body. It never replaces the requested font floor with a smaller value; unsupported or unsafe trials restore their complete preceding SVG."),
)


def comparison_baseline(spec):
    role = release.FOCUSED_BASELINES.get(spec["family"], "previous")
    baseline = release.stage_baseline(role, "unused")
    label = ("RC40 pre-A5 checkpoint (unaccepted)" if role == release.PRE_A5_ROLE else
             "RC40 checkpoint (unaccepted)" if role == release.CHECKPOINT_ROLE else "RC39")
    return dict(label=label, **baseline)


def bind_report_source(receipt):
    """A later report edit cannot be presented as part of an older acceptance."""
    hashes = receipt.get("inputSHA256")
    require(isinstance(hashes, dict), "Frozen report inputs are missing")
    require(hashes.get(GENERATOR) == digest(__file__), "Report producer was not part of the accepted source")
    dependencies = {name: digest(ROOT / name) for name in GENERATOR_DEPENDENCIES}
    require(all(hashes.get(name) == checksum for name, checksum in dependencies.items()),
            "Shared report producers were not part of the accepted source")
    return dependencies


def accepted_report_inputs(evidence):
    receipt = verify_acceptance(evidence, release=release)
    require(len(receipt["steps"]) == EXPECTED_STAGE_COUNT,
            "The RC40 report requires all 86 accepted stages")
    require(isinstance(receipt.get("sourceCommit"), str)
            and re.fullmatch(r"[0-9a-f]{40}", receipt["sourceCommit"]),
            "The report requires the accepted source commit")
    families = {name for name, _ in release.NEW_FOCUSED_STAGES}
    require(families == set(REPORT_FAMILIES) == {spec["family"] for spec in SPECS},
            "The report does not cover all ten RC40 families")
    return receipt, bind_report_source(receipt)


def selected_request(spec, paper):
    special = {"er-rank-width": rank_width_conditions,
               "er-plain-branch-width": plain_branch_conditions,
               "er-compound-branch": compound_branch_conditions,
               "er-staggered-branch": staggered_branch_conditions,
               "sequence-critical-activation-clearance": critical_activation_conditions}
    conditions = special[spec["family"]]() if spec["family"] in special else feature_conditions(spec["family"])
    source, request = conditions[spec["case"].format(paper=paper)]
    require(source == spec["source"], "Selected report fixture differs from the required condition")
    return request


def selected_case(spec, paper, record):
    key = spec["case"].format(paper=paper)
    require(isinstance(record.get("cases"), dict) and key in record["cases"], "Selected report condition is missing")
    pair = record["cases"][key]
    source = (ROOT / spec["source"]).read_bytes()
    require(pair.get("request") == selected_request(spec, paper), "Selected request differs")
    require(isinstance(pair.get("source"), str) and pair["source"].encode() == source
            and pair.get("sourceSHA256") == sha256(source).hexdigest()
            and pair.get("sourceFile") == spec["source"], "Selected source differs")
    return pair


def saved_type_floors(row):
    live, saved = row.get("textFloors"), row.get("reopenedTextFloors")
    require(isinstance(live, list) and isinstance(saved, list) and len(live) == len(saved) > 0,
            "Saved ER type measurements are incomplete")
    roles = {"body": [], "heading": [], "relationship": []}
    for before, after in zip(live, saved):
        role = after.get("role")
        size = finite(after.get("fontPt"), "saved ER type", positive=True)
        require(role in roles and before.get("role") == role and before.get("text") == after.get("text")
                and abs(finite(before.get("fontPt"), "live ER type", positive=True) - size) <= .01,
                "Live and saved ER type differ")
        roles[role].append(size)
    require(all(roles.values()), "ER text roles are incomplete")
    minima = {role: min(values) for role, values in roles.items()}
    return min(minima.values()), minima


def saved_er_gutters(row):
    live, saved = row.get("padding"), row.get("reopenedPadding")
    require(isinstance(live, dict) and isinstance(saved, dict)
            and live.get("complete") is True and saved.get("complete") is True,
            "Live and saved ER padding audits are incomplete")
    groups = []
    for name in ("minimumClearancePt", "minimumTitleClearancePt"):
        values, original = saved.get(name), live.get(name)
        require(isinstance(values, dict) and isinstance(original, dict)
                and set(values) == set(original) == {"left", "right", "top", "bottom"},
                "ER gutter directions are incomplete")
        for side, value in values.items():
            require(abs(finite(value, "saved ER gutter") - finite(original[side], "live ER gutter")) <= .001,
                    "Live and saved ER gutters differ")
        groups.append(values)
    return dict(minimumVerticalClearancePt=min(group[side] for group in groups for side in ("top", "bottom")),
                minimumHorizontalClearancePt=min(group[side] for group in groups for side in ("left", "right")))


def selected_measurements(spec, row):
    family = spec["family"]
    if family.startswith("sequence-"):
        require(row.get("savedAudit", {}).get("complete") is True, "Saved sequence audit is incomplete")
        minimum = finite(row.get("minPaintPt"), "physical sequence type", positive=True)
        for name in ("messageInkContacts", "allCaptionContacts"):
            require(isinstance(row.get(name), list), "Sequence contacts are incomplete")
        measured = dict(messageInkContacts=len(row["messageInkContacts"]),
                        captionContacts=len(row["allCaptionContacts"]),
                        wordSplits=finite(row["savedAudit"].get("wordSplits"), "word splits"))
        if family == "sequence-same-row-headings":
            headings = row.get("reopenedHeadings")
            require(isinstance(headings, dict) and headings == row.get("headings")
                    and type(headings.get("applied")) is bool and headings.get("rows"),
                    "Saved participant headings are incomplete")
            measured.update(headingWrapped=headings["applied"],
                            maximumHeadingRows=max(len(item["lines"]) for item in headings["rows"]))
        inset = finite(row.get("savedBoxAudit", {}).get("fragmentTabInsetPt"), "saved tab inset")
        require(abs(inset - finite(row.get("fragmentTabInsetPt"), "live tab inset")) <= .01,
                "Live and saved keyword insets differ")
        measured["minimumTabInsetPt"] = inset
        if family == "sequence-critical-activation-clearance":
            contacts = row.get("tabEventContacts")
            require(isinstance(contacts, list) and contacts == row.get("reopenedTabEventContacts"),
                    "Live and saved critical-tab event contacts differ")
            measured["tabEventContacts"] = len(contacts)
        return minimum, measured
    minimum, roles = saved_type_floors(row)
    measured = dict(minimumTypeByRolePt=roles, sourceDirection=row["native"]["sourceDirection"],
                    selectedDirection=row["native"]["selectedDirection"])
    if family == "er-comment-density":
        measured.update(saved_er_gutters(row))
        comments = [cell for table in row["reopenedTables"]["tables"] for record in table["rows"]
                    for cell in record["cells"] if cell["kind"] == "attribute-comment"]
        require(comments and all(isinstance(cell.get("lines"), list) and cell["lines"] for cell in comments),
                "Saved ER comment rows are incomplete")
        measured["maximumCommentRows"] = max(len(cell["lines"]) for cell in comments)
    elif family == "er-comment-branch":
        saved = row.get("reopenedRecordGutters", {})
        gutter = finite(saved.get("minimumClearancePt"), "saved record gutter")
        require(abs(gutter - finite(row.get("recordGutters", {}).get("minimumClearancePt"), "live record gutter")) <= .01,
                "Live and saved record gutters differ")
        measured.update(minimumRecordClearancePt=gutter, commentBranchTables=row["commentBranchTableCount"])
    elif family == "er-rank-width":
        measured.update(saved_er_gutters(row))
        count, four = row.get("rankWidthCount"), row.get("fourTableCount")
        tables = row.get("reopenedTables", {}).get("tables")
        require(isinstance(tables, list) and len(tables) == 4
                and type(count) is int and count in (0, 4)
                and type(four) is int and count <= four <= len(tables),
                "Saved rank-width allocation counts are incomplete or inconsistent")
        measured.update(rankWidthTables=count, fourTableLayoutTables=four)
    elif family in ("er-plain-branch-width", "er-compound-branch"):
        measured.update(saved_er_gutters(row))
        count = row.get("plainBranchCount")
        tables = row.get("reopenedTables", {}).get("tables")
        require(isinstance(tables, list) and len(tables) == 3
                and type(count) is int and count in (0, 3),
                "Saved three-table allocation counts are incomplete or inconsistent")
        measured.update(rankWidthTables=count, plainBranchTables=count)
        if family == "er-compound-branch":
            measured["compoundKeyTables"] = count
    elif family == "er-staggered-branch":
        measured.update(saved_er_gutters(row))
        count = row.get("staggeredBranchCount")
        tables = row.get("reopenedTables", {}).get("tables")
        require(isinstance(tables, list) and len(tables) == 3
                and type(count) is int and count in (0, 3),
                "Saved staggered allocation counts are incomplete or inconsistent")
        measured.update(staggeredBranchTables=count)
    elif family == "er-authored-width-limits":
        constraint = row.get("widthConstraint", {})
        require(constraint.get("status") in ("exceeds-page", "not-proven") and isinstance(constraint.get("model"), str),
                "The retained width constraint is incomplete")
        lower = constraint.get("minimumIdentifierWidthPt")
        if lower is not None:
            finite(lower, "identifier width lower bound")
        available = finite(constraint.get("availableWidthPt"), "available width", positive=True)
        floor = finite(constraint.get("requestedFontFloorPt"), "requested font floor", positive=True)
        require(constraint["status"] != "exceeds-page" or lower is not None and lower > available,
                "A width-limit claim lacks a measured lower bound")
        measured["widthConstraint"] = dict(status=constraint["status"], model=constraint["model"],
            minimumIdentifierWidthPt=lower, availableWidthPt=available, requestedFontFloorPt=floor)
    else:
        raise ValueError("Unknown report measurement family: " + family)
    if family in ("er-rank-width", "er-plain-branch-width", "er-staggered-branch"):
        budgets = []
        for trial in row.get("native", {}).get("trials", []):
            budget = trial.get("erWidthBudget")
            if budget is None:
                continue
            require(budget.get("scope") == "refused-stacked-record-trial"
                    and budget.get("model") == "separate-horizontal-ranks" and budget.get("units") == "pt",
                    "Refused trial width scope differs")
            summary = {key: finite(budget.get(key), "refused width " + key, positive=True) for key in (
                "requestedMinFontSizePt", "measuredMinBodyPt", "availableWidthPt", "requiredWidthPt", "shortfallPt")}
            require(abs(summary["requiredWidthPt"] - summary["availableWidthPt"] - summary["shortfallPt"]) < .0002,
                    "Refused trial width total differs")
            budgets.append(dict(strategy=trial["strategy"], **summary))
        if budgets:
            measured["refusedWidthTrials"] = budgets
    return minimum, measured


def select_drawings(evidence, output):
    (output / "figures").mkdir()
    selected = []
    for spec in SPECS:
        raw_source = (ROOT / spec["source"]).read_bytes()
        source_file = "figures/" + spec["id"] + ".mmd"
        (output / source_file).write_bytes(raw_source)
        item = {**spec, "baseline": comparison_baseline(spec), "sourcePath": spec["source"], "source": source_file,
                "sourceSHA256": sha256(raw_source).hexdigest(), "browsers": {}}
        for engine in ENGINES:
            folder = evidence / spec["family"] / engine
            record = checked_json(folder / f'{spec["family"]}-{engine}.json')
            item["browsers"][engine] = {}
            for paper in PAPERS:
                pair = selected_case(spec, paper, record)
                item["browsers"][engine][paper] = {}
                for phase in ("before", "after"):
                    row = pair[phase]
                    require(row.get("sourcePreserved") is True, "Selected source was not preserved")
                    validate_paper_fit(row, paper)
                    raw_path = within(folder, row["svgFile"], "selected drawing")
                    require(digest(raw_path) == row["svgSHA256"], "Selected SVG bytes changed")
                    dimensions = {key: finite(row.get(key), key, positive=True) for key in ("widthPt", "heightPt")}
                    filename = f'figures/{spec["id"]}-{engine}-{paper}-{phase}.svg'
                    (output / filename).write_text(embed_drawing(raw_path.read_text(), dimensions))
                    minimum, measurements = selected_measurements(spec, row)
                    item["browsers"][engine][paper][phase] = dict(file=filename, svgSHA256=digest(output / filename),
                        rawSvgSHA256=row["svgSHA256"], fits=row["fits"], minPt=minimum,
                        diagnostics=row["diagnostics"], measurements=measurements, **dimensions)
        selected.append(item)
    return selected


def measurement_text(row):
    values = row["measurements"]
    if "messageInkContacts" in values:
        text = f'Message ink contacts {values["messageInkContacts"]}; caption contacts {values["captionContacts"]}; word splits {values["wordSplits"]}.'
        if "maximumHeadingRows" in values:
            text += f' Maximum participant heading rows {values["maximumHeadingRows"]}; aligned automatic wrapping {"applied" if values["headingWrapped"] else "not applied"}.'
        if "minimumTabInsetPt" in values:
            text += f' Keyword-tab inset {values["minimumTabInsetPt"]:.3f} pt.'
        if "tabEventContacts" in values:
            text += f' Keyword-tab/event contacts {values["tabEventContacts"]}.'
        return text
    roles = values["minimumTypeByRolePt"]
    text = f'Type: body {roles["body"]:.3f} pt, heading {roles["heading"]:.3f} pt, relationship {roles["relationship"]:.3f} pt. '
    for trial in values.get("refusedWidthTrials", []):
        text += (f'Refused separate-rank {trial["strategy"]} attempt: {trial["requiredWidthPt"]:.2f} pt required, '
                 f'{trial["availableWidthPt"]:.2f} pt available, {trial["shortfallPt"]:.2f} pt excess; '
                 f'measured body {trial["measuredMinBodyPt"]:.2f} pt, requested floor {trial["requestedMinFontSizePt"]:g} pt. ')
    if "staggeredBranchTables" in values:
        return text + (f'Explicit staggered allocation {values["staggeredBranchTables"]} tables; '
                       f'saved vertical gutter {values["minimumVerticalClearancePt"]:.3f} pt; '
                       f'saved horizontal gutter {values["minimumHorizontalClearancePt"]:.3f} pt.')
    if "rankWidthTables" in values:
        allocation = "Compound-key stacked allocation" if "compoundKeyTables" in values else "Rank-width allocation"
        return text + (f'{allocation} {values["rankWidthTables"]} tables; '
                       f'saved vertical gutter {values["minimumVerticalClearancePt"]:.3f} pt; '
                       f'saved horizontal gutter {values["minimumHorizontalClearancePt"]:.3f} pt.')
    if "maximumCommentRows" in values:
        return text + (f'Longest comment {values["maximumCommentRows"]} rows; vertical gutter {values["minimumVerticalClearancePt"]:.3f} pt; '
                       f'horizontal gutter {values["minimumHorizontalClearancePt"]:.3f} pt.')
    if "minimumRecordClearancePt" in values:
        return text + f'Record gutter {values["minimumRecordClearancePt"]:.3f} pt; transformed branch tables {values["commentBranchTables"]}.'
    bound = values["widthConstraint"]
    if bound["status"] != "exceeds-page":
        return text + 'No width impossibility has been established for this condition.'
    return text + (f'Identifier-width lower bound {bound["minimumIdentifierWidthPt"]:.2f} pt exceeds '
                   f'{bound["availableWidthPt"]:.2f} pt at a {bound["requestedFontFloorPt"]:g} pt floor under the retained LR-rank model.')


def table(headers, rows):
    heading = "".join("<th>" + escape(str(value)) + "</th>" for value in headers)
    body = "".join("<tr>" + "".join("<td>" + escape(str(value)) + "</td>" for value in row) + "</tr>" for row in rows)
    return '<div class="scroll" tabindex="0"><table><thead><tr>' + heading + "</tr></thead><tbody>" + body + "</tbody></table></div>"


def focused_summary(evidence):
    control_groups = ("directControls", "tabDirectControls", "ordinaryTabDirectControls", "fanoutDirectControls",
                      "mixedRowDirectControls", "mixedTableDirectControls", "jointDirectControls",
                      "directControlsCompact", "flowControls", "widthBudgetControls")
    return {engine: {family: dict(conditions=len(record["cases"]), directControls=sum(len(record.get(key, {})) for key in control_groups),
                                 receiptSHA256=digest(evidence / family / engine / f"{family}-{engine}.json"))
                    for family in REPORT_FAMILIES
                    for record in [checked_json(evidence / family / engine / f"{family}-{engine}.json")]}
            for engine in ENGINES}


def remaining_controls(evidence):
    rows = []
    for engine in ENGINES:
        for family in ("sequence-same-row-headings", "sequence-nested-keyword-tabs", "er-authored-width-limits",
                       "er-plain-branch-width", "sequence-critical-activation-clearance"):
            record = checked_json(evidence / family / engine / f"{family}-{engine}.json")
            for name, pair in record["cases"].items():
                request, row = pair["request"], pair["after"]
                if request.get("paperFit", request.get("fit")) != "auto" or request.get("appearance"):
                    continue
                if family == "sequence-same-row-headings" and row["messageInkContacts"]:
                    rows.append((engine.title(), name, f'{len(row["messageInkContacts"])} message-ink contacts'))
                elif family == "sequence-nested-keyword-tabs" and row["fragmentTabInsetPt"] < 0:
                    rows.append((engine.title(), name, f'Keyword inset {row["fragmentTabInsetPt"]:.3f} pt'))
                elif family == "er-authored-width-limits" and row["widthConstraint"]["status"] == "exceeds-page":
                    bound = row["widthConstraint"]
                    rows.append((engine.title(), name,
                                 f'LR identifier lower bound {bound["minimumIdentifierWidthPt"]:.2f} pt > {bound["availableWidthPt"]:.2f} pt'))
                elif family == "er-plain-branch-width" and row["fits"] is False:
                    limit = ("The bounded two-rank target retains its preceding overflow at the requested type floor"
                             if name in ("long-word-A5-auto-8", "long-word-A5-auto-10") else
                             "The protected drawing retains its preceding overflow; the new allocation was not selected")
                    rows.append((engine.title(), name, limit))
                elif family == "sequence-critical-activation-clearance" and row["tabEventContacts"]:
                    rows.append((engine.title(), name, f'{len(row["tabEventContacts"])} keyword-tab/event contacts'))
    return table(("Browser", "Condition", "Retained measured limit"), rows)


def make_reader(evidence, output, receipt, selected, focused, proofs):
    cards = []
    for item in selected:
        pairs = []
        checkpoint = item["baseline"].get("sourceCommit")
        baseline_note = (f'<p class="metric">Comparison baseline source: '
                         f'<a href="https://github.com/surimono-app/zugumi/commit/{checkpoint}">{checkpoint[:12]}</a>'
                         ' (unaccepted RC40 checkpoint).</p>' if checkpoint else "")
        for engine in ENGINES:
            for paper in ("A5", "A4"):
                panels = []
                for phase, label in (("before", item["baseline"]["label"]), ("after", "RC40")):
                    row = item["browsers"][engine][paper][phase]
                    codes = ", ".join(entry.get("code", "unknown") for entry in row["diagnostics"]) or "none"
                    panels.append(f'<section class="panel"><h4>{engine.title()} · {paper} / {label}</h4>'
                        f'<p class="metric">{escape(metric(row))}</p><p class="metric">{escape(measurement_text(row))}</p>'
                        f'<p class="metric">Diagnostics: {escape(codes)}</p><a class="art" href="{row["file"]}">'
                        f'<img loading="lazy" src="{row["file"]}" alt="{escape(item["title"])}: {label}, {engine}, {paper}"></a>'
                        f'<a class="view-full" href="{row["file"]}">Open full-size SVG</a></section>')
                pairs.append(f'<div class="comparison" data-engine="{engine}" data-paper="{paper}"><div class="pair">{"".join(panels)}</div></div>')
        cards.append(f'<article class="case" id="{item["id"]}"><h3>{escape(item["title"])}</h3>'
                     f'<p class="note">{escape(item["note"])}</p>{baseline_note}{"".join(pairs)}'
                     f'<p><a href="{item["source"]}" download>Download the exact manuscript</a></p></article>')
    comparisons = {engine: checked_json(evidence / f"catalogue-comparison-{engine}.json") for engine in ENGINES}
    catalogue = table(("Browser", "Manuscripts", "A4/A5 conditions", "Regressions", "New clean passes", "Retained diagnostics"),
        [(engine.title(), row["counts"]["sharedDocuments"], row["counts"]["sharedConditions"], len(row["regressions"]),
          len(row["newPasses"]), row["counts"]["retainedDiagnosticConditions"]) for engine, row in comparisons.items()])
    focus = table(("Browser", "Comparison family", "Conditions", "Direct controls"),
        [(engine.title(), family, row["conditions"], row["directControls"]) for engine, groups in focused.items() for family, row in groups.items()])
    source_url = "https://github.com/surimono-app/zugumi/blob/" + receipt["sourceCommit"]
    links = '<a href="proof-A4.pdf">A4 physical proof</a><a href="proof-A5.pdf">A5 physical proof</a>' if proofs else ""
    proof_note = (f"The PDF books contain {len(selected) * len(ENGINES)} pages per paper: {len(selected)} current specimens from each drawing engine, converted by Chromium at 100% with 15 mm margins. Overflow receives a diagnostic page."
                  if proofs else "PDF proof books were not requested for this report. Saved SVGs retain their accepted physical dimensions.")
    body = f'''<main><p class="eyebrow">Zugumi · {VERSION} · MIT</p>
<h1>Compact records and clearer sequences.<br>Preserved source and physical type.</h1>
<p class="intro">RC40 integrates ER comment width with vertical layout, clears reduced-scale self calls under aligned headings, places supported nested keywords and conditions within their existing headers, and fits bounded authored-LR branches. Comment-free three- and four-table LR layouts can use nonuniform rank widths while preserving complete identifiers and physical type. A compound-key branch can stack complete records to fit A5 at ordinary or requested type. A bounded critical frame can use room beside an unchanged activation and lower its tab and frame top clear of the first marker while keeping its condition, background and event positions fixed. An explicit staggered LR policy can fit the supported long three-table branch on A5 while preserving its body floor. Refused separate-rank attempts retain measured width explanations, and verified long-word width limits remain explicit. Every comparison is bound to complete frozen acceptance.</p>
<nav class="actions"><a href="https://github.com/surimono-app/zugumi">GitHub repository</a><a href="{source_url}/examples/browser.html">Browser example source</a>{links}<a href="{source_url}/docs/rc40-acceptance.md">Acceptance procedure</a></nav>
<h2>Measured before and after</h2><p>Screen previews fit their columns. Downloadable SVGs keep the accepted sizes. {proof_note}</p>
<form class="selectors" aria-label="Comparison view"><label>Paper <select id="paper"><option>A5</option><option>A4</option></select></label><label>Drawing engine <select id="engine"><option value="chromium">Chromium</option><option value="webkit">WebKit</option></select></label><span id="view-status" role="status" aria-live="polite"></span></form>
<noscript><p>JavaScript is disabled; all comparisons remain visible.</p></noscript>{''.join(cards)}
<h2>Ten focused comparison families</h2>{focus}
<p>Automatic, fixed and explicit-setting controls are distinct. Saved SVGs preserve complete identifiers, source ownership, marker paint and role-specific physical type. A refused candidate restores its input; passing an unchanged control is not counted as an improvement.</p>
<h2>The unchanged 360-manuscript catalogue</h2>{catalogue}
<p>The complete RC40 run contains {len(receipt['steps'])} stages: 66 retained stages and twenty new focused stages. The catalogue covers 1,440 browser/paper conditions. Seven new families and catalogue comparisons use RC39. Three incremental families additionally compare with two exact unaccepted RC40 checkpoints identified in each specimen; neither checkpoint replaces accepted release evidence. Inherited repairs retain their original RC29 through RC38 baselines.</p>
<h2>Remaining measured limits</h2>{remaining_controls(evidence)}
<p>A fitting page does not prove zero contacts. Negative keyword insets and reported width bounds remain visible. The LR width bound applies to nonoverlapping authored ranks, the measured font and the specified type floor; it does not declare a branched or different layout impossible. The complete catalogue retains its measured diagnostics.</p>
<p>Linux browser evidence and Chromium PDF conversion do not establish native macOS WKWebView or physical-printer acceptance.</p>
<h2>Reproduce and inspect</h2><p><a href="acceptance.json">Complete acceptance receipt</a> · <a href="report.json">Report identities</a> · <a href="catalogue-comparison-chromium.json">Chromium catalogue</a> · <a href="catalogue-comparison-webkit.json">WebKit catalogue</a></p>
<p>The source and procedure links identify the accepted commit. The copied acceptance receipt records the full evidence inventory, which remains a separate reproducibility artifact. Run <code>scripts/reproduce_rc40.py</code> from that source checkout to repeat acceptance.</p>
<p class="hash">Current core SHA-256<br><code>{receipt['coreSHA256']}</code></p><p class="footer">Original code: MIT. Bundled engines and Japanese fonts retain their notices and corresponding sources.</p></main>'''
    style = STYLE + '.selectors{display:flex;flex-wrap:wrap;gap:20px;align-items:center;padding:16px;background:#e8eee8;border-radius:8px}.selectors select{font:inherit;padding:8px;border:1px solid #829c91;border-radius:4px;background:white}.selectors label{display:flex;gap:10px;align-items:center}[hidden]{display:none!important}h2{margin-top:36px}.panel{min-width:0}'
    script = "const paper=document.getElementById('paper'),engine=document.getElementById('engine');function choose(){document.querySelectorAll('.comparison').forEach(e=>{e.hidden=e.dataset.paper!==paper.value||e.dataset.engine!==engine.value});document.getElementById('view-status').textContent=paper.value+' / '+engine.selectedOptions[0].text;}paper.addEventListener('change',choose);engine.addEventListener('change',choose);choose();"
    (output / "index.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zugumi RC40 - compact ER comments and aligned sequence layouts</title><style>'
        + font_css(re.sub('<[^>]+>', '', body)) + style + '</style>' + body + '<script>' + script + '</script></html>')
    return comparisons


def build_report(evidence, output, *, with_pdf=False):
    require(not output.exists() and not output.is_symlink(), "Choose a fresh report directory")
    evidence, output = evidence.absolute(), output.resolve()
    require(not output.is_relative_to(ROOT), "Choose a report directory outside the source checkout")
    require(not output.is_relative_to(evidence.resolve()), "Choose a report directory outside the frozen evidence")
    receipt, dependencies = accepted_report_inputs(evidence)
    acceptance_hash = digest(evidence / "acceptance.json")
    output.mkdir(parents=True)
    selected = select_drawings(evidence, output)
    focused = focused_summary(evidence)
    shutil.copyfile(evidence / "acceptance.json", output / "acceptance.json")
    for engine in ENGINES:
        name = f"catalogue-comparison-{engine}.json"
        shutil.copyfile(evidence / name, output / name)
    books = make_pdfs(output, selected, receipt["coreSHA256"], release_name="rc40", version=VERSION) if with_pdf else {}
    comparisons = make_reader(evidence, output, receipt, selected, focused, bool(books))
    accepted_report_inputs(evidence)
    require(digest(evidence / "acceptance.json") == acceptance_hash, "Acceptance receipt changed during report generation")
    require(digest(output / "acceptance.json") == acceptance_hash, "Copied acceptance receipt differs")
    files = {path.relative_to(output).as_posix(): digest(path) for path in sorted(output.rglob("*")) if path.is_file()}
    report = dict(kind="rc40-review", version=VERSION, coreSHA256=receipt["coreSHA256"], sourceCommit=receipt["sourceCommit"],
        baselineVersion=BASELINE_VERSION, baselineCoreSHA256=BASELINE_CORE,
        additionalBaselines=release.ADDITIONAL_BASELINES,
        completeAcceptance=True, acceptedStageCount=len(receipt["steps"]), acceptanceSHA256=acceptance_hash,
        generatorSHA256=digest(__file__), generatorDependencies=dependencies, selected=selected, focused=focused,
        filesSHA256=files, proofs=books, physicalPrinterChecked=False, macOSWKWebViewChecked=False,
        summary={engine: dict(conditions=row["counts"]["sharedConditions"], regressions=len(row["regressions"]),
                             newCleanPasses=len(row["newPasses"]), retainedDiagnosticConditions=row["counts"]["retainedDiagnosticConditions"])
                 for engine, row in comparisons.items()})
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
