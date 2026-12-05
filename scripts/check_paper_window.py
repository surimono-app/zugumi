"""Recheck the measured Japanese flowchart over 5,043 nearby body sizes, offline."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = "fixtures/layout/field-notes-a5.json"
MANUSCRIPT = "fixtures/field-notes.mmd"
WORKER = "scripts/sweep-paper-window.ts"
NS = "{http://www.w3.org/2000/svg}"


def digest(name):
    return sha256((ROOT / name).read_bytes()).hexdigest()


def layout_source_hash(directory):
    h = sha256()
    for source in sorted(directory.glob("*.ts")):
        h.update(source.name.encode() + b"\x00" + source.read_bytes() + b"\x00")
    return h.hexdigest()


def svg_profile(name, sample_ids, *, compare_paths=False):
    """Recover real font advances from the printed label box including its padding."""
    root = ET.parse(ROOT / name).getroot()
    roles = {"node": "data-node", "edge": "data-edge-label", "group": "data-group"}
    samples = {}
    for role, key in roles.items():
        g = root.find(f".//{NS}g[@{key}='{sample_ids[role]}']")
        assert g is not None, (role, sample_ids[role])
        # For a group the first rectangle is its frame and the next one is its title.
        box = g.findall(NS + "rect")[1 if role == "group" else 0]
        label = g.find(NS + "text")
        lines = [s.text for s in label.iter(NS + "tspan")]
        assert len(lines) == 1 and lines[0]
        samples[role] = {
            "family": label.get("font-family").strip('"'),
            "fontSizePx": float(label.get("font-size").removesuffix("px")),
            "sampleId": sample_ids[role],
            "sampleText": lines[0],
            "boxWidthPx": float(box.get("width")),
        }
    result = {"file": name, "fileSHA256": digest(name), "samples": samples}
    if compare_paths:
        result["paths"] = {
            edge.get("data-edge"): edge.find(NS + "path").get("d")
            for edge in root.iter(NS + "g")
            if "data-edge" in edge.attrib
        }
    return result


def run(out, specimen):
    seeds = {
        "shiokaze": svg_profile(
            specimen,
            {"node": "invite", "edge": "L_subject_coast_0", "group": "gather"},
            compare_paths=True,
        ),
        "senmei": svg_profile(
            "evidence/rc3/gallery/senmei.svg",
            {"node": "a", "edge": "L_b_a_0", "group": "desk"},
        ),
    }
    core_digest = digest("dist/zugumi.js")
    worker = subprocess.run(
        ["bun", WORKER],
        input=json.dumps(seeds, ensure_ascii=False),
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    if worker.returncode:
        raise RuntimeError(worker.stderr or worker.stdout)
    result = json.loads(worker.stdout)
    assert digest("dist/zugumi.js") == core_digest
    assert digest(MANUSCRIPT) == result["sourceSHA256"]
    for item in seeds.values():
        item.pop("paths", None)
    result.update(
        {
            "command": f"python3 scripts/check_paper_window.py --specimen {specimen}",
            "packageCoreSHA256": core_digest,
            "layoutSourceSHA256": layout_source_hash(ROOT / "src/layout"),
            "inputsSHA256": {
                name: digest(name)
                for name in (
                    MANUSCRIPT,
                    FIXTURE,
                    "fixtures/themes/shiokaze.json",
                    WORKER,
                    "scripts/field-notes-manuscript.ts",
                    "scripts/check_paper_window.py",
                )
            },
            "svgCalibration": seeds,
        }
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    for theme, series in result["themes"].items():
        print(
            f"{theme}: {series['fit']}/{series['tested']} fit, "
            f"{series['heightReversals']} height and {series['widthReversals']} width reversals"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "evidence/rc5/paper-window.json"
    )
    parser.add_argument(
        "--specimen",
        default="evidence/rc5/specimens/field-notes-a5.svg",
        help="確認する候補版のA5潮風SVG（プロジェクトからの相対パス）",
    )
    args = parser.parse_args()
    run(args.output, args.specimen)
