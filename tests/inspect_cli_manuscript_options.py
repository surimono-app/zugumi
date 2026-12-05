"""Export two differently annotated documents, then override their paper rules from the CLI."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, bundle_hashes, write_json
from inspect_manuscript_options import SOURCE


def inspect(out):
    with tempfile.TemporaryDirectory(prefix="zg-hints-cli-") as directory:
        tmp = Path(directory)
        source = tmp / "review.mmd"
        source.write_text(SOURCE)
        simplified = tmp / "queue.mmd"
        simplified.write_text(
            "flowchart LR\n%% zugumi: theme=wakaba fit=fixed fold=off\na --> b --> c\n"
        )
        target = tmp / "drawings.zip"
        cmd = [
            sys.executable,
            str(ROOT / "scripts/export_diagrams.py"),
            str(source),
            str(simplified),
            "--output",
            str(target),
            "--paper",
            "both",
        ]

        def run(extra, require_fit=True):
            completed = subprocess.run(
                [*cmd, *extra], check=False, capture_output=True, text=True
            )
            assert not completed.returncode, completed.stderr
            results = []
            with ZipFile(target) as archive:
                manifest = json.loads(archive.read("manifest.json"))
                for path, doc in zip(
                    [source, simplified], manifest["documents"], strict=True
                ):
                    assert (
                        doc["sourceSHA256"]
                        == hashlib.sha256(path.read_bytes()).hexdigest()
                    )
                    pages = []
                    for item in doc["pages"]:
                        if require_fit:
                            assert item["fits"]
                        svg = ET.fromstring(archive.read(item["file"]))
                        count = sum("data-node" in el.attrib for el in svg.iter())
                        pages.append(
                            {
                                "paper": item["paper"],
                                "theme": item["theme"]["id"],
                                "fold": item.get("fold"),
                                "nodes": count,
                                "fits": item["fits"],
                            }
                        )
                    results.append(pages)
            return results

        authored = run([])
        assert all(
            r["theme"] == "benigara"
            and r["fold"]["lanes"] == 3
            and r["fold"]["style"] == "return"
            and r["nodes"] == 12
            for r in authored[0]
        )
        assert all(
            r["theme"] == "wakaba" and not r["fold"] and r["nodes"] == 3
            for r in authored[1]
        )
        style_override = run(["--paper-fold-style", "snake"])
        assert all(
            item["fold"]["lanes"] == 3 and item["fold"]["style"] == "snake"
            for item in style_override[0]
        )
        assert all(item["fold"] is None for item in style_override[1])
        overridden = run(
            [
                "--theme",
                "aizuri",
                "--paper-fold",
                "off",
                "--paper-fit",
                "fixed",
                "--mode",
                "view",
            ],
            require_fit=False,
        )
        assert all(
            r["theme"] == "aizuri" and not r["fold"] for doc in overridden for r in doc
        )
        stamped = target.read_bytes()
        simplified.write_text(simplified.read_text().replace("fit=fixed", "unknown=42"))
        bad = subprocess.run(cmd, check=False, capture_output=True, text=True)
        assert (
            bad.returncode
            and "manuscript-option.invalid" in bad.stderr
            and "2行目" in bad.stderr
        )
        assert target.read_bytes() == stamped
        raw = run(["--ignore-manuscript-options", "--mode", "view"], require_fit=False)
        assert all(
            item["theme"] == "sumikei" and not item["fold"]
            for doc in raw
            for item in doc
        )
        write_json(
            out,
            {
                "bundleSHA256": bundle_hashes(),
                "sourceOptions": authored,
                "cliOptions": overridden,
                "onlyReadingOrderFromCLI": style_override,
                "ignoreAuthored": True,
                "invalidOptionKeepsPreviousZIP": True,
            },
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    inspect(p.parse_args().out)
