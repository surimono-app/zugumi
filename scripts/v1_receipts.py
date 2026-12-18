"""Validate stable stage evidence against current bytes and the original historical controls."""

import argparse
from dataclasses import replace
from functools import cache
import json
from pathlib import Path

import rc42_receipts as inherited
import reproduce_v1 as release
from rc41_receipts import reread_catalogue, validate_generic


def retained_inputs(identities):
    """Present RC41 under the keys the RC42 reader originally consumed."""
    local = dict(identities)
    for name in release.inherited.PREVIOUS_JS:
        key = "baseline-rc41/" + name
        if key not in identities:
            raise ValueError("Missing RC41 shipping identity: " + name)
        local["baseline-previous/" + name] = identities[key]
    for engine in release.ENGINES:
        key = "rc41Catalogue-" + engine
        if key in identities:
            local["catalogueBaseline-" + engine] = identities[key]
    return local


def retained_stage(stage, identities):
    local = replace(stage, baseline="previous") if stage.baseline == "rc41" else stage
    return local, retained_inputs(identities)


@cache
def retained_roles():
    rows = release.predecessor(release.ROOT)["resumeProtocol"]["plan"]
    return {row["name"]: ("rc41" if row["baseline"] == "previous" else row["baseline"]) for row in rows}


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    release.require_pins()
    release.require_families()
    family, engine = stage.name.rsplit("-", 1)
    if version != release.VERSION or engine not in release.ENGINES:
        raise ValueError("Stable release or engine identity differs")
    core = identities["dist/zugumi.js"]
    expected_role = retained_roles().get(stage.name)
    if family in release.REQUIRED_FAMILIES:
        expected_role = "current" if family == "offline-recipient" else "previous"
    if family == "rc42-catalogue-comparison":
        expected_role = "previous"
    if expected_role is None or stage.baseline != expected_role or baseline != release.stage_baseline(expected_role, core):
        raise ValueError(stage.name + ": unknown stage or incorrect public baseline")
    shipping = {key.removeprefix("baseline-previous/"): value for key, value in identities.items()
                if key.startswith("baseline-previous/")}
    if shipping != release.PREVIOUS_JS:
        raise ValueError("All four accepted RC42 shipping identities must match")
    if family in release.REQUIRED_FAMILIES:
        validate_generic(stage, output, identities, baseline, version, lock)
        data = json.loads((output / stage.artifact).read_bytes())
        if (data.get("version") != version or data.get("strictEnvironment") is not True
                or any(data.get(key) != [] for key in ("failures", "pageErrors", "externalRequests"))
                or any(data.get(key, False) is not False for key in ("partial", "targetOnly", "developmentOnly"))
                or stage.baseline == "previous" and (data.get("baselineVersion") != baseline["version"]
                    or data.get("baselineCoreSHA256") != baseline["coreSHA256"])):
            raise ValueError(stage.name + ": incomplete stable family receipt")
        _, read = release.FAMILY_GATES[family]
        return read(stage, output, identities, baseline, version, lock)
    if family == "rc42-catalogue-comparison":
        generic = replace(stage, name="catalogue-comparison-" + engine)
        validate_generic(generic, output, identities, baseline, version, lock)
        return reread_catalogue(stage, output, identities, baseline, version,
                                "catalogueBaseline-" + engine, release.CATALOGUE_SHA256[engine])
    if identities.get("rc41Catalogue-" + engine) != release.inherited.CATALOGUE_SHA256[engine]:
        raise ValueError(stage.name + ": accepted RC41 catalogue identity differs")
    local_stage, local_ids = retained_stage(stage, identities)
    local_baseline = release.inherited.stage_baseline("previous", core) if stage.baseline == "rc41" else baseline
    return inherited.validate_v1_retained(local_stage, output, local_ids, local_baseline, version, lock)


def verify(evidence, root=release.ROOT):
    from verify_frozen_acceptance import verify_acceptance
    release.require_pins()
    release.require_families()
    release.predecessor(root)
    release.inherited.required_anchors(root)
    return verify_acceptance(evidence, root, release=release)


def verify_and_report(evidence):
    record = verify(evidence)
    print(f"Verified frozen browser evidence for {record['version']} ({len(record['steps'])} stages).")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    verify_and_report(parser.parse_args().evidence)
