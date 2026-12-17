"""Run the public batch command without system Japanese fonts and reopen its delivery."""

import argparse
from hashlib import sha256
import json
from io import BytesIO
from PIL import Image
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from inspect_portable_preview import without_japanese_fonts


def main(report):
    with tempfile.TemporaryDirectory(prefix="zugumi-校正-") as directory:
        temp = Path(directory)
        font_root = temp / "fontconfig"
        font_root.mkdir()
        with without_japanese_fonts(font_root):
            kit = temp / "校正見本.zip"
            # Include two original filenames that collide after removing their directory.
            paths = []
            for folder, original in (("一次", "cycle"), ("二次", "proof-loop")):
                path = temp / folder / "入稿.mmd"
                path.parent.mkdir()
                path.write_bytes(
                    (ROOT / f"fixtures/corpus/{original}.mmd").read_bytes()
                )
                paths.append(path)

            def invoke(*args):
                return subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "scripts/export_diagrams.py"),
                        *map(str, args),
                        "-o",
                        str(kit),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )

            outcome = invoke(
                *paths,
                "--png",
                "--theme",
                "aizuri",
                "--appearance",
                '{"rulePt":0.85,"paddingPt":5,"edgeFinish":"round"}',
            )
            assert outcome.returncode == 0, (outcome.stderr, outcome.stdout)
            before = sha256(kit.read_bytes()).hexdigest()
            with ZipFile(kit) as zipped:
                assert not zipped.testzip()
                manifest = json.loads(zipped.read("manifest.json"))
                assert manifest["mode"] == "proof" and len(manifest["documents"]) == 2
                cards = []
                for index, (doc, source) in enumerate(
                    zip(manifest["documents"], paths), 1
                ):
                    assert (
                        doc["sourceSHA256"] == sha256(source.read_bytes()).hexdigest()
                        and doc["name"] == source.name
                    )
                    assert [p["paper"] for p in doc["pages"]] == ["A4", "A5"]
                    for page in doc["pages"]:
                        blob = zipped.read(page["file"])
                        assert (
                            page["file"] == f"diagrams/{index:03}/{page['paper']}.svg"
                        )
                        assert (
                            page["fits"]
                            and page["svgSHA256"] == sha256(blob).hexdigest()
                        )
                        assert (
                            page["fontAssets"]["embedded"]
                            and not page["fontAssets"]["local"]
                        )
                        png = zipped.read(page["pngFile"])
                        assert sha256(png).hexdigest() == page["pngSHA256"]
                        with Image.open(BytesIO(png)) as bitmap:
                            assert list(bitmap.size) == page["pngPixels"]
                            assert all(
                                abs(px - pt * 96 / 72 * 2) <= 3
                                for px, pt in zip(
                                    bitmap.size, [page["widthPt"], page["heightPt"]]
                                )
                            )
                            assert (
                                sum(
                                    n
                                    for n, color in bitmap.convert("RGB").getcolors(
                                        bitmap.width * bitmap.height
                                    )
                                    if color == (237, 243, 248)
                                )
                                > 50
                            )
                        root = ET.fromstring(blob)
                        assert (
                            b"data:font/woff;base64," in blob
                            and b"SIL OPEN FONT LICENSE" in blob
                        )
                        edges = [
                            e for e in root.iter() if e.get("data-zg-rule") == "edge"
                        ]
                        assert len(edges) == (3 if index == 1 else 5)
                        assert (
                            "再読" in "".join(root.itertext())
                            if index == 2
                            else "差し戻す" in "".join(root.itertext())
                        )
                        cards.append(
                            {
                                "file": page["file"],
                                "paper": page["paper"],
                                "nodes": sum(
                                    e.get("data-zg-role") == "node" for e in root.iter()
                                ),
                                "edges": len(edges),
                                "embeddedFont": True,
                            }
                        )
                zipped.extractall(temp / "opened")
            with browser_session(strict=False) as (context, meta, requests):
                page = context.new_page()
                page.goto((temp / "opened/index.html").as_uri())
                page.get_by_role("link", name="A5のSVG").last.click()
                page.locator("svg").first.wait_for()
                page.evaluate("document.fonts.ready")
                assert page.locator('[data-zg-rule="edge"]').count() == 5
                result = page.evaluate(
                    """() => [...document.querySelectorAll('svg text')].filter(t=>t.textContent.trim()).every(t=>t.getBBox().width>0)"""
                )
                assert result and not requests
            refused = invoke(paths[0], ROOT / "fixtures/unsupported/multi-target-style.mmd")
            assert (
                refused.returncode
                and "source-unsupported [source.line[3]]" in refused.stderr
                and kit.exists()
            )
            assert sha256(kit.read_bytes()).hexdigest() == before
            bad = temp / "未収録.mmd"
            bad.write_text("flowchart TD\n a[原稿\ue000] --> b[出稿]", encoding="utf-8")
            missing = invoke(bad)
            assert missing.returncode and "glyph" in missing.stderr, missing.stderr
            assert sha256(kit.read_bytes()).hexdigest() == before
            private_name = "Unselected Editorial Font"
            theme_data = json.loads(
                (ROOT / "fixtures/themes/shiokaze.json").read_text()
            )
            theme_data["fonts"]["node"].append(private_name)
            private_theme = temp / "external-theme.json"
            private_theme.write_text(
                json.dumps(theme_data, ensure_ascii=False), encoding="utf-8"
            )
            custom = invoke(paths[0], "--theme-json", private_theme, "--paper", "A5")
            assert custom.returncode == 0, custom.stderr
            with ZipFile(kit) as package:
                ext = json.loads(package.read("manifest.json"))
                assert [p["theme"]["id"] for p in ext["documents"][0]["pages"]] == [
                    "shiokaze"
                ]
                assert (
                    ext["externalThemeSHA256"]
                    == sha256(private_theme.read_bytes()).hexdigest()
                )
                assert private_name.encode() not in package.read("manifest.json")
            # A user can name their external JSON file anything, including .zip.
            kit.write_bytes(private_theme.read_bytes())
            conflict = invoke(paths[0], "--theme-json", kit)
            assert (
                conflict.returncode != 0
                and kit.read_bytes() == private_theme.read_bytes()
            )
            oversize = invoke(
                ROOT / "fixtures/corpus/long-chain.mmd",
                "--mode",
                "view",
                "--paper",
                "A5",
                "--png",
            )
            assert oversize.returncode == 0, oversize.stderr
            with ZipFile(kit) as package:
                row = json.loads(package.read("manifest.json"))["documents"][0][
                    "pages"
                ][0]
                assert (
                    not row["fits"]
                    and "台帳を閉じる" in package.read(row["file"]).decode()
                )
                with Image.open(BytesIO(package.read(row["pngFile"]))) as bitmap:
                    assert (
                        bitmap.height > 1440
                        and abs(bitmap.height - row["heightPt"] * 96 / 72 * 2) <= 3
                    ), (bitmap.size, row["heightPt"])
                    lower = bitmap.convert("RGB").crop(
                        (0, bitmap.height * 3 // 4, bitmap.width, bitmap.height)
                    )
                    assert lower.convert("L").getextrema()[0] < 150
            previous_png_zip = sha256(kit.read_bytes()).digest()
            giant = temp / "再読工程.mmd"
            giant.write_text(
                "flowchart TB\n a[校正]\n" + "\n".join(
                    " a -->|再読再読再読再読| a" for _ in range(80)
                ),
                encoding="utf-8",
            )
            blocked = invoke(giant, "--mode", "view", "--paper", "A5", "--png")
            assert blocked.returncode and "png-size-limit" in blocked.stderr, blocked.stderr
            assert sha256(kit.read_bytes()).digest() == previous_png_zip
            summary = {
                "pngsChecked": 5,
                "oversizePngPixels": row["pngPixels"],
                "bundleSHA256": bundle_hashes(),
                "comparisonSHA256": comparison_hashes(),
                "browser": meta["chromium"],
                "externalRequests": requests,
                "systemJapaneseFonts": 0,
                "accepted": cards,
                "missingGlyphRejected": True,
                "failurePreservedPreviousZip": True,
                "checkedSourceBytes": 2,
                "checkedStandaloneText": result,
                "externalTheme": "shiokaze",
                "oversizedPngRejectedBeforeRaster": True,
                "oversizedPngPreservedExistingZip": True,
                "oversizedPngDiagnostic": blocked.stderr.strip(),
                "protectedThemeInput": True,
                "excludedUnusedThemeMetadata": True,
            }
    write_json(report, summary)
    print(
        "4 standalone SVGs, 5 PNGs, oversized diagram, local index and transactional failures verified"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=ROOT / "evidence/rc3/batch-export.json")
    main(parser.parse_args().report)
