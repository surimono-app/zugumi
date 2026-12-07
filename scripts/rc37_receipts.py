"""Bind RC37 layout comparisons to their exact source and saved SVG bytes.

The preceding receipt validator retains every historical contract. New feature
records additionally identify each original manuscript and both saved drawings;
an empty or partially saved comparison cannot become complete acceptance.
"""

from hashlib import sha256
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from package_oss_handoff import safe_name
from rc36_receipts import validate_stage_receipt as validate_retained_receipt
from reproduce_rc28 import digest


FEATURE_PRODUCERS = {
    "sequence-self-label-clearance": "tests/inspect_sequence_self_label_clearance.py",
    "er-single-table-width": "tests/inspect_er_single_table_width.py",
    "svg-language-context": "tests/inspect_svg_language_context.py",
}
MINIMUM_CASES = {"sequence-self-label-clearance": 36, "er-single-table-width": 42,
                 "svg-language-context": 2}
LANGUAGE_CONTROLS = {"html-ja", "body-ja-JP", "body-empty", "root-en", "root-empty",
                     "root-xml", "root-xml-precedence", "nested-lang", "nested-xml",
                     "body-xml", "literal-xml-ignored", "unspecified"}
SELF_CONTROLS = {name + "-" + paper for name in (
    "available", "idempotent", "source-mismatch", "actor-alias", "frame-identity", "root-transform",
    "actor-transform", "unknown-curve", "unknown-marker", "activation-owner", "actor-box-overflow",
    "oversized-caption-patch", "invalid-paper-width", "measurement-failure", "late-measurement-failure",
    "write-failure") for paper in ("A4", "A5")}
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
SVG_NS = "{http://www.w3.org/2000/svg}"


def feature_conditions(family, identities):
    """Declare the complete source/request matrix independently of its receipt."""
    cases = {}
    if family == "sequence-self-label-clearance":
        theme_file = "fixtures/themes/shiokaze.json"
        raw = (Path(__file__).resolve().parents[1] / theme_file).read_bytes()
        if sha256(raw).hexdigest() != identities.get(theme_file):
            raise ValueError("The frozen custom-theme fixture differs")
        custom_theme = json.loads(raw)
        for name in ("self-tight", "self-markers", "self-authored-frame", "self-authored-message-control"):
            source = f"fixtures/rc37-sequence-self-cases/{name}.mmd"
            for paper in ("A4", "A5"):
                for suffix, fit, appearance in (("auto", "auto", None), ("fixed", "fixed", None),
                                                ("padding", "auto", {"paddingPt": 8})):
                    cases[f"{name}-{paper}-{suffix}"] = (source,
                        dict(paper=paper, paperFit=fit, theme="sumikei", plannedScale=1, appearance=appearance))
        source = "fixtures/rc37-sequence-self-cases/self-tight.mmd"
        for name, theme in (("benigara", "benigara"), ("shiokaze", custom_theme)):
            for paper in ("A4", "A5"):
                for fit in ("auto", "fixed"):
                    cases[f"self-tight-theme-{name}-{paper}-{fit}"] = (source,
                        dict(paper=paper, paperFit=fit, theme=theme, plannedScale=1, appearance=None))
        for scale, suffix in ((.75, "075"), (1.25, "125")):
            for fit in ("auto", "fixed"):
                cases[f"self-tight-scale-{suffix}-A5-{fit}"] = (source,
                    dict(paper="A5", paperFit=fit, theme="sumikei", plannedScale=scale, appearance=None))
    elif family == "er-single-table-width":
        sources = {name: f"fixtures/rc37-er-single-table-cases/{name}.mmd" for name in
                   ("audit-table", "event-log", "authored-rows", "two-tables", "no-comments", "long-identifier")}
        sources.update({"unbroken-name": "fixtures/rc31-er-cases/unbroken-name-control.mmd",
                        "unbroken-reference": "fixtures/rc36-er-cases/unbroken-reference-tb.mmd"})
        for name, source in sources.items():
            for paper in ("A4", "A5"):
                for fit in ("auto", "fixed"):
                    cases[f"{name}-{paper}-{fit}"] = (source,
                        dict(paper=paper, fit=fit, orientation="auto" if name == "unbroken-name" else "preserve"))
        extras = {
            "padding": {"appearance": {"paddingPt": 12}},
            "required-padding": {"theme": {"schemaVersion": 1, "id": "er-single-table-padding", "version": "1",
                                           "sizes": {"paddingPt": 12}, "requiredProperties": ["sizes.paddingPt"]}},
            "font-floor": {"minFontSizePt": 10}, "scale-08": {"plannedScale": .8}, "scale-12": {"plannedScale": 1.2},
            "benigara": {"themeName": "benigara"},
            "custom-theme": {"theme": {"schemaVersion": 1, "id": "er-single-table-colors", "version": "1",
                                       "colors": {"paper": "#f5f0e8", "ink": "#263849", "rule": "#536577"}}},
            "strict-proof": {"mode": "proof"}, "candidate-render-failure": {"failCandidate": "render"},
            "candidate-measure-failure": {"failCandidate": "measurement"}}
        for suffix, extra in extras.items():
            cases["audit-table-A5-" + suffix] = (sources["audit-table"],
                dict(paper="A5", fit="auto", orientation="preserve", **extra))
    elif family == "svg-language-context":
        cases = {paper: ("fixtures/rc37-er-single-table-cases/audit-table.mmd",
                        dict(paper=paper, theme="benigara", paperFit="auto")) for paper in ("A4", "A5")}
    return cases


def language_contexts():
    return {
        "html-ja": dict(html="ja", expected="ja"),
        "body-ja-JP": dict(html="en", body="ja-JP", expected="ja-JP"),
        "body-empty": dict(html="ja", body="", expected=""),
        "root-en": dict(html="ja", attributes='lang="en"', expected="en"),
        "root-empty": dict(html="ja", attributes='lang=""', expected=""),
        "root-xml": dict(html="en", attributes='xml:lang="ja"', expectedXml="ja", expected=None),
        "root-xml-precedence": dict(html="en", attributes='lang="en" xml:lang="ja"', expected="en", expectedXml="ja"),
        "nested-lang": dict(html="ja", child='lang="en"', expected="ja"),
        "nested-xml": dict(html="en", child='xml:lang="ja"', expected="en"),
        "body-xml": dict(html="en", bodyXml="ja", expected="ja"),
        "literal-xml-ignored": dict(html="ja", literalXml="en", expected="ja"),
        "unspecified": dict(html=None, expected=None),
    }


def same_json(left, right):
    # Python considers True == 1; a request must keep its declared JSON types.
    return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(right, sort_keys=True, allow_nan=False)


def read_language_svg(path, require):
    try:
        root = ET.fromstring(path.read_bytes())
    except ET.ParseError as error:
        raise ValueError("Saved language SVG is malformed") from error
    require(root.tag == SVG_NS + "svg", "Saved language document is not an SVG")
    return root, list(root.iter(SVG_NS + "text"))


def metrics_agree(live, reopened, require):
    require(isinstance(live, list) and live and isinstance(reopened, list) and len(live) == len(reopened),
            "Saved language measurements are incomplete")
    for row in [*live, *reopened]:
        require(isinstance(row, dict) and isinstance(row.get("text"), str)
                and all(type(row.get(key)) in (int, float) and math.isfinite(row[key]) for key in ("x", "y", "width", "height"))
                and row["width"] >= 0 and row["height"] >= 0,
                "Language measurements must have finite geometry and exact text")
    require([row["text"] for row in live] == [row["text"] for row in reopened],
            "Reopened language text differs")
    return all(abs(a[key] - b[key]) <= .002 for a, b in zip(live, reopened) for key in ("x", "y", "width", "height"))


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    validate_retained_receipt(stage, output, identities, baseline, version, lock)
    family, _engine = stage.name.rsplit("-", 1)
    if family not in FEATURE_PRODUCERS:
        return
    data = json.loads((output / stage.artifact).read_text())

    def require(condition, message):
        if not condition:
            raise ValueError(stage.name + ": " + message)

    producer = FEATURE_PRODUCERS[family]
    require(producer in identities and data.get("producerSHA256") == identities[producer],
            "Feature producer differs from the frozen source")
    require(data.get("developmentOnly") is not True and data.get("targetOnly") is not True,
            "A focused development run is incomplete")
    expected_conditions = feature_conditions(family, identities)
    cases = data.get("cases")
    require(isinstance(cases, dict) and set(cases) == set(expected_conditions)
            and len(cases) == MINIMUM_CASES[family],
            "Feature conditions are missing or incomplete")
    papers = set()
    saved_paths = set()
    folder = (output / stage.artifact).parent

    def saved_svg(filename, checksum):
        require(isinstance(filename, str), "Saved feature SVG is missing")
        safe_name(filename)
        require(filename not in saved_paths, "Feature conditions reuse a saved SVG path")
        saved_paths.add(filename)
        saved = folder / filename
        require(saved.is_file() and not saved.is_symlink()
                and all(not p.is_symlink() for p in saved.parents if p != folder and p.is_relative_to(folder))
                and digest(saved) == checksum, "Saved feature SVG differs from its record")
        return saved

    if family == "sequence-self-label-clearance":
        controls = data.get("directControls")
        require(isinstance(controls, dict) and set(controls) == SELF_CONTROLS,
                "Self-message transaction controls are incomplete")
        for name, row in controls.items():
            require(isinstance(row, dict) and row.get("passed") is True,
                    "Self-message transaction control failed")
            kind, paper = name.rsplit("-", 1)
            require(row.get("kind") == kind, "Self-message control kind differs")
            expected_source = cases[f"self-tight-{paper}-auto"].get("source")
            require(isinstance(expected_source, str), "Self-message control source is missing")
            if kind == "source-mismatch":
                expected_source = expected_source.replace("InventoryTransactionReady", "DifferentTransactionReady")
            elif kind == "actor-alias":
                expected_source = expected_source.replace("受付窓口", "別の窓口")
            require(row.get("source") == expected_source
                    and row.get("sourceSHA256") == sha256(expected_source.encode()).hexdigest(),
                    "Self-message control source differs")
            require(row.get("applied") is (kind == "available")
                    and row.get("unchanged") is (kind != "available"),
                    "Self-message control did not reach its expected decision")
            require(all(type(row.get(field)) is int and row[field] >= 0 for field in ("trips", "writes")),
                    "Self-message fault counters are missing")
            if kind in ("available", "idempotent"):
                audit = row.get("audit")
                require(isinstance(audit, dict) and isinstance(audit.get("signature"), str)
                        and audit.get("contacts") == [], "Self-message positive control did not clear its ink")
            if kind == "idempotent":
                require(row.get("firstApplied") is True, "Self-message idempotence setup did not apply")
            if "failure" in kind:
                require(row["trips"] > 0, "Self-message control did not reach its fault")
            if kind in ("available", "late-measurement-failure", "write-failure"):
                require(row["writes"] > 0, "Self-message control did not reach a drawing write")
            for phase in ("before", "after"):
                saved_svg(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
            require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"],
                    "Self-message rollback differs from its saved drawings")
    if family == "svg-language-context":
        probe = "tests/browser_svg_language_context.ts"
        require(probe in identities and data.get("probeSHA256") == identities[probe],
                "Language probe differs from the frozen source")
        controls = data.get("controls")
        require(isinstance(controls, dict) and set(controls) == LANGUAGE_CONTROLS,
                "Language inheritance controls are incomplete")
        for name, row in controls.items():
            require(isinstance(row, dict) and row.get("passed") is True,
                    "Language inheritance control failed")
            path = saved_svg(row.get("svgFile"), row.get("svgSHA256"))
            spec = language_contexts()[name]
            require(same_json(row.get("context"), spec), "Language control context differs")
            root, texts = read_language_svg(path, require)
            expected_language = (spec["expected"], spec.get("expectedXml"))
            require((root.get("lang"), root.get(XML_LANG)) == expected_language,
                    "Saved language control declaration differs")
            live, reopened = row.get("live"), row.get("reopened")
            require(isinstance(live, dict) and isinstance(reopened, dict), "Language control observations are missing")
            require(metrics_agree(live.get("texts"), reopened.get("texts"), require),
                    "Language control metrics changed after reopening")
            child = ET.fromstring("<text " + spec.get("child", "") + "/>")
            declarations = [(None, None), (child.get("lang"), child.get(XML_LANG))]
            require(len(texts) == 2 and ["".join(text.itertext()) for text in texts] == [item["text"] for item in live["texts"]],
                    "Saved language control text differs")
            require([(text.get("lang"), text.get(XML_LANG)) for text in texts] == declarations,
                    "Saved child language declaration differs")
            for observation in (live, reopened):
                require("language" in observation and "xmlLanguage" in observation
                        and (observation["language"], observation["xmlLanguage"]) == expected_language,
                        "Language control observation differs from its actual SVG")
                require(all("language" in item and "xmlLanguage" in item for item in observation["texts"])
                        and [(item["language"], item["xmlLanguage"]) for item in observation["texts"]] == declarations,
                        "Observed child language differs from its actual SVG")
    for name, pair in cases.items():
        require(isinstance(pair, dict), "Feature condition must be an object: " + name)
        source, source_file = pair.get("source"), pair.get("sourceFile")
        require(isinstance(source, str) and isinstance(source_file, str)
                and source_file.startswith("fixtures/") and source_file in identities,
                "Feature source must identify a frozen fixture")
        require(sha256(source.encode()).hexdigest() == pair.get("sourceSHA256") == identities[source_file],
                "Feature source differs from its frozen fixture")
        request = pair.get("request")
        expected_source, expected_request = expected_conditions[name]
        require(source_file == expected_source and isinstance(request, dict) and same_json(request, expected_request),
                "Feature fixture or request differs from its named condition")
        papers.add(request["paper"])
        for phase in ("before", "after"):
            row = pair.get(phase)
            require(isinstance(row, dict) and row.get("sourcePreserved") is True,
                    "Feature rendering is incomplete")
            path = saved_svg(row.get("svgFile"), row.get("svgSHA256"))
            if family == "svg-language-context":
                agrees = metrics_agree(row.get("live"), row.get("reopened"), require)
                root, texts = read_language_svg(path, require)
                require("language" in row and row["language"] == root.get("lang")
                        and root.get(XML_LANG) is None and row.get("metricsMatch") is agrees,
                        "Saved language differs from its measured declaration")
                require(["".join(text.itertext()) for text in texts] == [item["text"] for item in row["live"]],
                        "Language measurements refer to different saved text")
                if phase == "after":
                    require(agrees and row["language"] == "ja",
                            "Standalone SVG lost the measured language")
                else:
                    require(not agrees and row["language"] is None,
                            "The language baseline did not reproduce its standalone measurement defect")
                continue
            require(isinstance(row.get("fits"), bool), "Feature rendering is incomplete")
            for field in ("widthPt", "heightPt"):
                value = row.get(field)
                require(type(value) in (int, float) and math.isfinite(value) and value > 0,
                        "Feature dimensions must be finite and positive")
    require(papers == {"A4", "A5"}, "Both paper sizes must receive feature acceptance")
