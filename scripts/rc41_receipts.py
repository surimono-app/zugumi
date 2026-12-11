"""Bind RC41 focus and checkpoint evidence without weakening inherited gates."""

import json

from reproduce_rc28 import ROOT, digest
from reproduce_rc34 import Stage
from rc35_receipts import validate_stage_receipt as validate_generic
from rc40_receipts import validate_stage_receipt as validate_retained


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    family, engine = stage.name.rsplit("-", 1)
    if family == "er-staggered-continuation":
        from er_staggered_continuation_receipts import validate_continuation_stage
        validate_generic(stage, output, identities, baseline, version, lock)
        validate_continuation_stage(stage, output, identities)
        return
    if family == "rc40-catalogue-comparison":
        import reproduce_rc41 as release
        from compare_catalogues import compare_catalogues
        if stage.baseline != release.FROZEN_ROLE or baseline != release.stage_baseline(release.FROZEN_ROLE, identities["dist/zugumi.js"]):
            raise ValueError("RC40 catalogue must remain an unaccepted checkpoint")
        projected = {**identities, "catalogueBaseline-" + engine: identities["rc40Catalogue-" + engine]}
        validate_generic(Stage("catalogue-comparison-" + engine, stage.command, stage.artifact, stage.baseline),
                         output, projected, baseline, version, lock)
        before_path = ROOT / release.FROZEN_CATALOGUE_PATH / f"development-{engine}.json"
        after_path = output / f"development-{engine}.json"
        if digest(before_path) != identities["rc40Catalogue-" + engine]:
            raise ValueError("The recovered RC40 catalogue bytes changed")
        observed = json.loads((output / stage.artifact).read_text())
        expected = compare_catalogues(json.loads(before_path.read_text()), json.loads(after_path.read_text()),
            before_version=baseline["version"], after_version=version,
            before_core=baseline["coreSHA256"], after_core=identities["dist/zugumi.js"])
        expected["recordSHA256"] = {"before": digest(before_path), "after": digest(after_path)}
        if observed != expected:
            raise ValueError("RC40 catalogue comparison differs from an independent re-read")
        return
    validate_retained(stage, output, identities, baseline, version, lock)
