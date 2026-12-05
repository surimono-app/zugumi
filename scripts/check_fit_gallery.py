"""Check every interactive proof at phone and desktop widths, using only packaged files."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from browser_env import ROOT, browser_session, write_json

GALLERY = ROOT / "evidence/rc11/paper-fit/index.html"


def inspect(args):
    report = {}
    expected = sha256((ROOT / "dist/zugumi.js").read_bytes()).hexdigest()

    def read(filename):
        return json.loads((GALLERY.parent / filename).read_text())

    summary = read("summary.json")
    for engine in ("chromium", "webkit"):
        assert read(f"107-{engine}.json")["coreSHA256"] == expected
        assert read(f"examples-{engine}.json")["bundles"]["rc11"] == expected
        assert read(f"timing-{engine}.json")["sourceBundles"]["rc11"] == expected
        assert summary["browsers"][engine]["sources"]["rc11"] == expected
    with browser_session(engine=args.browser, strict=True) as (context, env, network):
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(GALLERY.as_uri() + "?case=service-identifiers&paper=A4")
        assert (
            page.evaluate("globalThis.ZugumiFitProofs")
            == read("examples-chromium.json")["cases"]
        )
        for engine in ("chromium", "webkit"):
            times = page.evaluate(
                "engine => globalThis.ZugumiFitTiming[engine]", engine
            )
            for case, measurements in read(f"timing-{engine}.json")["cases"].items():
                assert times[case]["rc11"] == measurements["rc11"]["medianMs"]
            for paper in ("A4", "A5"):
                card = page.evaluate(
                    "([e,p])=>globalThis.ZugumiFitSummary[e][p]", [engine, paper]
                )
                assert (
                    card["totals"]
                    == summary["browsers"][engine]["papers"][paper]["totals"]
                )
        assert page.locator("#sample").input_value() == "service-identifiers"
        assert page.locator("#paper").input_value() == "A4"
        for width in (393, 1280):
            page.set_viewport_size({"width": width, "height": 900})
            checked = 0
            cases = page.locator("#sample option").evaluate_all(
                "(options) => options.map(o => o.value)"
            )
            assert len(cases) == 6
            for sample in cases:
                page.locator("#sample").select_option(sample)
                papers = page.locator("#paper option").evaluate_all(
                    "(options) => options.map(o => o.value)"
                )
                for paper in papers:
                    page.locator("#paper").select_option(paper)
                    page.locator(".sheet img").evaluate_all(
                        "(images) => Promise.all(images.map(i => i.decode()))"
                    )
                    assert page.locator("#trials .selected").count() == 1
                    assert page.locator("#parts tr").count() == 6
                    assert page.locator(".sheet img").count() == 2
                    assert (
                        page.locator("#source").get_attribute("href")
                        == f"sources/{sample}.mmd"
                    )
                    sizes = page.locator(".sheet").evaluate_all(
                        "(sheets) => sheets.map(s => [s.offsetLeft,s.offsetTop])"
                    )
                    assert (sizes[0][0] == sizes[1][0]) == (width < 620)
                    assert (sizes[0][1] == sizes[1][1]) == (width >= 620)
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth"
                    )
                    checked += 1
            assert checked == 11
            assert page.locator("#summaries tr").count() == 2
            assert page.locator("#timings tr").count() == 9
            assert not errors, errors
            report[width] = checked
            if args.captures:
                args.captures.mkdir(exist_ok=True, parents=True)
                page.locator("#sample").select_option("service-responsibilities")
                page.locator("#paper").select_option("A5")
                page.locator(".sheet img").evaluate_all(
                    "(images) => Promise.all(images.map(i => i.decode()))"
                )
                page.screenshot(
                    path=args.captures / f"auto-gallery-{args.browser}-{width}.png",
                    full_page=True,
                )
        assert not network, network
        for path in page.locator("a[href]").evaluate_all(
            "(links) => links.map(a => a.getAttribute('href'))"
        ):
            if not path.startswith("file:"):
                assert (GALLERY.parent / path).is_file(), path
    write_json(
        args.output or GALLERY.with_name(f"gallery-{args.browser}.json"),
        {
            "browser": env[args.browser],
            "renderedPairsPerViewport": report,
            "externalRequests": network,
            "pageErrors": errors,
        },
    )
    print(args.browser, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--captures", type=Path)
    parser.add_argument("--output", type=Path)
    inspect(parser.parse_args())
