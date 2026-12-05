"""Render the authored coverage manuscripts and check the shipped SVG against their contracts."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from functools import partial
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from browser_env import DIFFERENCES, ROOT, browser_session, clean_consumer, render, write_json
from corpus import EXTERNAL, THEMES
from coverage_geometry import MEASURE_TEXT, examine_svg, require

SOURCE = ROOT / "fixtures/coverage"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inspect_result(
    host, case, result, source, theme, baseline, view_render, *, paper=None
):
    require(result["source"] == source, "原文が変わった")
    requested = case.get("expectDiagnosticByPaper", {}).get(
        paper, case.get("expectDiagnostic")
    )
    if baseline and case.get("legacyDiagnostic"):
        requested = case["legacyDiagnostic"]
    adapted_fit = not baseline and theme in case.get("expectFitByPaper", {}).get(paper, [])
    if adapted_fit:
        requested = None
    required_paths = [] if baseline else case.get("expectThemeDifferences", {}).get(theme, [])
    actual = [d["code"] for d in result["diagnostics"]]
    if required_paths:
        expected = sorted(("theme-unapplied", p) for p in required_paths)
        require(not result["ok"] and "svg" not in result, "必須の色が異なる校正結果を生成した")
        require(sorted((d["code"], d["path"]) for d in result["diagnostics"]) == expected,
                f"必須テーマ指定の診断が異なる {result['diagnostics']}")
        result = view_render(allowThemeDifferences=[*DIFFERENCES, *required_paths])
        require(result["ok"] and result["fits"] and result["source"] == source,
                "指定した差異を許容した閲覧結果を生成できない")
        require(sorted((d["code"], d["path"]) for d in result["diagnostics"]) == expected,
                "差異を許容した閲覧結果で診断が失われた")
        colors = host.evaluate("""({ text, rules }) => {
          const pen = document.createElement('canvas').getContext('2d');
          const colorsOf = marks => [...new Set(marks.map(mark => {
            pen.fillStyle = mark.color;
            return pen.fillStyle;
          }))].sort();
          return {ink:colorsOf(text), rule:colorsOf(rules)};
        }""", result["appearance"])
        for path in required_paths:
            name = path.removeprefix("colors.")
            require(any(value != EXTERNAL["colors"][name] for value in colors[name]),
                    f"実際の配色に相違がない {path}")
        row = {"status": "diagnostic", "diagnostic": "theme-unapplied",
               "paths": required_paths, "observedColors": colors, "viewWithThemeDifferences": True}
    elif requested:
        require(
            not result["ok"] and "svg" not in result,
            f"校正時に拒否する原稿をSVG化した {requested}",
        )
        require(actual == [requested], f"想定した診断 {requested}, 実際 {actual}")
        diag = result["diagnostics"][0]
        require(
            diag["engine"] == "print"
            and bool(diag.get("path"))
            and bool(diag.get("message")),
            "診断対象・本文がない",
        )
        row = {"status": "diagnostic", "diagnostic": requested, "path": diag["path"]}
        if requested != "paper.overflow":
            return row, None
        require(
            diag["path"] == "paper.heightPt" and diag["actual"] > diag["expected"],
            "高さ超過の根拠",
        )
        result = view_render()
        require(
            result["ok"]
            and not result["fits"]
            and result["source"] == source
            and [d["code"] for d in result["diagnostics"]] == [requested],
            "超過の閲覧表示",
        )
        row["view"] = True
    else:
        require(result["ok"] and not actual, f"有効な校正原稿を描けない {actual}")
        row = {"status": "fit"}
        if adapted_fit:
            fit = result["layout"]["printFit"]
            available = result["paper"]["heightPt"]
            used = result["placement"]["after"]["heightPt"]
            require(result["fits"] and used <= available + 0.002, "高さ調整後も本文を超える")
            require(fit["smallestTextPt"] >= 8, "本文に収めた文字が8 ptを下回る")
            fixed = render(host, source, theme=EXTERNAL if theme == "shiokaze" else theme,
                           paper=paper, paperFit="fixed", mode="proof")
            require(not fixed["ok"] and "svg" not in fixed, "固定組版での高さ不足を再現できない")
            diagnostics = fixed["diagnostics"]
            require(len(diagnostics) == 1 and diagnostics[0]["code"] == "paper.overflow"
                    and diagnostics[0]["path"] == "paper.heightPt"
                    and diagnostics[0]["actual"] > available, "固定組版の高さ超過に根拠がない")
            row["paperFit"] = {"strategy": fit["strategy"], "availableHeightPt": available,
                               "fixedHeightPt": diagnostics[0]["actual"], "heightPt": used,
                               "smallestTextPt": fit["smallestTextPt"]}
    require(result["theme"]["id"] == theme, f"適用テーマ {theme}")
    if case.get("nativeType"):
        native = result["nativeLayout"]
        require(native["diagramType"] == case["nativeType"] and result["fits"], "紙面と図種を維持する")
        root = ET.fromstring(result["svg"])
        labels = ["".join(el.itertext()) for el in root.iter("{http://www.w3.org/2000/svg}text")]
        text = "".join("".join(labels).split())
        require(all("".join(anchor.split()) in text for anchor in case["anchors"]), "原稿の表示文字を維持する")
        require(not native["outsideLabels"], "文字が図の外にある")
        return {**row, "diagramType": native["diagramType"], "textLines": len(labels), "frameEnds": []}, result["svg"]
    geometry = examine_svg(case, result, bool(requested), baseline=baseline)
    ink = host.evaluate(
        MEASURE_TEXT,
        {
            "svg": result["svg"],
            "headings": result["layout"]["groups"],
            "theme": EXTERNAL if theme == "shiokaze" else theme,
            "fontSizes": case.get("fontSizes", {}),
        },
    )
    require(not ink["issues"], f"実フォントの文字が領域外 {ink['issues'][:2]}")
    geometry.update(textLines=ink["lines"], minTextBoxInsetPx=round(ink["minimum"], 4))
    paint_issues = geometry.pop("paintIssues")
    require(not paint_issues, f"紙面外に描画罫がある {paint_issues}")
    if not baseline and not requested:
        # These manuscripts, unlike the overflow control, are short enough
        # for the intended 1.25 em treatment; do not silently reduce the target.
        for frame in geometry["frameEnds"]:
            white = frame.get("minMemberEm")
            require(
                white is None or white >= 1.249,
                f"枠 {frame['group']} の読み終わり側の白地 {white} em < 1.25 em",
            )
    return row | geometry, result["svg"]


def read_cases():
    manifest = SOURCE / "manifest.json"
    cases = json.loads(manifest.read_text())["cases"]
    ids = [c["id"] for c in cases]
    require(len(ids) == len(set(ids)), "原稿IDが重複")
    require(
        set(ids) == {p.stem for p in SOURCE.glob("*.mmd")}, "原稿と目録が一致しない"
    )
    texts = {i: (SOURCE / (i + ".mmd")).read_text() for i in ids}
    return cases, texts, digest(manifest.read_bytes())


def matrix(dist, browser, baseline, previous_report, specimens):
    cases, texts, manifest_sha = read_cases()
    previous = None
    if previous_report:
        previous = json.loads(previous_report.read_text())
        require(
            previous["manifestSHA256"] == manifest_sha
            and previous["environment"]["engine"] == browser,
            "比較用の原稿・ブラウザーが異なる",
        )
        require(
            previous["sourceSHA256"]
            == {i: digest(s.encode()) for i, s in texts.items()},
            "比較用の原稿の内容が異なる",
        )
        require(previous["totals"]["failures"] == 0, "比較元に未説明の異常")
        previous = {(r["case"], r["theme"], r["paper"]): r for r in previous["results"]}
    if specimens:
        specimens.mkdir(parents=True, exist_ok=True)
    # clean_consumer supplies the locked Mermaid parser from the local tree.
    # The comparison engines and the public API come from the named distribution.
    runtime = ["zugumi.js", "beautiful-1.1.3.js"]
    vendor = ROOT / "comparison/vendor/mermaid-12.2.0.min.js"
    original_vendor = dist.parent / "comparison/vendor" / vendor.name
    if original_vendor.is_file():
        require(
            digest(original_vendor.read_bytes()) == digest(vendor.read_bytes()),
            "Mermaid 配布物が異なる",
        )
    files = {n: digest((dist / n).read_bytes()) for n in runtime}
    files[vendor.name] = digest(vendor.read_bytes())
    rows = []
    failures = []
    with TemporaryDirectory(prefix="zugumi-coverage-") as temporary:
        # Take one immutable snapshot even when a development build runs concurrently.
        frozen = Path(temporary)
        for name in runtime:
            copyfile(dist / name, frozen / name)
            require(
                digest((frozen / name).read_bytes()) == files[name],
                "検証開始時に配布物が変わった",
            )
        with (
            browser_session(engine=browser, strict=True) as (
                context,
                environment,
                network,
            ),
            clean_consumer(context, dist=frozen) as host,
        ):
            version = host.evaluate("Zugumi.version")
            if baseline:
                require(version == "0.1.0-rc.5", "基準はRC5の配布物を使用")
            for case in cases:
                cid = case["id"]
                source = texts[cid]
                for theme in THEMES:
                    request_theme = EXTERNAL if theme == "shiokaze" else theme
                    for paper in ("A4", "A5"):
                        selection = {"case": cid, "theme": theme, "paper": paper}
                        try:
                            opts = {"theme": request_theme, "paper": paper}
                            result = render(host, source, mode="proof", **opts)

                            view_render = partial(
                                render,
                                host,
                                source,
                                mode="view",
                                allowOverflow=True,
                                **opts,
                            )
                            row, svg = inspect_result(
                                host,
                                case,
                                result,
                                source,
                                theme,
                                baseline,
                                view_render,
                                paper=paper,
                            )
                            if previous is not None and not case.get("legacyDiagnostic"):
                                prior = previous[(cid, theme, paper)]
                                expected = (prior["status"], prior.get("diagnostic"))
                                if theme in case.get("expectFitByPaper", {}).get(paper, []):
                                    require(expected == ("diagnostic", "paper.overflow"),
                                            "比較元で校正時の紙面超過が再現していない")
                                    expected = ("fit", None)
                                require((row["status"], row.get("diagnostic")) == expected,
                                        "旧版からの収容・診断の変化")
                            if svg and specimens and theme == "shiokaze":
                                (specimens / f"{cid}-{paper.lower()}.svg").write_text(
                                    svg
                                )
                            rows.append(selection | row)
                        except (
                            AssertionError,
                            ValueError,
                            KeyError,
                            TypeError,
                            ET.ParseError,
                        ) as error:
                            issue = selection | {"error": str(error)}
                            failures.append(issue)
                            rows.append(issue | {"status": "failure"})
            attempts = len(cases) * len(THEMES) * 2
            require(len(rows) == attempts, "検査件数が一致しない")
            require(not network, f"外部通信 {network}")
    status = Counter(r["status"] for r in rows)
    diagnostics = Counter(r["diagnostic"] for r in rows if "diagnostic" in r)
    spaces = [
        f["minMemberEm"]
        for r in rows
        for f in r.get("frameEnds", [])
        if "minMemberEm" in f
    ]
    return {
        "version": version,
        "environment": environment,
        "bundleSHA256": files,
        "manifestSHA256": manifest_sha,
        "sourceSHA256": {i: digest(s.encode()) for i, s in texts.items()},
        "papers": ["A4", "A5"],
        "themes": THEMES,
        "contract": "校正時の期待結果は各原稿のmanifestで固定。超過時の閲覧も検証。白地はノードのインク外縁から罫の内縁まで。BTのみ見出しの下端から測定。",
        "totals": {
            "manuscripts": len(cases),
            "proofRuns": len(rows),
            "fit": status["fit"],
            "expectedDiagnostics": status["diagnostic"],
            "overflowViewRuns": sum(bool(r.get("view")) for r in rows),
            "themeDifferenceViewRuns": sum(bool(r.get("viewWithThemeDifferences")) for r in rows),
            "diagnosticsByCode": dict(diagnostics),
            "externalRequests": len(network),
            "checkedFrameEnds": len(spaces),
            "checkedTextLines": sum(r.get("textLines", 0) for r in rows),
            "belowFullFrameWhite": sum(x < 1.249 for x in spaces),
            "minWhiteEm": min(spaces, default=None),
            "failures": len(failures),
        },
        "failures": failures,
        "results": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument(
        "--baseline", action="store_true", help="RC5の配布物を旧仕様の基準として測定"
    )
    parser.add_argument("--previous", type=Path, help="同じブラウザーの基準レポート")
    parser.add_argument(
        "--specimens", type=Path, help="外部テーマの単体SVGを各用紙で出力"
    )
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    report = matrix(
        options.dist.resolve(),
        options.browser,
        options.baseline,
        options.previous,
        options.specimens,
    )
    write_json(options.output, report)
    print(report["version"], options.browser, report["totals"])
    if report["failures"]:
        for failure in report["failures"][:8]:
            print(failure, file=sys.stderr)
        sys.exit(1)
