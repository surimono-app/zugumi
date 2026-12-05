"""Open the distributed RC7 archive and apply its original Mermaid files through the offline UI."""

import argparse
import base64
import json
import sys
import tempfile
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from inspect_portable_preview import without_japanese_fonts
from inspect_workbench import settled


def check_font_files(project, manuscripts):
    script = (project / "comparison/font-data.js").read_text()
    data = json.loads(script.split(" = ", 1)[1].rstrip(";\n"))
    points = {ord(c) for source in manuscripts.values() for c in source if ord(c) >= 32}
    assert points.issubset(data["codepoints"]), sorted(points - set(data["codepoints"]))
    coverage = {}
    for entry in data["faces"]:
        binary = base64.b64decode(entry["woff"], validate=True)
        assert sha256(binary).hexdigest() == entry["sha256"]
        with TTFont(BytesIO(binary)) as face:
            cmap = face.getBestCmap()
            missing = sorted(
                chr(p) for p in points if cmap.get(p, ".notdef") == ".notdef"
            )
            assert not missing, (entry["family"], missing)
            coverage[entry["family"]] = len(cmap)
    assert set(coverage) == {"Noto Serif CJK JP", "Noto Sans CJK JP"}
    return {"sourceCodepoints": len(points), "woffCoverage": coverage}


def result(page, source, mode):
    assert page.locator("#source").text_content() == source
    assert page.locator("#mode").input_value() == mode
    return page.evaluate("""() => [...document.querySelectorAll('#papers > [data-size]')].map(col => {
      const svg = col.querySelector('.drawing svg');
      return {
        size: col.dataset.size, svg: !!svg, reason: col.querySelector('.drawing .failure')?.dataset.code,
        diagnostics: [...col.querySelectorAll('.diagnostics [data-code]')].map(x=>x.dataset.code),
        save: !col.querySelector('.save').hidden, dimensions: col.querySelector('.dimensions').innerText,
        embedded: col.querySelector('.font-info').innerText.includes('SVGに埋込'),
        nodes: svg?.querySelectorAll('[data-node]').length || 0,
        held: [...(svg?.querySelectorAll('[data-edge-label]') || [])].some(g=>g.textContent.includes('保留'))
      };
    })""")


def inspect(project, engine, output):
    all_results = {}
    counts = Counter()
    with tempfile.TemporaryDirectory(prefix="zugumi-source-import-") as temp:
        folder = Path(temp)
        with (
            without_japanese_fonts(folder),
            browser_session(engine=engine) as (ctx, env, network),
        ):
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto((project.parent / "OPEN.html").as_uri())
            with page.expect_download() as download:
                page.locator("#paper-manuscripts").click()
            archive_file = folder / download.value.suggested_filename
            download.value.save_as(archive_file)
            assert archive_file.name == "paper-manuscripts.zip"
            with ZipFile(archive_file) as archive:
                manuscripts = {
                    n: archive.read(n).decode("utf-8") for n in archive.namelist()
                }
            assert all(Path(n).suffix == ".mmd" for n in manuscripts)
            assert len(manuscripts) == len(set(manuscripts.values())) == 107
            font_check = check_font_files(project, manuscripts)
            page.locator("#folded-demo").click()
            settled(page)
            assert page.locator("#paper-fold").input_value() == "branches"
            assert page.locator("#engine").input_value() == "print"
            assert page.locator("#theme").input_value() == "shoseki"
            assert set(page.evaluate("ZugumiPreviewFonts.ready")) == set(
                font_check["woffCoverage"]
            )
            page.locator("#open-editor").click()
            file_input = page.locator("#import-file")
            apply = page.locator("#apply-draft")

            def import_manuscript(name, source):
                file_input.set_input_files(
                    {
                        "name": Path(name).name,
                        "mimeType": "text/plain",
                        "buffer": source.encode(),
                    }
                )
                page.wait_for_function(
                    "source => document.querySelector('#draft').value === source && document.querySelector('#draft-state').textContent.includes('読み込みました')",
                    arg=source,
                )
                if apply.is_enabled():
                    apply.click()
                    settled(page)

            def check_view(name, source):
                viewed = result(page, source, "view")
                assert len(viewed) == 2
                for sheet in viewed:
                    assert (
                        sheet["svg"]
                        and sheet["save"]
                        and sheet["nodes"] > 0
                        and sheet["embedded"]
                    ), (name, sheet)
                    assert not any(
                        code.startswith("font.") for code in sheet["diagnostics"]
                    ), (name, sheet)
                    if "保留" in source:
                        assert sheet["held"], (name, sheet)
                        counts["sheetsWithVisibleHoldLabel"] += 1
                    counts[f"{sheet['size']}.viewSVG"] += 1

            # Process proof results first, then through the real refusal button
            # enter viewing mode. The queue keeps one drawing resident per page.
            fallback_name = None
            fallback_size = None
            for i, (name, source) in enumerate(manuscripts.items()):
                if i % 20 == 0:
                    print(engine, "proof", i, name, flush=True)
                import_manuscript(name, source)
                proof = result(page, source, "proof")
                assert [sheet["size"] for sheet in proof] == ["A4", "A5"]
                outcomes = []
                for sheet in proof:
                    size = sheet["size"]
                    assert not any(
                        code.startswith("font.") for code in sheet["diagnostics"]
                    ), (name, sheet)
                    assert sheet["save"] == sheet["svg"]
                    if sheet["svg"]:
                        assert sheet["nodes"] > 0 and sheet["embedded"], (name, sheet)
                        assert "追加縮小なし" in sheet["dimensions"], (name, sheet)
                        outcomes.append("fit")
                    else:
                        assert sheet["reason"] in (
                            "paper.overflow",
                            "paper.below-minimum",
                        ), (name, sheet)
                        button = page.locator(f'[data-size="{size}"] .show-view')
                        assert button.is_visible() and "閲覧" in button.inner_text()
                        fallback_name, fallback_size = name, size
                        outcomes.append(sheet["reason"])
                    counts[f"{size}.{outcomes[-1]}"] += 1
                if any(outcome != "fit" for outcome in outcomes):
                    counts["manuscriptsOfferingViewButton"] += 1
                all_results[name] = outcomes

            assert fallback_name
            import_manuscript(fallback_name, manuscripts[fallback_name])
            page.locator(f'[data-size="{fallback_size}"] .show-view').click()
            settled(page)
            check_view(fallback_name, manuscripts[fallback_name])
            counts["manuscriptsUsingViewButton"] += 1
            for i, (name, source) in enumerate(manuscripts.items()):
                if i % 20 == 0:
                    print(engine, "view", i, name, flush=True)
                if name != fallback_name:
                    import_manuscript(name, source)
                    check_view(name, source)
            assert not errors and not network, (errors, network)
            assert (
                counts["manuscriptsUsingViewButton"]
                and counts["sheetsWithVisibleHoldLabel"]
            )
            write_json(
                output,
                {
                    "browser": engine,
                    "version": env[engine],
                    "systemJapaneseFonts": 0,
                    "corpusArchiveSHA256": sha256(
                        archive_file.read_bytes()
                    ).hexdigest(),
                    "coreSHA256": bundle_hashes(project)["dist/zugumi.js"],
                    "comparisonSHA256": comparison_hashes(project),
                    **font_check,
                    "files": len(manuscripts),
                    "proofModeByPaper": ["A4", "A5"],
                    "settings": {
                        "engine": "print",
                        "theme": "shoseki",
                        "paperFold": "branches",
                    },
                    "counts": dict(sorted(counts.items())),
                    "externalRequests": network,
                    "browserErrors": errors,
                    "manuscripts": all_results,
                },
            )
            print(engine, len(manuscripts), dict(counts), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    inspect(
        args.project.resolve(),
        args.browser,
        args.output or ROOT / f"evidence/rc7/fontless-manuscripts-{args.browser}.json",
    )
