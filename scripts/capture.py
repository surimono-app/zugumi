"""Generate print specimens and compare them against the accepted PNGs offline."""

import argparse
from collections import Counter
import json
from pathlib import Path
import tempfile
from PIL import Image, ImageChops, ImageStat
from browser_env import comparison_hashes
from browser_env import (
    bundle_hashes,
    ROOT,
    browser_session,
    clean_consumer,
    render,
    write_json,
)

THEMES = {
    "sumikei": "墨罫",
    "shoseki": "書籍",
    "chohyo": "帳票",
    "shiokaze": "潮風出版",
}
ENGINES = {
    "print": "Zugumi 印刷向け",
    "mermaid": "Mermaid 標準",
    "beautiful": "Beautiful Mermaid",
}
CSS_MM = 96 / 25.4
EXTERNAL = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
PAPER_HTML = """<!doctype html><html lang="ja"><meta charset="utf-8"><style>
*{box-sizing:border-box}html,body{margin:0;background:white;color:#26362d;font-family:'Noto Sans CJK JP',sans-serif}
article{position:relative;background:white;overflow:hidden}header,footer{position:absolute;left:15mm;right:15mm;display:flex;align-items:center;justify-content:space-between;color:#415349;font-size:7.5pt}
header{top:5mm;border-bottom:0.4pt solid #bac4bd;padding-bottom:1.6mm}footer{bottom:5mm;border-top:0.4pt solid #bac4bd;padding-top:1.3mm}
.frame{position:absolute;top:15mm;left:15mm;right:15mm;bottom:15mm}.figure{position:relative;left:50%;width:max-content;transform-origin:top center}.figure svg{display:block}
@media print{html,body,article{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
</style><article><header><span>自然観察通信の編集工程</span><span id="theme"></span></header><div class="frame"><div class="figure"></div></div><footer><span id="engine"></span><span id="scale"></span></footer></article></html>"""


def capture(output, strict):
    figures = output / "specimens"
    figures.mkdir(parents=True, exist_ok=True)
    manifest = []
    with (
        browser_session(
            strict=strict, dpr=2, viewport={"width": 1000, "height": 1250}
        ) as (ctx, meta, net),
        clean_consumer(ctx) as consumer,
    ):
        sheet = ctx.new_page()
        for engine, title in ENGINES.items():
            for theme, title_theme in THEMES.items():
                for size, width, height in [("A4", 210, 297), ("A5", 148, 210)]:
                    key = f"{engine}-{theme}-{size.lower()}"
                    r = render(
                        consumer,
                        engine=engine,
                        theme=EXTERNAL if theme == "shiokaze" else theme,
                        paper=size,
                        mode="view",
                        allowOverflow=True,
                    )
                    if not r["ok"]:
                        raise RuntimeError(f"{key}: {r['diagnostics']}")
                    placed = r["placement"]["after"]
                    fit = min(
                        1,
                        (width - 30) * 72 / 25.4 / placed["widthPt"],
                        (height - 30) * 72 / 25.4 / placed["heightPt"],
                    )
                    (figures / f"{key}.svg").write_text(r["svg"])
                    sheet.set_content(PAPER_HTML)
                    sheet.add_style_tag(
                        content=f"article{{width:{width}mm;height:{height}mm}}@page{{size:{width}mm {height}mm;margin:0}}"
                    )
                    sheet.evaluate(
                        """({svg,theme,engine,size,fit})=>{
                      const figure=document.querySelector('.figure');
                      figure.append(document.importNode(new DOMParser().parseFromString(svg,'image/svg+xml').documentElement,true));
                      figure.style.transform=`translateX(-50%) scale(${fit})`;
                      document.querySelector('#theme').textContent=theme;
                      document.querySelector('#engine').textContent=engine;
                      document.querySelector('#scale').textContent=(fit<.99999?'全体見本 '+(fit*100).toFixed(1)+'%':'原寸')+'　'+size;
                    }""",
                        {
                            "svg": r["svg"],
                            "theme": title_theme,
                            "engine": title,
                            "size": size,
                            "fit": fit,
                        },
                    )
                    sheet.evaluate("document.fonts.ready")
                    png = figures / f"{key}.png"
                    sheet.locator("article").screenshot(path=png, animations="disabled")
                    roles = sheet.locator("[data-zg-role]").evaluate_all(
                        "nodes=>nodes.map(n=>n.getAttribute('data-zg-role'))"
                    )
                    summary = {
                        "key": key,
                        "engine": engine,
                        "theme": theme,
                        "paper": size,
                        "fits": r["fits"],
                        "beforePt": r["placement"]["before"],
                        "afterPt": placed,
                        "viewBox": r["viewBox"],
                        "paperPreviewScale": fit,
                        "fonts": r["fonts"],
                        "textRoles": dict(Counter(roles)),
                        "samples": len(r["placement"]["samples"]),
                        "diagnostics": r["diagnostics"],
                    }
                    if engine == "print":
                        if not r["fits"] or abs(fit - 1) > 1e-7:
                            raise RuntimeError(
                                f"representative print diagram outside page: {key}"
                            )
                        # Same CSS-pixel rectangle at both paper sizes and for every theme.
                        anchor = sheet.locator('[data-node="outline"]').bounding_box()
                        if not anchor:
                            raise RuntimeError("missing merge anchor")
                        left = max(
                            0,
                            min(
                                width * CSS_MM - 388,
                                anchor["x"] + anchor["width"] / 2 - 194,
                            ),
                        )
                        top = max(0, anchor["y"] - 96)
                        crop = (
                            round(left * 2),
                            round(top * 2),
                            round((left + 388) * 2),
                            round((top + 154) * 2),
                        )
                        with Image.open(png) as im:
                            im.crop(crop).save(figures / f"{key}-merge.png")
                        summary["mergeCropPixels"] = crop
                        if theme in ["sumikei", "shoseki"]:
                            sheet.pdf(
                                path=figures / f"{key}.pdf",
                                print_background=True,
                                prefer_css_page_size=True,
                            )
                    manifest.append(summary)
        sheet.close()
        screen = ctx.new_page()
        screen.set_viewport_size({"width": 1400, "height": 1050})
        screen.goto((ROOT / "comparison/index.html").as_uri())
        screen.wait_for_selector("#papers[aria-busy=false] .drawing svg", timeout=60000)
        screen.screenshot(path=output / "comparison.png", full_page=True, scale="css")
        screen.close()
        if net:
            raise RuntimeError(f"unexpected external requests: {net!r}")
    write_json(
        output / "specimens.json",
        {
            "bundleSHA256": bundle_hashes(),
            "comparisonSHA256": comparison_hashes(),
            "environment": meta,
            "offlineRequests": net,
            "figures": manifest,
        },
    )
    return manifest


def compare(reference, candidate):
    errors = []
    expected = {
        p.relative_to(reference) for p in (reference / "specimens").glob("*.png")
    } | {Path("comparison.png")}
    actual = {
        p.relative_to(candidate) for p in (candidate / "specimens").glob("*.png")
    } | {Path("comparison.png")}
    if expected != actual:
        errors.append(f"Missing or extra images: {expected ^ actual}")
    for path in sorted(actual & expected):
        with Image.open(reference / path) as a, Image.open(candidate / path) as b:
            if a.size != b.size:
                errors.append(f"{path}: changed from {a.size} to {b.size}")
                continue
            delta = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
            if delta.getbbox():
                errors.append(
                    f"{path}: first differing region {delta.getbbox()}, mean RGB delta {ImageStat.Stat(delta).mean}"
                )
    if errors:
        raise RuntimeError("\n".join(errors))
    write_json(
        reference / "pixel-regression.json",
        {
            "bundleSHA256": bundle_hashes(),
            "comparisonSHA256": comparison_hashes(),
            "filesCompared": len(expected),
            "differingPixels": 0,
            "files": [str(p) for p in sorted(expected)],
        },
    )
    print(
        f"{len(expected)} PNGs exactly matched at the pinned viewport, fonts, browser and DPR."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "evidence")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--strict-environment", action="store_true")
    args = parser.parse_args()
    if args.verify:
        with tempfile.TemporaryDirectory(prefix="zugumi-pixels-") as temporary:
            candidate = Path(temporary)
            capture(candidate, True)
            compare(args.out, candidate)
    else:
        manifest = capture(args.out, args.strict_environment)
        print(f"{len(manifest)} specimens generated")
