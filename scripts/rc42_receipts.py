"""Verify the RC42 stage receipts and the complete frozen release inventory."""

import argparse
from dataclasses import replace
import json
from pathlib import Path

import reproduce_rc42 as release
import rc41_receipts as inherited


def retained_inputs(identities):
    """Present RC39 under its original key only inside the inherited validators."""
    projected = {key: value for key, value in identities.items()
                 if not key.startswith(("baseline-previous/", "catalogueBaseline-"))}
    for key, value in identities.items():
        if key.startswith("baseline-rc39/"):
            projected["baseline-previous/" + key.removeprefix("baseline-rc39/")] = value
        elif key.startswith("rc39Catalogue-"):
            projected["catalogueBaseline-" + key.removeprefix("rc39Catalogue-")] = value
    return projected


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    if version != release.VERSION:
        raise ValueError("RC42 release or engine identity differs")
    return _validate_retained(stage, output, identities, baseline, version, lock)


def validate_v1_retained(stage, output, identities, baseline, version, lock):
    """Read a stable candidate with the caller's RC41 controls under their historical keys."""
    if version != "1.0.0":
        raise ValueError("Retained v1 stages require the stable 1.0.0 candidate")
    return _validate_retained(stage, output, identities, baseline, version, lock)


def _validate_retained(stage, output, identities, baseline, version, lock):
    release.require_pins()
    family, engine = stage.name.rsplit("-", 1)
    if engine not in release.ENGINES:
        raise ValueError("RC42 release or engine identity differs")
    core = identities["dist/zugumi.js"]
    expected = release.stage_baseline(stage.baseline, core)
    if stage.baseline == "current":
        expected = {**expected, "version": version}
    if baseline != expected:
        raise ValueError(stage.name + ": incorrect baseline identity")
    prefix = "baseline-previous/"
    observed = {key[len(prefix):]: value for key, value in identities.items() if key.startswith(prefix)}
    if observed != release.PREVIOUS_JS:
        raise ValueError("All four accepted RC41 shipping identities must match")
    if family in release.REQUIRED_FAMILIES:
        release.require_families()
        if stage.baseline != "previous":
            raise ValueError("The family gate must compare accepted RC41")
        inherited.validate_generic(stage, output, identities, baseline, version, lock)
        # Historical receipts may omit these fields. New families emit them explicitly.
        data = json.loads((output / stage.artifact).read_bytes())
        if (data.get("version") != version or data.get("baselineVersion") != baseline["version"]
                or data.get("baselineCoreSHA256") != baseline["coreSHA256"]
                or data.get("strictEnvironment") is not True
                or any(data.get(key) != [] for key in ("failures", "pageErrors", "externalRequests"))
                or any(data.get(key, False) is not False for key in ("partial", "targetOnly", "developmentOnly"))):
            raise ValueError(stage.name + ": incomplete full family comparison identity or status")
        _, read = release.FAMILY_GATES[family]
        return read(stage, output, identities, baseline, version, lock)
    if family == "rc41-catalogue-comparison":
        if stage.baseline != "previous":
            raise ValueError("The primary catalogue must compare accepted RC41")
        generic = replace(stage, name="catalogue-comparison-" + engine)
        inherited.validate_generic(generic, output, identities, baseline, version, lock)
        return inherited.reread_catalogue(stage, output, identities, baseline, version,
                                          "catalogueBaseline-" + engine, release.CATALOGUE_SHA256[engine])

    if stage.baseline == "previous":
        raise ValueError(stage.name + ": an inherited gate cannot substitute RC41")
    projected = retained_inputs(identities)
    if stage.baseline == "rc39":
        stage = replace(stage, baseline="previous")
        baseline = release.inherited.stage_baseline("previous", core)
    if family == "er-staggered-continuation":
        from er_staggered_continuation_receipts import validate_continuation_stage
        inherited.validate_generic(stage, output, projected, baseline, version, lock)
        return validate_continuation_stage(stage, output, projected, expected_version=version)
    return inherited.validate_stage_receipt(stage, output, projected, baseline, version, lock)


def verify(evidence, root=release.ROOT):
    from verify_frozen_acceptance import verify_acceptance
    release.require_pins()
    release.require_families()
    release.required_anchors(root)
    return verify_acceptance(evidence, root, release=release)


def verify_and_report(evidence):
    record = verify(evidence)
    print(f"Verified frozen browser evidence for {record['version']} ({len(record['steps'])} stages). "
          "Delivery archive verification is a separate gate.")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    verify_and_report(parser.parse_args().evidence)
