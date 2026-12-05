"""Measure architecture, UML, data, PR and operations manuscripts using actual offline renderers."""

import argparse
import base64
import json
import re
import shutil
from hashlib import sha256
from html import escape
from math import isfinite
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from make_systems_fonts import FAMILY, FIXTURES, LICENSE, OUT, build_shared, glyph_woff

PAPERS = {"A4": (180, 267), "A5": (118, 180)}
PX_MM = 25.4 / 96
SCRIPTS = Path(__file__).parent


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_anchors(art, row):
    labels = "".join("".join(art["labels"]).split())
    for anchor in row["anchors"]:
        if "".join(anchor.split()) not in labels:
            raise ValueError(f"{row['id']}: label {anchor} missing in {art['labels']}")
    assert art["families"] == [FAMILY], (row["id"], art["families"])


def write_figure(art, file, width_mm, height_mm, title):
    markup = art["svg"]
    # Node labels, edge captions, automatic sequence numbers and native type annotations.
    chars = "".join(sorted({c for t in art["labels"] for c in t if c.isprintable()}))
    data = glyph_woff(chars)
    css = f'@font-face{{font-family:"{FAMILY}";src:url(data:font/woff;base64,{data}) format("woff");font-weight:normal;font-style:normal}}'
    # Preserve standard geometry and root selectors, including markers bound to the original id.
    head, body = markup.split(">", 1)
    head = re.sub(r' (width|height)="[^"]*"', "", head)
    head = re.sub(
        r' (role|aria-label|aria-labelledby|aria-describedby)="[^"]*"', "", head
    )
    head += f' width="{width_mm:.6f}mm" height="{height_mm:.6f}mm" role="img" aria-label="{escape(title)}"'
    extra = f"<title>{escape(title)}</title><metadata>{escape(LICENSE)}</metadata><style>{css}</style>"
    file.write_text(head + ">" + extra + body)


def record(art, row, size, kind, browser, fold=None, diagnostics=None):
    verify_anchors(art, row)
    w, h = (a * PX_MM for a in art["viewBox"][2:])
    assert all(isfinite(a) and a > 0 for a in (w, h))
    limit_w, limit_h = PAPERS[size]
    scale = min(1, limit_w / w, limit_h / h)
    actual_w, actual_h = w * scale, h * scale
    output = f"svg/{row['id']}-{kind}-{size.lower()}.svg"
    if browser == "chromium":
        write_figure(art, OUT / output, actual_w, actual_h, row["title"])
    measurement = {
        "figure": output,
        "scale": round(scale, 5),
        "widthMm": round(actual_w, 3),
        "heightMm": round(actual_h, 3),
        "intrinsicMm": [round(w, 3), round(h, 3)],
        "minTextPt": round(art["minCssPx"] * 0.75 * scale, 3),
        "textPieces": art["textPieces"],
        "roleAnchors": row["anchors"],
        "outsideLabels": art["outside"],
    }
    if browser == "chromium":
        measurement["svgSHA256"] = digest(OUT / output)
    if kind == "standard":
        placement = art["placement"]
        assert abs(placement["smallestTextPt"] - measurement["minTextPt"]) < 0.05, (
            row["id"], size, placement, measurement
        )
        measurement["profile"] = placement["profile"]
        measurement["considered"] = placement["considered"]
        measurement["overlappingLabels"] = placement["overlappingLabels"]
    if kind == "print":
        measurement["fold"] = (
            {k: fold[k] for k in ("axis", "lanes", "style") if k in fold}
            if fold
            else None
        )
        measurement["diagnosticCodes"] = list(
            dict.fromkeys(d["code"] for d in diagnostics)
        )
    return measurement


def collect(engine):
    rows = json.loads((FIXTURES / "manifest.json").read_text())["cases"]
    (OUT / "svg").mkdir(parents=True, exist_ok=True)
    data = {}
    core_hash = digest(ROOT / "dist/zugumi.js")
    encoded = base64.b64encode((OUT / "system-sans.woff").read_bytes()).decode()
    native_script = (SCRIPTS / "systems_native.js").read_text()
    # Each batch releases upstream layout caches before measuring the next group.
    for start in range(0, len(rows), 8):
        with (
            browser_session(engine=engine) as (ctx, env, requests),
            clean_consumer(ctx, with_beautiful=False) as standard,
            clean_consumer(ctx, with_beautiful=False) as print_page,
        ):
            for page in (standard, print_page):
                page.evaluate(native_script)
                page.evaluate("x=>ZugumiSystemProofs.prepareFont(x)", encoded)
            for row in rows[start : start + 8]:
                source = (FIXTURES / (row["id"] + ".mmd")).read_text()
                doc = {
                    "id": row["id"],
                    "type": row["type"],
                    "sourceSHA256": sha256(source.encode()).hexdigest(),
                    "papers": {},
                }
                options = {} if "%% zugumi:" in source else {"paperFold": "auto"}
                for size in PAPERS:
                    variants = doc["papers"][size] = {}
                    native = standard.evaluate(
                        "args=>ZugumiSystemProofs.standard(args)",
                        {"source": source, "size": size},
                    )
                    variants["standard"] = record(native, row, size, "standard", engine)
                    if row["type"] == "flowchart":
                        result = render(
                            print_page,
                            source,
                            "print",
                            "sumikei",
                            size,
                            mode="proof",
                            additionalFonts=[FAMILY],
                            **options,
                        )
                        if not result["ok"]:
                            result = render(
                                print_page,
                                source,
                                "print",
                                "sumikei",
                                size,
                                mode="view",
                                allowOverflow=True,
                                additionalFonts=[FAMILY],
                                **options,
                            )
                        if not result["ok"]:
                            raise ValueError((row["id"], size, result["diagnostics"]))
                        print_art = print_page.evaluate(
                            "svg=>ZugumiSystemProofs.measure(svg)", result["svg"]
                        )
                        layout = result["layout"]
                        routes = print_page.evaluate("layout=>Zugumi.inspectLayoutRoutes(layout)", layout)
                        variants["print"] = record(
                            print_art,
                            row,
                            size,
                            "print",
                            engine,
                            layout.get("fold"),
                            result["diagnostics"],
                        )
                        variants["print"]["routes"] = {
                            k: routes[k] for k in ("crossings", "contacts", "bends", "shortApproaches")
                        }
                        if fit := layout.get("printFit"):
                            variants["print"]["fit"] = {
                                k: fit[k] for k in ("strategy", "bodyPt", "candidates", "scoreParts")
                            }
                data[row["id"]] = doc
                print(engine, row["id"], flush=True)
            assert not requests, requests
            version = print_page.evaluate("Zugumi.version")
    assert digest(ROOT / "dist/zugumi.js") == core_hash, "Renderer changed during measurement"
    output = {
        "zugumiVersion": version,
        "browser": engine,
        "browserVersion": env[engine],
        "mermaidVersion": "12.2.0",
        "mermaidSHA256": digest(ROOT / "comparison/vendor/mermaid-12.2.0.min.js"),
        "zugumiSHA256": core_hash,
        "fontSHA256": digest(OUT / "system-sans.woff"),
        "fontSourceSHA256": env["fonts"][FAMILY]["sha256"],
        "rendererOptionsSHA256": digest(SCRIPTS / "systems_native.js"),
        "paperBodyMm": PAPERS,
        "externalRequests": requests,
        "cases": list(data.values()),
    }
    write_json(OUT / f"measurements-{engine}.json", output)
    return output


def prepare():
    docs = build_shared()
    source_dir = OUT / "sources"
    source_dir.mkdir(parents=True, exist_ok=True)
    groups = dict(
        architecture="アーキテクチャ", interaction="相互作用・API", domain="ドメインモデル",
        data="データ設計・移行", review="プルリクエスト", operations="リリース・運用",
    )
    guide = [
        "# システム開発の図例", "",
        f"{len(docs)}本のMermaid原稿を収録しています。各ファイルはUTF-8テキストです。",
        "PR本文に貼るときは、原稿を ```mermaid と ``` で囲みます。図組の折り返し指定はMermaidのコメントとして扱えます。", "",
    ]
    for category, title in groups.items():
        guide.extend([f"## {title}", ""])
        for row in docs:
            if row["category"] == category:
                guide.extend([f"### [{row['title']}]({row['id']}.mmd)", "",
                              row["purpose"], "", f"確認すること　{row['check']}", ""])
    with ZipFile(OUT / "manuscripts.zip", "w") as archive:
        index = ZipInfo("README.md", (2026, 1, 1, 0, 0, 0))
        index.compress_type = ZIP_DEFLATED
        archive.writestr(index, "\n".join(guide))
        for doc in docs:
            name = doc["id"] + ".mmd"
            shutil.copyfile(FIXTURES / name, source_dir / name)
            info = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, (source_dir / name).read_bytes())
        info = ZipInfo("manifest.json", (2026, 1, 1, 0, 0, 0))
        info.compress_type = ZIP_DEFLATED
        archive.writestr(info, (FIXTURES / "manifest.json").read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"])
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare()
    if args.browser:
        collect(args.browser)
