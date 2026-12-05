"""Check that a machine with just one installed Japanese family gets the other one."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from xml.etree import ElementTree as ET

from inspect_portable_preview import ROOT, browser_session, local_font_fixture
from browser_env import bundle_hashes, comparison_hashes, write_json


def run(engine, installed, source, families):
    with (
        tempfile.TemporaryDirectory(prefix="zugumi-partial-font-") as folder,
        local_font_fixture(Path(folder), [source]),
        browser_session(engine=engine) as (ctx, meta, network),
    ):
        page = ctx.new_page()
        page.goto(
            (ROOT / "comparison/index.html").as_uri()
            + "?manuscript=field-notes&engine=print&theme=shoseki&mode=proof"
        )
        page.wait_for_selector('#papers[aria-busy="false"]')
        assert page.locator(".drawing svg").count() == 2, page.locator(
            ".failure"
        ).all_text_contents()
        local = page.evaluate("families=>Zugumi.localFontNames(families)", families)
        assert local == [installed], local
        added = page.evaluate("""Array.from(document.fonts).filter(
              f => f.family.startsWith("Noto") && f.status === "loaded").map(f=>f.family)""")
        missing = next(f for f in families if f != installed)
        assert added == [missing], added
        with page.expect_download() as event:
            page.locator('[data-size="A5"] .save').click()
        svg_file = Path(folder) / "export.svg"
        event.value.save_as(svg_file)
        tree = ET.fromstring(svg_file.read_bytes())
        ns = "{http://www.w3.org/2000/svg}"
        rules = "\n".join(t.text or "" for t in tree.iter(ns + "style"))
        embedded = re.findall(r'@font-face\{font-family:"([^"]+)"', rules)
        assert embedded == [missing] and "SIL OPEN FONT LICENSE" in "".join(
            tree.itertext()
        )
        external = list(network)
        assert not external
        return {
            "browserVersion": meta[engine],
            "installedFamily": installed,
            "sourceCollectionSHA256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "discoveredLocalFamilies": local,
            "addedWebFaces": added,
            "embeddedInExport": embedded,
            "proofSVGs": 2,
            "downloadBytes": svg_file.stat().st_size,
            "externalRequests": external,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    args = parser.parse_args()
    pinned = json.loads((ROOT / "scripts/browser-lock.json").read_text())["fonts"]
    records = []
    for family, digest in pinned.items():
        source = Path(
            subprocess.check_output(["fc-match", "-f", "%{file}", family], text=True)
        ).resolve()
        assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
        records.append(run(args.browser, family, source, list(pinned)))
    out = {
        "browser": args.browser,
        "cases": records,
        "bundleSHA256": bundle_hashes(),
        "comparisonSHA256": comparison_hashes(),
    }
    write_json(ROOT / f"evidence/portable-preview/mixed-{args.browser}.json", out)
    print(args.browser, len(records), "partial font inventories")
