"""Check native print figures through the same batch and pagination interfaces as user documents."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_development_print import documents
import host_roundtrip_driver as host


def bridge(browser, dist, selected):
    scripts = host.read_upstream()
    cases = []
    with (
        browser_session(engine=browser, strict=True) as (context, env, network),
        clean_consumer(context, dist=dist) as page,
    ):
        page.emulate_media(media="print")
        page.add_style_tag(
            content="\n".join(
                (host.UPSTREAM / n).read_text() for n in ("common.css", "paper.css")
            )
        )
        page.evaluate((dist / "surimono-bridge.js").read_text())
        for doc in selected:
            source = (ROOT / doc["path"]).read_text()
            for size in ("A4", "A5"):
                data = host.one_case(
                    page,
                    scripts,
                    doc["id"],
                    source,
                    paper=size,
                    expect="whole",
                    request={"paperFit": "auto"},
                )
                meta = page.evaluate("()=>attempts[0].result.nativeLayout ?? null")
                assert (
                    doc["type"] == "flowchart" or meta["diagramType"] == doc["type"]
                ), doc
                data["nativeLayout"] = meta
                cases.append(data)
        assert not network, network
    return {"browser": env, "externalRequests": network, "cases": cases}


def batch(selected):
    with TemporaryDirectory() as tmp:
        archive = Path(tmp) / "diagrams.zip"
        cmd = [
            sys.executable,
            str(ROOT / "scripts/export_diagrams.py"),
            "--output",
            str(archive),
            "--mode",
            "proof",
            "--paper-fit",
            "auto",
            "--markdown",
            *[str(ROOT / d["path"]) for d in selected],
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        reports = []
        with ZipFile(archive) as z:
            data = json.loads(z.read("manifest.json"))
            assert len(selected) == len(data["documents"])
            for doc, meta in zip(selected, data["documents"], strict=True):
                assert (
                    meta["sourceSHA256"]
                    == sha256((ROOT / doc["path"]).read_bytes()).hexdigest()
                )
                for r in meta["pages"]:
                    blob = z.read(r["file"])
                    xml = ET.fromstring(blob)
                    labels = "".join(
                        "".join(el.itertext())
                        for el in xml.iter("{http://www.w3.org/2000/svg}text")
                    )
                    clean = "".join(labels.split())
                    assert all("".join(a.split()) in clean for a in doc["anchors"]), doc
                    assert (
                        r["engine"] == "print"
                        and r["fits"]
                        and sha256(blob).hexdigest() == r["svgSHA256"]
                    ), r
                    assert (
                        doc["type"] == "flowchart"
                        or r["nativeLayout"]["diagramType"] == doc["type"]
                    ), r
                    assert r["file"] in z.read("paper-" + r["paper"] + ".md").decode()
                    reports.append(
                        {
                            "id": doc["id"],
                            "type": doc["type"],
                            "paper": r["paper"],
                            "widthPt": r["widthPt"],
                            "heightPt": r["heightPt"],
                            "sha256": r["svgSHA256"],
                        }
                    )
        # A later unsupported diagram must leave the first successful mixed batch intact.
        saved = sha256(archive.read_bytes()).hexdigest()
        bad = Path(tmp) / "rejected.mmd"
        bad.write_text("notAMermaidDiagram\ntext\n")
        failure = subprocess.run([*cmd, str(bad)], capture_output=True, text=True)
        assert (
            failure.returncode
            and "rejected.mmd" in failure.stderr
            and sha256(archive.read_bytes()).hexdigest() == saved
        )
    return {"cases": reports, "previousBatchPreserved": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", default="chromium", choices=("chromium", "webkit"))
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--mode", choices=("bridge", "batch"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    requested = args.only or [
        "ports-adapters",
        "payment-idempotency",
        "storage-contract",
        "order-lifecycle",
        "stock-ledger",
    ]
    selected = [d for d in documents() if d["id"] in requested]
    assert len(selected) == len(set(requested))
    output = (
        bridge(args.browser, args.dist, selected)
        if args.mode == "bridge"
        else batch(selected)
    )
    output["coreSHA256"] = sha256(
        (
            (args.dist if args.mode == "bridge" else ROOT / "dist") / "zugumi.js"
        ).read_bytes()
    ).hexdigest()
    write_json(args.out, output)
    print(args.mode, len(output["cases"]), "successful placements")
