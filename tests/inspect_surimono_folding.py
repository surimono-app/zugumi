"""Check the actual pinned Surimono pagination and saved SVG index with folded inputs."""

import argparse
import re
import sys
from collections import Counter
from functools import partial
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import host_roundtrip_driver as host
from browser_env import ROOT, browser_session, clean_consumer, write_json
from coverage_geometry import NS, child, indexed, markers_of

# These examples put each directed edge on its own line. Decode that narrow
# fixture notation independently of the application's Mermaid layout data.
AUTHORED_EDGE = re.compile(
    r"^\s*(\w+)(?:\[.*?\]|\{.*?\}|\(.*?\))?\s+(-->|-\.->)(?:\|([^|]+)\|)?\s*(\w+)",
    re.MULTILINE,
)


def check_export(page, markup, _paper, name, labels, *, source, tail):
    svg = ET.fromstring(markup)
    markers = indexed(svg.iter(NS + "marker"), "id")
    captions = {
        g.get("data-edge-label"): "".join(g.itertext())
        for g in svg.iter(NS + "g")
        if "data-edge-label" in g.attrib
    }
    observed = Counter()
    for group in svg.iter(NS + "g"):
        if "data-edge" not in group.attrib:
            continue
        path = child(group, "data-zg-rule", "edge")
        assert markers_of(path, markers) == ("none", "arrow_point")
        key = (
            group.get("data-start"),
            group.get("data-end"),
            path.get("stroke-dasharray", "none") != "none",
            captions.get(group.get("data-edge"), ""),
        )
        observed[key] += 1
    expected = Counter(
        (start, end, style == "-.->", label)
        for start, style, label, end in AUTHORED_EDGE.findall(source)
    )
    assert expected and observed == expected, (name, observed, expected)
    physical = page.evaluate("() => attempts[0].result.placement.after")
    opened = host.reopen_saved(
        page.context, markup, labels, physical, tail=tail, filename="折り返し原図.svg"
    )
    return {"authoredEdgesVerified": expected.total(), "standaloneSVG": opened}


def verify(browser, dist):
    scripts = host.read_upstream()
    horizontal = (ROOT / "fixtures/folding/edition-long-lr.mmd").read_text()
    branch = (ROOT / "fixtures/folding/edition-branch-tb.mmd").read_text()
    with (
        browser_session(engine=browser, strict=True) as (context, env, network),
        clean_consumer(context, dist=dist) as page,
    ):
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.emulate_media(media="print")
        page.add_style_tag(
            content="\n".join(
                (host.UPSTREAM / name).read_text()
                for name in ("common.css", "paper.css")
            )
        )
        page.evaluate((dist / "surimono-bridge.js").read_text())
        width, height = host.PAPER["A5"]
        host.reset_page(page, width)
        straight = host.mount(page, horizontal, width, height)
        assert not straight["ok"] and straight["source"] == horizontal
        assert [
            d["path"] for d in straight["diagnostics"] if d["code"] == "paper.overflow"
        ] == ["paper.widthPt"]
        # The bridge must reject invalid options without replacing the author's manuscript.
        invalid = host.mount(
            page, horizontal, width, height, request={"paperFold": True}
        )
        assert (
            not invalid["ok"]
            and invalid["isPre"]
            and invalid["diagnostics"][0]["path"] == "paperFold"
        )
        records = []
        for name, source, policy, axis, blocks, tail in [
            ("horizontal", horizontal, "linear", "rows", 0, "台帳を閉じる"),
            (
                "right-to-left",
                horizontal.replace("flowchart LR", "flowchart RL"),
                "linear",
                "rows",
                0,
                "台帳を閉じる",
            ),
            ("branch", branch, "branches", "columns", 1, "台帳を閉じる"),
            (
                "bottom-to-top-branch",
                branch.replace("flowchart TB", "flowchart BT"),
                "branches",
                "columns",
                1,
                "台帳を閉じる",
            ),
            ("short", host.SHORT, "branches", None, 0, "校了する"),
        ]:
            report = host.one_case(
                page,
                scripts,
                name,
                source,
                request={"paperFold": policy},
                expect="whole",
                visual=partial(check_export, source=source, tail=tail),
            )
            fold = page.evaluate("() => attempts[0].result.layout.fold ?? null")
            if axis:
                assert (
                    fold
                    and fold["axis"] == axis
                    and fold["lanes"] >= 2
                    and fold["branchBlocks"] == blocks
                ), (name, report, fold)
            else:
                assert fold is None
            assert report["fitsOnePageBeforeFit"] and report["scaleAfterFit"] >= 0.999
            report["savedSVG"] = report.pop("pdf")
            report["fold"] = fold
            records.append(report)

        # Measured block width, not the nominal A5 body width, sets the number of rows.
        # The margin models a narrow manuscript column in Surimono's print stylesheet.
        style_tag = page.add_style_tag(
            content=".mermaid-block{margin-inline:60px!important}"
        )
        try:
            for scale in (1, 0.8):
                narrow = host.one_case(
                    page,
                    scripts,
                    f"narrow-at-{scale}",
                    horizontal,
                    request={"paperFold": "linear"},
                    expect="whole",
                    scale=scale,
                )
                state = page.evaluate(
                    "() => ({ fold: attempts[0].result.layout.fold, paper: attempts[0].result.paper })"
                )
                assert state["fold"]["lanes"] > records[0]["fold"]["lanes"]
                assert (
                    state["paper"]["widthPt"] < 240
                    and state["paper"]["plannedScale"] == scale
                )
                assert narrow["scaleAfterFit"] >= 0.9999
                narrow.update(state)
                records.append(narrow)
        finally:
            style_tag.evaluate("tag => tag.remove()")
        # A4 can hold the original branch. Only the optional elongated policy can recompose it.
        for trigger, folded in (("overflow", False), ("elongated", True)):
            report = host.one_case(
                page,
                scripts,
                f"a4-branch-{trigger}",
                branch,
                paper="A4",
                request={"paperFold": "branches", "paperFoldWhen": trigger},
                expect="whole",
            )
            info = page.evaluate("() => attempts[0].result.layout.fold ?? null")
            assert bool(info) == folded, (trigger, info)
            report["fold"] = info
            records.append(report)
        # Unsupported grouped geometry still reaches native strip pagination and the single SVG index.
        split = host.one_case(
            page,
            scripts,
            "grouped-fallback",
            host.grouped(7, 5),
            request={"paperFold": "branches"},
            expect="split",
        )
        assert not split["fitsOnePageBeforeFit"] and page.evaluate(
            "() => !attempts[0].result.layout.fold"
        )
        records.append(split)
        assert not errors and not network, (errors, network)
        return {
            "browser": env[browser],
            "surimonoCommit": host.UPSTREAM_SHA,
            "runtimeSHA256": {
                name: sha256((dist / name).read_bytes()).hexdigest()
                for name in ("zugumi.js", "surimono-bridge.js")
            },
            "sourceSHA256": host.UPSTREAM_FILES,
            "cases": records,
            "invalidOptionPreservesSource": True,
            "externalRequests": network,
            "pageErrors": errors,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = verify(args.browser, args.dist)
    if args.output:
        write_json(args.output, report)
    for row in report["cases"]:
        print(row["case"], row.get("fold"), row["strips"], row["scaleAfterFit"])
