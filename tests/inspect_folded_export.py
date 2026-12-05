"""Export folded diagrams through the public CLI and reopen the Markdown's linked SVGs."""

import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, bundle_hashes, comparison_hashes, write_json
from inspect_portable_preview import without_japanese_fonts


def inspect_cli_modes(folder, branch):
    """Use a new process for each public command, just as the recipient does."""
    short = folder / "短い原稿.mmd"
    short.write_text("flowchart LR\nA[編集] --> B[発送]\n")
    output = folder / "cli-mode.zip"
    results = []
    for name, source, switches in [
        ("default", short, []),
        ("auto", branch, ["--paper-fold", "auto"]),
        (
            "manual",
            branch,
            [
                "--paper-fold",
                "branches",
                "--paper-fold-style",
                "return",
                "--paper-fold-lanes",
                "3",
            ],
        ),
    ]:
        command = [
            sys.executable,
            str(ROOT / "scripts/export_diagrams.py"),
            str(source),
            "--paper",
            "A5",
            "--theme",
            "shoseki",
            "--output",
            str(output),
            *switches,
        ]
        subprocess.run(command, text=True, capture_output=True, check=True)
        with ZipFile(output) as package:
            manifest = json.loads(package.read("manifest.json"))
            document = manifest["documents"][0]
            assert document["sourceSHA256"] == sha256(source.read_bytes()).hexdigest()
            page = document["pages"][0]
            assert page["fits"]
            fold = page.get("fold")
            if name == "default":
                assert not fold and "paperFold" not in manifest
            elif name == "auto":
                assert (
                    manifest["paperFold"] == "auto" and "paperFoldWhen" not in manifest
                )
                assert fold and fold["lanes"] >= 2
            else:
                assert (
                    manifest["paperFoldStyle"] == "return"
                    and manifest["paperFoldLanes"] == 3
                )
                assert fold and fold["lanes"] == 3 and fold["style"] == "return"
            results.append({"mode": name, "fold": fold, "fits": page["fits"]})
    previous = sha256(output.read_bytes()).digest()
    rejected = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/export_diagrams.py"),
            str(short),
            "--output",
            str(output),
            "--paper-fold",
            "branches",
            "--paper-fold-lanes",
            "1",
        ],
        capture_output=True,
        text=True,
    )
    assert rejected.returncode and "--paper-fold-lanes" in rejected.stderr
    assert sha256(output.read_bytes()).digest() == previous
    return results


def inspect(output):
    sources = [
        ("制作と発送", "fixtures/folding/edition-long-lr.mmd", 12, 11),
        ("海辺と林の取材", "fixtures/folding/edition-branch-tb.mmd", 25, 25),
        ("制作から保管まで", "fixtures/corpus/long-chain.mmd", 26, 25),
    ]
    output.mkdir(parents=True, exist_ok=True)
    result = output / "folded-manuscripts.zip"
    with TemporaryDirectory() as work:
        folder = Path(work)
        font_dir = folder / "fontconfig"
        font_dir.mkdir()
        files = []
        for title, rel, *_ in sources:
            path = folder / (title + ".mmd")
            path.write_bytes((ROOT / rel).read_bytes())
            files.append(path)
        args = [sys.executable, str(ROOT / "scripts/export_diagrams.py"), *map(str, files),
                "--theme", "shoseki", "--markdown", "--output", str(result)]
        with without_japanese_fonts(font_dir):
            completed = subprocess.run([*args, "--paper-fold", "branches", "--paper-fold-when", "elongated"],
                                       capture_output=True, text=True, check=True)
            fingerprint = sha256(result.read_bytes()).hexdigest()
            rejected = subprocess.run([*args, "--paper-fold", "linear"], capture_output=True, text=True)
            assert rejected.returncode and "paper.overflow" in rejected.stderr and "海辺と林" in rejected.stderr, rejected
            assert sha256(result.read_bytes()).hexdigest() == fingerprint
            with ZipFile(result) as archive:
                assert not archive.testzip()
                manifest = json.loads(archive.read("manifest.json"))
                assert manifest["paperFold"] == "branches" and manifest["paperFoldWhen"] == "elongated"
                archive.extractall(folder / "opened")
                for doc, (_, _, nodes, edges) in zip(manifest["documents"], sources, strict=True):
                    for item in doc["pages"]:
                        svg = archive.read(item["file"])
                        tree = ElementTree.fromstring(svg)
                        assert sum("data-node" in el.attrib for el in tree.iter()) == nodes
                        assert sum("data-edge" in el.attrib for el in tree.iter()) == edges
                        assert item["fits"] and item["fold"]["lanes"] >= 2
                        assert item["fontAssets"]["embedded"] and not item["fontAssets"]["local"]
                        assert b"SIL OPEN FONT LICENSE" in svg
            new_modes = inspect_cli_modes(folder, files[1])
            base = folder / "opened"
            observed = {}
            css = (ROOT / "integration/surimono/upstream/common.css").read_text()
            for size in ("A4", "A5"):
                markup = subprocess.check_output(["pandoc", "-f", "commonmark", "-t", "html5", str(base / f"paper-{size}.md")], text=True)
                (base / f"paper-{size}.html").write_text(f'<!doctype html><html lang="ja"><meta charset="utf-8"><style>{css}</style><title>{escape(size)}</title><body>{markup}</body>')
            for engine in ("chromium", "webkit"):
                observed[engine] = []
                with browser_session(engine=engine, strict=False) as (context, env, requests):
                    page = context.new_page()
                    for i, size in enumerate(("A4", "A5")):
                        page.goto((base / f"paper-{size}.html").as_uri(), wait_until="load")
                        page.emulate_media(media="print")
                        images = page.evaluate("""async () => {
                          await Promise.all(Array.from(document.images, img => img.decode()));
                          return Array.from(document.images, img => ({src: img.getAttribute('src'),
                            width: img.naturalWidth, height: img.naturalHeight}));
                        }""")
                        for img, doc in zip(images, manifest["documents"], strict=True):
                            item = doc["pages"][i]
                            assert img["src"] == item["file"] and item["paper"] == size
                            for side in ("width", "height"):
                                assert abs(img[side] - item[side + "Pt"] * 96 / 72) <= 2, (img, item)
                        observed[engine].append({"size": size, "images": images})
                    assert not requests
    write_json(output / "folded-export.json", {
        "archiveSHA256": fingerprint, "bundleSHA256": bundle_hashes(), "comparisonSHA256": comparison_hashes(),
        "settings": {"paperFold": "branches", "paperFoldWhen": "elongated", "mode": "proof"},
        "documents": len(sources), "placements": sum(len(doc["pages"]) for doc in manifest["documents"]),
        "drawings": [{"name": doc["name"], "papers": [{"paper": p["paper"], "fold": p["fold"]} for p in doc["pages"]]} for doc in manifest["documents"]],
        "cliModes": new_modes, "invalidLaneCountKeptPreviousArchive": True,
        "recipientChecks": observed, "wrongModeKeptPreviousArchive": True, "externalRequests": [],
    })
    print(completed.stdout.strip())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, required=True)
    inspect(cli.parse_args().output)
