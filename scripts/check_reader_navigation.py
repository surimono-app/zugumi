"""Follow the developer-kit links locally and compare live settings to the atlas."""

import argparse
import json
import re
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
from urllib.parse import parse_qsl, unquote, urlsplit

from playwright.sync_api import expect

from browser_env import ROOT, browser_session, write_json


def document_path(url):
    return Path(unquote(urlsplit(url).path))


def wait_live(page):
    page.locator('#papers[aria-busy="false"]').wait_for()


def live_case(page, doc, paper, mode, *, edited=False):
    wait_live(page)
    row = doc["samples"][paper][mode]
    expected = {
        "manuscript": doc["id"],
        "theme": doc.get("theme", "shoseki"),
        "paper-fold": mode if mode in ("off", "auto") else "manual",
        "engine": "print",
        "mode": "proof" if row["proof"] else "view",
    }
    if mode in ("snake", "return", "manual"):
        expected["fold-lanes"] = "3"
        expected["fold-style"] = "auto" if mode == "manual" else mode
    for element, value in expected.items():
        assert page.input_value("#" + element) == value, (doc["id"], element, value)
    if not edited:
        assert page.locator("#source").text_content().strip() == doc["source"].strip()
    sheet = page.locator(f'.column[data-size="{paper}"]')
    svg = sheet.locator(".drawing > svg")
    assert svg.count() == 1, (doc["id"], mode, sheet.inner_text())
    assert svg.locator("[data-node]").count() == row["nodes"]
    dimensions = re.search(
        r"配置寸法 ([.\d]+) × ([.\d]+) mm", sheet.locator(".dimensions").inner_text()
    )
    assert dimensions, sheet.inner_text()
    size = [float(n) for n in dimensions.groups()]
    assert all(abs(a - b) <= 0.03 for a, b in zip(size, row["size"])), (
        doc["id"],
        paper,
        mode,
        size,
        row["size"],
    )
    return {
        "case": doc["id"],
        "paper": paper,
        "fold": mode,
        "mode": expected["mode"],
        "sizeMm": size,
    }


def check_cards(page, docs):
    # Change the actual selectors. Each selected card has its own public hyperlink.
    return page.evaluate(
        """docs => {
      const select=(id,value) => {const el=document.getElementById(id);el.value=value;el.dispatchEvent(new Event("change"));};
      let settings=0,view=0;
      for (const doc of docs) {
        select("case",doc.id);
        for (const [paper,modes] of Object.entries(doc.samples)) {
          document.querySelector('[name=paper][value='+paper+']').click();
          for (const [mode,r] of Object.entries(modes)) {
            select("left",mode);select("right",mode);
            for (const a of document.querySelectorAll("#boards article")) {
              const url=new URL(a.querySelector(".edit").href), p=url.searchParams, manual=!["auto","off"].includes(mode);
              const expected={manuscript:doc.id,theme:doc.theme||"shoseki",engine:"print",mode:r.proof?"proof":"view",focusPaper:paper,paperFold:manual?"manual":mode};
              if(manual) Object.assign(expected,{paperFoldLanes:"3",paperFoldStyle:mode==="manual"?"auto":mode});
              if(Object.keys(expected).length!==p.size || !Object.entries(expected).every(([k,v])=>p.get(k)===v) ||
                 !a.querySelector(".art").href.endsWith("/"+r.file)) throw Error(doc.id+"/"+paper+"/"+mode+": "+p);
            }
            settings++;if (!r.proof) view++;
          }
        }
      }
      return {settings,view};
    }""",
        list(docs.values()),
    )


def test(engine):
    folder = ROOT / "evidence/rc9/patterns"
    payload = json.loads(
        (folder / "samples.js").read_text().split(" = ", 1)[1].rstrip(";\n")
    )
    docs = {d["id"]: d for d in payload["cases"]}
    collected, errors = [], []
    with (
        TemporaryDirectory(prefix="zugumi-reader-") as name,
        browser_session(engine=engine, strict=True) as (context, meta, network),
    ):
        # OPEN.html is copied to this exact location by package_candidate.py.
        directory = Path(name)
        copyfile(ROOT / "distribution/open-kit.html", directory / "OPEN.html")
        kit = directory / "zugumi"
        # A real extracted kit has ordinary files. WebKit forbids following a
        # symlink to live resources outside the directory of a local document.
        for path in ("dist", "comparison", "distribution", "evidence/rc9"):
            copytree(ROOT / path, kit / path)
        cover = Path("evidence/rc7/fold-workbench.png")
        (kit / cover).parent.mkdir(parents=True)
        copyfile(ROOT / cover, kit / cover)
        page = context.new_page()
        page.set_viewport_size({"width": 390, "height": 840})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((directory / "OPEN.html").as_uri())
        page.locator("#proofreading").click()
        for case, section in (
            ("nested-exit-LR-05", "nested-exit-LR-05"),
            ("nested-exit-RL-11", "nested-exit-RL-11"),
            ("nested-exit-TB-03", "corners"),
        ):
            page.locator(f'#{section} a[href*="comparison/index"]').click()
            collected.append(live_case(page, docs[case], "A5", "auto"))
            assert page.locator("[data-size=A5]").bounding_box()["y"] < 100
            page.go_back()
        page.locator('nav a[href="patterns/index.html"]').click()
        expect(page.locator("#case")).to_have_value("proof-tb")
        all_cards = {"settings": 0, "view": 0}
        # The Cartesian product is not one reader rapidly changing controls.
        # WebKit throttles history updates within a document. Give each small
        # group its own tab and leave the actual navigation history untouched.
        items = list(docs.items())
        for index in range(0, len(items), 2):
            matrix_page = context.new_page()
            matrix_page.on("pageerror", lambda e: errors.append(str(e)))
            matrix_page.goto(page.url)
            counts = check_cards(matrix_page, dict(items[index : index + 2]))
            for key, value in counts.items():
                all_cards[key] += value
            matrix_page.close()
        # A4 must carry through even when the link is opened in another tab.
        page.check("[name=paper][value=A4]")
        page.select_option("#case", "proof-bt")
        previous_url = page.url
        link = page.locator("#catalog a").filter(
            has_text=docs["nested-exit-RL-11"]["title"]
        )
        copy_url = link.get_attribute("href")
        assert dict(parse_qsl(urlsplit(copy_url).query))["paper"] == "A4"
        link.click()
        page.wait_for_url(copy_url)
        expect(page.locator("#case")).to_have_value("nested-exit-RL-11")
        expect(page.locator("[name=paper][value=A4]")).to_be_checked()
        page.go_back()
        page.wait_for_url(previous_url)
        expect(page.locator("#case")).to_have_value("proof-bt")
        page.go_forward()
        page.wait_for_url(copy_url)
        expect(page.locator("#case")).to_have_value("nested-exit-RL-11")
        for case, paper, mode in [
            ("nested-exit-LR-05", "A5", "off"),
            ("nested-exit-RL-11", "A5", "return"),
            ("nested-exit-TB-03", "A5", "auto"),
            ("proof-lr", "A5", "snake"),
            ("port-relay", "A5", "manual"),
            ("independent-desks", "A5", "off"),
            ("archive-nesting", "A4", "return"),
            ("proof-bt", "A4", "snake"),
            ("cross-index", "A4", "manual"),
            ("proof-rl", "A4", "auto"),
            ("six-steps", "A4", "off"),
        ]:
            page.select_option("#case", case)
            page.check(f"[name=paper][value={paper}]")
            page.select_option("#right", mode)
            page.locator("#boards .edit").nth(1).click()
            collected.append(live_case(page, docs[case], paper, mode))
            if case == "nested-exit-LR-05":
                page.click("#open-editor")
                assert (
                    page.input_value("#draft").strip() == docs[case]["source"].strip()
                )
                page.fill(
                    "#draft", docs[case]["source"].replace("地図を公開", "地図を校閲")
                )
                page.click("#apply-draft")
                page.wait_for_function(
                    "document.querySelector('#source').textContent.includes('地図を校閲') && document.querySelector('#papers').getAttribute('aria-busy')==='false'"
                )
            page.go_back()
            assert (page.input_value("#case"), page.input_value("#right")) == (
                case,
                mode,
            )
            assert page.is_checked(f"[name=paper][value={paper}]")
            if case == "nested-exit-LR-05":
                page.go_forward()
                wait_live(page)
                assert "地図を校閲" in page.locator("#source").text_content()
                page.go_back()
        # Native PDF viewers can open the local document or download it. Check
        # that clicking the actual print link requests the verified PDF.
        print_link = page.locator('.downloads a[href$=".pdf"]')
        pdf_url = print_link.evaluate("a=>a.href")
        pdf = document_path(pdf_url)
        assert pdf.read_bytes().startswith(b"%PDF-")
        assert pdf == kit / "evidence/rc9/patterns/a5-reading.pdf"
        assert pdf.read_bytes() == (folder / "a5-reading.pdf").read_bytes()
        with page.expect_request(lambda request: request.url == pdf_url):
            print_link.click()
        page.close()
        assert not errors and not network, (errors, network)
    return {
        "engine": engine,
        "version": meta[engine],
        "coreSHA256": payload["coreSHA256"],
        "allCards": all_cards,
        "liveVisits": collected,
        "catalogueBackForward": True,
        "appliedEditAfterForward": True,
        "printDocument": pdf.name,
        "pageErrors": errors,
        "externalRequests": network,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = test(args.browser)
    write_json(args.output, result)
    print(result["engine"], result["allCards"], len(result["liveVisits"]))
