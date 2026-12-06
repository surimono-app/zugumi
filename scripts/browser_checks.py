"""Run independent acceptance checks against the built public API and browser page."""

import argparse
from host_browser_checks import check_host_details
from layout_browser_checks import check_print_details
from pathlib import Path
from time import monotonic
from xml.etree import ElementTree as ET
from browser_env import comparison_hashes
from browser_env import (
    bundle_hashes,
    ROOT,
    browser_session,
    clean_consumer,
    render,
    write_json,
)

SVG = "{http://www.w3.org/2000/svg}"
short = "flowchart TD\nA[原稿を読む] -->|校了| B[印刷する]"
parsed = lambda r: ET.fromstring(r["svg"])


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def good(r):
    require(r.get("ok"), str(r.get("diagnostics")))
    return r


def rejected(r, code=None):
    require(
        not r.get("ok") and "svg" not in r and r.get("source") is not None,
        str(r)[:1200],
    )
    if code:
        require(any(code in d["code"] for d in r["diagnostics"]), str(r["diagnostics"]))


def run(strict, browser):
    results = []

    def check(name, test):
        try:
            details = test()
            results.append({"name": name, "pass": True, "details": details})
            print("PASS", name)
        except Exception as ex:
            results.append({"name": name, "pass": False, "error": str(ex)[:2400]})
            print("FAIL", name, str(ex)[:800])

    with (
        browser_session(strict=strict, engine=browser) as (ctx, meta, net),
        clean_consumer(ctx) as page,
    ):
        for engine in ["mermaid", "beautiful", "print"]:

            def minimal(engine=engine):
                r = good(render(page, short, engine))
                require(r["engine"] == engine and r["fits"], str(r["diagnostics"]))
                root = parsed(r)
                require(
                    root.tag == SVG + "svg" and root.get("width", "").endswith("pt"),
                    "physical root missing",
                )
                for text in ["原稿を読む", "校了", "印刷する"]:
                    require(text in "".join(root.itertext()), text)
                require(len(r["placement"]["samples"]) >= 4, str(r["placement"]))
                return {
                    "viewBox": r["viewBox"],
                    "fonts": r["fonts"],
                    "samples": len(r["placement"]["samples"]),
                }

            check(f"最小図・使用方式・物理寸法 / {engine}", minimal)

        def pair():
            for name, expected in [("semicolon", False), ("newline", True)]:
                source = (ROOT / f"fixtures/corpus/{name}.mmd").read_text()
                r = render(page, source, "beautiful")
                if expected:
                    good(r)
                else:
                    rejected(r, "beautiful-incompatible")
                    rejected(
                        render(page, source, "beautiful", mode="view", fallbacks=[]),
                        "beautiful-incompatible",
                    )
                    r = good(
                        render(
                            page,
                            source,
                            "beautiful",
                            mode="view",
                            fallbacks=["mermaid"],
                        )
                    )
                    require(r["engine"] == "mermaid", r["engine"])
                text = "".join(parsed(r).itertext())
                require(all(s in text for s in "ABC"), text)
                outlines = [
                    e for e in parsed(r).iter() if e.get("data-zg-rule") == "edge"
                ]
                require(len(outlines) == 2, len(outlines))

        check("セミコロン欠落を拒否し、許可した閲覧のみ図単位で代替", pair)

        def layout():
            r = good(render(page))
            graph = r["layout"]
            require(
                (len(graph["nodes"]), len(graph["edges"]), len(graph["groups"]))
                == (14, 14, 2),
                "count",
            )
            fans = [e for e in graph["edges"] if e["end"] == "outline"]
            require(
                {e["start"] for e in fans} == {"coast", "woods", "excerpt"}, "incoming"
            )
            require(
                len({(e["points"][-1]["x"], e["points"][-1]["y"]) for e in fans}) == 3,
                "ports",
            )
            require(
                next(e for e in fans if e["start"] == "excerpt")["stroke"] == "dotted",
                "dotted",
            )
            require(
                next(e for e in graph["nodes"] if e["id"] == "outline")["label"][
                    "lines"
                ]
                == ["特集の構成を", "決める"],
                "break",
            )
            require(r["fits"], "A5")

        check("A5代表図の14ノード・14辺・2グループ・3合流・明示改行", layout)
        check_print_details(page, check)
        check_host_details(page, check)

        def final_candidate():
            s = "flowchart TD\nA[受付] --> B[完了]"
            without = render(
                page, s, engine="mermaid", mode="view", allowThemeDifferences=[]
            )
            rejected(without, "theme-unapplied")
            allowed = good(
                render(
                    page,
                    s,
                    engine="mermaid",
                    mode="view",
                    fallbacks=["print"],
                    allowThemeDifferences=[],
                )
            )
            require(
                allowed["engine"] == "print"
                and allowed["requestedEngine"] == "mermaid",
                allowed["diagnostics"],
            )
            require(
                any(d["code"] == "engine-substituted" for d in allowed["diagnostics"]),
                allowed["diagnostics"],
            )

        check("意味に加えて必須意匠も満たした最初の許可エンジンを選ぶ", final_candidate)

        def scale():
            r = page.evaluate(
                """async s=>Zugumi.renderDiagram({source:s,mermaid,paper:Zugumi.paperPreset('A5',15,0.8)})""",
                short,
            )
            good(r)
            pts = [
                x["effectivePt"]
                for x in r["placement"]["samples"]
                if x["kind"] == "edge"
            ]
            require(pts and all(abs(p - 7.5) < 0.001 for p in pts), pts)
            after = page.evaluate(
                "r=>Zugumi.inspectPlacement(r.paper,r.placement.before,r.placement.samples,r.minimums,0.9)",
                r,
            )
            require(
                not after["ok"]
                and any(
                    d["code"] == "paper.below-minimum" for d in after["diagnostics"]
                ),
                after,
            )

        check("0.8予定倍率と0.9追加縮小を実SVGで再検査", scale)

        def identity():
            pair = page.evaluate(
                """s=>Promise.all([1,2].map(()=>Zugumi.renderDiagram({source:s,mermaid})))""",
                short,
            )
            a, b = map(good, pair)
            ids = lambda r: {el.get("id") for el in parsed(r).iter() if el.get("id")}
            require(ids(a).isdisjoint(ids(b)) and ids(a), "id collision")

        check("並行描画した二つの単独SVGでIDを分離", identity)

        def brand():
            theme = {
                "schemaVersion": 1,
                "id": "brand",
                "version": "1",
                "colors": {"rule": "#123456"},
                "requiredProperties": ["colors.rule"],
            }
            s = "flowchart TD\nA[入稿] --> B[保存]\nstyle A stroke:#992233"
            proof = render(page, s, theme=theme)
            rejected(proof, "theme.source-conflict")
            d = next(
                d for d in proof["diagnostics"] if d["code"] == "theme.source-conflict"
            )
            require(d.get("actual") == "#992233" and d.get("expected") == "#123456", d)
            view = good(render(page, s, theme=theme, mode="view"))
            require(
                "#992233" in view["svg"] or "153, 34, 51" in view["svg"],
                "author stroke",
            )

        check("必須ブランド罫と原文の衝突を校正・閲覧で区別", brand)

        def font():
            theme = {
                "schemaVersion": 1,
                "id": "brand",
                "version": "1",
                "fonts": {"node": ["架空書体", "Noto Sans CJK JP"]},
                "requiredProperties": ["fonts.node"],
            }
            rejected(
                render(page, short, theme=theme, allowFontFallback=True),
                "font.unavailable",
            )
            r = good(
                render(page, short, theme=theme, mode="view", allowFontFallback=True)
            )
            require(r["fonts"]["node"] == "Noto Sans CJK JP", "fallback")
            require(
                any(d["code"] == "font.substitution" for d in r["diagnostics"]),
                r["diagnostics"],
            )

        check("ローカル書体がない時の校正拒否と許可された代替", font)

        def source_font():
            source = "flowchart TD\nA[観察] --> B[保存]\nstyle A font-family:ZugumiMissingLocalFace"
            for engine in ["print", "mermaid", "beautiful"]:
                rejected(render(page, source, engine), "font.source-unavailable")
                r = good(
                    render(page, source, engine, mode="view", allowFontFallback=True)
                )
                require(
                    r["source"] == source
                    and any(
                        d["code"] == "font.source-substitution"
                        for d in r["diagnostics"]
                    ),
                    str(r["diagnostics"]),
                )
                require(
                    "ZugumiMissingLocalFace" not in r["svg"], "unresolved source font"
                )

        check("原文で指定した書体も実環境で確認する", source_font)

        def abort_and_error():
            aborted = page.evaluate(
                """async s=>{const c=new AbortController();c.abort();return Zugumi.renderDiagram({source:s,signal:c.signal,mermaid});}""",
                short,
            )
            rejected(aborted, "aborted")
            invalid = render(page, "flowchart TD\nA -->", "mermaid")
            rejected(invalid)
            require(
                not any(d["code"] == "aborted" for d in invalid["diagnostics"]),
                "syntax vs abort",
            )

        check("構文エラーと中断済みの要求を区別", abort_and_error)

        def separates():
            with clean_consumer(ctx, with_beautiful=False) as minimalist:
                good(render(minimalist, short))
            with clean_consumer(ctx, with_mermaid=False) as beautiful_only:
                good(render(beautiful_only, short, "beautiful"))

        check("独立消費側で必要なエンジンだけをロード", separates)

        def ui():
            page.goto((ROOT / "comparison/index.html").as_uri())
            page.wait_for_selector("#papers[aria-busy=false]", timeout=60000)
            require(
                page.locator(".drawing svg").count() == 2,
                page.locator("#status").inner_text(),
            )
            for select, value in [
                ("theme", "shoseki"),
                ("engine", "beautiful"),
                ("manuscript", "newline"),
            ]:
                page.select_option("#" + select, value)
            page.wait_for_selector("#papers[aria-busy=false]", timeout=60000)
            require(
                "Beautiful Mermaid" in page.locator("#status").inner_text(),
                "stale control result",
            )
            require(
                page.locator("a.save:visible").count() == 2,
                page.locator("#status").inner_text(),
            )
            page.set_viewport_size({"width": 390, "height": 844})
            # Poll measured DOM state from the host. wait_for_function compiles
            # its predicate in the page, which this page's CSP intentionally blocks.
            deadline = monotonic() + 3
            while True:
                viewport = page.locator("html").evaluate(
                    "root => ({scrollWidth: root.scrollWidth, innerWidth: window.innerWidth})"
                )
                if viewport["scrollWidth"] <= viewport["innerWidth"]:
                    break
                require(monotonic() < deadline, f"390 px viewport overflow: {viewport}")
                page.wait_for_timeout(50)
            return {
                "viewport": viewport,
                "status": page.locator("#status").inner_text(),
                "downloads": [
                    link.get_attribute("download")
                    for link in page.locator("a.save:visible").all()
                ],
            }

        check("比較画面の切り替え、連続操作、390 px画面", ui)
        check("file://・オフラインで外部通信要求0件", lambda: require(not net, net))
    return {
        "bundleSHA256": bundle_hashes(),
        "comparisonSHA256": comparison_hashes(),
        "environment": meta,
        "checks": results,
        "networkRequests": net,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict-environment", action="store_true")
    ap.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    ap.add_argument("--report", type=Path)
    args = ap.parse_args()
    report = run(args.strict_environment, args.browser)
    write_json(args.report or ROOT / f"evidence/{args.browser}-tests.json", report)
    raise SystemExit(0 if all(r["pass"] for r in report["checks"]) else 1)
