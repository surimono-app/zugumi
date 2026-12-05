"""Follow the normal download links on the packaged file: comparison page."""

import argparse
from pathlib import Path
import tempfile
from xml.etree import ElementTree as ET
from browser_env import comparison_hashes
from browser_env import ROOT, browser_session, bundle_hashes, write_json


def inspect(browser, strict):
    rows = []
    with (
        browser_session(strict=strict, engine=browser) as (ctx, meta, network),
        tempfile.TemporaryDirectory() as directory,
    ):
        page = ctx.new_page()

        def choose(source, engine="print", mode="view"):
            page.goto(
                (ROOT / "comparison/index.html").as_uri()
                + f"?manuscript={source}&engine={engine}&mode={mode}"
            )
            page.wait_for_selector('#papers[aria-busy="false"]')

        def download(source, size):
            section = page.locator(f'section[data-size="{size}"]')
            link = section.locator(".save")
            with page.expect_download(timeout=15000) as pending:
                link.click()
            chosen = pending.value
            if chosen.failure():
                raise RuntimeError(chosen.failure())
            path = Path(directory) / chosen.suggested_filename
            chosen.save_as(path)
            svg = ET.parse(path).getroot()
            assert svg.tag == "{http://www.w3.org/2000/svg}svg" and svg.get(
                "width"
            ).endswith("pt")
            assert not any(
                e.tag.endswith(("script", "foreignObject", "image")) for e in svg.iter()
            )
            return {
                "file": chosen.suggested_filename,
                "source": source,
                "paper": size,
                "widthPt": float(svg.get("width")[:-2]),
                "heightPt": float(svg.get("height")[:-2]),
                "bytes": path.stat().st_size,
            }, svg

        for engine in ("print", "mermaid", "beautiful"):
            choose("field-notes", engine)
            for size in ("A4", "A5"):
                row, svg = download("field-notes", size)
                row["engine"] = engine
                assert sum(e.get("data-zg-role") == "node" for e in svg.iter()) == 14
                assert sum(e.get("data-zg-rule") == "edge" for e in svg.iter()) == 14
                assert "配布部数を記録する" in "".join(svg.itertext())
                rows.append(row)
        choose("long-chain")
        row, svg = download("long-chain", "A5")
        assert (
            row["heightPt"] > 180 * 72 / 25.4
            and sum(e.get("data-zg-role") == "node" for e in svg.iter()) == 26
        )
        assert "台帳を閉じる" in "".join(svg.itertext())
        rows.append(row)
        choose("semicolon", "beautiful", "proof")
        links = page.locator(".save")
        assert links.count() == 2
        assert all(
            not link.is_visible() and link.get_attribute("href") is None
            for link in links.all()
        )
        assert page.locator(".failure").count() == 2
        assert not network, network
    write_json(
        ROOT / f"evidence/{browser}-downloads.json",
        {
            "bundleSHA256": bundle_hashes(),
            "comparisonSHA256": comparison_hashes(),
            "environment": meta,
            "downloads": rows,
            "incompatibleProofHidesBothLinks": True,
            "externalRequests": network,
        },
    )
    print(
        f"{browser}: 7 actual SVG downloads, full 26-node overflow export and hidden unavailable links verified."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--strict-environment", action="store_true")
    a = parser.parse_args()
    inspect(a.browser, a.strict_environment)
