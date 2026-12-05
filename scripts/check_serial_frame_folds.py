"""Compare the reported four-row manuscript and A5 return, shortcut and nested cases."""

from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from check_connected_frames import marker_crossings
from check_folded_papers import specimens
from check_large_manuscripts import documents
from collect_paper_examples import stats, unchanged_meaning
from generate_route_manuscripts import Case
from make_reading_atlas import EmbeddedFaces


EXAMPLE = "framed-sections-RL-28"
MANUAL = {"paperFold": "branches", "paperFoldLanes": 4, "paperFoldStyle": "return"}


def configurations():
    for case in documents():
        if case.motif == "framed-sections":
            for size in ("A4", "A5"):
                for mode in ("manual", "auto"):
                    yield case, size, mode
        if case.key == "parallel-review-RL-12":
            yield case, "A4", "auto"
        if case.motif == "shortcuts" and (
            case.direction in ("LR", "RL") or len(case.labels) == 28
        ):
            yield case, "A5", "auto"
        if case.motif == "split-sections" and case.direction in ("LR", "RL") and len(case.labels) == 12:
            yield case, "A5", "auto"
    for key, (kind, source, labels, edges) in specimens().items():
        if key not in ("cycle-LR", "cycle-RL", "nested-LR", "nested-RL"):
            continue
        parents = {**dict.fromkeys(labels, "inner"), "inner": "frame"} if kind == "nested" else {}
        expected = [[a, b, "none", "arrow_point", caption] for a, b, _, caption in edges]
        yield Case(key, kind, key[-2:], source, "shoseki", "A5", labels, parents, expected, {}), "A5", "auto"


def summarize(result):
    layout = result["layout"]
    return {
        **stats(result),
        "minimumNodePt": round(min(n["label"]["font"]["size"] for n in layout["nodes"]) * 0.75, 3),
        "crampedNodes":sum(len(n["label"]["lines"])>=3 and sum(len(line.strip())==1 for line in n["label"]["lines"]) >= len(n["label"]["lines"])/2 for n in layout["nodes"]),
        "maximumNodeLines": max(len(n["label"]["lines"]) for n in layout["nodes"]),
        "groupDirections": {g["id"]: g["direction"] for g in layout["groups"]},
        "foreignShaftAcrossMarkers": marker_crossings(layout),
    }


def check(args):
    inspect = (ROOT / "scripts/inspect_route_manuscript.js").read_text()
    faces = EmbeddedFaces() if args.svg_dir else None
    if args.svg_dir:
        args.svg_dir.mkdir(parents=True, exist_ok=True)
    report, bad, paired = [], [], []
    with (
        browser_session(engine=args.browser) as (context, env, external),
        clean_consumer(context, dist=args.dist, with_beautiful=False) as page,
    ):
        for case, size, mode in configurations():
            options = MANUAL if mode == "manual" else {"paperFold": "auto"}
            theme = "benigara" if case.key == EXAMPLE else case.theme
            spec = {**asdict(case), "theme": theme, "paper": size, "mode": "proof", "inspectOutput": True, "inspectLayout": True, **options}
            inspected = page.evaluate(inspect, spec)
            row = {
                "source": case.key, "paper": size, "mode": mode, "theme": theme,
                "sourceSHA256": sha256(case.source.encode()).hexdigest(),
                "inkIssues": inspected.get("issues", []),
                "elapsedMs": round(inspected["elapsedMs"], 1),
                "checkedTerminals": inspected.get("checkedTerminals", 0),
            }
            result = inspected
            row["ok"] = result["ok"]
            row["diagnostics"] = result["diagnostics"]
            if result["ok"]:
                row.update(summarize({**result, "diagnostics":[{"code":code} for code in result["diagnostics"]]}))
            if case.key == EXAMPLE and mode == "manual" and result["ok"]:
                if args.svg_dir:
                    (args.svg_dir / f"{case.key}-{size}-after.svg").write_text(faces.include(result["svg"]))
                if args.previous:
                    paired.append((case, size, theme, row, unchanged_meaning(result["svg"])))
            report.append(row)
            if (not result["ok"] or not row["fits"] or row["diagnostics"] or row["scale"] != 1
                    or row["inkIssues"] or row["foreignShaftAcrossMarkers"]
                    or row.get("semanticMatch") is False
                    or mode == "manual" and (row["fold"] or {}).get("lanes") != 4
                    or case.key == EXAMPLE and row["crossings"]
                    or case.key == "parallel-review-RL-12" and row["crampedNodes"]):
                bad.append(row)
        if args.previous:
            with clean_consumer(context, dist=args.previous, with_beautiful=False) as baseline:
                for case, size, theme, row, meaning in paired:
                    old = render(baseline, case.source, theme=theme, paper=size,
                                 mode="view", allowOverflow=True, **MANUAL)
                    row["before"] = summarize(old)
                    row["semanticMatch"] = unchanged_meaning(old["svg"]) == meaning
                    if not row["semanticMatch"]:
                        bad.append(row)
                    if args.svg_dir:
                        (args.svg_dir / f"{case.key}-{size}-before.svg").write_text(faces.include(old["svg"]))
        assert not external
        version = env[args.browser]
    result = {"browser": args.browser, "version": version,
              "bundleSHA256": sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
              "cases": report}
    if args.previous:
        result["previousSHA256"] = sha256((args.previous / "zugumi.js").read_bytes()).hexdigest()
    write_json(args.output, result)
    if bad:
        for row in bad:
            print(row["source"], row["paper"], row["mode"], row["inkIssues"], row["diagnostics"], row.get("foreignShaftAcrossMarkers"), row.get("semanticMatch"))
        raise SystemExit(f"{len(bad)} of {len(report)} configurations failed")
    print(f"{version}: {len(report)} printable configurations, all checks passed")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous", type=Path, help="RC9 distribution for the submitted four-row comparison")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--svg-dir", type=Path)
    check(parser.parse_args())
