"""Match the supplied Surimono sources to the resources used for the print integration tests."""

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from browser_env import ROOT, write_json

PACKAGE = "Packages/SurimonoKit/Sources/"
RESOURCES = {
    "SurimonoRendering/Resources/diagram-pages.js": "integration/surimono/upstream/diagram-pages.js",
    "SurimonoRendering/DiagramGeometry.swift": "integration/surimono/upstream/DiagramGeometry.swift",
    "SurimonoCore/Resources/common.css": "integration/surimono/upstream/common.css",
    "SurimonoCore/Resources/paper.css": "integration/surimono/upstream/paper.css",
    "SurimonoRendering/Resources/mermaid.min.js": "comparison/vendor/mermaid-12.2.0.min.js",
}


def check(snapshot):
    matches = {}
    with ZipFile(snapshot) as archive:
        for member, reference in RESOURCES.items():
            supplied = archive.read(PACKAGE + member)
            if supplied != (ROOT / reference).read_bytes():
                raise ValueError(f"Supplied resource differs from test input: {member}")
            matches[PACKAGE + member] = {
                "testInput": reference,
                "sha256": sha256(supplied).hexdigest(),
            }
    return {
        "snapshot": snapshot.name,
        "snapshotSHA256": sha256(snapshot.read_bytes()).hexdigest(),
        "upstreamFixtureCommit": "0cddd0c8be6eb8341fee6afac1696686b8a63d37",
        "matchedResources": matches,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    options = parser.parse_args()
    write_json(options.output, check(options.snapshot))
