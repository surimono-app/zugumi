"""Print each comparison pair to a bookmarked PDF from the actual offline UI."""

import argparse
from pathlib import Path
import tempfile
import hashlib
import fitz
from browser_env import (
    ROOT,
    browser_session,
    comparison_hashes,
    bundle_hashes,
    write_json,
)

ENGINES = {
    "print": "図組 印刷向け",
    "mermaid": "Mermaid 標準",
    "beautiful": "Beautiful Mermaid",
}
THEMES = {
    "sumikei": "墨罫",
    "shoseki": "書籍",
    "chohyo": "帳票",
    "shiokaze": "潮風出版",
}
SIZES = {"A4": (210, 297), "A5": (148, 210)}


def label_printed_samples(page):
    """Keep the displayed scale and viewing status on each exported paper."""
    return page.locator(".column").evaluate_all(r"""columns => columns.map(column => {
        const info = column.querySelector(".dimensions").textContent;
        const scale = info.match(/全体見本は ([0-9.]+)%/)?.[1] ??
          (info.includes("追加縮小なし") ? "100" : undefined);
        if (!scale) throw Error("Cannot determine the displayed paper scale");
        const footer = column.querySelector(".folio span");
        footer.textContent = footer.textContent + "　閲覧見本 " + scale + "%";
        return Number(scale);
    })""")


def make(output, strict):
    evidence = []
    with (
        tempfile.TemporaryDirectory(prefix="zugumi-printed-samples-") as d,
        browser_session(strict=strict) as (ctx, meta, network),
        fitz.open() as document,
    ):
        target = Path(d)
        page = ctx.new_page()
        toc = []
        for engine, name in ENGINES.items():
            toc.append([1, name, len(document) + 1])
            for theme, label in THEMES.items():
                page.goto(
                    (ROOT / "comparison/index.html").as_uri()
                    + f"?manuscript=field-notes&engine={engine}&theme={theme}&mode=view"
                )
                page.wait_for_selector('#papers[aria-busy="false"] .drawing svg')
                assert page.locator(".drawing svg").count() == 2
                dims = page.locator(".dimensions").all_text_contents()
                scales = label_printed_samples(page)
                local = target / f"{engine}-{theme}.pdf"
                page.pdf(path=local, prefer_css_page_size=True, print_background=True)
                with fitz.open(local) as sheet_pair:
                    assert len(sheet_pair) == 2, local
                    toc.append([2, label, len(document) + 1])
                    for i, (size, (w, h)) in enumerate(SIZES.items()):
                        p = sheet_pair[i]
                        clean = "".join(p.get_text().split())
                        assert "閲覧見本" in clean and "%" in clean, clean
                        for expected in [
                            "自然観察通信の編集工程",
                            "配布部数を記録する",
                            "取材と資料集め",
                        ]:
                            assert expected in clean, (
                                engine,
                                theme,
                                size,
                                expected,
                                clean,
                            )
                        assert (
                            max(
                                abs(n * 25.4 / 72 - expected)
                                for n, expected in zip(
                                    (p.rect.width, p.rect.height), (w, h)
                                )
                            )
                            < 0.7
                        )
                        toc.append([3, size, len(document) + i + 1])
                        evidence.append(
                            {
                                "page": len(document) + i + 1,
                                "engine": engine,
                                "theme": theme,
                                "paper": size,
                                "widthPt": p.rect.width,
                                "heightPt": p.rect.height,
                                "placement": dims[i],
                                "viewPercent": scales[i],
                            }
                        )
                    document.insert_pdf(sheet_pair)
        assert not network, network
        document.set_toc(toc)
        document.set_metadata(
            {
                "title": "図組　自然観察通信の紙面見本（3方式・4テーマ・A4/A5）",
                "author": "Zugumi",
                "subject": "比較画面の閲覧モードで表示した24枚。縮小率は各ページのフッターに表示。",
            }
        )
        document.save(output, deflate=True, garbage=4, no_new_id=True)
    with fitz.open(output) as final:
        assert len(final) == 24 and len(final.get_toc()) == 39
        for row, page in zip(evidence, final):
            assert "配布部数を記録する" in "".join(page.get_text().split()), row
    return {
        "bundleSHA256": bundle_hashes(),
        "comparisonSHA256": comparison_hashes(),
        "browser": meta,
        "mode": "view",
        "networkRequests": [],
        "pdfSHA256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "bookmarks": 39,
        "pages": evidence,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "evidence/paper-samples.pdf")
    p.add_argument("--strict-environment", action="store_true")
    a = p.parse_args()
    write_json(a.output.with_suffix(".json"), make(a.output, a.strict_environment))
    print(a.output)
