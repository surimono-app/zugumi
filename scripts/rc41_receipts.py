"""Bind RC41 focus and checkpoint evidence without weakening inherited gates."""

from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from frozen_acceptance_resume import checksum, plain_path
from reproduce_rc34 import Stage
from rc35_receipts import validate_stage_receipt as validate_generic
from rc37_receipts import same_json
from rc40_receipts import validate_stage_receipt as validate_retained


def validate_catalogue_comparison(stage, output, identities, baseline, version, lock):
    """Recompute both comparisons from the pinned records and one saved current catalogue."""
    import reproduce_rc41 as release

    family, engine = stage.name.rsplit("-", 1)
    checkpoint = family == "rc40-catalogue-comparison"
    core = identities["dist/zugumi.js"]
    role = release.FROZEN_ROLE if checkpoint else "previous"
    if stage.baseline != role or baseline != release.stage_baseline(role, core):
        raise ValueError("RC40 catalogue must remain an unaccepted checkpoint" if checkpoint
                         else "RC39 catalogue must remain the accepted baseline")
    key = ("rc40Catalogue-" if checkpoint else "catalogueBaseline-") + engine
    pinned = (release.FROZEN_CATALOGUE_SHA256 if checkpoint else release.CATALOGUE_SHA256)[engine]
    if checkpoint:
        projected = {**identities, "catalogueBaseline-" + engine: identities[key]}
        validate_generic(Stage("catalogue-comparison-" + engine, stage.command, stage.artifact, stage.baseline),
                         output, projected, baseline, version, lock)
    else:
        validate_retained(stage, output, identities, baseline, version, lock)

    reread_catalogue(stage, output, identities, baseline, version, key, pinned)


def reread_catalogue(stage, output, identities, baseline, version, key, pinned):
    """Recompute the exact frozen comparison from the two saved input records."""
    from compare_catalogues import compare_catalogues
    _, engine = stage.name.rsplit("-", 1)
    core = identities["dist/zugumi.js"]
    # Honor --previous-catalogue-dir at execution; the independent reader
    # reconstructs the same plan with the checked-in copy of those exact bytes.
    before = Path(stage.command[stage.command.index("--before") + 1]).read_bytes()
    if identities[key] != pinned or sha256(before).hexdigest() != pinned:
        raise ValueError(stage.name + ": pinned catalogue bytes changed")
    after_path = Path(stage.command[stage.command.index("--after") + 1])
    if after_path != output / f"development-{engine}.json":
        raise ValueError(stage.name + ": current catalogue path differs from the shared drawing record")
    after = after_path.read_bytes()
    candidate = json.loads(after)
    if not isinstance(candidate, dict) or any(candidate.get(flag, False) is not False
                                               for flag in ("partial", "targetOnly", "developmentOnly")):
        raise ValueError(stage.name + ": a partial catalogue cannot receive acceptance")
    expected = compare_catalogues(json.loads(before), candidate,
        before_version=baseline["version"], after_version=version,
        before_core=baseline["coreSHA256"], after_core=core)
    expected["recordSHA256"] = {"before": pinned, "after": sha256(after).hexdigest()}
    observed = json.loads((output / stage.artifact).read_text())
    if not same_json(observed, expected):
        raise ValueError(stage.name + ": catalogue comparison differs from an independent re-read")
    # The general comparator permits added IDs; this frozen plan does not.
    required = dict(beforeDocuments=360, afterDocuments=360, sharedDocuments=360, sharedConditions=720)
    if not required.items() <= expected["counts"].items():
        raise ValueError(stage.name + ": expected exactly 360 manuscripts and 720 shared conditions")


def validate_catalogue_artwork(stage, output):
    """Bind each primary successful proof to its owned, saved print SVG."""
    _, engine = stage.name.rsplit("-", 1)

    def require(condition, message):
        if not condition:
            raise ValueError(stage.name + ": " + message)

    directory = output / f"development-svg-{engine}"
    require(stage.command.count("--artwork") == 1, "the full catalogue needs an artwork directory")
    index = stage.command.index("--artwork") + 1
    require(index < len(stage.command) and Path(stage.command[index]) == directory,
            "the artwork directory differs from the full catalogue plan")
    plain_path(directory, exists=True, directory=True)
    require(stage.artifact == f"development-{engine}.json", "the catalogue receipt path differs from the plan")
    record = json.loads(plain_path(output / stage.artifact, exists=True).read_bytes())
    require(record.get("mode") == "proof", "the primary catalogue must be a proof, not a view")

    expected = set()
    for case in record["cases"]:
        require(isinstance(case, dict), "invalid catalogue case")
        identifier, papers = case.get("id"), case.get("papers")
        require(isinstance(identifier, str) and identifier
                and not any(character in identifier for character in ("/", "\\", "\0"))
                and isinstance(papers, dict) and set(papers) == {"A4", "A5"}, "invalid A4/A5 catalogue case")
        for paper, row in papers.items():
            require(isinstance(row, dict) and type(row.get("ok")) is bool,
                    f"{identifier}/{paper}: missing primary drawing status")
            # Refusals have no primary SVG. An optional view-mode overflow
            # measurement is a different observation and is not written to disk.
            if not row["ok"]:
                continue
            require(row.get("engine") == "print", f"{identifier}/{paper}: primary drawing must use the print engine")
            filename = f"{identifier}-{paper}.svg"
            require(row.get("svgFile") == filename and checksum(row.get("svgSHA256")) and filename not in expected,
                    f"{identifier}/{paper}: primary SVG identity differs from the artwork plan")
            expected.add(filename)
            data = plain_path(directory / filename, exists=True).read_bytes()
            require(sha256(data).hexdigest() == row["svgSHA256"], f"{filename}: primary SVG bytes differ from receipt")
            try:
                root = ET.fromstring(data)
            except ET.ParseError as error:
                raise ValueError(f"{stage.name}: {filename} is not a static SVG") from error
            require(root.tag == "{http://www.w3.org/2000/svg}svg"
                    and not any(node.tag.rsplit("}", 1)[-1] in {"foreignObject", "script", "parsererror"}
                                for node in root.iter()),
                    f"{filename} is not a static SVG")

    observed = {path.name for path in directory.iterdir()}
    require(bool(expected) and observed == expected, "the primary SVG inventory differs from successful proof rows")


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    family = stage.name.rsplit("-", 1)[0]
    if family == "er-staggered-continuation":
        from er_staggered_continuation_receipts import validate_continuation_stage
        validate_generic(stage, output, identities, baseline, version, lock)
        validate_continuation_stage(stage, output, identities)
        return
    if family in ("catalogue-comparison", "rc40-catalogue-comparison"):
        validate_catalogue_comparison(stage, output, identities, baseline, version, lock)
        return
    validate_retained(stage, output, identities, baseline, version, lock)
    if family == "catalogue":
        validate_catalogue_artwork(stage, output)
    if family == "timeline-title-clearance":
        from timeline_portable_receipts import validate_portable_stage
        validate_portable_stage(stage, output, identities)
