"""Exercise the JS used by the native print probe in regular browser worlds.

This test never creates an Apple PDF result or a native.json file.
"""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import fitz
from browser_env import ROOT, browser_session, write_json
from host_roundtrip_driver import read_upstream, source_index
from mac_proof import (
    CASES, INPUTS, LABELS, PAPERS, REJECTED, SANKEY,
    check_rejection, digest, inspect_original, inspect_sankey,
)
from mac_proof_audit import measure

HTML = """<!doctype html><html lang="ja"><meta charset="utf-8">
<style>*{box-sizing:border-box}html,body,.mermaid-block{margin:0;padding:0}
.mermaid-block>svg{display:block;margin:0 auto}html{background:white;color:black}</style>
<body><div class="mermaid-block"><pre class="mermaid-source"></pre></div></body></html>"""
SCRIPTS = (
    "comparison/vendor/mermaid-12.2.0.min.js",
    "dist/zugumi.js",
    "dist/surimono-bridge.js",
    "integration/macos/proof.js",
)
SOURCES = {
    p: (ROOT / p).read_text()
    for p in ("fixtures/field-notes.mmd", SANKEY, REJECTED)
}


def chromium_print_control(page, clean_pdf, name, paper, drawing, save_dir):
    index_pdf = page.pdf(prefer_css_page_size=True, print_background=True)
    with (
        fitz.open(stream=clean_pdf, filetype="pdf") as plain,
        fitz.open(stream=index_pdf, filetype="pdf") as marked,
    ):
        assert len(plain) == len(marked) == 1
        clean_page, indexed_page = plain[0], marked[0]
        assert not clean_page.get_links()
        links = indexed_page.get_links()
        assert (
            len(links) == 1 and links[0].get("uri") == "surimono-diagram:proof-token/0"
        )
        assert clean_page.get_pixmap().digest == indexed_page.get_pixmap().digest
        box = links[0]["from"]
        ratio = box.width / drawing["placed"]["widthPt"]
        # This is an intentional control: a normal Chromium print uses 0.75
        # pt/px, while the native host bridge prepared 1.25 px/pt.
        assert abs(ratio - 0.9375) < 0.005, (name, ratio)
        offsets = []
        for probe in drawing["anchors"]:
            matches = clean_page.search_for(probe["label"])
            assert len(matches) == 1, (probe, matches)
            bounds = matches[0]
            offsets.append(
                {
                    "label": probe["label"],
                    "dx": (bounds.x0 + bounds.x1) / 2
                    - (box.x0 + probe["x"] * box.width),
                    "dy": (bounds.y0 + bounds.y1) / 2
                    - (box.y0 + probe["y"] * box.height),
                }
            )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "clean.pdf"
        path.write_bytes(clean_pdf)
        measured = measure(path, paper)
    assert not measured["strictMinimumsPassed"]
    if name == "a5-100" and save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
        (save_dir / "mac-proof-chromium-native-units.pdf").write_bytes(clean_pdf)
        (save_dir / "mac-proof-chromium-native-units-index.pdf").write_bytes(index_pdf)
    return {
        "cleanLinks": 0,
        "indexLinks": 1,
        "identicalRaster": True,
        "printRatio": ratio,
        "indexWidthPt": box.width,
        "labelOffsetsPt": offsets,
        "minimumTextPt": measured["minimumTextPt"],
        "minimumStrokePt": measured["minimumStrokePt"],
        "inkedGlyphs": measured["inkedGlyphs"],
        "cleanPdfSHA256": measured["pdfSHA256"],
        "indexPdfSHA256": hashlib.sha256(index_pdf).hexdigest(),
        "nativeVerdict": "NOT_RUN",
        "chromiumStrictMinimumsPassed": False,
    }


def run_one(engine, strict, image_dir, pdf_dir, drawings):
    rows = []
    controls = {}
    _, anchor_js = read_upstream()
    with browser_session(engine=engine, strict=strict) as (
        context,
        environment,
        network,
    ):
        page = context.new_page()
        page_errors = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        for name in [*CASES, "sankey", "rejected"]:
            paper, scale = CASES.get(name, ("A5", 1))
            w, h = PAPERS[paper]
            margin = 15 * 72 / 25.4
            width, height = (w - 2 * margin) * 1.25, (h - 2 * margin) * 1.25
            # Isolate consecutive fields and rerun the same consumer scripts.
            page.goto("about:blank")
            page.set_content(HTML)
            for script in SCRIPTS:
                page.add_script_tag(path=ROOT / script)
            source = SOURCES[{"sankey": SANKEY, "rejected": REJECTED}.get(name, "fixtures/field-notes.mmd")]
            result = page.evaluate(
                "input => globalThis.runZugumiMacProof(input)",
                {
                    "source": source,
                    "scenario": name,
                    "widthPx": width,
                    "heightPx": height,
                    "scale": scale,
                    "font": "Noto Sans CJK JP",
                },
            )
            assert result.pop("source") == source
            result["sourceSHA256"] = hashlib.sha256(source.encode()).hexdigest()
            if name == "rejected":
                check_rejection(result, digest(ROOT / REJECTED))
                controls["rejection"] = result
                continue
            assert result["ok"] and result["fits"] and result["sourcePreserved"], result
            if name == "sankey":
                for variant in ("whole", "paper"):
                    path = drawings / f"{engine}-sankey-{variant}.svg"
                    path.write_text(result.pop(variant), encoding="utf-8")
                    inspect_sankey(path, source)
                    result[variant + "SHA256"] = digest(path)
                controls["sankey"] = result
                continue
            assert result["fonts"] == dict.fromkeys(
                ("node", "edge", "group"), "Noto Sans CJK JP"
            )
            clean_pdf = None
            if engine == "chromium":
                page.add_style_tag(content=f"@page{{size:{paper};margin:15mm}}")
                clean_pdf = page.pdf(prefer_css_page_size=True, print_background=True)
            original = result.pop("svg")
            with tempfile.TemporaryDirectory() as temp:
                svg = Path(temp) / "whole.svg"
                svg.write_text(original)
                canonical_pt = inspect_original(svg)
                sources = source_index(page, anchor_js, width)
                assert len(sources) == 1
                svg.write_text(sources[0]["svg"])
                exported_pt = inspect_original(svg)
                assert all(abs(a - b) < 0.01 for a, b in zip(canonical_pt, exported_pt))
                assert page.locator("a.surimono-diagram-anchor").count() == 1
                result["indexedPointSize"] = exported_pt
                if clean_pdf is not None:
                    result["chromiumNativeUnits"] = chromium_print_control(
                        page, clean_pdf, name, paper, result, pdf_dir
                    )
            dims = page.evaluate(
                """w => {
                document.documentElement.style.width = w+'px';
                const svg = document.querySelector('.mermaid-block > svg');
                const measured = svg.getBoundingClientRect();
                const canonical = svg.surimonoWhole;
                return {widthPx:measured.width, heightPx:measured.height,
                  originalWidthPt:parseFloat(canonical.getAttribute('width')),
                  originalHeightPt:parseFloat(canonical.getAttribute('height'))};
            }""",
                width,
            )
            for actual, wanted in [
                (dims["widthPx"], dims["originalWidthPt"] * 1.25),
                (dims["heightPx"], dims["originalHeightPt"] * 1.25),
            ]:
                assert abs(actual - wanted) <= 0.05, (actual, wanted)
            for key in ("widthPt", "heightPt"):
                assert (
                    abs(result["placed"][key] - result["intrinsic"][key] * scale) < 1e-6
                )
            if image_dir is not None and engine == "webkit" and name.endswith("-100"):
                image_dir.mkdir(parents=True, exist_ok=True)
                page.locator(".mermaid-block > svg").screenshot(
                    path=image_dir / f"{name}.png"
                )
            rows.append(
                {
                    "id": name,
                    **result,
                    "geometry": dims,
                    "labelsVerified": list(LABELS),
                }
            )
        assert not page_errors and not network, (page_errors, network)
    return {
        "environment": environment,
        "cases": rows,
        **controls,
        "externalRequests": network,
        "pageErrors": page_errors,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--strict-environment", action="store_true")
    p.add_argument(
        "--report", type=Path, default=ROOT / "evidence/mac-proof-linux-v2.json"
    )
    p.add_argument("--capture-dir", type=Path)
    p.add_argument(
        "--pdf-dir", type=Path, help="A5の負の対照の実PDFを2枚保存するディレクトリ"
    )
    args = p.parse_args()
    drawings = args.report.parent / (args.report.stem + "-drawings")
    if args.report.exists() or drawings.exists():
        p.error("新しい検証記録の出力先を指定してください。")
    drawings.mkdir(parents=True)
    records = {
        engine: run_one(engine, args.strict_environment, args.capture_dir, args.pdf_dir, drawings)
        for engine in ("chromium", "webkit")
    }
    report = {
        "schema": 2,
        "drawings": drawings.name,
        "scope": "Browser-side staging on Linux; regular content world. Native macOS print, PDF and physical paper are pending.",
        "assetSHA256": {
            p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in INPUTS
        },
        "browsers": records,
    }
    write_json(args.report, report)
    print(json.dumps({k: len(v["cases"]) for k, v in records.items()}))


if __name__ == "__main__":
    main()
