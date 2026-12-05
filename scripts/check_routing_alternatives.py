"""Reproduce the same-width nested frame example and audit alternatives for a crowded manuscript."""

import json
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from check_crossing_changes import intersect
from collect_paper_examples import stats, unchanged_meaning
from generate_route_manuscripts import cases
from theme_gallery import standalone_svg


def emit(out, tag, source, theme, appearance, svg, assets):
    standalone, _ = standalone_svg(svg, assets)
    (out / f"{tag}.svg").write_text(standalone)
    if appearance.get("paddingPt") not in (None, 3, 5, 7):
        return
    write_json(
        out / f"{tag}.zugumi.json",
        {
            "format": "zugumi-comparison",
            "version": 1,
            "manuscript": "decision",
            "mode": "proof",
            "engine": "print",
            "theme": theme,
            "source": source,
            "appearance": appearance,
        },
    )


def run(args):
    manuscripts = {c.key: c for c in cases()}
    if args.case not in manuscripts:
        raise ValueError(args.case)
    case = manuscripts[args.case]
    out = args.output / case.key
    out.mkdir(parents=True, exist_ok=True)
    source_header, body = case.source.split("\n", 1)
    axes = (
        [case.direction]
        if case.key == "nested-exit-LR-11"
        else [case.direction]
        + [d for d in ("TB", "BT", "LR", "RL") if d != case.direction]
    )
    assets = json.loads(
        (ROOT / "comparison/font-data.js").read_text().split(" = ", 1)[1].rstrip(";\n")
    )
    assert source_header == f"flowchart {case.direction}"
    results = {}
    for engine in ["chromium", "webkit"]:
        rows = []
        with (
            browser_session(strict=True, engine=engine) as (ctx, env, network),
            clean_consumer(ctx, dist=args.baseline_dist) as old,
            clean_consumer(ctx, dist=args.candidate_dist) as new,
        ):
            before = render(
                old, case.source, theme=case.theme, paper=case.paper, mode="proof"
            )
            assert before["ok"], before["diagnostics"]
            truth = unchanged_meaning(before["svg"])
            baseline = stats(before)
            if engine == "chromium" and case.key == "nested-exit-LR-11":
                # The old graph can be inspected or printed in its original geometry.
                standalone, _ = standalone_svg(before["svg"], assets)
                (out / "rc6.svg").write_text(standalone)
            for axis in axes:
                source = f"flowchart {axis}\n{body}"
                for paper in [case.paper, "A4" if case.paper == "A5" else "A5"]:
                    for padding in [None, 3, 4, 5, 6, 7]:
                        appearance = {} if padding is None else {"paddingPt": padding}
                        result = render(
                            new,
                            source,
                            theme=case.theme,
                            paper=paper,
                            mode="proof",
                            appearance=appearance,
                        )
                        row = {
                            "direction": axis,
                            "paper": paper,
                            "paddingPt": padding,
                            "ok": result["ok"],
                            "diagnostics": [d["code"] for d in result["diagnostics"]],
                        }
                        if not result["ok"]:
                            assert "paper.overflow" in row["diagnostics"], row
                            rows.append(row)
                            continue
                        assert (
                            result["fits"] and unchanged_meaning(result["svg"]) == truth
                        )
                        row.update(stats(result))
                        if (
                            case.key == "nested-exit-LR-11"
                            and axis == "LR"
                            and paper == "A5"
                            and padding is None
                        ):
                            old_model, model = before["layout"], result["layout"]
                            assert (baseline["crossings"], row["crossings"]) == (5, 0)
                            assert (
                                baseline["widthMm"] == row["widthMm"]
                                and row["heightMm"] > baseline["heightMm"]
                            )
                            for field in ["nodes", "groups"]:
                                boxes = {n["id"]: n for n in old_model[field]}
                                for n in model[field]:
                                    old_box = boxes[n["id"]]
                                    assert (
                                        abs(n["x"] - old_box["x"]) < 0.01
                                        and old_box["width"] == n["width"]
                                    )
                                    if field == "nodes":
                                        assert (
                                            old_box["height"] == n["height"]
                                            and old_box["label"]["lines"]
                                            == n["label"]["lines"]
                                        )
                            row["unchangedHorizontalGeometry"] = True
                        if (
                            engine == "chromium"
                            and paper == case.paper
                            and axis == case.direction
                            and (
                                padding is None
                                or case.key != "nested-exit-LR-11"
                                and padding in (3, 6)
                            )
                        ):
                            emit(
                                out,
                                f"{axis}-{paper}-{padding or 'standard'}",
                                source,
                                case.theme,
                                appearance,
                                result["svg"],
                                assets,
                            )
                        rows.append(row)
            imported = {}
            if case.key == "nested-exit-LR-01":
                workbench = ctx.new_page()
                workbench.goto((ROOT / "comparison/index.html").as_uri())
                workbench.wait_for_selector('#papers[aria-busy="false"]')
                workbench.locator("#open-editor").click()
                for tag, pad, expected_crossings in (
                    ("standard", "", 3),
                    ("3", "3", 0),
                ):
                    file = out / f"LR-A5-{tag}.zugumi.json"
                    workbench.locator("#import-file").set_input_files(file)
                    workbench.wait_for_function(
                        "s => document.querySelector('#source').textContent === s.source && document.querySelector('#padding-pt').value === s.pad && document.querySelector('#papers').getAttribute('aria-busy') === 'false'",
                        arg={"source": case.source, "pad": pad},
                    )
                    exported = workbench.locator(
                        '[data-size="A5"] .drawing svg'
                    ).evaluate("s=>s.outerHTML")
                    actual = len(intersect(exported))
                    assert (
                        actual == expected_crossings
                        and unchanged_meaning(exported) == truth
                    )
                    assert workbench.locator('[data-size="A5"] .save').is_visible()
                    imported[file.name] = {
                        "crossings": actual,
                        "manuscriptMatched": True,
                    }
                workbench.close()
            assert not network
            results[engine] = {
                "browser": env[engine],
                "baseline": baseline,
                "rows": rows,
                **({"importedA5Recipes": imported} if imported else {}),
            }
    write_json(
        out / "results.json",
        {
            "case": case.key,
            "source": case.source,
            "theme": case.theme,
            "paper": case.paper,
            "rc6BundleSHA256": sha256(
                (args.baseline_dist / "zugumi.js").read_bytes()
            ).hexdigest(),
            "rc7BundleSHA256": sha256(
                (args.candidate_dist / "zugumi.js").read_bytes()
            ).hexdigest(),
            "browsers": results,
        },
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--baseline-dist", type=Path, required=True)
    p.add_argument("--candidate-dist", type=Path, default=ROOT / "dist")
    p.add_argument("--output", type=Path, default=ROOT / "evidence/rc7/routing")
    p.add_argument("--case", default="nested-exit-LR-11")
    run(p.parse_args())
