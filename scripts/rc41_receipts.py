"""Bind RC41 focus and checkpoint evidence without weakening inherited gates."""

from hashlib import sha256
import json
from pathlib import Path

from reproduce_rc34 import Stage
from rc35_receipts import validate_stage_receipt as validate_generic
from rc37_receipts import same_json
from rc40_receipts import validate_stage_receipt as validate_retained


def validate_catalogue_comparison(stage, output, identities, baseline, version, lock):
    """Recompute both comparisons from the pinned records and one saved current catalogue."""
    from compare_catalogues import compare_catalogues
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
