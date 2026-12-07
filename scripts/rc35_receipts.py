"""Bind successful stage receipts to RC35's actual frozen execution inputs.

A zero process exit is insufficient: empty, partial or stale JSON must never
contribute to complete acceptance. Historical producers keep their original
schemas; this release validates the positive evidence and identity they emit.
"""

import json

from reproduce_rc28 import digest


MINIMUM_CASES = {
    "c4-authored-paper": 2, "sequence-inline-activation": 56,
    "sequence-tab-padding": 52, "state-terminals": 14,
    "c4-occurrences": 8, "c4-authored-captions": 8,
    "er-four-table-fit": 65, "er-cycle-fit": 57, "er-branch-fit": 53,
    "er-cell-padding": 53, "box-padding": 50, "timeline-title-clearance": 10,
    "class-authored-titles": 26, "native-provider-errors": 8,
    "request-isolation": 4, "module": 6, "example": 13, "catalogue": 360,
}
MINIMUM_AUXILIARY = {
    "c4-authored-paper": {"controls": 35},
    "sequence-inline-activation": {"strictProofs": 2},
    "sequence-tab-padding": {"directControls": 23},
    "state-terminals": {"fixed": 3, "authoredPadding": 3, "customFloors": 6,
                        "directControls": 14, "strictProofs": 2},
    "c4-occurrences": {"controls": 25, "isolation": 10},
    "c4-authored-captions": {"controls": 31, "isolation": 8},
    "er-four-table-fit": {"directControls": 37}, "er-cycle-fit": {"directControls": 41},
    "er-branch-fit": {"directControls": 16}, "er-cell-padding": {"directControls": 13},
    "box-padding": {"direct": 3}, "timeline-title-clearance": {"direct": 3},
    "class-authored-titles": {"direct": 9}, "request-isolation": {"cancellation": 3},
}
WITHOUT_PASS_FLAG = {
    "sequence-tab-padding", "state-terminals", "c4-occurrences", "c4-authored-captions",
    "module", "browser-api", "catalogue", "runtime",
}


def validate_stage_receipt(stage, output, identities, baseline, version, lock):
    data = json.loads((output / stage.artifact).read_text())
    family, engine = stage.name.rsplit("-", 1)

    def require(value, message):
        if not value:
            raise ValueError(stage.name + ": " + message)

    def equal(actual, expected, label):
        require(actual == expected, label + " does not match the frozen run")

    def collection(name, minimum=1):
        value = data.get(name)
        require(isinstance(value, (dict, list)) and len(value) >= minimum,
                name + " is missing or incomplete")
        return value

    require(isinstance(data, dict) and bool(data), "receipt must contain positive execution evidence")
    require(data.get("partial") is not True and data.get("targetOnly") is not True,
            "a partial stage cannot receive acceptance")
    for name in ("failures", "pageErrors", "externalRequests", "networkRequests", "validationErrors", "regressions",
                 "unhandledRejections"):
        if name in data:
            equal(data[name], [], name)
    if family not in WITHOUT_PASS_FLAG:
        require(data.get("passed") is True, "positive passed status is missing")
    if family != "catalogue-comparison":
        environment = data.get("environment", data.get("browser"))
        require(isinstance(environment, dict), "browser environment is missing")
        equal(environment.get("engine"), engine, "browser engine")
        for key in (engine, "playwrightPython", "pillowPython"):
            equal(environment.get(key), lock[key], key)
        fonts = environment.get("fonts")
        require(isinstance(fonts, dict), "font identities are missing")
        for name, expected in lock["fonts"].items():
            face = fonts.get(name, {})
            equal(face.get("family"), name, "font family")
            equal(face.get("sha256"), expected, "font bytes")
            for field, value in lock["fontFaces"][name].items():
                equal(face.get(field), value, "font face " + field)
    if "strictEnvironment" in data:
        require(data["strictEnvironment"] is True, "strict environment was not requested")
    if family != "runtime" and "version" in data:
        equal(data["version"], version, "release version")
    if "versions" in data:
        equal(data["versions"].get("after"), version, "current release version")
        equal(data["versions"].get("before"), baseline["version"], "baseline release version")
    if "baselineVersion" in data:
        equal(data["baselineVersion"], baseline["version"], "baseline release version")

    core = identities["dist/zugumi.js"]
    if family == "module":
        equal(data.get("moduleSHA256"), identities["dist/index.js"], "module bundle")
        collection("exports", 19)
        collection("missingOptionalEngine")
    elif family in ("example", "browser-api"):
        key = "assetSHA256" if family == "example" else "bundleSHA256"
        hashes = data.get(key)
        require(isinstance(hashes, dict), key + " is missing")
        equal(hashes.get("dist/zugumi.js"), core, "current core bundle")
        for name, checksum in hashes.items():
            equal(checksum, identities.get(name), "tested asset " + name)
    elif family == "runtime":
        equal(data.get("archiveSHA256"), identities["runtimeArchive"], "runtime archive")
        equal(data.get("hostMermaidSHA256"), identities["hostMermaid"], "host Mermaid bundle")
        runtime = data.get("runtime", {})
        equal(runtime.get("version"), version, "packaged version")
        equal(runtime.get("scripts", {}).get("dist/zugumi.js"), core, "packaged core bundle")
        outcome = data.get("outcome", {})
        equal(outcome.get("version"), version, "executed runtime version")
        require(outcome.get("bridge") is True, "runtime bridge did not complete")
        rows = outcome.get("rows", [])
        require(isinstance(rows, list) and len(rows) == 3 and all(
            row.get("sourcePreserved") is True and row.get("terminalLabel") is True for row in rows
        ), "runtime rendering controls are incomplete")
        collection("cyclicProof", 4)
        require(data.get("heightThroughHost", {}).get("sourcePreserved") is True,
                "host height control did not preserve the source")
    elif family == "catalogue-comparison":
        require(data.get("comparable") is True, "catalogues were not comparable")
        for phase, expected_core, expected_version in (
            ("before", baseline["coreSHA256"], baseline["version"]), ("after", core, version),
        ):
            row = data.get(phase, {})
            equal(row.get("coreSHA256"), expected_core, phase + " catalogue core")
            equal(row.get("version"), expected_version, phase + " catalogue version")
            require(row.get("strictEnvironment") is True, phase + " catalogue is not strict")
        hashes = data.get("recordSHA256", {})
        equal(hashes.get("before"), identities["catalogueBaseline-" + engine], "baseline catalogue receipt")
        equal(hashes.get("after"), digest(output / f"development-{engine}.json"), "current catalogue receipt")
        counts = data.get("counts", {})
        for name, minimum in (("beforeDocuments", 360), ("afterDocuments", 360),
                              ("sharedDocuments", 360), ("sharedConditions", 720)):
            require(isinstance(counts.get(name), int) and counts[name] >= minimum,
                    "catalogue comparison is incomplete")
    else:
        equal(data.get("coreSHA256"), core, "current core bundle")
    if stage.baseline != "current" and family != "catalogue-comparison":
        fields = [name for name in ("beforeSHA256", "previousSHA256", "baselineCoreSHA256") if name in data]
        require(bool(fields), "comparison baseline identity is missing")
        for field in fields:
            equal(data[field], baseline["coreSHA256"], "comparison baseline bundle")
    if family in MINIMUM_CASES:
        collection("cases", MINIMUM_CASES[family])
    for name, minimum in MINIMUM_AUXILIARY.get(family, {}).items():
        collection(name, minimum)
    if family == "request-validation":
        equal(data.get("unhandledRejections"), [], "unhandled promise rejections")
        for name, minimum in (("controls", 20), ("accepted", 7)):
            rows = collection(name, minimum)
            require(isinstance(rows, list) and all(row.get("passed") is True for row in rows),
                    "request validation contains unsuccessful controls")
    if family == "browser-api":
        checks = collection("checks", 26)
        require(isinstance(checks, list) and all(row.get("pass") is True for row in checks),
                "browser API check did not pass")
    if "inputsBefore" in data or "inputsAfter" in data:
        require(isinstance(data.get("inputsBefore"), dict) and bool(data["inputsBefore"]),
                "producer input identity is missing")
        equal(data.get("inputsAfter"), data["inputsBefore"], "producer input identities")
