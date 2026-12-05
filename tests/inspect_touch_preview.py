"""Exercise the font-free review recovery using touch and narrow viewports."""

import argparse
from pathlib import Path
import tempfile
from inspect_portable_preview import ROOT, browser_session, without_japanese_fonts
from browser_env import bundle_hashes, comparison_hashes, write_json


def check(engine, target):
    observed = []
    with (
        tempfile.TemporaryDirectory(prefix="zugumi-touch-") as d,
        without_japanese_fonts(Path(d)),
        browser_session(
            engine=engine, touch=True, dpr=2, viewport={"width": 390, "height": 844}
        ) as (ctx, meta, network),
    ):
        page = ctx.new_page()
        for width, height in ((344, 820), (390, 844), (768, 1024), (1100, 790)):
            page.set_viewport_size({"width": width, "height": height})
            page.goto(
                (ROOT / "comparison/index.html").as_uri()
                + "?manuscript=field-notes&engine=beautiful&theme=shoseki&mode=proof"
            )
            page.wait_for_selector('#papers[aria-busy="false"] .proof-help button')
            page.wait_for_function("""Array.from(document.querySelectorAll(".reference-slot img")).length===2 &&
              Array.from(document.querySelectorAll(".reference-slot img")).every(i=>i.naturalWidth>0)""")
            before = page.evaluate("""() => {
              const refs=[...document.querySelectorAll(".reference-slot img")].map(i=>i.getBoundingClientRect().width);
              const columns=[...document.querySelectorAll(".column")].map(c=>c.getBoundingClientRect());
              return {width:innerWidth, scrollWidth:document.documentElement.scrollWidth,
                ratio:refs[1]/refs[0], sameRow:Math.abs(columns[0].top-columns[1].top)<2,
                touches:navigator.maxTouchPoints};
            }""")
            if engine == "chromium":
                assert before["touches"] > 0
            assert (
                before["scrollWidth"] <= width
                and abs(before["ratio"] - 148 / 210) < 0.003
            ), before
            assert before["sameRow"] == (width > 690), before
            button = page.locator('[data-size="A5"] .proof-help button')
            page.evaluate("""() => {
              window.inputEvents = [];
              for (const type of ["touchstart","touchend","pointerdown","click"]) {
                document.addEventListener(type, e => window.inputEvents.push([type,e.pointerType || null]), {once:true});
              }
            }""")
            if before["touches"] > 0:
                button.tap()
                activation = "touch"
            else:
                button.click()
                activation = "mouse"
            events = page.evaluate("window.inputEvents")
            assert "click" in [event[0] for event in events], events
            if activation == "touch":
                assert ["pointerdown", "touch"] in events or any(
                    e[0] == "touchstart" for e in events
                ), events
            page.wait_for_selector(
                '#papers[aria-busy="false"] [data-size="A5"] .save:visible'
            )
            assert (
                page.locator("#mode").input_value() == "view"
                and page.locator(".drawing svg").count() == 2
            )
            if engine == "chromium" and width == 390:
                page.evaluate("window.scrollTo(0,0)")
                page.screenshot(path=target / "touch-390.png")
            observed.append(
                {
                    "viewport": [width, height],
                    **before,
                    "activation": activation,
                    "inputEvents": events,
                    "viewSVGs": 2,
                }
            )
        assert not network, network
        return {
            "engine": engine,
            "version": meta[engine],
            "systemJapaneseFonts": 0,
            "touchEmulation": all(row["activation"] == "touch" for row in observed),
            "checks": observed,
            "externalRequests": network,
            "bundleSHA256": bundle_hashes(),
            "comparisonSHA256": comparison_hashes(),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", required=True, choices=["chromium", "webkit"])
    args = parser.parse_args()
    target = ROOT / "evidence/portable-preview"
    target.mkdir(exist_ok=True, parents=True)
    result = check(args.browser, target)
    write_json(target / ("touch-" + args.browser + ".json"), result)
    print(args.browser, len(result["checks"]), "touch viewports")
